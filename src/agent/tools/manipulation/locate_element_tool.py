"""
Locate Element Tool: Disentangles semantic targets and spatial anchors
across the document AST using query terms, element types, and spatial constraints.
"""

import re
from typing import Dict, Any, List, Optional, Tuple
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
        query_stopwords = {"section", "part", "paragraph", "block", "heading", "area", "text", "the", "a", "an", "this", "that", "all", "completely", "completly", "entirely", "remove", "delete"}
        query_keywords = [w for w in re.split(r"[^a-zA-Z0-9]+", q_lower) if len(w) >= 3 and w not in query_stopwords]
        is_heading_req = any(h in q_lower for h in ("heading", "header", "title"))
        is_section_req = "section" in q_lower

        def _search_pages(pages_list: List[Tuple[int, Any]]):
            local_matches = []
            for p_idx, page in pages_list:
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
                        local_matches.append({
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
                    clean_el_lower = re.sub(r"[^a-z0-9\s]", "", el_lower).strip()
                    matched = False
                    match_score = 0.0

                    if el.id.lower() == q_lower or (q_lower and el.id.lower() == re.sub(r"[\[\]\"']", "", q_lower).strip()):
                        matched = True
                        match_score = 1.0
                    elif is_title_query and p_idx == 0 and el.bbox[1] < 140 and (el.type == "heading" or getattr(el.style, "font_size", 0) >= 16):
                        matched = True
                        match_score = 0.98
                    elif is_abstract_query and ("abstract" in el_lower or el_lower == "abstract"):
                        matched = True
                        match_score = 1.0 if el_lower == "abstract" else 0.95
                    elif is_author_query and p_idx == 0 and 100 <= el.bbox[1] <= 320 and "abstract" not in el_lower:
                        matched = True
                        match_score = 0.90
                    elif query_keywords:
                        combined_kw = " ".join(query_keywords)
                        if el_lower == combined_kw or clean_el_lower == combined_kw or any(el_lower == kw for kw in query_keywords):
                            matched = True
                            match_score = 1.0 if el.type == "heading" else 0.85
                        elif el.type == "heading" and (combined_kw in el_lower or any(kw in el_lower for kw in query_keywords)):
                            matched = True
                            match_score = 0.95
                        elif any(kw in el_lower for kw in query_keywords):
                            matched = True
                            match_score = 0.60
                        elif q_lower in el_lower:
                            matched = True
                            match_score = 0.70

                    if matched:
                        if is_heading_req:
                            if el.type == "heading":
                                match_score += 0.15
                            else:
                                match_score -= 0.30
                        if page_idx is not None and p_idx == page_idx:
                            match_score += 0.01

                        local_matches.append({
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
            return local_matches

        # Search across all pages to ensure cross-page targets are not missed
        matched_elements = _search_pages(list(enumerate(doc.pages)))

        # Sort by match score descending, then page and vertical position
        matched_elements.sort(key=lambda item: (-item["score"], item["page_idx"], item["bbox"][1]))

        # Filter to headings only if heading was specifically requested and headings matched
        if is_heading_req and any(m["type"] == "heading" for m in matched_elements):
            matched_elements = [m for m in matched_elements if m["type"] == "heading"]

        # Expand section matches if query requested a section (and not just the heading)
        if is_section_req and not is_heading_req and matched_elements:
            top_match = matched_elements[0]
            if top_match["type"] == "heading":
                section_matches = [top_match]
                top_p_idx = top_match["page_idx"]
                top_id = top_match["element_id"]
                heading_found = False
                for pi in range(top_p_idx, len(doc.pages)):
                    pg = doc.pages[pi]
                    start_i = 0
                    if pi == top_p_idx:
                        start_i = next((i + 1 for i, e in enumerate(pg.elements) if e.id == top_id), 0)
                    for e in pg.elements[start_i:]:
                        if e.type == "heading":
                            heading_found = True
                            break
                        section_matches.append({
                            "element_id": e.id,
                            "page_idx": pi,
                            "type": e.type,
                            "text": e.text.strip(),
                            "bbox": e.bbox,
                            "style": {
                                "font_family": e.style.font_family,
                                "font_size": e.style.font_size,
                                "bold": e.style.bold,
                                "italic": e.style.italic,
                                "color": e.style.color,
                                "alignment": e.style.alignment,
                                "line_spacing": e.style.line_spacing
                            },
                            "score": top_match["score"] - 0.01
                        })
                    if heading_found:
                        break
                matched_elements = section_matches

        ids = [m["element_id"] for m in matched_elements]
        first_page = matched_elements[0]["page_idx"] if matched_elements else (page_idx or 0)
        return ToolResult(
            success=len(matched_elements) > 0,
            output=matched_elements,
            message=f"Located {len(matched_elements)} element(s) matching query '{query}'. IDs: {ids}",
            metadata={
                "count": len(matched_elements),
                "matched_ids": ids,
                "first_id": ids[0] if ids else None,
                "first_page_idx": first_page
            }
        )
