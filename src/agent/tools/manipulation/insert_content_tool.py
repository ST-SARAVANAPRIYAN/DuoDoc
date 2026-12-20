"""
Insert Content Tool: Inserts new headings, paragraphs, or multi-paragraph content blocks
into the UnifiedDocument AST, supporting rich generative document expansion.
"""
import re
from typing import Dict, Any, List, Optional
from schema import UnifiedDocument, DocumentElement, ElementStyle
from agent.base import BaseDocumentTool, ToolResult


class InsertContentTool(BaseDocumentTool):
    """Tool to insert new text elements, headings, or generated essay sections into the document."""

    @property
    def name(self) -> str:
        return "insert_content"

    @property
    def description(self) -> str:
        return (
            "Inserts one or more new paragraphs or headings into the document. "
            "Supports adding essays, sections, body paragraphs, and titles. "
            "Appends to the document or inserts at a specific page."
        )

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": "Text content to insert. Can contain multiple paragraphs separated by newlines."
                },
                "element_type": {
                    "type": "string",
                    "description": "Semantic type: 'paragraph' or 'heading'. Default: 'paragraph'.",
                    "enum": ["paragraph", "heading"],
                    "default": "paragraph"
                },
                "page_idx": {
                    "type": "integer",
                    "description": "Target page index to insert into. Default: 0.",
                    "default": 0
                },
                "style": {
                    "type": "object",
                    "description": "Optional styling (font_size, bold, italic, alignment, color)."
                }
            },
            "required": ["text"]
        }

    def execute(self, doc: UnifiedDocument, **kwargs) -> ToolResult:
        text = kwargs.get("text", "").strip()
        elem_type = kwargs.get("element_type", "paragraph")
        page_idx = kwargs.get("page_idx", 0)
        style_dict = kwargs.get("style", {}) or {}

        if not text:
            return ToolResult(
                success=False,
                output={},
                message="Error: 'text' parameter is required to insert content."
            )

        if not doc.pages:
            from schema import DocumentPage
            doc.pages.append(DocumentPage(page_id=0, width=612.0, height=792.0, elements=[]))

        target_page_idx = min(max(0, page_idx), len(doc.pages) - 1)
        target_page = doc.pages[target_page_idx]

        # Parse text into paragraphs/sections if multi-line
        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
        if not paragraphs:
            paragraphs = [text]

        inserted_ids = []
        base_y = 100.0
        target_el_id = kwargs.get("target_element_id") or kwargs.get("target_id")
        insert_idx = len(target_page.elements)

        if target_el_id:
            for i, el in enumerate(target_page.elements):
                if el.id == target_el_id:
                    insert_idx = i + 1
                    if el.bbox and len(el.bbox) == 4:
                        base_y = el.bbox[3] + 15.0
                    break
        elif target_page.elements:
            last_el = target_page.elements[-1]
            if last_el.bbox and len(last_el.bbox) == 4:
                base_y = max(base_y, last_el.bbox[3] + 20.0)

        for idx, para_text in enumerate(paragraphs):
            is_heading = para_text.startswith("#") or (idx == 0 and len(para_text) < 60 and elem_type == "heading")
            clean_para_text = re.sub(r"^#+\s*", "", para_text).strip()

            el_style = ElementStyle(
                font_size=16.0 if is_heading else float(style_dict.get("font_size", 11.0)),
                bold=True if is_heading else bool(style_dict.get("bold", False)),
                italic=bool(style_dict.get("italic", False)),
                font_family=style_dict.get("font_family", "Times New Roman"),
                alignment=style_dict.get("alignment", "center" if is_heading else "left"),
                color=style_dict.get("color", "#0F172A")
            )

            new_id = f"{'heading' if is_heading else 'paragraph'}_{target_page_idx}_{len(target_page.elements)}"
            new_bbox = [50.0, base_y, 562.0, base_y + (40.0 if is_heading else 80.0)]
            base_y += (50.0 if is_heading else 90.0)

            new_el = DocumentElement(
                id=new_id,
                type="heading" if is_heading else "paragraph",
                page=target_page_idx,
                bbox=new_bbox,
                text=clean_para_text,
                style=el_style
            )
            target_page.elements.insert(insert_idx, new_el)
            insert_idx += 1
            inserted_ids.append(new_id)

        return ToolResult(
            success=True,
            output={
                "inserted_ids": inserted_ids,
                "count": len(inserted_ids),
                "page_idx": target_page_idx
            },
            message=f"Inserted {len(inserted_ids)} content element(s) on Page {target_page_idx + 1}.",
            metadata={"inserted_ids": inserted_ids}
        )
