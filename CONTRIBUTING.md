# Contributing to Open Support Desk 🤝

Thank you for your interest in contributing to Open Support Desk! We welcome contributions to add new AI providers, email integrations, vector stores, documentation, or starter kits.

---

## 🏗️ Architecture & Extension Guide

Open Support Desk uses pluggable interfaces (`BaseLLMProvider`, `BaseEmailSource`, `BaseEmailSender`). Adding a new integration requires adding **only one file** without rewriting existing pipeline logic.

### Adding a New AI / LLM Provider

1. Create a new file in `src/llm/` (e.g., `src/llm/my_provider.py`).
2. Subclass `BaseLLMProvider` from `src/llm/base.py`:

```python
from typing import Any, Dict
from src.llm.base import BaseLLMProvider

class MyCustomLLMProvider(BaseLLMProvider):
    def __init__(self, config: Dict[str, Any]) -> None:
        self.config = config

    def extract_requirement(self, email: Any) -> Dict[str, Any]:
        # Extract fields: company_name, contact, requirement, product, priority, email_type
        ...

    def generate_solution(self, extracted: Dict[str, Any], context: str) -> str:
        # Generate grounded recommendation text
        ...

    def test_connection(self) -> bool:
        # Verify provider API is healthy
        return True
```

3. Register your class in `src/llm/factory.py` under `get_llm_provider()`.

---

### Adding a New Email Source (e.g., Webhooks / EML folder)

1. Create a new file in `src/email_parser/`.
2. Subclass `BaseEmailSource` from `src/email_parser/base.py` and implement `read_emails()` and `test_connection()`.
3. Register the new source type in `src/email_parser/factory.py`.

---

## 🧪 Development & Testing

1. Activate your virtual environment:
   ```powershell
   .\venv\Scripts\Activate.ps1
   ```
2. Run test suite:
   ```powershell
   pytest
   ```
3. Test diagnostics:
   ```powershell
   python src/main.py --test-connections
   ```

---

## 📜 Pull Request Guidelines

- Ensure all existing and new unit tests pass (`pytest`).
- Maintain the **Safe by Default** principle: never allow automatic email sending without an explicit `auto_send: true` configuration opt-in.
- Keep secret credentials strictly out of git (verify `.gitignore`).

