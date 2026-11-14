# Changelog 📦

All notable changes to **Open Support Desk** will be documented in this file.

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
