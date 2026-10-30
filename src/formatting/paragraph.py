"""
Paragraph Directive Handler
Handles alignment, indentation, line spacing, and paragraph spacing before/after.
"""

import re
from typing import Dict, Any, Optional, List
from schema import DocumentElement
from .base import BaseFormatDirective


class ParagraphDirectiveHandler(BaseFormatDirective):
    """Extracts paragraph layout, alignment, and spacing mutations."""

    def extract(
        self,
        instruction: str,
        inst_lower: str,
        elements: Optional[List[DocumentElement]] = None,
        current_directives: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        updates: Dict[str, Any] = {}

        # 1. Alignment (supports variations and common typos like 'alginment', 'algined', 'algned')
        align_val = None
        for d in ("center", "left", "right", "justify"):
            if re.search(r"\b" + d + r"\b", inst_lower):
                align_val = d
                break
        if not align_val:
            if re.search(r"\b(?:align(?:ed|ment)?|algined|algned|aligment|allign(?:ed|ment)?|alginment)\b", inst_lower):
                align_val = "center"
        if align_val:
            updates["alignment"] = align_val

        # 2. Indentation
        ind_match = re.search(
            r"\bindent(?:ation)?(?:\s+\w+){0,3}?\s*(?:by|of|to)?\s*(\d+(?:\.\d+)?)(?:\s*pt|\s*px)?\b",
            instruction,
            re.IGNORECASE
        )
        if ind_match and ind_match.group(1):
            updates["indent"] = float(ind_match.group(1))
        elif re.search(r"\bindent(?:ed)?\b", instruction, re.IGNORECASE):
            updates["indent"] = 24.0

        # 3. Line Spacing
        if re.search(r"\b(?:double|2\.0|2x)\s*(?:line\s*spac(?:e|ing)|spacing)\b", instruction, re.IGNORECASE):
            updates["line_spacing"] = 2.0
        elif re.search(r"\b(?:1\.5|1\.5x|one\s*and\s*a\s*half)\s*(?:line\s*spac(?:e|ing)|spacing)\b", instruction, re.IGNORECASE):
            updates["line_spacing"] = 1.5
        elif re.search(r"\b(?:single|1\.0|1x)\s*(?:line\s*spac(?:e|ing)|spacing)\b", instruction, re.IGNORECASE):
            updates["line_spacing"] = 1.0
        else:
            ls_match = re.search(r"\bline\s*spac(?:e|ing)(?:\s*(?:to|of|by))?\s*(\d+(?:\.\d+)?)\b", instruction, re.IGNORECASE)
            if ls_match:
                updates["line_spacing"] = float(ls_match.group(1))

        # 4. Paragraph Spacing Before / After
        sp_before = re.search(r"\bspac(?:e|ing)\s*before\s*(?:of|by|to)?\s*(\d+(?:\.\d+)?)(?:\s*pt|\s*px)?\b", instruction, re.IGNORECASE)
        if sp_before:
            updates["spacing_before"] = float(sp_before.group(1))

        sp_after = re.search(r"\bspac(?:e|ing)\s*after\s*(?:of|by|to)?\s*(\d+(?:\.\d+)?)(?:\s*pt|\s*px)?\b", instruction, re.IGNORECASE)
        if sp_after:
            updates["spacing_after"] = float(sp_after.group(1))

        return updates
