"""
Page Manipulation Tool: Add, delete, reorder, or change orientation/size of document pages.
"""

from typing import Dict, Any, List, Optional
from schema import UnifiedDocument, DocumentPage, DocumentElement, ElementStyle
from agent.base import BaseDocumentTool, ToolResult


class PageManipulationTool(BaseDocumentTool):
    """Tool to manage pages in UnifiedDocument (add, delete, reorder, set orientation)."""

    @property
    def name(self) -> str:
        return "manage_page"

    @property
    def description(self) -> str:
        return (
            "Manages document pages: add_page (with optional initial heading/text), "
            "delete_page, reorder_page, or set_orientation (portrait/landscape)."
        )

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["add_page", "delete_page", "reorder_page", "set_orientation"],
                    "description": "Page operation to execute."
                },
                "page_idx": {
                    "type": "integer",
                    "description": "0-indexed source/target page index (default: last page for add_page, 0 otherwise)."
                },
                "target_page_idx": {
                    "type": "integer",
                    "description": "Destination 0-indexed page position for reorder_page."
                },
                "orientation": {
                    "type": "string",
                    "enum": ["portrait", "landscape"],
                    "description": "Page orientation for set_orientation."
                },
                "initial_title": {
                    "type": "string",
                    "description": "Optional heading text placed on a newly added page."
                }
            },
            "required": ["action"]
        }

    @staticmethod
    def _reindex_pages(doc: UnifiedDocument, old_to_new: Optional[Dict[int, int]] = None) -> None:
        for idx, p in enumerate(doc.pages):
            p.page_id = idx
            for el in p.elements:
                el.page = idx
        if old_to_new and doc.metadata:
            for meta_key in ("orig_image_paths", "dirty_elements", "deleted_bboxes"):
                old_map = doc.metadata.get(meta_key)
                if isinstance(old_map, dict):
                    new_map = {}
                    for old_i, new_i in old_to_new.items():
                        if str(old_i) in old_map:
                            new_map[str(new_i)] = old_map[str(old_i)]
                    doc.metadata[meta_key] = new_map

    def execute(self, doc: UnifiedDocument, **kwargs) -> ToolResult:
        action = kwargs.get("action")
        if action == "add_page":
            ref_w = doc.pages[0].width if doc.pages else 612.0
            ref_h = doc.pages[0].height if doc.pages else 792.0
            new_idx = len(doc.pages)
            insert_idx = kwargs.get("page_idx")
            if isinstance(insert_idx, int) and 0 <= insert_idx <= len(doc.pages):
                new_idx = insert_idx

            elements: List[DocumentElement] = []
            title_txt = (kwargs.get("initial_title") or "").strip()
            if title_txt:
                elements.append(
                    DocumentElement(
                        id=f"heading_{new_idx}_0",
                        type="heading",
                        page=new_idx,
                        text=title_txt,
                        bbox=[72.0, 72.0, ref_w - 72.0, 102.0],
                        style=ElementStyle(font_size=16.0, bold=True, alignment="left"),
                    )
                )
            old_indices = list(range(len(doc.pages)))
            new_page = DocumentPage(page_id=new_idx, width=ref_w, height=ref_h, elements=elements)
            doc.pages.insert(new_idx, new_page)
            old_indices.insert(new_idx, -1)
            mapping = {old_i: new_i for new_i, old_i in enumerate(old_indices) if old_i >= 0}
            self._reindex_pages(doc, mapping)
            tid = elements[0].id if elements else f"page_{new_idx}"
            msg = f"Added page {new_idx + 1} (total pages: {len(doc.pages)})."

        elif action == "delete_page":
            if len(doc.pages) <= 1:
                return ToolResult(success=False, output={}, message="Cannot delete the only remaining page.")
            p_idx = int(kwargs.get("page_idx", len(doc.pages) - 1))
            if p_idx < 0 or p_idx >= len(doc.pages):
                return ToolResult(success=False, output={}, message=f"page_idx {p_idx} out of range.")
            old_indices = list(range(len(doc.pages)))
            doc.pages.pop(p_idx)
            old_indices.pop(p_idx)
            mapping = {old_i: new_i for new_i, old_i in enumerate(old_indices)}
            self._reindex_pages(doc, mapping)
            tid = f"page_{p_idx}"
            msg = f"Deleted page {p_idx + 1} (remaining pages: {len(doc.pages)})."

        elif action == "reorder_page":
            src = int(kwargs.get("page_idx", 0))
            dst = int(kwargs.get("target_page_idx", 0))
            if not (0 <= src < len(doc.pages)) or not (0 <= dst < len(doc.pages)):
                return ToolResult(success=False, output={}, message="Source or target page index out of range.")
            old_indices = list(range(len(doc.pages)))
            page = doc.pages.pop(src)
            moved_old = old_indices.pop(src)
            doc.pages.insert(dst, page)
            old_indices.insert(dst, moved_old)
            mapping = {old_i: new_i for new_i, old_i in enumerate(old_indices)}
            self._reindex_pages(doc, mapping)
            tid = f"page_{dst}"
            msg = f"Moved page {src + 1} to position {dst + 1}."

        elif action == "set_orientation":
            p_idx = int(kwargs.get("page_idx", 0))
            orient = (kwargs.get("orientation") or "portrait").lower()
            if p_idx < 0 or p_idx >= len(doc.pages):
                return ToolResult(success=False, output={}, message=f"page_idx {p_idx} out of range.")
            pg = doc.pages[p_idx]
            lo, hi = min(pg.width, pg.height), max(pg.width, pg.height)
            pg.width, pg.height = (hi, lo) if orient == "landscape" else (lo, hi)
            tid = f"page_{p_idx}"
            msg = f"Set page {p_idx + 1} orientation to {orient} ({pg.width:.0f}x{pg.height:.0f}pt)."

        else:
            return ToolResult(success=False, output={}, message=f"Unsupported page action '{action}'.")

        return ToolResult(
            success=True,
            output={"action": action, "page_count": len(doc.pages)},
            message=msg,
            metadata={
                "affected_ids": [tid],
                "applied_plans": [{"target_id": tid, "operation": "MANAGE_PAGE", "property": action, "value": True}],
            },
        )
