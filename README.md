# EcoSphere Edge AI — Privacy-First Carbon Tracker & AI Coach

EcoSphere Edge AI is a privacy-focused carbon footprint analytics platform designed for the **Prompt Wars Hackathon**.

It simulates a local on-device privacy engine that scrubs personally identifiable information (PII) like names, credit card numbers, emails, phone numbers, and SSNs from raw notification streams, transmitting only anonymous metrics to a FastAPI backend. The backend uses Google's **Gemini 3.5 Flash** model with structured outputs to generate carbon calculations, math audits, actionable 80/20 tips, and gamified micro-challenges.

---

## 🚀 Key Features

* **🛡️ Privacy Engine:** Formalized on-device regex parsing engine with pre-compiled patterns. Intercepts raw SMS bank logs, GPS coordinates, and screen time data, redacting names, credit card details, emails, phone numbers, and SSNs — leaving only anonymous telemetry numbers. Generates a privacy audit trail documenting what was scrubbed.
* **⚡ FastAPI Telemetry Endpoints:** High-performance ingestion using `collections.deque` (O(1) bounded buffer), batch ingestion, telemetry history retrieval, and carbon equivalents API.
* **🧠 Structured Edge LLM Simulator:** Connects to Gemini 3.5 Flash using structured output validation (Pydantic schemas) with connection pooling, async semaphore concurrency control, SHA-256 cache key generation, and retry with exponential backoff.
* **🌱 Carbon Science Engine:** EPA-sourced emission factors, O(1) dictionary lookup tables, diet-based emission analysis, regional baseline deviation comparisons (US-East, US-National, EU-Average), and human-readable carbon equivalents (trees, flights, streaming hours).
* **🔒 Security Middleware Stack:** OWASP security headers (X-Content-Type-Options, X-Frame-Options, X-XSS-Protection), request ID tracing, rate limiting (sliding window), input sanitization (XSS/injection prevention), SecretStr API key protection.
* **♿ WCAG Accessibility:** Skip-to-content navigation, `aria-live` polite regions for dynamic content, `prefers-reduced-motion` support, `:focus-visible` keyboard navigation outlines, `role` attributes on all interactive elements.
* **🎨 Glassmorphic Control Panel:** Responsive dark-mode developer sandbox with preset stories, real-time PII diff visualization, and animated carbon gauge.
* **🧪 Comprehensive Test Suite:** 78 unit and integration tests covering carbon calculations, privacy scrubbing, schema validation, security utilities, cache systems, mock generators, API endpoints, and edge cases.

---

## 🛠️ Tech Stack

* **Backend:** FastAPI, Uvicorn, GZip middleware, modern `lifespan` context manager
* **AI Orchestration:** Google GenAI SDK (Gemini 3.5 Flash) with structured outputs
* **Validation:** Pydantic v2, `Literal` types, `field_validator`, `SecretStr`
* **Efficiency:** Connection pooling, TTL LRU cache, `collections.deque`, async semaphore
* **Security:** OWASP headers, rate limiting, input sanitization, SecretStr
* **Frontend:** HTML5 with WCAG-compliant accessibility, CSS3 glassmorphism, vanilla JavaScript
* **Testing:** 78 tests via `unittest` (also compatible with `pytest`)

---

## 📁 Project Structure

```
h2s/
├── app/
│   ├── __init__.py
│   ├── main.py                    # FastAPI entry point with lifespan & middleware
│   ├── api/
│   │   └── v1/
│   │       ├── telemetry.py       # Telemetry ingestion, batch, history, equivalents
│   │       └── simulator.py       # Privacy parsing & HTML simulator UI
│   ├── core/
│   │   ├── config.py              # Pydantic Settings with SecretStr & validators
│   │   ├── constants.py           # Named constants (eliminates magic strings)
│   │   ├── exceptions.py          # Custom exception hierarchy
│   │   └── security.py            # Rate limiter, security headers, request ID
│   ├── models/
│   │   └── schemas.py             # Pydantic models with Literal types & examples
│   ├── services/
│   │   ├── carbon_calculator.py   # O(1) emission lookups, diet impact, equivalents
│   │   ├── llm_orchestrator.py    # Connection pool, TTL cache, retry, semaphore
│   │   └── privacy_engine.py      # Pre-compiled PII scrubbing with audit trail
│   └── templates/
│       └── index.html             # WCAG-accessible glassmorphic sandbox UI
├── test_app.py                    # 78 comprehensive tests
├── requirements.txt               # Dependencies
├── render.yaml                    # Render deployment config
├── .env.example                   # Environment variable template
├── .gitignore
└── README.md
```

---

## 🏃 Getting Started (Local Setup)

### 1. Clone the repository and install dependencies:
```bash
pip install -r requirements.txt
```

### 2. Configure Environment Variables:
Create a `.env` file in the root directory and add your Google AI Studio API Key:
```ini
GEMINI_API_KEY=your_google_ai_studio_api_key_here
LLM_PROVIDER=gemini
LLM_MODEL=gemini-3.5-flash
DEBUG=true
```

### 3. Start the FastAPI Dev Server:
```bash
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
Open **[http://127.0.0.1:8000/](http://127.0.0.1:8000/)** in your browser.

---

## 🧪 Running Tests

To verify that all 78 tests pass:
```bash
python test_app.py
```
Or with pytest:
```bash
python -m pytest test_app.py -v
```

---

## 📡 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/` | Interactive simulator sandbox UI |
| `GET` | `/health` | Service health check & config status |
| `POST` | `/api/v1/telemetry` | Ingest anonymous telemetry payload |
| `POST` | `/api/v1/telemetry/batch` | Batch ingest multiple payloads |
| `GET` | `/api/v1/telemetry/history` | Retrieve telemetry history buffer |
| `POST` | `/api/v1/insights/generate` | Generate AI carbon insights |
| `POST` | `/api/v1/carbon/equivalents` | Compute carbon equivalents |
| `POST` | `/simulator/parse-raw-log` | Simulate on-device PII scrubbing |

---

## 💡 Quick Demo Guide

1. **Select a Preset:** On the left pane under Section 2, click a story preset (e.g. 🚗 *Gasoline Trip*).
2. **Scrub PII:** Click **Analyze Locally**. Watch the local regex engine scrub names and credit card details in real-time.
3. **Get Insights:** Click **Securely Transmit Payload**. Watch the carbon gauge, math audit log, and AI Coach cards update instantly.
