
"""
Log Analyzer MVP - FastAPI Backend
Features: Upload/Paste logs, Regex parsing, LLM Analysis, Error counting
"""

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
from typing import Optional, List
import re
import os
import json
import httpx
from datetime import datetime

app = FastAPI(title="Log Analyzer MVP", version="1.0")

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# ============================================
# CONFIGURATION
# ============================================
# Set your LLM endpoint here. Examples:
# Ollama: "http://localhost:11434/api/generate"
# OpenAI: "https://api.openai.com/v1/chat/completions"
# Or any compatible API

LLM_API_URL = os.getenv("LLM_API_URL", "http://localhost:11434/api/generate")
LLM_MODEL = os.getenv("LLM_MODEL", "llama3.2")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")

# ============================================
# DATA MODELS
# ============================================

class LogEntry(BaseModel):
    timestamp: Optional[str] = None
    level: Optional[str] = None
    message: str
    raw: str

class AnalysisRequest(BaseModel):
    logs: str

class AnalysisResponse(BaseModel):
    issue: str
    cause: str
    fix: str
    severity: str

class ErrorStats(BaseModel):
    total_errors: int
    total_warnings: int
    total_info: int
    top_error: Optional[str] = None
    top_error_count: int = 0
    error_patterns: dict

class FullAnalysis(BaseModel):
    parsed_logs: List[LogEntry]
    stats: ErrorStats
    ai_analysis: AnalysisResponse
    summary: str

# ============================================
# REGEX PATTERNS FOR LOG PARSING
# ============================================

# Common timestamp patterns
TIMESTAMP_PATTERNS = [
    r'\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?',  # ISO 8601
    r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}',  # 04/25/2024 10:30:00
    r'\w{3} \d{1,2}, \d{4} \d{1,2}:\d{2}:\d{2}',  # Apr 25, 2024 10:30:00
    r'\d{2}-\w{3}-\d{4} \d{2}:\d{2}:\d{2}',  # 25-Apr-2024 10:30:00
    r'\d{2}:\d{2}:\d{2}',  # Simple time only
]

# Log level patterns
LEVEL_PATTERN = r'\b(DEBUG|INFO|WARN(?:ING)?|ERROR|FATAL|CRITICAL|TRACE)\b'

# Combined parser regex - tries to extract timestamp, level, and message
LOG_PATTERN = re.compile(
    r'^(?:' + '|'.join(f'({p})' for p in TIMESTAMP_PATTERNS) + r')?\s*'
    r'(?:\[?(' + LEVEL_PATTERN + r')\]?)?\s*'
    r'(.*)$',
    re.IGNORECASE
)

# ============================================
# PARSING FUNCTIONS
# ============================================

def parse_log_line(line: str) -> LogEntry:
    """Parse a single log line using regex."""
    line = line.strip()
    if not line:
        return LogEntry(message="", raw=line)

    # Try combined pattern
    match = LOG_PATTERN.match(line)

    if match:
        groups = match.groups()
        # Find which timestamp group matched (they're in order)
        timestamp = None
        level = None
        message = groups[-1] if groups[-1] else line

        # Extract timestamp from the first non-None group
        for g in groups[:-2]:  # Exclude level and message
            if g is not None:
                timestamp = g
                break

        # Extract level
        if groups[-2] is not None:
            level = groups[-2].upper()
            if level == 'WARN':
                level = 'WARNING'

        return LogEntry(
            timestamp=timestamp,
            level=level,
            message=message.strip(),
            raw=line
        )

    # Fallback: try to find level anywhere in the line
    level_match = re.search(LEVEL_PATTERN, line, re.IGNORECASE)
    level = level_match.group(1).upper() if level_match else None
    if level == 'WARN':
        level = 'WARNING'

    return LogEntry(
        timestamp=None,
        level=level,
        message=line,
        raw=line
    )

def parse_logs(log_text: str) -> List[LogEntry]:
    """Parse full log text into structured entries."""
    lines = log_text.strip().split('\n')
    parsed = []
    for line in lines:
        if line.strip():
            parsed.append(parse_log_line(line))
    return parsed

def compute_error_stats(logs: List[LogEntry]) -> ErrorStats:
    """Compute error statistics from parsed logs."""
    error_count = 0
    warn_count = 0
    info_count = 0
    error_messages = []

    for log in logs:
        if log.level:
            level = log.level.upper()
            if level == 'ERROR' or level == 'FATAL' or level == 'CRITICAL':
                error_count += 1
                error_messages.append(log.message)
            elif level == 'WARNING' or level == 'WARN':
                warn_count += 1
            elif level == 'INFO' or level == 'DEBUG' or level == 'TRACE':
                info_count += 1

    # Find top error by simple message similarity (first 50 chars)
    error_patterns = {}
    for msg in error_messages:
        key = msg[:60].strip()
        error_patterns[key] = error_patterns.get(key, 0) + 1

    top_error = None
    top_count = 0
    for pattern, count in error_patterns.items():
        if count > top_count:
            top_count = count
            top_error = pattern

    return ErrorStats(
        total_errors=error_count,
        total_warnings=warn_count,
        total_info=info_count,
        top_error=top_error,
        top_error_count=top_count,
        error_patterns=error_patterns
    )

