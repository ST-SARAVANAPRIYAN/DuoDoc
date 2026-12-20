"""
Clear Formatting Tool: Resets all character and paragraph styling on target elements
back to clean document defaults.
"""

from typing import Dict, Any, List
from schema import UnifiedDocument, ElementStyle
from agent.base import BaseDocumentTool, ToolResult


class ClearFormattingTool(BaseDocumentTool):
    """Tool to strip all custom formatting from one or more document elements."""

    @property
    def name(self) -> str:
        return "clear_formatting"

    @property
    def description(self) -> str:
        return "Removes all custom formatting (bold, italic, underline, color, highlight, size, alignment) from target element IDs."

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "target_element_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Element IDs whose formatting should be cleared."
                }
            },
            "required": ["target_element_ids"]
        }

    def execute(self, doc: UnifiedDocument, **kwargs) -> ToolResult:
        target_ids = kwargs.get("target_element_ids") or []
        if isinstance(target_ids, str):
            target_ids = [target_ids]

        cleared: List[str] = []
        applied_plans: List[Dict[str, Any]] = []

        for tid in target_ids:
            found = doc.find_element(tid)
            if not found:
                continue
            p_idx, elem = found
            elem.style = ElementStyle()
            elem.metadata.pop("spans", None)
            cleared.append(tid)
            applied_plans.append({
                "target_id": tid,
                "page_idx": p_idx,
                "target_text": (elem.text or "").strip(),
                "operation": "CLEAR_STYLE",
                "property": "clear_formatting",
                "value": True,
                "updates": {},
            })

        if not cleared:
            return ToolResult(success=False, output="No matching elements found to clear.", message="Clear formatting failed.")

        return ToolResult(
            success=True,
            output={"cleared_elements": cleared},
            message=f"Cleared formatting on {len(cleared)} element(s): {cleared}",
            metadata={"affected_ids": cleared, "applied_plans": applied_plans}
        )
