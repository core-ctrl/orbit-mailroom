"""
Email response composer for the Open Support Desk.

Generates a professional draft response email from extracted requirements
and the generated solution using YAML templates from config/response_templates.yaml
and business configurations.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

import yaml

from src.utils.logger import get_logger

logger = get_logger(__name__)

DEFAULT_TEMPLATES_PATH = "config/response_templates.yaml"

# Built-in fallback template (clean and generic)
_FALLBACK_TEMPLATE = """\
Dear {contact_name},

Thank you for reaching out to {business_name} support.

We have received your inquiry regarding {product} and have carefully analysed your requirement:
"{requirement}"

Based on our documentation and analysis, here is our recommendation:

{solution}

{citations}

If you have any further questions, please reply directly to this email.

{signature}
"""


class EmailComposer:
    """Generates professional response email drafts.

    Args:
        templates_path: Path to the response_templates.yaml file.
        business_config: Dict containing business profile settings (name, signature, etc.).
    """

    def __init__(
        self,
        templates_path: str = DEFAULT_TEMPLATES_PATH,
        business_config: Optional[Dict[str, Any]] = None,
    ) -> None:
        self._templates_path = templates_path
        self._business = business_config or {}
        self._templates = self._load_templates(templates_path)
        logger.info("EmailComposer initialised")

    def generate(
        self,
        email: Any,
        extracted: Dict[str, str],
        solution: str,
        citations: str = "",
    ) -> str:
        """Generate a response email draft.

        Args:
            email: Processed Email object (has sender, subject, body).
            extracted: Dict with company_name, contact, requirement, product, priority, email_type.
            solution: The generated solution recommendation text.
            citations: Document references or citations to append.

        Returns:
            A formatted plain-text email draft string.
        """
        contact_name = extracted.get("contact") or "Customer"
        product = extracted.get("product") or "our services"
        requirement = extracted.get("requirement", "your inquiry")
        email_type = extracted.get("email_type", "general").lower()

        business_name = self._business.get("name", "Support")
        website = self._business.get("website", "")
        signature = self._business.get("signature") or f"Best regards,\n{business_name} Support Team"

        citation_block = f"References used:\n{citations}" if citations else ""

        # Select template matching email_type or product
        template_text = self._select_template(email_type, extracted.get("product", ""))

        format_args = {
            "contact_name": contact_name,
            "product": product,
            "requirement": requirement,
            "solution": solution,
            "business_name": business_name,
            "website": website,
            "signature": signature,
            "citations": citation_block,
        }

        try:
            draft = template_text.format(**format_args)
        except (KeyError, IndexError, ValueError):
            # Graceful fallback if custom template has mismatched formatting
            draft = _FALLBACK_TEMPLATE.format(**format_args)

        logger.debug("Generated response draft (%d chars)", len(draft))
        return draft.strip()

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _select_template(self, email_type: str, product: str) -> str:
        """Select a template based on email_type or product name."""
        if not self._templates:
            return _FALLBACK_TEMPLATE

        # 1. Match by email category (e.g. sales, technical, billing)
        clean_type = email_type.lower()
        if "sales" in clean_type or "catalog" in clean_type:
            tmpl = self._templates.get("sales_inquiry")
            if tmpl and tmpl.get("body"):
                return tmpl["body"]
        elif "tech" in clean_type or "issue" in clean_type:
            tmpl = self._templates.get("technical_support")
            if tmpl and tmpl.get("body"):
                return tmpl["body"]
        elif "bill" in clean_type or "refund" in clean_type:
            tmpl = self._templates.get("billing")
            if tmpl and tmpl.get("body"):
                return tmpl["body"]

        # 2. Match by product keyword
        product_lower = product.lower()
        for key, template in self._templates.items():
            if key.lower() in product_lower or product_lower in key.lower():
                body = template.get("body", "")
                if body:
                    return body

        # 3. Default general template
        general = self._templates.get("general", {})
        body = general.get("body", "")
        return body if body else _FALLBACK_TEMPLATE

    def _load_templates(self, path: str) -> Dict[str, Any]:
        """Load templates from the YAML file."""
        try:
            resolved = Path(path)
            if not resolved.is_absolute():
                project_root = Path(__file__).resolve().parents[2]
                resolved = project_root / path

            if not resolved.exists():
                logger.warning("Templates file not found at %s, using defaults.", resolved)
                return {}

            with open(resolved, "r", encoding="utf-8") as fh:
                data = yaml.safe_load(fh) or {}

            templates = data.get("templates", {})
            logger.info("Loaded %d response template(s) from %s", len(templates), resolved)
            return templates

        except Exception as exc:
            logger.error("Failed to load templates: %s. Using defaults.", exc)
            return {}
