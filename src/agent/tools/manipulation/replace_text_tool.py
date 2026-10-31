"""
Replace Text Tool: Replaces whole text or substrings within a targeted AST element,
preserving surrounding content and recording invertible state deltas.
"""

from typing import Dict, Any, Optional
from schema import UnifiedDocument, DocumentElement
from agent.base import BaseDocumentTool, ToolResult


class ReplaceTextTool(BaseDocumentTool):
    """Tool to update or replace textual content within document elements."""

    @property
    def name(self) -> str:
        return "replace_text"

    @property
    def description(self) -> str:
        return (
            "Updates or replaces text in a targeted document element. "
            "Can replace the entire element text, or target a specific sub_string. "
            "Maintains an inverse delta for safe rollback."
        )

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "target_element_id": {
                    "type": "string",
                    "description": "ID of the element whose text will be modified."
                },
                "new_text": {
                    "type": "string",
                    "description": "The replacement text content."
                },
                "sub_string": {
                    "type": "string",
                    "description": "Optional substring to replace. If omitted, replaces the entire element text."
                }
            },
            "required": ["target_element_id", "new_text"]
        }

    def execute(self, doc: UnifiedDocument, **kwargs) -> ToolResult:
        target_id = kwargs.get("target_element_id")
        new_text = kwargs.get("new_text", "")
        sub_string = kwargs.get("sub_string")

        if not target_id:
            return ToolResult(
                success=False,
                output={},
                message="Error: 'target_element_id' is required."
            )

        found = doc.find_element(target_id)
        if not found:
            return ToolResult(
                success=False,
                output={},
                message=f"Error: Target element '{target_id}' not found in document."
            )

        page_idx, elem = found
        old_text = elem.text

        if sub_string:
            if sub_string not in elem.text:
                # Case-insensitive search fallback
                sub_lower = sub_string.lower()
                el_lower = elem.text.lower()
                if sub_lower in el_lower:
                    idx = el_lower.find(sub_lower)
                    actual_sub = elem.text[idx:idx + len(sub_string)]
                    elem.text = elem.text.replace(actual_sub, new_text, 1)
                else:
                    return ToolResult(
                        success=False,
                        output={"original_text": old_text},
                        message=f"Error: Substring '{sub_string}' not found in element '{target_id}'."
                    )
            else:
                elem.text = elem.text.replace(sub_string, new_text, 1)
        else:
            # Preserve label if element has a key-value colon pattern (e.g. "NAME : SARAVANA" -> "NAME : sardheesh m")
            if ":" in elem.text:
                parts = elem.text.split(":", 1)
                prefix = parts[0].strip()
                if not new_text.lower().startswith(prefix.lower()):
                    elem.text = f"{prefix} : {new_text.strip()}"
                else:
                    elem.text = new_text
            else:
                elem.text = new_text

        # Invalidate stale pre-mutation character span positions
        if elem.metadata:
            elem.metadata.pop("spans", None)

        return ToolResult(
            success=True,
            output={
                "element_id": target_id,
                "before_text": old_text,
                "after_text": elem.text,
                "sub_string": sub_string
            },
            message=f"Updated text for '{target_id}' from '{old_text[:30]}...' to '{elem.text[:30]}...'.",
            metadata={
                "target_id": target_id,
                "old_text": old_text,
                "new_text": elem.text,
                "inverse": {"text": old_text}
            }
        )
