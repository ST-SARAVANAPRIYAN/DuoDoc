"""
Locate Element Tool: Disentangles semantic targets and spatial anchors
across the document AST using query terms, element types, and spatial constraints.
"""

import re
from typing import Dict, Any, List, Optional
from schema import UnifiedDocument, DocumentElement
from agent.base import BaseDocumentTool, ToolResult


class LocateElementTool(BaseDocumentTool):
    """Tool to locate specific target elements in the document AST for manipulation."""

    @property
    def name(self) -> str:
        return "locate_elements"

    @property
    def description(self) -> str:
        return (
            "Locates target document elements (paragraphs, headings, tables, labels) "
            "matching a search query, element type, or spatial region (e.g. title, abstract, authors). "
            "Returns matched element IDs, text excerpts, bounding boxes, and current styles."
        )

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Text, phrase, or semantic target keyword (e.g., 'title', 'abstract', 'author', or specific words)."
                },
                "element_type": {
                    "type": "string",
                    "description": "Optional element type filter: 'heading', 'paragraph', 'table_row', 'image'.",
                    "enum": ["heading", "paragraph", "table_row", "image", "all"],
                    "default": "all"
                },
                "page_idx": {
                    "type": "integer",
                    "description": "Optional 0-indexed page index to restrict search. Omit to search entire document."
                },
                "spatial_region": {
                    "type": "string",
                    "description": "Optional spatial region filter: 'top', 'bottom', 'left_column', 'right_column'.",
                    "enum": ["top", "bottom", "left_column", "right_column", "any"],
                    "default": "any"
                }
            },
            "required": ["query"]
        }

    def execute(self, doc: UnifiedDocument, **kwargs) -> ToolResult:
        query = kwargs.get("query", "").strip()
        elem_type = kwargs.get("element_type", "all")
        page_idx = kwargs.get("page_idx")
        spatial_region = kwargs.get("spatial_region", "any")

        if not query and elem_type == "all" and spatial_region == "any":
            return ToolResult(
                success=False,
                output=[],
                message="Error: 'query', 'element_type', or 'spatial_region' parameter is required to locate elements."
            )

        q_lower = query.lower() if query else ""
        matched_elements: List[Dict[str, Any]] = []

        pages_to_search = (
            [(page_idx, doc.pages[page_idx])]
            if (page_idx is not None and 0 <= page_idx < len(doc.pages))
            else list(enumerate(doc.pages))
        )

        for p_idx, page in pages_to_search:
            page_w = page.width or 612.0
            page_h = page.height or 792.0

            # Special semantic query handling
            is_title_query = any(k in q_lower for k in ("title", "paper title", "main title")) if q_lower else False
            is_abstract_query = "abstract" in q_lower if q_lower else False
            is_author_query = any(k in q_lower for k in ("author", "authors", "affiliation", "professor", "college")) if q_lower else False

            for el in page.elements:
                # Type filter
                if elem_type != "all" and el.type != elem_type:
                    continue

                # Spatial filter
                if spatial_region == "top" and el.bbox[1] > page_h * 0.33:
                    continue
                if spatial_region == "bottom" and el.bbox[3] < page_h * 0.66:
                    continue
                if spatial_region == "left_column" and el.bbox[0] > page_w * 0.5:
                    continue
                if spatial_region == "right_column" and el.bbox[2] < page_w * 0.5:
                    continue

                if not q_lower:
                    matched_elements.append({
                        "element_id": el.id,
                        "id": el.id,
                        "page_idx": p_idx,
                        "page": p_idx,
                        "type": el.type,
                        "bbox": el.bbox,
                        "text": el.text[:80] if el.text else "",
                        "match_type": "type_spatial_filter",
                        "score": 1.0
                    })
                    continue

                el_text = el.text.strip()
                el_lower = el_text.lower()
                matched = False
                match_score = 0.0

                if is_title_query and p_idx == 0 and el.bbox[1] < 140 and (el.type == "heading" or getattr(el.style, "font_size", 0) >= 16):
                    matched = True
                    match_score = 0.95
                elif is_abstract_query and "abstract" in el_lower:
                    matched = True
                    match_score = 0.95
                elif is_author_query and p_idx == 0 and 100 <= el.bbox[1] <= 320 and "abstract" not in el_lower:
                    matched = True
                    match_score = 0.90
                elif q_lower in el_lower:
                    matched = True
                    match_score = 1.0 if q_lower == el_lower else 0.85
                elif el.id.lower() == q_lower or (q_lower and el.id.lower() == re.sub(r"[\[\]\"']", "", q_lower).strip()):
                    matched = True
                    match_score = 1.0

                if matched:
                    matched_elements.append({
                        "element_id": el.id,
                        "page_idx": p_idx,
                        "type": el.type,
                        "text": el_text,
                        "bbox": el.bbox,
                        "style": {
                            "font_family": el.style.font_family,
                            "font_size": el.style.font_size,
                            "bold": el.style.bold,
                            "italic": el.style.italic,
                            "color": el.style.color,
                            "alignment": el.style.alignment,
                            "line_spacing": el.style.line_spacing
                        },
                        "score": match_score
                    })

        # Sort by match score descending, then page and vertical position
        matched_elements.sort(key=lambda item: (-item["score"], item["page_idx"], item["bbox"][1]))

        ids = [m["element_id"] for m in matched_elements]
        return ToolResult(
            success=len(matched_elements) > 0,
            output=matched_elements,
            message=f"Located {len(matched_elements)} element(s) matching query '{query}'. IDs: {ids}",
            metadata={
                "count": len(matched_elements),
                "matched_ids": ids,
                "first_id": ids[0] if ids else None
            }
        )
