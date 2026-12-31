"""
Delete Element Tool: Removes target AST elements or entire sections from the document,
recording atomic state transitions and inverse operations for rollback.
"""

from typing import Dict, Any, List, Optional
from schema import UnifiedDocument, DocumentElement
from agent.base import BaseDocumentTool, ToolResult


class DeleteElementTool(BaseDocumentTool):
    """Tool to cleanly remove AST elements or entire sections from document pages."""

    @property
    def name(self) -> str:
        return "delete_element"

    @property
    def description(self) -> str:
        return (
            "Deletes one or more target elements from the document AST. "
            "Supports removing headings, paragraphs, or entire sections with full reversible rollback."
        )

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "target_element_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of element IDs to delete (e.g. ['heading_0_11', 'paragraph_0_12'])."
                },
                "page_idx": {
                    "type": "integer",
                    "description": "Optional page index hint where elements reside."
                }
            },
            "required": ["target_element_ids"]
        }

    def execute(self, doc: UnifiedDocument, **kwargs) -> ToolResult:
        target_ids = kwargs.get("target_element_ids", [])
        if not target_ids and "target_id" in kwargs:
            target_ids = [kwargs["target_id"]]
        if isinstance(target_ids, str):
            target_ids = [target_ids]

        if not target_ids:
            return ToolResult(
                success=False,
                output=[],
                message="Error: 'target_element_ids' parameter is required to delete elements."
            )

        deleted_elements: List[Dict[str, Any]] = []
        inverses: List[Dict[str, Any]] = []

        for tid in target_ids:
            found = False
            for p_idx, page in enumerate(doc.pages):
                for e_idx, el in enumerate(page.elements):
                    if el.id == tid:
                        # Record inverse state for full undo capability
                        inverses.append({
                            "element_id": tid,
                            "page_idx": p_idx,
                            "element_index": e_idx,
                            "element_dict": el.to_dict()
                        })
                        deleted_elements.append({
                            "element_id": tid,
                            "page_idx": p_idx,
                            "type": el.type,
                            "text": el.text[:80] if el.text else ""
                        })
                        # Record deleted bbox so base-image rendering whites out removed text
                        if el.bbox and len(el.bbox) == 4:
                            if doc.metadata is None:
                                doc.metadata = {}
                            del_map = doc.metadata.setdefault("deleted_bboxes", {})
                            del_map.setdefault(str(p_idx), []).append(list(el.bbox))
                        # Remove element from page
                        page.elements.pop(e_idx)
                        found = True
                        break
                if found:
                    break

        if not deleted_elements:
            return ToolResult(
                success=False,
                output=[],
                message=f"Error: None of the target elements {target_ids} were found in the document.",
                metadata={"target_ids": target_ids}
            )

        return ToolResult(
            success=True,
            output=deleted_elements,
            message=f"Successfully deleted {len(deleted_elements)} element(s): {[d['element_id'] for d in deleted_elements]}.",
            metadata={
                "deleted_count": len(deleted_elements),
                "deleted_ids": [d["element_id"] for d in deleted_elements],
                "inverse": inverses
            }
        )
