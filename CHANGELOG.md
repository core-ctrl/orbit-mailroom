# Changelog 📦

All notable changes to **Orbit Mailroom** will be documented in this file.

## [1.2.0] - 2026-11-10

### Added & Enhanced (Self-Hosting & Container Readiness)
- **Production Multi-Stage Dockerfile:** Multi-arch build (`linux/amd64`, `linux/arm64`) using `python:3.11-slim`, non-root user `mailroom` (UID 10001), and runtime separation.
- **Strict `.dockerignore`:** Excludes `.env`, local SQLite files, ChromaDB stores, logs, virtual environments, and caches from container context.
- **Container Healthcheck (`/healthz`):** Web server endpoint reporting database connectivity, queue metrics, and configuration status without exposing sensitive credentials.
- **Graceful Termination Handling:** Requeues in-flight `processing` jobs back to `pending` in `JobQueue` on `SIGTERM` / `SIGINT` to prevent ticket loss during container updates or restarts.

## [1.1.0] - 2026-11-10

### Fixed & Enhanced (Bottleneck Resolution)
- **Step 1: Multi-Threaded Dashboard Server:**
  - Upgraded HTTP server to `ThreadingHTTPServer` to eliminate single-threaded request blocking.
  - Enabled SQLite WAL mode (`PRAGMA journal_mode=WAL;`) and 5000ms busy timeout for concurrent dashboard reads during active processing.
- **Step 2: SQLite Source of Truth & On-Demand Excel/CSV Export:**
  - Eliminated live Excel file-locking crashes when `tracking.xlsx` is open in Microsoft Excel.
  - Writes occur exclusively to SQLite during pipeline execution.
  - Added on-demand export via CLI (`python src/main.py --export [excel|csv]`) and web dashboard buttons (`📥 Export Excel`, `📥 Export CSV`).
  - Added one-time migration for legacy `tracking.xlsx` rows into SQLite.
- **Step 3: Conversation Thread Tracking:**
  - Extracted and tracked RFC-5322 `Message-ID`, `In-Reply-To`, `References`, and `Thread-Index` headers.
  - Added SQLite thread linking with parent message history injection into LLM prompts for context-aware customer follow-ups.
  - Outgoing drafts preserve reply headers for compliant email client threading.
- **Step 4: Fewer LLM Calls Per Email:**
  - Merged extraction and classification into a single unified JSON LLM call with `needs_solution: bool`.
  - Added automated JSON repair retry prompt and graceful fallback.
  - Inquiries not requiring solutions (e.g. spam, automated receipts, simple gratitude) bypass Call 2, reducing LLM calls by 50%.
- **Step 5: Decoupled Persistent Worker Queue:**
  - Introduced SQLite-backed `JobQueue` supporting states: `pending`, `processing`, `done`, `failed`, `dead_letter`.
  - Atomic job claim and stale lock recovery for worker crash resilience.
  - Built-in multi-threaded `WorkerPool` with configurable concurrency (`--workers N`) and `--enqueue-only` mode.
  - Dashboard API endpoints for queue metrics (`/api/queue`) and dead-letter retry (`/api/queue/retry`).
- **Step 6: Ingestion & Sending Reliability:**
  - Added RFC 2177 IMAP IDLE support with automatic fallback to polling when IDLE is unavailable.
  - Persistent IMAP connection with automatic reconnection on drops.
  - Incoming webhook receiver (`POST /api/webhook/email`) supporting SendGrid, Mailgun, and custom JSON payloads.
  - SMTP send rate limiting with configurable inter-email delay (`min_send_interval_s`) and daily circuit breaker (`max_daily_sends`).
- **Step 7: LLM Provider Concurrency Controls & Retry Backoff:**
  - Configurable `max_concurrent_calls` bounded by concurrency semaphores per provider.
  - Exponential backoff retry for HTTP 429 (rate limits) and 5xx server errors in cloud providers.
  - Startup diagnostics reporting active provider, measured latency, and parameter warnings for local models < 7B.

## [1.0.0] - 2026-11-10

### Added
- **Pluggable Architecture:** Swappable AI providers (Ollama, OpenAI, Groq, vLLM, LM Studio, Mock) via `BaseLLMProvider`.
- **Email Ingestion & Dispatch:** Pluggable IMAP and offline JSON sources with safe SMTP and Draft-only senders.
- **Human-in-the-Loop Review Dashboard:** Built-in web dashboard on port 8080 with review queue, inline draft editor, and metrics.
- **Safety Engine:**
  - Automated sensitive keyword escalation (legal, lawsuit, breach, refund).
  - PII redaction for phone numbers, emails, and credit cards.
  - Infinite reply loop protection and bot/mailer-daemon filtering.
  - Hallucination guardrail for grounding responses in RAG citations.
- **Starter Kits:** Ready-to-use business configurations for SaaS, E-Commerce, IT Helpdesk, and Creative Agencies.
- **CLI Utilities:**
  - `--init`: Interactive setup wizard.
  - `--test-connections`: Diagnostic connectivity checker.
  - `--seed`: One-command knowledge base re-sync.
  - `--stats`: Analytics summary.
  - `--dry-run`: Safe dry run mode.
- **Full Test Suite:** 23 automated unit and integration tests passing across Python 3.10, 3.11, and 3.12.

