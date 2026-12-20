"""
Format List Tool: Converts paragraphs to bulleted or numbered lists, or removes list markers.
"""

import re
from typing import Dict, Any, List
from schema import UnifiedDocument
from agent.base import BaseDocumentTool, ToolResult


class FormatListTool(BaseDocumentTool):
    """Tool to apply or remove bulleted/numbered list formatting on document elements."""

    @property
    def name(self) -> str:
        return "format_list"

    @property
    def description(self) -> str:
        return "Formats target element IDs as a bulleted list, numbered list, or removes list formatting ('none')."

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "target_element_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of element IDs to format as a list."
                },
                "list_type": {
                    "type": "string",
                    "enum": ["bullet", "numbered", "none"],
                    "description": "List style to apply."
                }
            },
            "required": ["target_element_ids", "list_type"]
        }

    def execute(self, doc: UnifiedDocument, **kwargs) -> ToolResult:
        target_ids = kwargs.get("target_element_ids") or []
        if isinstance(target_ids, str):
            target_ids = [target_ids]
        list_type = str(kwargs.get("list_type") or "bullet").lower()

        affected_ids: List[str] = []
        applied_plans: List[Dict[str, Any]] = []

        for idx, tid in enumerate(target_ids, start=1):
            found = doc.find_element(tid)
            if not found:
                continue
            p_idx, elem = found
            clean = re.sub(r"^(?:[•\-\*]|\d+[\.\)])\s+", "", (elem.text or "").strip())
            if list_type == "bullet":
                elem.text = f"• {clean}"
                elem.type = "list_item"
                elem.style.indent = max(elem.style.indent, 18.0)
            elif list_type == "numbered":
                elem.text = f"{idx}. {clean}"
                elem.type = "list_item"
                elem.style.indent = max(elem.style.indent, 18.0)
            else:
                elem.text = clean
                elem.type = "paragraph"
                elem.style.indent = 0.0

            affected_ids.append(tid)
            applied_plans.append({
                "target_id": tid,
                "page_idx": p_idx,
                "target_text": clean,
                "operation": "REPLACE_TEXT",
                "property": "text",
                "value": elem.text,
                "updates": {"text": elem.text, "indent": elem.style.indent},
            })

        if not affected_ids:
            return ToolResult(success=False, output="No matching elements found.", message="List formatting failed.")

        return ToolResult(
            success=True,
            output={"affected_elements": affected_ids, "list_type": list_type},
            message=f"Applied '{list_type}' list formatting to {len(affected_ids)} element(s).",
            metadata={"affected_ids": affected_ids, "applied_plans": applied_plans}
        )
