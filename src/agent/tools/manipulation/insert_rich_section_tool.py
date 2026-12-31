"""
Insert Rich Section Tool: Inserts callout boxes, code blocks, equation blocks,
auto-generated Table of Contents (TOC), and horizontal dividers into UnifiedDocument.
"""

from typing import Dict, Any, List
from schema import UnifiedDocument, DocumentElement, ElementStyle
from agent.base import BaseDocumentTool, ToolResult


class InsertRichSectionTool(BaseDocumentTool):
    """Tool to insert structured rich document sections (callout, code, equation, TOC, divider)."""

    @property
    def name(self) -> str:
        return "insert_rich_section"

    @property
    def description(self) -> str:
        return (
            "Inserts a formatted rich section onto a page: 'callout_box' (highlighted note/summary box), "
            "'code_block' (monospace code snippet), 'equation' (centered formula block), "
            "'toc' (auto-generated Table of Contents from document headings), or 'divider' (horizontal rule)."
        )

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "section_type": {
                    "type": "string",
                    "enum": ["callout_box", "code_block", "equation", "toc", "divider"],
                    "description": "Type of rich section to insert."
                },
                "page_idx": {
                    "type": "integer",
                    "description": "0-indexed page number to insert onto (default 0).",
                    "default": 0
                },
                "title": {
                    "type": "string",
                    "description": "Optional header/title for callout_box or toc (e.g. 'Key Takeaway', 'Table of Contents')."
                },
                "text": {
                    "type": "string",
                    "description": "Body content for callout_box, code_block, or equation."
                },
                "accent_color": {
                    "type": "string",
                    "description": "Optional hex color for callout border (default '#2563EB')."
                }
            },
            "required": ["section_type"]
        }

    def execute(self, doc: UnifiedDocument, **kwargs) -> ToolResult:
        sec_type = (kwargs.get("section_type") or "").lower()
        page_idx = int(kwargs.get("page_idx", 0) or 0)
        title = (kwargs.get("title") or "").strip()
        text = (kwargs.get("text") or "").strip()
        accent_color = (kwargs.get("accent_color") or "#2563EB").strip()

        if page_idx < 0 or page_idx >= len(doc.pages):
            return ToolResult(success=False, output={}, message=f"Invalid page_idx: {page_idx}.")

        page = doc.pages[page_idx]
        page_w = page.width or 595.0
        x_left, x_right = 54.0, max(320.0, page_w - 54.0)
        max_y = max([el.bbox[3] for el in page.elements if len(el.bbox) == 4] + [72.0])
        y0 = max_y + 14.0

        if sec_type == "divider":
            el_id = f"divider_{page_idx}_{len(page.elements)}"
            el = DocumentElement(
                id=el_id,
                type="divider",
                page=page_idx,
                text="────────────────────────────────────────",
                bbox=[x_left, y0, x_right, y0 + 10.0],
                style=ElementStyle(color="#CBD5E1"),
                metadata={"section_type": "divider"},
            )
            page.elements.append(el)
            msg = f"Inserted horizontal divider #{el_id} on page {page_idx + 1}."

        elif sec_type == "toc":
            toc_lines: List[str] = []
            for p_i, pg in enumerate(doc.pages):
                for h_el in pg.elements:
                    if h_el.type in ("title", "heading") and (h_el.text or "").strip():
                        toc_lines.append(f"• {h_el.text.strip()}  ............  Page {p_i + 1}")
            toc_body = "\n".join(toc_lines) if toc_lines else "No headings found yet."
            full_txt = f"{title or 'Table of Contents'}\n{toc_body}"
            box_h = max(36.0, (len(toc_lines) + 2) * 16.0)
            el_id = f"toc_{page_idx}_{len(page.elements)}"
            el = DocumentElement(
                id=el_id,
                type="callout_box",
                page=page_idx,
                text=full_txt,
                bbox=[x_left, y0, x_right, y0 + box_h],
                style=ElementStyle(font_size=10.5, color="#0F172A"),
                metadata={"section_type": "toc", "accent_color": "#0F172A", "bg_color": "#F8FAFC"},
            )
            page.elements.append(el)
            msg = f"Inserted Table of Contents ({len(toc_lines)} entries) as #{el_id} on page {page_idx + 1}."

        elif sec_type == "callout_box":
            if not text and not title:
                return ToolResult(success=False, output={}, message="callout_box requires 'text' or 'title'.")
            full_txt = f"{title}\n{text}".strip() if title else text
            n_lines = max(2, len(full_txt.splitlines()) + len(full_txt) // 75)
            box_h = max(42.0, n_lines * 16.5 + 16.0)
            el_id = f"callout_{page_idx}_{len(page.elements)}"
            el = DocumentElement(
                id=el_id,
                type="callout_box",
                page=page_idx,
                text=full_txt,
                bbox=[x_left, y0, x_right, y0 + box_h],
                style=ElementStyle(font_size=10.5, color="#0F172A"),
                metadata={"section_type": "callout_box", "accent_color": accent_color, "bg_color": "#EFF6FF"},
            )
            page.elements.append(el)
            msg = f"Inserted callout box #{el_id} on page {page_idx + 1}."

        elif sec_type == "code_block":
            if not text:
                return ToolResult(success=False, output={}, message="code_block requires 'text'.")
            n_lines = max(1, len(text.splitlines()))
            box_h = max(34.0, n_lines * 15.0 + 18.0)
            el_id = f"code_{page_idx}_{len(page.elements)}"
            el = DocumentElement(
                id=el_id,
                type="code_block",
                page=page_idx,
                text=text,
                bbox=[x_left, y0, x_right, y0 + box_h],
                style=ElementStyle(font_size=9.5, font_family="DejaVu Sans Mono", color="#0F172A"),
                metadata={"section_type": "code_block", "bg_color": "#F1F5F9"},
            )
            page.elements.append(el)
            msg = f"Inserted code block #{el_id} on page {page_idx + 1}."

        elif sec_type == "equation":
            if not text:
                return ToolResult(success=False, output={}, message="equation requires 'text'.")
            el_id = f"equation_{page_idx}_{len(page.elements)}"
            el = DocumentElement(
                id=el_id,
                type="equation",
                page=page_idx,
                text=text,
                bbox=[x_left, y0, x_right, y0 + 32.0],
                style=ElementStyle(font_size=12.0, italic=True, alignment="center", color="#1E293B"),
                metadata={"section_type": "equation"},
            )
            page.elements.append(el)
            msg = f"Inserted equation #{el_id} on page {page_idx + 1}."

        else:
            return ToolResult(success=False, output={}, message=f"Unsupported section_type '{sec_type}'.")

        return ToolResult(
            success=True,
            output={"element_id": el_id, "section_type": sec_type, "page_idx": page_idx},
            message=msg,
            metadata={
                "affected_ids": [el_id],
                "applied_plans": [{"target_id": el_id, "operation": "INSERT_RICH_SECTION", "property": sec_type, "value": True}],
            },
        )
