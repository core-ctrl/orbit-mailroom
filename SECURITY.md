# Security Policy 🛡️

## Supported Versions

| Version | Supported          |
| ------- | ------------------ |
| 1.0.x   | :white_check_mark: |

## Reporting a Vulnerability

We take the security of Open Support Desk seriously. If you believe you have discovered a vulnerability, please do NOT file a public issue.

Instead, please email **security@acmecloud.io** (or your designated security contact) with:
1. A description of the issue and potential impact.
2. Steps or a proof-of-concept script to reproduce the vulnerability.
3. Any mitigations you have identified.

You will receive an acknowledgment within 48 hours, and we will coordinate a fix and release timeline before public disclosure.

## Security Architecture Principles

- **Safe By Default:** Automatic email dispatching is disabled out of the box (`safety.auto_send: false`).
- **Data Privacy:** Local models (Ollama, LM Studio) run without network transmission. For cloud providers, optional PII masking (`safety.pii_redaction: true`) sanitizes sensitive user details before transmission.

