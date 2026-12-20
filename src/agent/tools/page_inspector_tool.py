"""
Page Inspector Tool (ColPali-style): Scans an entire page in a single call,
returning compact structural text blocks and the full-page raster image.
"""

import os
from typing import Dict, Any, List
from PIL import Image
from schema import UnifiedDocument
from agent.base import BaseDocumentTool, ToolResult


class InspectPageTool(BaseDocumentTool):
    """Tool to inspect an entire document page (text + full-page visual) in one step."""

    @property
    def name(self) -> str:
        return "inspect_page"

    @property
    def description(self) -> str:
        return (
            "Scans an entire page in one call (ColPali-style): returns all structural text blocks "
            "with #element_ids and attaches the full-page image when vision is enabled. "
            "Use this for overall summaries or page-wide questions instead of reading small headings one by one."
        )

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "page": {
                    "type": "integer",
                    "description": "1-indexed page number to scan (e.g. 1, 2, 3)."
                },
                "include_image": {
                    "type": "boolean",
                    "description": "Whether to attach the full-page image for visual inspection (default: true).",
                    "default": True
                }
            },
            "required": ["page"]
        }

    def execute(self, doc: UnifiedDocument, **kwargs) -> ToolResult:
        page_num = int(kwargs.get("page") or 1)
        include_image = bool(kwargs.get("include_image", True))
        p_idx = page_num - 1

        if not (0 <= p_idx < len(doc.pages)):
            return ToolResult(
                success=False,
                output=f"Page {page_num} is out of range (document has {len(doc.pages)} pages).",
                message=f"Invalid page {page_num}."
            )

        page = doc.pages[p_idx]
        sorted_elems = sorted(page.elements, key=lambda e: (e.bbox[1], e.bbox[0]) if e.bbox else (0, 0))
        lines: List[str] = [f"Page {page_num} ({len(sorted_elems)} elements):"]
        for el in sorted_elems:
            txt = (el.text or "").strip().replace("\n", " ")
            if len(txt) > 220:
                txt = txt[:220] + "..."
            lines.append(f"- #{el.id} [{el.type}]: {txt}")

        full_img = None
        if include_image:
            if page.image_path and os.path.exists(page.image_path):
                try:
                    full_img = Image.open(page.image_path).convert("RGB")
                except Exception:
                    full_img = None
            if full_img is None:
                try:
                    from render import render_canvas
                    full_img = render_canvas(doc, page_id=p_idx)
                except Exception:
                    full_img = None

        w = float(page.width or 612.0)
        h = float(page.height or 792.0)
        return ToolResult(
            success=True,
            output="\n".join(lines),
            message=f"Scanned Page {page_num} ({len(sorted_elems)} elements).",
            metadata={
                "page": page_num,
                "page_idx": p_idx,
                "element_id": f"page_{page_num}",
                "primary_grounded_element_id": f"page_{page_num}",
                "bbox": [0.0, 0.0, w, h],
                "cropped_image": full_img,
            }
        )
