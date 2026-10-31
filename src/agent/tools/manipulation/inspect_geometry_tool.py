"""
Inspect Geometry Tool: Analyzes 2D bounding boxes, vertical gaps,
page margin containment, and inter-element collision risks across pages.
"""

from typing import Dict, Any, List, Optional
from schema import UnifiedDocument, DocumentElement
from agent.base import BaseDocumentTool, ToolResult


class InspectGeometryTool(BaseDocumentTool):
    """Tool to inspect spatial layout, bounding boxes, margins, and overlaps."""

    @property
    def name(self) -> str:
        return "inspect_geometry"

    @property
    def description(self) -> str:
        return (
            "Audits the 2D layout geometry on a page. Detects bounding box collisions, "
            "overlaps between headings/paragraphs/tables, page margin overflow, and orphan headings."
        )

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "page_idx": {
                    "type": "integer",
                    "description": "0-indexed page index to inspect. Default: 0.",
                    "default": 0
                },
                "target_element_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional list of element IDs to inspect specifically."
                }
            },
            "required": []
        }

    def execute(self, doc: UnifiedDocument, **kwargs) -> ToolResult:
        page_idx = kwargs.get("page_idx", 0)
        target_ids = kwargs.get("target_element_ids")

        if not (0 <= page_idx < len(doc.pages)):
            return ToolResult(
                success=False,
                output={},
                message=f"Error: Page index {page_idx} is out of range (total pages: {len(doc.pages)})."
            )

        page = doc.pages[page_idx]
        page_w = page.width or 612.0
        page_h = page.height or 792.0

        elements = page.elements
        if target_ids:
            target_set = set(target_ids)
            elements = [el for el in elements if el.id in target_set]

        collisions: List[Dict[str, Any]] = []
        margin_overflows: List[Dict[str, Any]] = []
        orphan_headings: List[Dict[str, Any]] = []

        # Sort elements by reading order / vertical position
        sorted_elems = sorted(page.elements, key=lambda e: (e.bbox[1], e.bbox[0]))

        # Check margin overflows (standard 36pt margins)
        margin_top, margin_bottom = 36.0, page_h - 36.0
        margin_left, margin_right = 36.0, page_w - 36.0

        for el in elements:
            b = el.bbox
            if b[0] < margin_left - 10.0 or b[2] > margin_right + 10.0 or b[1] < margin_top - 10.0 or b[3] > margin_bottom + 10.0:
                margin_overflows.append({
                    "element_id": el.id,
                    "bbox": b,
                    "text": el.text[:40],
                    "issue": "Protrudes beyond page margin boundaries"
                })

            # Check orphan heading (heading within 45pt of bottom margin)
            if el.type == "heading" and b[3] > margin_bottom - 45.0:
                orphan_headings.append({
                    "element_id": el.id,
                    "bbox": b,
                    "text": el.text[:40],
                    "issue": "Orphan heading detected near page bottom boundary"
                })

        # Check pair-wise vertical overlaps between consecutive elements in the same column
        for i in range(len(sorted_elems)):
            el1 = sorted_elems[i]
            b1 = el1.bbox
            for j in range(i + 1, min(i + 6, len(sorted_elems))):
                el2 = sorted_elems[j]
                b2 = el2.bbox

                # Check horizontal overlap (same column)
                x_overlap = min(b1[2], b2[2]) - max(b1[0], b2[0])
                if x_overlap > 20.0:
                    # Check vertical collision
                    y_overlap = min(b1[3], b2[3]) - max(b1[1], b2[1])
                    if y_overlap > 2.0:
                        collisions.append({
                            "elem1_id": el1.id,
                            "elem2_id": el2.id,
                            "overlap_px": round(y_overlap, 1),
                            "elem1_text": el1.text[:30],
                            "elem2_text": el2.text[:30]
                        })

        has_issues = len(collisions) > 0 or len(margin_overflows) > 0 or len(orphan_headings) > 0
        status_msg = (
            f"Geometry Check: {len(collisions)} collision(s), {len(margin_overflows)} margin overflow(s), "
            f"{len(orphan_headings)} orphan heading(s) on Page {page_idx + 1}."
        )

        return ToolResult(
            success=True,
            output={
                "page_idx": page_idx,
                "elements_checked": len(elements),
                "is_clean": not has_issues,
                "collisions": collisions,
                "margin_overflows": margin_overflows,
                "orphan_headings": orphan_headings
            },
            message=status_msg,
            metadata={
                "page_idx": page_idx,
                "collision_count": len(collisions),
                "overflow_count": len(margin_overflows),
                "orphan_count": len(orphan_headings),
                "is_clean": not has_issues
            }
        )