# ============================================
# LLM ANALYSIS
# ============================================

ANALYSIS_PROMPT = """You are an expert DevOps engineer and system administrator. Analyze the following server logs and identify the main issue.

LOGS:
{logs}

Provide your analysis in this EXACT JSON format (no markdown, no code blocks, just raw JSON):
{{
    "issue": "Brief description of the main problem (1 sentence)",
    "cause": "Most likely root cause (1-2 sentences)",
    "fix": "Specific actionable fix (1-2 sentences)",
    "severity": "LOW|MEDIUM|HIGH|CRITICAL"
}}

Be concise and specific. Focus on the most critical issue. If logs look normal, say so."""

async def analyze_with_llm(logs_text: str) -> AnalysisResponse:
    """Send logs to LLM for analysis."""

    # Truncate if too long (keep last 4000 chars for context)
    truncated = logs_text[-4000:] if len(logs_text) > 4000 else logs_text

    prompt = ANALYSIS_PROMPT.format(logs=truncated)

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            # Ollama format
            if "ollama" in LLM_API_URL.lower() or ":11434" in LLM_API_URL:
                payload = {
                    "model": LLM_MODEL,
                    "prompt": prompt,
                    "stream": False,
                    "format": "json"
                }
                response = await client.post(LLM_API_URL, json=payload)
                result = response.json()
                content = result.get("response", "{}")

            # OpenAI-compatible format
            else:
                headers = {"Content-Type": "application/json"}
                if LLM_API_KEY:
                    headers["Authorization"] = f"Bearer {LLM_API_KEY}"

                payload = {
                    "model": LLM_MODEL,
                    "messages": [
                        {"role": "system", "content": "You are a log analysis expert. Respond only with valid JSON."},
                        {"role": "user", "content": prompt}
                    ],
                    "temperature": 0.3,
                    "max_tokens": 500
                }
                response = await client.post(LLM_API_URL, json=payload, headers=headers)
                result = response.json()
                content = result["choices"][0]["message"]["content"]

            # Parse JSON response
            content = content.strip()
            if content.startswith("```json"):
                content = content[7:]
            if content.startswith("```"):
                content = content[3:]
            if content.endswith("```"):
                content = content[:-3]
            content = content.strip()

            analysis = json.loads(content)

            return AnalysisResponse(
                issue=analysis.get("issue", "Unable to determine issue"),
                cause=analysis.get("cause", "Unknown"),
                fix=analysis.get("fix", "No fix suggested"),
                severity=analysis.get("severity", "MEDIUM").upper()
            )

    except Exception as e:
        # Fallback analysis if LLM fails
        return AnalysisResponse(
            issue="LLM analysis unavailable - check LLM configuration",
            cause=f"Error: {str(e)}",
            fix="Verify LLM_API_URL and LLM_MODEL environment variables are set correctly",
            severity="MEDIUM"
        )

# ============================================
# API ENDPOINTS
# ============================================

@app.get("/", response_class=HTMLResponse)
async def serve_frontend():
    """Serve the main HTML frontend."""
    with open("static/index.html", "r") as f:
        return HTMLResponse(content=f.read())

@app.post("/api/analyze", response_model=FullAnalysis)
async def analyze_logs(request: AnalysisRequest):
    """Main analysis endpoint - parse logs, compute stats, get AI insights."""
    if not request.logs.strip():
        raise HTTPException(status_code=400, detail="No logs provided")

    # Step 1: Parse logs
    parsed = parse_logs(request.logs)

    # Step 2: Compute stats
    stats = compute_error_stats(parsed)

    # Step 3: AI Analysis
    ai_result = await analyze_with_llm(request.logs)

    # Step 4: Generate summary
    summary = f"Analyzed {len(parsed)} log lines. Found {stats.total_errors} errors, {stats.total_warnings} warnings."
    if stats.top_error:
        summary += f" Top error: \"{stats.top_error[:50]}...\" ({stats.top_error_count} times)."

    return FullAnalysis(
        parsed_logs=parsed,
        stats=stats,
        ai_analysis=ai_result,
        summary=summary
    )

@app.post("/api/analyze-file")
async def analyze_file(file: UploadFile = File(...)):
    """Analyze uploaded log file."""
    content = await file.read()
    try:
        text = content.decode('utf-8')
    except UnicodeDecodeError:
        text = content.decode('latin-1')

    request = AnalysisRequest(logs=text)
    return await analyze_logs(request)

@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "ok", "timestamp": datetime.now().isoformat()}

# ============================================
# RUN
# ============================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
