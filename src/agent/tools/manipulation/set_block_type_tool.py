"""
Set Block Type Tool: Converts an element between heading levels (H1/H2/H3) and body paragraph.
"""

from typing import Dict, Any, List
from schema import UnifiedDocument
from agent.base import BaseDocumentTool, ToolResult


HEADING_SIZES = {1: 18, 2: 14, 3: 12}


class SetBlockTypeTool(BaseDocumentTool):
    """Tool to promote a paragraph to a heading (H1/H2/H3) or demote a heading to a paragraph."""

    @property
    def name(self) -> str:
        return "set_block_type"

    @property
    def description(self) -> str:
        return "Converts target element(s) to a heading (level 1, 2, or 3) or back to a body paragraph."

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "target_element_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Element IDs to convert."
                },
                "block_type": {
                    "type": "string",
                    "enum": ["heading", "paragraph"],
                    "description": "Target semantic block type."
                },
                "heading_level": {
                    "type": "integer",
                    "description": "Heading level 1, 2, or 3 (used when block_type='heading', default: 2).",
                    "default": 2
                }
            },
            "required": ["target_element_ids", "block_type"]
        }

    def execute(self, doc: UnifiedDocument, **kwargs) -> ToolResult:
        target_ids = kwargs.get("target_element_ids") or []
        if isinstance(target_ids, str):
            target_ids = [target_ids]
        block_type = str(kwargs.get("block_type") or "paragraph").lower()
        level = max(1, min(3, int(kwargs.get("heading_level") or 2)))

        affected_ids: List[str] = []
        applied_plans: List[Dict[str, Any]] = []

        for tid in target_ids:
            found = doc.find_element(tid)
            if not found:
                continue
            p_idx, elem = found
            elem.type = block_type
            if block_type == "heading":
                updates = {"bold": True, "font_size": HEADING_SIZES[level]}
                elem.style.bold = True
                elem.style.font_size = HEADING_SIZES[level]
            else:
                updates = {"bold": False, "font_size": 11}
                elem.style.bold = False
                elem.style.font_size = 11

            affected_ids.append(tid)
            applied_plans.append({
                "target_id": tid,
                "page_idx": p_idx,
                "target_text": (elem.text or "").strip(),
                "operation": "SET_STYLE",
                "property": "font_size",
                "value": updates["font_size"],
                "updates": updates,
            })

        if not affected_ids:
            return ToolResult(success=False, output="No matching elements found.", message="Block conversion failed.")

        return ToolResult(
            success=True,
            output={"affected_elements": affected_ids, "block_type": block_type},
            message=f"Converted {len(affected_ids)} element(s) to '{block_type}'.",
            metadata={"affected_ids": affected_ids, "applied_plans": applied_plans}
        )
