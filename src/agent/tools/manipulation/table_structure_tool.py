"""
Table Structure Tool: Add/delete rows and columns or style table headers in UnifiedDocument.
"""

from copy import deepcopy
from typing import Dict, Any, List, Optional
from schema import UnifiedDocument, DocumentElement, ElementStyle
from agent.base import BaseDocumentTool, ToolResult


class TableStructureTool(BaseDocumentTool):
    """Tool to structurally modify tables (add/delete rows, add/delete columns, style header)."""

    @property
    def name(self) -> str:
        return "modify_table_structure"

    @property
    def description(self) -> str:
        return (
            "Creates or modifies a table on a page: create_table (with headers and rows), "
            "add_row, delete_row, add_column, delete_column, or style_header."
        )

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["create_table", "add_row", "delete_row", "add_column", "delete_column", "style_header"],
                    "description": "Structural table operation to perform."
                },
                "page_idx": {
                    "type": "integer",
                    "description": "0-indexed page number containing the table (default 0).",
                    "default": 0
                },
                "headers": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Column header strings for create_table."
                },
                "rows": {
                    "type": "array",
                    "items": {"type": "array", "items": {"type": "string"}},
                    "description": "2D array of row cell values for create_table."
                },
                "row_idx": {
                    "type": "integer",
                    "description": "0-indexed row within the table for delete_row or insert position (optional)."
                },
                "col_idx": {
                    "type": "integer",
                    "description": "0-indexed column for delete_column (optional)."
                },
                "values": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Cell values for add_row or add_column (first item is header for add_column)."
                },
                "header_style": {
                    "type": "object",
                    "description": "Style properties for style_header (e.g. {'bold': true, 'color': '#1E3A8A'})."
                }
            },
            "required": ["action"]
        }

    @staticmethod
    def _split_cells(el: DocumentElement) -> List[str]:
        if el.metadata and isinstance(el.metadata.get("cells"), list):
            return [str(c) for c in el.metadata["cells"]]
        return [c.strip() for c in (el.text or "").split("|")]

    @staticmethod
    def _sync_row(el: DocumentElement, cells: List[str]) -> None:
        if el.metadata is None:
            el.metadata = {}
        el.metadata["cells"] = cells
        el.text = " | ".join(cells)

    def execute(self, doc: UnifiedDocument, **kwargs) -> ToolResult:
        action = kwargs.get("action")
        page_idx = int(kwargs.get("page_idx", 0) or 0)
        if page_idx < 0 or page_idx >= len(doc.pages):
            return ToolResult(success=False, output={}, message=f"Invalid page_idx: {page_idx}.")

        page = doc.pages[page_idx]
        affected_ids: List[str] = []

        if action == "create_table":
            headers = [str(h) for h in (kwargs.get("headers") or [])]
            data_rows = [[str(c) for c in r] for r in (kwargs.get("rows") or [])]
            all_rows = ([headers] if headers else []) + data_rows
            if not all_rows:
                return ToolResult(success=False, output={}, message="create_table requires 'headers' and/or 'rows'.")

            col_count = max(len(r) for r in all_rows)
            max_y = max([el.bbox[3] for el in page.elements if len(el.bbox) == 4] + [90.0])
            cur_y = max_y + 16.0
            row_h = 24.0
            x_left, x_right = 54.0, max(500.0, page.width - 54.0)

            for r_i, row_vals in enumerate(all_rows):
                padded = row_vals + [""] * (col_count - len(row_vals))
                tid = f"table_row_{page_idx}_{r_i}_{len(page.elements)}"
                is_hdr = bool(headers) and r_i == 0
                row_el = DocumentElement(
                    id=tid,
                    type="table_row",
                    page=page_idx,
                    text=" | ".join(padded),
                    bbox=[x_left, cur_y, x_right, cur_y + row_h],
                    style=ElementStyle(font_size=10.5, bold=is_hdr, alignment="left"),
                    metadata={"cells": padded},
                )
                page.elements.append(row_el)
                affected_ids.append(tid)
                cur_y += row_h

            applied_plans = [
                {"target_id": tid, "operation": "CREATE_TABLE", "property": "create_table", "value": True}
                for tid in affected_ids
            ]
            return ToolResult(
                success=True,
                output={"action": "create_table", "affected_ids": affected_ids, "rows": len(all_rows), "page_idx": page_idx},
                message=f"Created table with {len(all_rows)} rows on page {page_idx + 1}.",
                metadata={"affected_ids": affected_ids, "applied_plans": applied_plans},
            )

        table_indices = [idx for idx, el in enumerate(page.elements) if el.type == "table_row"]
        if not table_indices:
            return ToolResult(success=False, output={}, message=f"No table found on page {page_idx + 1}.")

        table_rows = [page.elements[idx] for idx in table_indices]

        if action == "add_row":
            last_idx = table_indices[-1]
            template = table_rows[-1]
            col_count = len(self._split_cells(template))
            vals = [str(v) for v in (kwargs.get("values") or [])]
            while len(vals) < col_count:
                vals.append("")
            vals = vals[:col_count]

            row_h = max(18.0, (template.bbox[3] - template.bbox[1]) if len(template.bbox) == 4 else 22.0)
            new_bbox = [
                template.bbox[0],
                template.bbox[3] + 2.0,
                template.bbox[2],
                template.bbox[3] + 2.0 + row_h,
            ]
            new_id = f"table_row_{page_idx}_{len(table_rows)}_{len(page.elements)}"
            new_el = DocumentElement(
                id=new_id,
                type="table_row",
                page=page_idx,
                text=" | ".join(vals),
                bbox=new_bbox,
                style=deepcopy(template.style),
                metadata={"cells": vals},
            )
            insert_at = kwargs.get("row_idx")
            if isinstance(insert_at, int) and 0 <= insert_at < len(table_indices):
                page.elements.insert(table_indices[insert_at], new_el)
            else:
                page.elements.insert(last_idx + 1, new_el)
            affected_ids.append(new_id)
            msg = f"Added table row '{new_id}' with {len(vals)} cells."

        elif action == "delete_row":
            r_idx = kwargs.get("row_idx")
            r_idx = (len(table_indices) - 1) if r_idx is None else int(r_idx)
            if r_idx < 0 or r_idx >= len(table_indices):
                return ToolResult(success=False, output={}, message=f"row_idx {r_idx} out of range (0..{len(table_indices)-1}).")
            removed = page.elements.pop(table_indices[r_idx])
            affected_ids.append(removed.id)
            msg = f"Deleted table row '{removed.id}' (row {r_idx})."

        elif action == "add_column":
            vals = [str(v) for v in (kwargs.get("values") or [])]
            for r_i, row_el in enumerate(table_rows):
                cells = self._split_cells(row_el)
                cells.append(vals[r_i] if r_i < len(vals) else "")
                self._sync_row(row_el, cells)
                affected_ids.append(row_el.id)
            msg = f"Added column across {len(table_rows)} table rows."

        elif action == "delete_column":
            c_idx = int(kwargs.get("col_idx", -1))
            first_cells = self._split_cells(table_rows[0])
            if c_idx < 0:
                c_idx = len(first_cells) - 1
            if c_idx < 0 or c_idx >= len(first_cells):
                return ToolResult(success=False, output={}, message=f"col_idx {c_idx} out of range.")
            for row_el in table_rows:
                cells = self._split_cells(row_el)
                if c_idx < len(cells):
                    cells.pop(c_idx)
                    self._sync_row(row_el, cells)
                    affected_ids.append(row_el.id)
            msg = f"Deleted column {c_idx} across {len(affected_ids)} table rows."

        elif action == "style_header":
            hdr = table_rows[0]
            h_style = kwargs.get("header_style") or {"bold": True}
            for k, v in h_style.items():
                if hasattr(hdr.style, k):
                    setattr(hdr.style, k, v)
            affected_ids.append(hdr.id)
            msg = f"Styled table header row '{hdr.id}' with {h_style}."

        else:
            return ToolResult(success=False, output={}, message=f"Unsupported action '{action}'.")

        applied_plans = [
            {
                "target_id": tid,
                "operation": "MODIFY_TABLE",
                "property": action,
                "value": True,
                "updates": {"action": action},
            }
            for tid in affected_ids
        ]
        return ToolResult(
            success=True,
            output={"action": action, "affected_ids": affected_ids, "page_idx": page_idx},
            message=msg,
            metadata={"affected_ids": affected_ids, "applied_plans": applied_plans},
        )
