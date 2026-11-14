# Security Policy 🛡️

## Supported Versions

| Version | Supported          |
| ------- | ------------------ |
| 1.2.x   | :white_check_mark: |
| 1.1.x   | :white_check_mark: |
| < 1.1   | :x:                |

## Reporting a Vulnerability

We take the security of Orbit Mailroom seriously. If you believe you have discovered a vulnerability, please do **NOT** open a public issue.

Instead, report it privately via:
- **GitHub Private Vulnerability Reporting** on the repository: [`core-ctrl/orbit-mailroom/security/advisories`](https://github.com/core-ctrl/orbit-mailroom/security/advisories)
- Or email the maintainers at **maintainers@core-ctrl.org**

Please include:
1. A clear description of the issue and potential impact.
2. Steps or a proof-of-concept script to reproduce it.
3. Any suggested mitigations.

You will receive an acknowledgment within 48 hours, and we will coordinate a fix and release before public disclosure.

## Security Architecture Principles

- **Safe By Default:** Automatic email dispatching is disabled out of the box (`safety.auto_send: false`). All responses default to human review drafts.
- **Local-Only UI by Default:** The web dashboard binds strictly to `127.0.0.1` unless explicitly proxied behind authentication.
- **Secret Separation & Masking:** API keys and passwords live in `.env`, are excluded from git and Docker builds (`.dockerignore`), and are masked everywhere (`sk-...abcd`) so credentials never leak into logs, browser responses, or exports.
- **Data Privacy:** Local models (Ollama) and local embeddings run fully offline. When using cloud providers, optional PII redaction (`safety.pii_redaction: true`) sanitizes sensitive details before transmission.
- **Duplicate-Reply Protection:** Durable SQLite markers record sent status at dispatch, preventing duplicate replies even if interrupted mid-flight.
