"""
Clear & Reset Format Directive Handler
Handles directives that strip formatting and reset element styles back to baseline defaults.
"""

import re
from typing import Dict, Any, Optional, List
from schema import DocumentElement
from .base import BaseFormatDirective


class ClearFormatDirectiveHandler(BaseFormatDirective):
    """Extracts clear formatting and reset style operations."""

    def extract(
        self,
        instruction: str,
        inst_lower: str,
        elements: Optional[List[DocumentElement]] = None,
        current_directives: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        clear_pattern = r"\b(?:clear|reset|strip|remove)\s+(?:all\s+)?(?:format|formatting|styles?|styling)\b"
        if re.search(clear_pattern, instruction, re.IGNORECASE):
            if current_directives is not None:
                current_directives["operation"] = "CLEAR_STYLE"
                current_directives["updates"] = {}

        return {}
