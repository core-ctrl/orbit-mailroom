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

### 4. Run the Pipeline
```powershell
python src/main.py
```
View generated drafts in your console, in your SQLite database (`data/emails.db`), or formatted in `data/tracking.xlsx`!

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
