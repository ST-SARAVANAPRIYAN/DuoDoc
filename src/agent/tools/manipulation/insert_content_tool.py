"""
Insert Content Tool: Inserts structured blocks (headings, paragraphs, bullets)
or multi-paragraph text into UnifiedDocument AST in a single tool call.
"""
import re
from typing import Dict, Any, List, Optional
from schema import UnifiedDocument, DocumentElement, ElementStyle
from agent.base import BaseDocumentTool, ToolResult


class InsertContentTool(BaseDocumentTool):
    """Tool to insert new headings, paragraphs, or bullet items in a single batch call."""

    @property
    def name(self) -> str:
        return "insert_content"

    @property
    def description(self) -> str:
        return (
            "Inserts one or more headings, paragraphs, or bullets into a page in a single call. "
            "Prefer passing `blocks` (list of {type, text, style}) to build an entire section at once, "
            "or pass `text` for simple multi-paragraph insertion."
        )

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "blocks": {
                    "type": "array",
                    "description": "Structured list of blocks to insert in order (recommended for multi-element sections).",
                    "items": {
                        "type": "object",
                        "properties": {
                            "type": {"type": "string", "enum": ["heading", "paragraph", "bullet"]},
                            "text": {"type": "string"},
                            "style": {"type": "object"}
                        },
                        "required": ["text"]
                    }
                },
                "text": {
                    "type": "string",
                    "description": "Plain text content to insert (paragraphs separated by blank lines). Used if `blocks` is omitted."
                },
                "element_type": {
                    "type": "string",
                    "description": "Semantic type when using `text`: 'paragraph' or 'heading'. Default: 'paragraph'.",
                    "enum": ["paragraph", "heading"],
                    "default": "paragraph"
                },
                "page_idx": {
                    "type": "integer",
                    "description": "0-indexed target page to insert into. Default: 0.",
                    "default": 0
                },
                "style": {
                    "type": "object",
                    "description": "Optional default styling (font_size, bold, italic, alignment, color)."
                }
            }
        }

    def execute(self, doc: UnifiedDocument, **kwargs) -> ToolResult:
        blocks = kwargs.get("blocks")
        text = (kwargs.get("text") or "").strip()
        elem_type = kwargs.get("element_type", "paragraph")
        page_idx = int(kwargs.get("page_idx", 0) or 0)
        default_style = kwargs.get("style", {}) or {}

        if not blocks and not text:
            return ToolResult(
                success=False,
                output={},
                message="Error: either 'blocks' or 'text' parameter is required."
            )

        if not doc.pages:
            from schema import DocumentPage
            doc.pages.append(DocumentPage(page_id=0, width=595.0, height=842.0, elements=[]))

        target_page_idx = min(max(0, page_idx), len(doc.pages) - 1)
        target_page = doc.pages[target_page_idx]
        page_w = target_page.width or 595.0
        x_left = 54.0
        x_right = max(320.0, page_w - 54.0)
        usable_w = x_right - x_left

        # Normalize either `blocks` or `text` into a unified list of items
        items_to_insert: List[Dict[str, Any]] = []
        if isinstance(blocks, list) and blocks:
            for b in blocks:
                if not isinstance(b, dict):
                    continue
                b_txt = (b.get("text") or "").strip()
                if not b_txt:
                    continue
                items_to_insert.append({
                    "type": (b.get("type") or "paragraph").lower(),
                    "text": b_txt,
                    "style": {**default_style, **(b.get("style") or {})},
                })
        else:
            paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()] or [text]
            for idx, para_text in enumerate(paragraphs):
                is_h = para_text.startswith("#") or (idx == 0 and len(para_text) < 60 and elem_type == "heading")
                clean_txt = re.sub(r"^#+\s*", "", para_text).strip()
                items_to_insert.append({
                    "type": "heading" if is_h else "paragraph",
                    "text": clean_txt,
                    "style": dict(default_style),
                })

        if not items_to_insert:
            return ToolResult(success=False, output={}, message="No valid non-empty blocks to insert.")

        inserted_ids: List[str] = []
        base_y = 72.0
        target_el_id = kwargs.get("target_element_id") or kwargs.get("target_id")
        insert_idx = len(target_page.elements)

        if target_el_id:
            for i, el in enumerate(target_page.elements):
                if el.id == target_el_id:
                    insert_idx = i + 1
                    if el.bbox and len(el.bbox) == 4:
                        base_y = el.bbox[3] + 12.0
                    break
        elif target_page.elements:
            last_el = target_page.elements[-1]
            if last_el.bbox and len(last_el.bbox) == 4:
                base_y = max(base_y, last_el.bbox[3] + 14.0)

        for item in items_to_insert:
            b_type = item["type"]
            b_text = item["text"]
            st = item["style"]

            is_heading = b_type == "heading"
            is_bullet = b_type == "bullet"
            ast_type = "heading" if is_heading else ("list_item" if is_bullet else "paragraph")

            f_size = float(st.get("font_size", 16.0 if is_heading else 11.0))
            el_style = ElementStyle(
                font_size=f_size,
                bold=bool(st.get("bold", is_heading)),
                italic=bool(st.get("italic", False)),
                font_family=st.get("font_family", "Times New Roman"),
                alignment=st.get("alignment", "left"),
                color=st.get("color", "#1E3A8A" if is_heading else "#0F172A"),
                indent=18.0 if is_bullet else float(st.get("indent", 0.0)),
            )

            prefix_id = "heading" if is_heading else ("list" if is_bullet else "paragraph")
            new_id = f"{prefix_id}_{target_page_idx}_{len(target_page.elements)}"
            chars_per_line = max(40, int(usable_w / max(5.5, f_size * 0.52)))
            est_lines = max(1, (len(b_text) + chars_per_line - 1) // chars_per_line)
            box_h = max(24.0 if is_heading else 18.0, est_lines * (f_size * 1.45) + 6.0)
            new_bbox = [x_left, base_y, x_right, base_y + box_h]
            base_y += box_h + (10.0 if is_heading else 6.0)

            display_text = f"• {b_text}" if (is_bullet and not b_text.startswith(("•", "-", "*"))) else b_text
            new_el = DocumentElement(
                id=new_id,
                type=ast_type,
                page=target_page_idx,
                bbox=new_bbox,
                text=display_text,
                style=el_style,
                metadata={"list_type": "bullet"} if is_bullet else {},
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
            message=f"Inserted {len(inserted_ids)} content block(s) on Page {target_page_idx + 1}.",
            metadata={
                "inserted_ids": inserted_ids,
                "affected_ids": inserted_ids,
                "applied_plans": [
                    {
                        "target_id": tid,
                        "operation": "INSERT_CONTENT",
                        "property": "content",
                        "value": True,
                        "updates": {"page_idx": target_page_idx},
                    }
                    for tid in inserted_ids
                ],
            }
        )
