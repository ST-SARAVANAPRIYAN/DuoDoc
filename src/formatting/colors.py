"""
Color & Highlight Directive Handler
Supports hex codes, 26 semantic tailwind/academic colors, and highlight mutations.
"""

import re
from typing import Dict, Any, Optional, List
from schema import DocumentElement
from .base import BaseFormatDirective


COLOR_DIRECTIVE_MAP: Dict[str, str] = {
    "yellow": "#EAB308",
    "gold": "#CA8A04",
    "amber": "#D97706",
    "red": "#DC2626",
    "crimson": "#DC2626",
    "blue": "#2563EB",
    "sky": "#0284C7",
    "green": "#059669",
    "emerald": "#059669",
    "purple": "#7C3AED",
    "violet": "#7C3AED",
    "indigo": "#4F46E5",
    "fuchsia": "#C026D3",
    "rose": "#E11D48",
    "orange": "#EA580C",
    "black": "#0F172A",
    "white": "#FFFFFF",
    "gray": "#64748B",
    "grey": "#64748B",
    "slate": "#475569",
    "zinc": "#71717A",
    "stone": "#78716C",
    "teal": "#0D9488",
    "pink": "#EC4899",
    "cyan": "#06B6D4",
    "navy": "#1E3A8A",
    "maroon": "#881337"
}


class ColorDirectiveHandler(BaseFormatDirective):
    """Handles text colors, palette mappings, and background highlight directives."""

    def extract(
        self,
        instruction: str,
        inst_lower: str,
        elements: Optional[List[DocumentElement]] = None,
        current_directives: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        updates: Dict[str, Any] = {}

        # 1. Direct Hex Code (#RRGGBB or #RGB)
        hex_match = re.search(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b", instruction)
        if hex_match:
            updates["color"] = hex_match.group(0).upper()
        else:
            # 2. Named Color Directives
            for cname, chex in COLOR_DIRECTIVE_MAP.items():
                if re.search(r"\b" + cname + r"\b", inst_lower):
                    updates["color"] = chex
                    break

        # 3. Highlight Handling (negative vs positive)
        neg_highlight = re.search(
            r"\b(?:remove|no|clear|turn\s+off|disable)[\s\-]*highlight(?:ed)?|highlight[\s\-_]*(?:as|to|=|:)?[\s\-_]*(?:none|false)\b",
            instruction,
            re.IGNORECASE
        )
        if neg_highlight:
            updates["highlight"] = False
        elif re.search(r"\bhighlight(?:ed)?\b", instruction, re.IGNORECASE):
            updates["highlight"] = True
            if current_directives is not None:
                current_directives["operation"] = "HIGHLIGHT_ELEMENT"
            if "color" not in updates:
                updates["color"] = "#FEF08A"

        return updates
