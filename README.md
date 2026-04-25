# 🔍 Log Analyzer MVP

AI-powered log analysis tool. Upload or paste logs, get instant insights.

## Features

- ✅ **Upload or Paste** logs (`.log`, `.txt`, `.out`)
- ✅ **Regex Parsing** — extracts timestamp, log level, message
- ✅ **AI Analysis** — identifies main issue, root cause, and fix
- ✅ **Error Stats** — counts errors/warnings, finds top error pattern
- ✅ **Clean Dark UI** — no dashboards, just results

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure LLM (choose one)

**Option A: Ollama (local, free)**
```bash
# Install Ollama: https://ollama.com
ollama pull llama3.2

# Set env (or use defaults)
export LLM_API_URL="http://localhost:11434/api/generate"
export LLM_MODEL="llama3.2"
```

**Option B: OpenAI / Compatible API**
```bash
export LLM_API_URL="https://api.openai.com/v1/chat/completions"
export LLM_MODEL="gpt-4o-mini"
export LLM_API_KEY="sk-your-key-here"
```

**Option C: Other (Groq, Together, etc.)**
```bash
export LLM_API_URL="https://api.groq.com/openai/v1/chat/completions"
export LLM_MODEL="llama-3.2-90b-vision-preview"
export LLM_API_KEY="gsk-your-key"
```

### 3. Run

```bash
python main.py
```

Open http://localhost:8000 in your browser.

## Architecture

```
User → Upload/Paste Logs
        ↓
    Parser (regex)
        ↓
    LLM Analysis
        ↓
    Results (Issue + Cause + Fix + Stats)
```

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Frontend UI |
| `/api/analyze` | POST | Analyze pasted logs |
| `/api/analyze-file` | POST | Analyze uploaded file |
| `/api/health` | GET | Health check |

### Example API Call

```bash
curl -X POST http://localhost:8000/api/analyze \
  -H "Content-Type: application/json" \
  -d '{"logs": "2024-04-25 ERROR Connection timeout\n2024-04-25 INFO Retry attempt 1"}'
```

## Log Format Support

The parser handles these timestamp formats:
- `2024-04-25 10:30:00` (ISO-like)
- `2024-04-25T10:30:00Z` (ISO 8601)
- `04/25/2024 10:30:00` (US format)
- `Apr 25, 2024 10:30:00` (verbose)
- `10:30:00` (time only)

And these log levels: `DEBUG`, `INFO`, `WARN`/`WARNING`, `ERROR`, `FATAL`, `CRITICAL`, `TRACE`

## Project Structure

```
log_analyzer/
├── main.py              # FastAPI backend
├── requirements.txt     # Python deps
├── static/
│   └── index.html       # Frontend UI
└── README.md
```

## V2 Ideas (after MVP)

- [ ] Real-time log streaming
- [ ] Anomaly detection
- [ ] Slack/email alerts
- [ ] Root cause timeline
- [ ] Dashboard with charts
