"""
Find and Replace Tool: Performs document-wide (or single-page) exact or
case-insensitive text replacement across all matching AST elements.
"""

import re
from typing import Dict, Any, List
from schema import UnifiedDocument
from agent.base import BaseDocumentTool, ToolResult


class FindAndReplaceTool(BaseDocumentTool):
    """Tool to find and replace a phrase across the entire document or a specific page."""

    @property
    def name(self) -> str:
        return "find_and_replace"

    @property
    def description(self) -> str:
        return (
            "Finds all occurrences of `find_text` across the document (or on a specific `page`) "
            "and replaces them with `replace_with`."
        )

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "find_text": {"type": "string", "description": "Exact text/phrase to search for."},
                "replace_with": {"type": "string", "description": "Replacement text."},
                "page": {"type": "integer", "description": "Optional 1-indexed page number to restrict replacement."},
                "case_sensitive": {"type": "boolean", "description": "Case-sensitive match (default: false).", "default": False}
            },
            "required": ["find_text", "replace_with"]
        }

    def execute(self, doc: UnifiedDocument, **kwargs) -> ToolResult:
        find_text = str(kwargs.get("find_text") or "")
        replace_with = str(kwargs.get("replace_with") or "")
        page_num = kwargs.get("page")
        case_sensitive = bool(kwargs.get("case_sensitive", False))

        if not find_text:
            return ToolResult(success=False, output="find_text cannot be empty.", message="Empty find_text.")

        flags = 0 if case_sensitive else re.IGNORECASE
        pattern = re.compile(re.escape(find_text), flags)

        pages = (
            [(page_num - 1, doc.pages[page_num - 1])]
            if page_num and 1 <= int(page_num) <= len(doc.pages)
            else list(enumerate(doc.pages))
        )

        affected_ids: List[str] = []
        applied_plans: List[Dict[str, Any]] = []
        total_count = 0

        for p_idx, pg in pages:
            for elem in pg.elements:
                if not elem.text:
                    continue
                new_text, count = pattern.subn(replace_with, elem.text)
                if count > 0:
                    elem.text = new_text
                    total_count += count
                    affected_ids.append(elem.id)
                    applied_plans.append({
                        "target_id": elem.id,
                        "page_idx": p_idx,
                        "target_text": find_text,
                        "operation": "REPLACE_TEXT",
                        "property": "text",
                        "value": replace_with,
                        "updates": {"text": replace_with},
                    })

        if total_count == 0:
            return ToolResult(
                success=False,
                output=f"No occurrences of '{find_text}' found.",
                message=f"'{find_text}' not found."
            )

        return ToolResult(
            success=True,
            output={"occurrences_replaced": total_count, "affected_elements": affected_ids},
            message=f"Replaced {total_count} occurrence(s) across {len(affected_ids)} element(s).",
            metadata={"affected_ids": affected_ids, "applied_plans": applied_plans}
        )
