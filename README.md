# 🛰️ Orbit Mailroom

<div align="center">

[![CI Build](https://github.com/core-ctrl/orbit-mailroom/actions/workflows/ci.yml/badge.svg)](https://github.com/core-ctrl/orbit-mailroom/actions)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%20%7C%203.11%20%7C%203.12-green.svg)](https://www.python.org/)
[![Safety: Safe by Default](https://img.shields.io/badge/Safety-Safe%20by%20Default-success.svg)](SECURITY.md)
[![Privacy: Offline Capable](https://img.shields.io/badge/Privacy-Offline%20Capable-purple.svg)](README.md#-supported-model-providers)

**Self-hosted AI email assistant. It reads your support inbox, drafts replies from your own docs, and lets your team approve them before sending. Works with local or cloud AI models.**

> **Status:** `v1.2` (Early release). Safe by default — all outbound replies require human approval until you explicitly enable auto-send.

[Installation](#-installation-procedure) • [Where to Run](#-run-mailroom-247-where-it-can-run) • [Limitations](#️-honest-limitations) • [Providers](#-supported-model-providers) • [Configuration](#-configuration-guide) • [Docker Compose](#-docker-compose-deployment)

</div>

---

> [!NOTE]
> **What Mailroom is NOT:**
> Mailroom is a headless email automation engine and framework, **not a full helpdesk SaaS**. It does not include team logins, SLA timers, ticket assignments, or customer CRM integrations. Organizations that need those can build on top of our API and SQLite database.

---

## 🌟 Why Orbit Mailroom?

Traditional support desks are either bloated SaaS platforms that train cloud models on your customer emails, or rigid scripts that break whenever a customer replies in a thread. 

**Orbit Mailroom** delivers a modern, decoupled, self-hosted alternative:
- **Zero Hardcoding:** Company identity, prompts, categories, signatures, and safety guardrails live 100% in configuration files.
- **Safe by Default:** Outbound email dispatch is strictly opt-in (`safety.auto_send: false`). AI drafts are placed into a built-in review queue where humans approve, edit, or reject before anything sends.
- **Fully Offline Capable:** Can run completely offline when configured with a local model (Ollama) and local embeddings (sentence-transformers). Cloud models (OpenAI, Groq, Anthropic, OpenRouter) are optional drop-ins.
- **High Concurrency & Resilience:** Decoupled SQLite worker queue (`JobQueue`) with background multi-worker pool, atomic claims, and automatic stale job recovery.
- **Conversation Threading & Duplicate Protection:** Follows email threads (`Message-ID`, `In-Reply-To`, `References`) and protects against duplicate replies, even across restarts.
- **RAG Grounding:** Reduces hallucinations by grounding answers in your docs and product catalog with citations, and flags when no source is found. Sensitive topics (legal, refund, vulnerability) trigger keyword-based escalation for human review.

---

## ⚠️ Honest Limitations

- **AI drafts can be inaccurate:** An LLM can misinterpret customer nuance or suggest incorrect advice. Always keep `safety.auto_send: false` until you have thoroughly reviewed performance on your real inquiries.
- **Small local models are less accurate:** Compact 1B–3B local models run fast on CPU, but follow complex JSON schemas and edge cases less reliably than 8B+ or frontier cloud models.
- **Safety escalation is keyword-based:** Keyword matching is a practical safety net, but it will not detect subtle sarcasm, sophisticated tone shifts, or unlisted issues.
- **RAG minimizes but cannot guarantee zero hallucinations:** If your documentation lacks the answer to a user's question, models can still extrapolate unless your fallback prompts instruct them to decline.

---

## 🤖 Supported Model Providers

| Provider | Status | Notes |
|---|:---:|---|
| **Ollama** | **Tested** | Recommended for offline / private self-hosting (`llama3.2:1b`, `llama3:8b`, etc.) |
| **OpenAI** | **Tested** | Tested with `gpt-4o-mini`, `gpt-4o`, `gpt-3.5-turbo` |
| **Mock Provider** | **Tested** | Built-in offline mock for automated CI tests without API keys or models |
| **Anthropic** | Should work | Compatible via LiteLLM or OpenAI-compatible proxy |
| **Groq** | Should work | High-speed inference via OpenAI-compatible endpoint |
| **OpenRouter** | Should work | Compatible via OpenAI base URL configuration |

---

## 🏗️ Architecture & Pipeline Flow

```mermaid
flowchart TD
    subgraph INGESTION["1. Ingestion Layer"]
        A1["IMAP Server (IDLE / Persistent)"] --> Q["SQLite JobQueue (Atomic Claim)"]
        A2["Webhooks (POST /api/webhook/email)"] --> Q
        A3["Offline Test Emails (JSON/EML)"] --> Q
    end

    subgraph WORKERS["2. Decoupled Worker Pool"]
        Q --> W1["Worker Thread 1"]
        Q --> W2["Worker Thread 2"]
        Q --> WN["Worker Thread N"]
    end

    subgraph AI_PIPELINE["3. Intelligence & RAG Core"]
        W1 & W2 & WN --> FLT["Spam & Loop Protection Filter"]
        FLT --> PII["PII Redaction Engine"]
        PII --> LLM1["Call 1: Unified Extraction & Classification"]
        LLM1 --> CHK{"Needs Solution?"}
        CHK -- "No (Spam/Receipt)" --> AUDIT["Store in SQLite (Bypasses Call 2)"]
        CHK -- "Yes (Support Inquiry)" --> RAG["Semantic Search (ChromaDB Docs & Catalog)"]
        RAG --> LLM2["Call 2: Grounded Solution Synthesizer"]
        LLM2 --> CMP["Professional Email Composer"]
    end

    subgraph DISPATCH["4. Human Review & Safe Dispatch"]
        CMP --> SAFE{"safety.auto_send?"}
        SAFE -- "false (Default)" --> DASH["Web Review Queue (Port 8080)"]
        DASH --> APPROV["Human Approval / Inline Edit"] --> SMTP["SMTP Dispatch (Rate-Limited)"]
        SAFE -- "true (Opt-In)" --> RATE["Send Rate Limiter & Circuit Breaker"] --> SMTP
    end

    subgraph STORE["5. Single Source of Truth"]
        APPROV & SMTP & AUDIT --> DB[("SQLite Database (WAL Mode)")]
        DB -.-> EXPORT["On-Demand Snapshot Export (Excel / CSV)"]
    end
```

---

## 💻 Installation Procedure

### Prerequisites
- **Python 3.10, 3.11, or 3.12** installed ([python.org](https://www.python.org/downloads/))
- **Git** installed ([git-scm.com](https://git-scm.com/))
- *(Optional for local AI)*: **Ollama** installed ([ollama.com](https://ollama.com/)) and model pulled:
  ```bash
  ollama pull llama3.2:1b    # Lightweight (CPU friendly)
  # or
  ollama pull llama3:8b      # Production grade (8GB+ RAM/VRAM)
  ```

---

### Step-by-Step Setup

````carousel
```powershell
# ----------------------------------------------------
# Windows (PowerShell) Installation
# ----------------------------------------------------

# 1. Clone repository
git clone https://github.com/core-ctrl/orbit-mailroom.git
cd orbit-mailroom

# 2. Create and activate virtual environment
python -m venv venv
.\venv\Scripts\Activate.ps1

# 3. Upgrade pip and install dependencies
pip install --upgrade pip
pip install -r requirements.txt

# 4. Copy environment template
Copy-Item .env.example .env
```
<!-- slide -->
```bash
# ----------------------------------------------------
# Linux / macOS (Bash / Zsh) Installation
# ----------------------------------------------------

# 1. Clone repository
git clone https://github.com/core-ctrl/orbit-mailroom.git
cd orbit-mailroom

# 2. Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate

# 3. Upgrade pip and install dependencies
pip install --upgrade pip
pip install -r requirements.txt

# 4. Copy environment template
cp .env.example .env
```
````

---

### Step 5: Interactive Setup Wizard

Run the built-in wizard to configure your business profile and model choice in under 60 seconds:

```bash
python src/main.py --init
```

The wizard prompts you for your company name, support address, business vertical (SaaS, E-Commerce, IT Helpdesk, or Agency), and AI provider, generating a tailored `config/config.yaml`.

---

### Step 6: Ingest Your Help Documentation

Place your guides, product manuals, FAQs, or troubleshooting docs (`.md`, `.txt`, `.pdf`) inside `data/docs/` and run:

```bash
python scripts/seed_docs.py
# Or via main CLI:
python src/main.py --seed
```

This chunks your documents and builds the semantic vector index in ChromaDB.

---

### Step 7: Run Connection Diagnostics

Verify your AI provider, database, and email credentials with one command:

```bash
python src/main.py --test-connections
```

Expected diagnostic output:
```text
🔍 Running Orbit Mailroom Diagnostics & Health Checks...
============================================================
[OLLAMA AI]: ✅ CONNECTED (Latency: 12.4ms, Workers: 2, Model: llama3.2:1b)
[EMAIL SOURCE (JSON)]: ✅ OK (3 sample emails available)
[EMAIL SENDER (DRAFT REVIEW MODE)]: ✅ OK (Safe by default)
[VECTOR STORE (ChromaDB)]: ✅ INITIALIZED (data/chroma_db)
[DATABASE (SQLite)]: ✅ OK (data/emails.db)
[EXCEL TRACKER]: ✅ OK (data/tracking.xlsx)
============================================================
```

---

## 🚀 Running Orbit Mailroom

### 1. Run the Background Processing Pipeline
Process incoming emails using the decoupled worker queue:

```bash
# Process with 2 concurrent worker threads (Default)
python src/main.py --workers 2

# Safe simulation without modifying live database
python src/main.py --dry-run
```

### 2. Launch the Web Review Queue Dashboard
Open the human-in-the-loop review queue on `http://localhost:8080`:

```bash
python src/web/server.py
```

- **Inspect Drafts:** Review AI-generated solutions with RAG citations side-by-side with original customer emails.
- **Inline Editor:** Edit drafts directly in the browser and hit **Approve & Send**.
- **Real-time Metrics:** Monitor total tickets, pending reviews, approvals, and escalations.
- **Instant Exports:** Download Excel (`.xlsx`) or CSV (`.csv`) exports with a single click.

### 3. Ingest via Incoming Webhook (SendGrid, Mailgun, Postmark)
Orbit Mailroom includes an instant HTTP ingestion endpoint:

```bash
curl -X POST http://localhost:8080/api/webhook/email \
  -H "Content-Type: application/json" \
  -d '{
    "from": "customer@acme.com",
    "subject": "Issue with API Gateway tokens",
    "body": "Hi team, we are receiving HTTP 401 when invoking the gateway endpoint.",
    "id": "msg-ext-901"
  }'
```

Returns `{"status": "enqueued", "email_id": "msg-ext-901"}` in < 20ms.

### 4. Export Tickets On Demand
Because SQLite is the single source of truth during processing, you can export tickets at any time without locking or crashing the processing pipeline:

```bash
# Export to styled Excel workbook with category tabs:
python src/main.py --export excel

# Export to clean CSV:
python src/main.py --export csv
```

---

## 🌐 Run Mailroom 24/7 (Where It Can Run)

> **Mailroom only reads and answers email while it is actively running.**
> Running Mailroom on your laptop is great for trying it out, running setup, and checking the review queue. However, when your laptop sleeps or closes, email processing pauses: no new emails are read and no replies are sent.
>
> For production 24/7 operation, deploy Mailroom to an always-on host: a VPS, an always-on container platform with persistent storage (Render, Railway, Fly.io), or a home server.

| Where | Good for | Notes | Guide |
|---|---|---|---|
| **Laptop / Desktop** | Trying it out, setup, demo mode, review queue | Pauses when computer sleeps or closes; no replies or emails processed while asleep. | [Quickstart](#-step-by-step-setup) |
| **VPS** (Hetzner, DigitalOcean, Linode, Oracle Free) | **Best choice for 24/7** | Full control, lowest cost ($4–$6/mo), runs reliably with Docker Compose. | [VPS Guide](docs/deploy/vps.md) |
| **Render, Railway, Fly.io** | 24/7 without managing a Linux server | Requires a **persistent disk/volume** for SQLite and ChromaDB, plus a non-sleeping plan. | [PaaS Guide](docs/deploy/railway_render.md) |
| **Home Server / Raspberry Pi** | Hobbyists, home labs, private use | Always on, but you handle power/uptime. Builds natively for ARM64 and x86_64. | [Home Server Guide](docs/deploy/home_server.md) |
| **Company's Own Servers** | Privacy-conscious enterprise teams | Runs on internal hardware or air-gapped networks with 100% data sovereignty. | [Docker Compose](#-docker-compose-deployment) |

> [!WARNING]
> **Vercel and Netlify are not suitable.**
> Serverless platforms run short-lived, ephemeral functions that terminate after seconds. They provide no persistent local disk for SQLite and ChromaDB vector embeddings, and cannot host long-running background workers or persistent IMAP connections. The engine requires an always-on host.

---

## 🐳 Docker Compose Deployment

Orbit Mailroom includes a production multi-stage Docker container (`python:3.11-slim`, non-root user `UID 10001`) and pre-configured Docker Compose profiles with persistent named volumes:

```bash
# 1. Standard mode (connects to Cloud AI or host Ollama):
docker compose up -d

# 2. Bundled local AI (runs Mailroom + bundled Ollama container):
docker compose --profile local up -d

# 3. Dedicated background worker (decoupled ingestion and processing):
docker compose --profile worker up -d

# 4. Production HTTPS reverse proxy with automatic SSL (via Caddy):
docker compose --profile proxy up -d
```

### Healthcheck Endpoint
Containers and uptime probes can monitor the health of the application without leaking secrets:
- `GET http://localhost:8080/healthz`
  - Returns `{"status": "ok"}` (HTTP 200) when healthy.
  - Returns `{"status": "unavailable"}` (HTTP 503) if the database is down.
  - Localhost callers receive extended diagnostic metadata (queue counts, safe mode status, AI connection). Never requires basic auth.

---

## ⚙️ Configuration Guide

The master configuration file is [`config/config.yaml`](config/config.yaml).

```yaml
# ------------------------------------------------------------------------------
# Business Profile (Zero hardcoding)
# ------------------------------------------------------------------------------
business:
  name: "Acme Cloud"
  support_email: "support@acmecloud.io"
  website: "https://acmecloud.io"
  tone: "professional, empathetic, and concise"
  signature: "Best regards,\nAcme Cloud Support Team\nhttps://acmecloud.io"
  working_hours: "Mon-Fri 09:00 - 18:00 UTC"
  escalation_contact: "escalations@acmecloud.io"

# ------------------------------------------------------------------------------
# Safety & Autonomy Controls (Safe By Default)
# ------------------------------------------------------------------------------
safety:
  auto_send: false              # Safe by default: false = save as draft for human review
  confidence_threshold: 0.70    # Below this, ticket is flagged for human escalation
  max_daily_sends: 50           # Circuit-breaker cap per day
  min_send_interval_s: 2.0      # Minimum seconds between SMTP dispatches (spam protection)
  pii_redaction: true           # Masks emails, phone numbers, and payment details
  escalate_keywords:
    - "lawsuit"
    - "legal"
    - "attorney"
    - "refund"
    - "breach"
    - "vulnerability"

# ------------------------------------------------------------------------------
# AI Provider (Pluggable: "ollama", "openai", "groq", "mock")
# ------------------------------------------------------------------------------
ai:
  provider: "ollama"            # "ollama" (local) or "openai" / "groq" (cloud)
  model: "llama3.2:1b"
  base_url: "http://localhost:11434"
  max_concurrent_calls: 2       # Worker limit protecting local LLM inference
  timeout: 120
  retry_attempts: 3
  retry_delay: 2
  retry_backoff: 2.0            # Exponential multiplier for HTTP 429 rate limits

# ------------------------------------------------------------------------------
# Decoupled Worker Queue
# ------------------------------------------------------------------------------
queue:
  workers: 2                    # Background worker thread pool size
  stale_timeout_s: 300          # Reclaims orphaned jobs after worker restarts
```

---

## 📦 Starter Kits

Orbit Mailroom ships with 4 ready-to-use business profiles in `config/starter_kits/`:

| Starter Kit | File | Best For |
|---|---|---|
| **SaaS & Cloud** | [`config/starter_kits/saas.yaml`](config/starter_kits/saas.yaml) | API gateways, cloud platforms, auth, developer tooling |
| **E-Commerce Store** | [`config/starter_kits/ecommerce.yaml`](config/starter_kits/ecommerce.yaml) | Order tracking, returns, sizing, shipping inquiries |
| **Enterprise IT Helpdesk** | [`config/starter_kits/it_helpdesk.yaml`](config/starter_kits/it_helpdesk.yaml) | VPN access, password resets, hardware provisioning |
| **Creative Agency** | [`config/starter_kits/agency.yaml`](config/starter_kits/agency.yaml) | Project quotes, deliverables, revision requests |

To apply a starter kit:
```bash
cp config/starter_kits/ecommerce.yaml config/config.yaml
```

---

## ⚡ Concurrency & Hardware Tuning Guide

| Deployment Tier | Hardware Spec | Recommended Model | Concurrency (`queue.workers`) | Best Suited For |
|---|---|---|:---:|---|
| **Local CPU (Light)** | 4-8 GB RAM, 4 CPU cores | `llama3.2:1b`, `qwen2.5:1.5b` | `1` | Solo founders, laptop testing, low-cost servers |
| **Local CPU / GPU (Medium)** | 16 GB RAM or 8 GB VRAM | `llama3:8b`, `mistral:7b` | `2` | High extraction accuracy, internal office servers |
| **Local Multi-GPU / vLLM** | 24+ GB VRAM | `llama3.1:70b`, `qwen2.5:72b` | `4 - 8` | Enterprise self-hosted privacy deployments |
| **Cloud API (OpenAI / Groq)** | Minimal local hardware | `gpt-4o-mini`, `llama-3.1-70b` | `5 - 10` | High-throughput inboxes (5,000+ emails/day) |

---

## 📁 Repository Structure

```text
orbit-mailroom/
├── config/
│   ├── config.yaml               # Master application settings
│   ├── response_templates.yaml   # Template blueprints per email category
│   └── starter_kits/             # Turnkey configs (SaaS, E-comm, Helpdesk, Agency)
├── data/
│   ├── docs/                     # Your internal knowledge base files (.md, .txt, .pdf)
│   ├── product_catalog.json      # Product / plan pricing catalog for sales inquiries
│   └── sample_emails.json        # Offline test email fixture dataset
├── scripts/
│   ├── seed_docs.py              # Knowledge base vector index builder
│   └── test_email.py             # IMAP/SMTP connectivity tester
├── src/
│   ├── main.py                   # CLI orchestrator & pipeline entrypoint
│   ├── cli/                      # Setup wizard (`--init`)
│   ├── email_parser/             # IMAP IDLE reader, JSON source, RFC-5322 thread parser
│   ├── excel/                    # On-demand Excel & CSV export manager
│   ├── llm/                      # Pluggable AI provider layer (Ollama, OpenAI, Groq, Mock)
│   ├── queue/                    # SQLite JobQueue & multi-threaded WorkerPool
│   ├── rag/                      # ChromaDB vector store, semantic retriever, chunking
│   ├── response/                 # Email template composer & rate-limited SMTP sender
│   ├── utils/                    # SQLite audit database, safety engine, health check
│   └── web/                      # Multi-threaded Web Review Queue Dashboard (Port 8080)
└── tests/
    ├── unit/                     # 38 isolated unit tests covering all components
    └── integration/              # End-to-end dry-run pipeline verification tests
```

---

## 🧪 Automated Testing & QA

Run the full automated test suite (zero API keys or external services required):

```bash
pytest -v
```

All **54 automated tests** run against offline fixtures and mock providers in ~10 seconds:
- `test_container_and_healthz.py`: Verifies `/healthz` HTTP status (200/503), secret masking, minimal public responses, graceful shutdown, and duplicate-reply prevention on crash recovery.
- `test_settings_service.py`: Verifies atomic configuration writing, secret separation to `.env`, and secret masking.
- `test_dashboard_threading.py`: Verifies concurrent non-blocking dashboard HTTP requests.
- `test_excel_on_demand.py`: Verifies Windows file-lock resilience during Excel export.
- `test_conversation_threading.py`: Verifies RFC-5322 message header extraction and thread linking.
- `test_fewer_llm_calls.py`: Verifies 1-call JSON extraction, JSON repair retry, and fast exit for spam.
- `test_worker_queue.py`: Verifies idempotent queue states, retry caps, and concurrent worker execution.
- `test_email_improvements.py`: Verifies persistent IMAP connection, IDLE capability, webhooks, and SMTP rate limiter.
- `test_llm_concurrency_and_retry.py`: Verifies concurrency semaphores and HTTP 429 exponential backoff.
- `test_safety_engine.py`: Verifies PII masking, sensitive keyword escalation, and reply loop protection.

---

## 🛡️ Security & Privacy Policy

- **No Remote Telemetry:** Orbit Mailroom does not phone home, report analytics, or transmit user data.
- **Safe by Default:** Automated sending is disabled until explicitly enabled in config.
- **Vulnerability Reporting:** See [`SECURITY.md`](SECURITY.md) for our responsible disclosure guidelines.
- **Code of Conduct:** Review [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md).

---

## 🤝 Contributing

Contributions are warmly welcomed! Please read [`CONTRIBUTING.md`](CONTRIBUTING.md) to get started.

1. Fork the repository (`https://github.com/core-ctrl/orbit-mailroom/fork`)
2. Create your feature branch (`git checkout -b feat/amazing-feature`)
3. Commit your changes (`git commit -m 'feat: Add amazing feature'`)
4. Push to your branch (`git push origin feat/amazing-feature`)
5. Open a Pull Request

---

## 📜 License

Distributed under the **MIT License**. See [`LICENSE`](LICENSE) for more information.

<div align="center">
Built with ❤️ for privacy-first, autonomous support teams.
</div>
