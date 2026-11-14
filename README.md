# Open Support Desk 🤖✉️

> **A self-hosted, privacy-first AI support inbox assistant that any team can set up in minutes.**

Open Support Desk connects to any email provider (IMAP/Gmail/Outlook) and uses local or cloud AI models to triage incoming inquiries, search private knowledge bases using RAG (Retrieval-Augmented Generation), draft context-grounded responses, and maintain structured tracking in Excel and SQLite.

---

## 🌟 Core Principles

1. **Zero Hardcoding:** Nothing is locked to a specific company, product, or model. Everything is controlled via simple configuration.
2. **Safe By Default:** Automatic email sending is strictly opt-in (`safety.auto_send: false`). By default, all AI responses are saved as drafts for human review.
3. **100% Offline & Free:** Works completely offline with local models (Ollama, LM Studio, local embeddings). No customer data ever leaves your machine unless you choose a cloud provider.
4. **10-Minute Setup:** Clone, configure your business name in `config/config.yaml`, and start processing tickets immediately.

---

## 🏗️ Architecture & Pipeline Flow

```
[ Incoming Emails (IMAP / JSON) ]
              │
              ▼
    [ Spam & Promotional Filter ] ────(Spam/Promo)────► Log to Tracking & DB (No Reply)
              │
              ▼ (Legitimate Support Ticket)
    [ AI Analysis & Extraction ]  ────► Extracts: Contact, Company, Category, Requirement, Urgency
              │
              ├───► [ Sales / Inquiry ]      ────► Matches against Product Catalog
              └───► [ Technical / Support ]  ────► Semantic RAG Search over Help Docs (ChromaDB)
              │
              ▼
    [ Grounded Solution Generator ] ────► Synthesizes technical solution with citations
              │
              ▼
    [ Professional Email Composer ] ────► Formats draft using configurable templates
              │
              ├───► [ If auto_send: false ]  ────► Queues draft for human approval (Default)
              └───► [ If auto_send: true ]   ────► Dispatches response via SMTP
              │
              ▼
    [ Audit & Tracking ]            ────► Appends to Excel category tab and SQLite database
```

---

## 🚀 Quickstart in Under 5 Minutes

### 1. Clone & Set Up Environment
```powershell
# Clone the repository
git clone https://github.com/your-username/open-support-desk.git
cd open-support-desk

# Create and activate virtual environment
python -m venv venv
.\venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Your Business
Copy the environment template:
```powershell
cp .env.example .env
```
Edit [`config/config.yaml`](config/config.yaml) to customize your business name, tone, and knowledge base settings:
```yaml
business:
  name: "Acme Cloud"
  support_email: "support@acmecloud.io"
  tone: "professional, empathetic, and concise"
  signature: "Best regards,\nAcme Cloud Support Team"

safety:
  auto_send: false # Keep false for draft/review mode
```

### 3. Ingest Your Knowledge Base
Drop your help guides, FAQs, or manuals (`.md`, `.txt`, `.pdf`) into `data/docs/` and run:
```powershell
python scripts/seed_docs.py
```

### 4. Run the Pipeline & Review Dashboard
```powershell
# Run the pipeline with persistent background worker queue (2 workers by default)
python src/main.py --workers 2

# Or launch the interactive Web Review Queue Dashboard on http://localhost:8080
python src/web/server.py

# Ingest via incoming webhook:
# POST http://localhost:8080/api/webhook/email

# Export tickets at any time to Excel or CSV without stopping the pipeline:
python src/main.py --export excel
python src/main.py --export csv
```
View generated drafts in your console, in your SQLite database (`data/emails.db`), in the web dashboard, or exported to `data/tracking.xlsx`!

---

## ⚡ Concurrency & LLM Provider Tuning Guide

Open Support Desk dynamically adapts to both modest local setups and high-throughput cloud endpoints. Concurrency is configured in `config/config.yaml` under `ai:` and `queue:`.

| Provider / Tier | Hardware Required | Recommended Model | Recommended Workers (`queue.workers`) | Notes |
|---|---|---|---|---|
| **Local CPU (Light)** | 4-8 GB RAM, 4 CPU cores | `llama3.2:1b`, `qwen2.5:1.5b` | `1` | Low memory footprint; warnings logged if < 7B. |
| **Local CPU / GPU (Medium)** | 16 GB RAM or 8 GB VRAM | `llama3:8b`, `mistral:7b` | `2` | Recommended baseline for high extraction precision. |
| **Local Multi-GPU / vLLM** | 24+ GB VRAM | `llama3.1:70b` | `4` to `8` | Enterprise-grade local hosting. |
| **Cloud API (OpenAI / Groq)** | Minimal local hardware | `gpt-4o-mini`, `llama-3.1-70b` | `5` to `10` | Fast response with exponential 429 rate-limit backoff. |

### Concurrency & Worker Queue Options
```yaml
ai:
  provider: "ollama"           # "ollama", "openai", "groq", "mock"
  model: "llama3.2:1b"
  max_concurrent_calls: 2      # Concurrency semaphore protecting LLM server
  retry_attempts: 3
  retry_delay: 2
  retry_backoff: 2.0           # Exponential multiplier on HTTP 429 rate limits

queue:
  workers: 2                   # Background thread pool size
  stale_timeout_s: 300         # Recovers orphaned tickets after worker restarts

safety:
  auto_send: false             # Safe by default: false saves drafts for review
  max_daily_sends: 50          # Daily circuit breaker cap
```

---

## 📂 Project Structure

```text
├── config/
│   ├── config.yaml               # Master application & business settings
│   ├── response_templates.yaml   # Email templates per ticket category
│   └── .env.example              # Example environment credentials
├── data/
│   ├── docs/                     # Put your company help docs (MD/TXT/PDF) here
│   ├── product_catalog.json      # Optional product/pricing catalog for sales inquiries
│   └── sample_emails.json        # Offline test email dataset
├── scripts/
│   ├── seed_docs.py              # Ingests and indexes documents into ChromaDB
│   └── test_email.py             # Diagnostic test script for IMAP connectivity
├── src/
│   ├── main.py                   # Main pipeline orchestrator
│   ├── email_parser/             # IMAP & JSON email readers, sanitizers, and models
│   ├── llm/                      # AI clients (Ollama, OpenAI, prompts, parsers)
│   ├── rag/                      # Document chunking, vector database, and semantic retriever
│   ├── response/                 # Email template rendering and SMTP delivery
│   ├── excel/                    # Dynamic spreadsheet tracking manager
│   └── utils/                    # Config loaders, SQLite audit DB, logger, state manager
└── tests/                        # Comprehensive unit and integration test suite
```

---

## 🛡️ Safety & Privacy Controls

- **Circuit Breaker:** Max daily sends limit (`safety.max_daily_sends`).
- **Sensitive Ticket Escalation:** Keywords like `legal`, `lawsuit`, `refund`, or `breach` are automatically escalated and never auto-replied.
- **Hallucination Protection:** If no matching knowledge base documents are found, the system drafts an escalation note rather than fabricating answers.
- **Loop Protection:** Ignores `no-reply`, automated mailer-daemons, and duplicate message IDs to prevent infinite auto-reply loops.

---

## 📜 License & Disclaimer

Distributed under the **MIT License**.

> **Disclaimer:** AI-generated email responses should always be monitored. While Open Support Desk provides guardrails and grounded citations, the deployer is responsible for final communications sent to customers.
