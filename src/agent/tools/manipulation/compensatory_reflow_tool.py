"""
Compensatory Reflow Tool: Implements CP-GRE micro-typography adjustments
(tightening line spacing, negative tracking, micro-scale font reduction)
to eliminate layout collisions, margin overflows, and orphan headings.
"""

from typing import Dict, Any, List, Optional
from schema import UnifiedDocument, DocumentElement
from agent.base import BaseDocumentTool, ToolResult


class CompensatoryReflowTool(BaseDocumentTool):
    """Tool to apply micro-typographic reflow adjustments to prevent layout blowout."""

    @property
    def name(self) -> str:
        return "compensate_reflow"

    @property
    def description(self) -> str:
        return (
            "Applies compensatory micro-typography tuning (adjusting line_spacing by -0.1 to -0.25, "
            "letter_spacing by -0.2 to -0.5pt, or micro font reduction by -0.5pt to -1.0pt) to elements "
            "on a target page to resolve detected collisions or margin overflows."
        )

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "page_idx": {
                    "type": "integer",
                    "description": "0-indexed page index where reflow is needed. Default: 0.",
                    "default": 0
                },
                "target_element_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional specific element IDs to adjust. If omitted, applies to all text elements on page."
                },
                "strategy": {
                    "type": "string",
                    "description": "Reflow strategy: 'tighten_spacing' (default), 'micro_font_reduction', or 'balanced'.",
                    "enum": ["tighten_spacing", "micro_font_reduction", "balanced"],
                    "default": "balanced"
                }
            },
            "required": []
        }

    def execute(self, doc: UnifiedDocument, **kwargs) -> ToolResult:
        page_idx = kwargs.get("page_idx", 0)
        target_ids = kwargs.get("target_element_ids")
        strategy = kwargs.get("strategy", "balanced")

        if not (0 <= page_idx < len(doc.pages)):
            return ToolResult(
                success=False,
                output={},
                message=f"Error: Page index {page_idx} is out of range."
            )

        page = doc.pages[page_idx]
        elements = page.elements
        if target_ids:
            target_set = set(target_ids)
            elements = [el for el in elements if el.id in target_set]

        adjustments_applied: List[Dict[str, Any]] = []
        inverses: Dict[str, Dict[str, Any]] = {}

        for el in elements:
            if el.type not in ("paragraph", "heading"):
                continue

            old_style = {
                "line_spacing": el.style.line_spacing,
                "letter_spacing": el.style.letter_spacing,
                "font_size": el.style.font_size
            }
            inverses[el.id] = old_style

            changed = False
            adj_detail = {"element_id": el.id, "changes": {}}

            if strategy in ("tighten_spacing", "balanced"):
                current_ls = el.style.line_spacing or 1.15
                if current_ls > 0.95:
                    new_ls = max(0.95, round(current_ls - 0.15, 2))
                    el.style.line_spacing = new_ls
                    adj_detail["changes"]["line_spacing"] = f"{current_ls} -> {new_ls}"
                    changed = True

                current_track = el.style.letter_spacing or 0.0
                if current_track > -0.5:
                    new_track = max(-0.5, round(current_track - 0.25, 2))
                    el.style.letter_spacing = new_track
                    adj_detail["changes"]["letter_spacing"] = f"{current_track} -> {new_track}"
                    changed = True

            if strategy in ("micro_font_reduction", "balanced"):
                current_sz = el.style.font_size or 12.0
                if current_sz >= 11.0:
                    new_sz = max(10.0, current_sz - 0.5)
                    el.style.font_size = new_sz
                    adj_detail["changes"]["font_size"] = f"{current_sz} -> {new_sz}"
                    changed = True

            if changed:
                adjustments_applied.append(adj_detail)

        return ToolResult(
            success=len(adjustments_applied) > 0,
            output={
                "page_idx": page_idx,
                "strategy": strategy,
                "elements_adjusted_count": len(adjustments_applied),
                "adjustments": adjustments_applied
            },
            message=f"Applied CP-GRE compensatory reflow ({strategy}) to {len(adjustments_applied)} element(s) on Page {page_idx + 1}.",
            metadata={
                "page_idx": page_idx,
                "adjusted_ids": [a["element_id"] for a in adjustments_applied],
                "inverses": inverses
            }
        )
