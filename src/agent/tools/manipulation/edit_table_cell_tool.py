"""
Edit Table Cell Tool: Updates a specific cell inside a pipe-delimited `table_row` AST element.
"""

from typing import Dict, Any, List
from schema import UnifiedDocument
from agent.base import BaseDocumentTool, ToolResult


class EditTableCellTool(BaseDocumentTool):
    """Tool to update text in a specific column of a table row element."""

    @property
    def name(self) -> str:
        return "edit_table_cell"

    @property
    def description(self) -> str:
        return "Edits a cell in a table_row element by 0-based `col_index`, preserving the remaining columns."

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "target_element_id": {"type": "string", "description": "ID of the table_row element (e.g. 'table_row_4_0_1')."},
                "col_index": {"type": "integer", "description": "0-based column index to update."},
                "new_value": {"type": "string", "description": "New cell text."}
            },
            "required": ["target_element_id", "col_index", "new_value"]
        }

    def execute(self, doc: UnifiedDocument, **kwargs) -> ToolResult:
        tid = str(kwargs.get("target_element_id") or "").strip()
        col_idx = int(kwargs.get("col_index", 0))
        new_val = str(kwargs.get("new_value") or "")

        found = doc.find_element(tid)
        if not found:
            return ToolResult(success=False, output=f"Table row '{tid}' not found.", message="Table row not found.")

        p_idx, elem = found
        cells = [c.strip() for c in (elem.text or "").split("|")]
        if not (0 <= col_idx < len(cells)):
            return ToolResult(
                success=False,
                output=f"col_index={col_idx} out of range for row with {len(cells)} columns.",
                message="Invalid column index."
            )

        old_cell = cells[col_idx]
        cells[col_idx] = new_val
        elem.text = " | ".join(cells)

        applied_plan = {
            "target_id": tid,
            "page_idx": p_idx,
            "target_text": old_cell,
            "operation": "REPLACE_TEXT",
            "property": "text",
            "value": new_val,
            "updates": {"text": new_val},
        }
        return ToolResult(
            success=True,
            output={"target_id": tid, "old_cell": old_cell, "new_cell": new_val, "row_text": elem.text},
            message=f"Updated column {col_idx} in #{tid}: '{old_cell}' -> '{new_val}'.",
            metadata={"affected_ids": [tid], "applied_plans": [applied_plan]}
        )
