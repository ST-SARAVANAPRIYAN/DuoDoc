"""
Native Microsoft Word (.docx) Document Exporter
Implements Slide 10: Stage 7 (Document Generation).

Serializes modified UnifiedDocument AST models back into fully editable,
native Microsoft Word (.docx) documents preserving styles, alignments, and tables.
"""

import io
import os
import re
from dataclasses import asdict
from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from typing import Optional, List, Dict, Any

from schema import UnifiedDocument, DocumentPage, DocumentElement, normalize_font_family_and_style


ALIGN_MAPPING = {
    "left": WD_ALIGN_PARAGRAPH.LEFT,
    "center": WD_ALIGN_PARAGRAPH.CENTER,
    "right": WD_ALIGN_PARAGRAPH.RIGHT,
    "justify": WD_ALIGN_PARAGRAPH.JUSTIFY
}


COLOR_EXPORT_MAP = {
    "yellow": "#EAB308",
    "gold": "#D97706",
    "amber": "#D97706",
    "red": "#DC2626",
    "blue": "#2563EB",
    "green": "#059669",
    "emerald": "#059669",
    "purple": "#7C3AED",
    "orange": "#EA580C",
    "black": "#0F172A",
    "gray": "#64748B",
    "grey": "#64748B"
}


def hex_to_rgb(hex_str: str) -> Optional[RGBColor]:
    if not hex_str:
        return None
    hex_clean = COLOR_EXPORT_MAP.get(str(hex_str).lower().strip(), str(hex_str).strip())
    if not hex_clean.startswith("#") or len(hex_clean) != 7:
        return None
    try:
        r = int(hex_clean[1:3], 16)
        g = int(hex_clean[3:5], 16)
        b = int(hex_clean[5:7], 16)
        return RGBColor(r, g, b)
    except Exception:
        return None


class DocxDocumentExporter:
    """
    Exports a UnifiedDocument to a native .docx file or in-memory byte stream.
    """

    @staticmethod
    def _apply_run_style(run, style_dict_or_obj):
        if hasattr(style_dict_or_obj, "bold"):
            bold = style_dict_or_obj.bold
            italic = style_dict_or_obj.italic
            underline = getattr(style_dict_or_obj, "underline", False)
            strike = getattr(style_dict_or_obj, "strikethrough", False)
            font_size = getattr(style_dict_or_obj, "font_size", 11)
            font_family = getattr(style_dict_or_obj, "font_family", None)
            color = getattr(style_dict_or_obj, "color", None)
        else:
            bold = style_dict_or_obj.get("bold")
            italic = style_dict_or_obj.get("italic")
            underline = style_dict_or_obj.get("underline")
            strike = style_dict_or_obj.get("strikethrough") or style_dict_or_obj.get("strike")
            font_size = style_dict_or_obj.get("font_size")
            font_family = style_dict_or_obj.get("font_family")
            color = style_dict_or_obj.get("color")

        if bold is not None:
            run.bold = bool(bold)
        if italic is not None:
            run.italic = bool(italic)
        if underline is not None:
            run.underline = bool(underline)
        if strike is not None:
            run.font.strike = bool(strike)
        if font_size:
            try:
                run.font.size = Pt(float(font_size))
            except Exception:
                pass
        if font_family and font_family != "Inter":
            clean_fam, _, _ = normalize_font_family_and_style(font_family)
            run.font.name = clean_fam
        if color:
            rgb = hex_to_rgb(color)
            if rgb:
                run.font.color.rgb = rgb

    @staticmethod
    def _add_runs_to_paragraph(p, text: str, base_style, spans: Optional[List[Dict[str, Any]]] = None):
        if not spans:
            run = p.add_run(text)
            DocxDocumentExporter._apply_run_style(run, base_style)
            return

        matches = []
        for s in spans:
            stext = s.get("text", "")
            if not stext:
                continue
            for m in re.finditer(re.escape(stext), text, re.IGNORECASE):
                matches.append((m.start(), m.end(), s.get("style", {})))

        if not matches:
            run = p.add_run(text)
            DocxDocumentExporter._apply_run_style(run, base_style)
            return

        matches.sort(key=lambda x: (x[0], -x[1]))
        cur_idx = 0
        for start, end, sstyle in matches:
            if start < cur_idx:
                continue
            if start > cur_idx:
                r_base = p.add_run(text[cur_idx:start])
                DocxDocumentExporter._apply_run_style(r_base, base_style)
            r_span = p.add_run(text[start:end])
            base_dict = asdict(base_style) if hasattr(base_style, "__dataclass_fields__") else dict(base_style)
            merged_style = {**base_dict, **sstyle}
            DocxDocumentExporter._apply_run_style(r_span, merged_style)
            cur_idx = end

        if cur_idx < len(text):
            r_tail = p.add_run(text[cur_idx:])
            DocxDocumentExporter._apply_run_style(r_tail, base_style)

    @staticmethod
    def export_to_stream(doc: UnifiedDocument) -> io.BytesIO:
        """
        Converts the UnifiedDocument into an in-memory BytesIO stream of a .docx file.
        """
        word_doc = Document()

        hf = (doc.metadata or {}).get("header_footer") or {}
        if hf and word_doc.sections:
            sec = word_doc.sections[0]
            if hf.get("header_text"):
                hp = sec.header.paragraphs[0]
                hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                hr = hp.add_run(hf["header_text"])
                hr.font.size = Pt(9)
                hr.font.color.rgb = RGBColor(100, 116, 139)
            if hf.get("footer_text") or hf.get("page_numbers"):
                fp = sec.footer.paragraphs[0]
                fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                parts = [p for p in [hf.get("footer_text"), "Page 1" if hf.get("page_numbers") else ""] if p]
                fr = fp.add_run("  •  ".join(parts))
                fr.font.size = Pt(9)
                fr.font.color.rgb = RGBColor(100, 116, 139)

        for p_idx, page in enumerate(doc.pages):
            if p_idx > 0 and page.elements:
                word_doc.add_page_break()

            elements = page.elements
            i = 0
            while i < len(elements):
                elem = elements[i]
                style = elem.style
                text = (elem.text or "").strip("\r\n")

                # Embedded images / charts
                if elem.type == "image":
                    img_path = (elem.metadata or {}).get("image_path")
                    if img_path and os.path.exists(img_path):
                        try:
                            p_img = word_doc.add_paragraph()
                            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
                            p_img.add_run().add_picture(img_path, width=Inches(5.0))
                        except Exception:
                            pass
                    i += 1
                    continue

                # Group consecutive table_row elements into one native multi-row table
                if elem.type == "table_row":
                    group_rows = []
                    while i < len(elements) and elements[i].type == "table_row":
                        r_el = elements[i]
                        cells = (r_el.metadata or {}).get("cells") or [c.strip() for c in (r_el.text or "").split("|")]
                        group_rows.append((r_el, [str(c) for c in cells]))
                        i += 1

                    n_cols = max((len(c) for _, c in group_rows), default=1)
                    table = word_doc.add_table(rows=len(group_rows), cols=n_cols)
                    table.style = "Table Grid"
                    for r_i, (r_el, cells) in enumerate(group_rows):
                        row_cells = table.rows[r_i].cells
                        for c_i in range(n_cols):
                            c_txt = cells[c_i] if c_i < len(cells) else ""
                            row_cells[c_i].text = c_txt
                            if r_el.style.bold or r_i == 0:
                                try:
                                    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="F1F5F9"/>')
                                    row_cells[c_i]._tc.get_or_add_tcPr().append(shading)
                                except Exception:
                                    pass
                            for p_cell in row_cells[c_i].paragraphs:
                                for r_cell in p_cell.runs:
                                    r_cell.font.size = Pt(max(9, r_el.style.font_size or 10.5))
                                    r_cell.bold = bool(r_el.style.bold or r_i == 0)
                    continue

                if not text:
                    i += 1
                    continue

                is_form_field = "\t" in text or (":" in text and any(k in text.lower() for k in ("name", "date", "dept", "department", "reg no", "reg. no", "reg", "topic", "roll", "subject", "code")))
                align_enum = WD_ALIGN_PARAGRAPH.LEFT if is_form_field else ALIGN_MAPPING.get(style.alignment.lower(), WD_ALIGN_PARAGRAPH.LEFT)
                spans = elem.metadata.get("spans") if elem.metadata else None

                if elem.type == "divider":
                    p_div = word_doc.add_paragraph()
                    p_div.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    try:
                        pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="6" w:space="1" w:color="CBD5E1"/></w:pBdr>')
                        p_div._p.get_or_add_pPr().append(pBdr)
                    except Exception:
                        p_div.add_run("────────────────────────────────────────")
                    i += 1
                    continue

                if elem.type in ("callout_box", "code_block"):
                    meta = elem.metadata or {}
                    bg_hex = (meta.get("bg_color") or ("F1F5F9" if elem.type == "code_block" else "EFF6FF")).lstrip("#")
                    accent_hex = (meta.get("accent_color") or "2563EB").lstrip("#")
                    p_box = word_doc.add_paragraph()
                    p_box.paragraph_format.left_indent = Pt(10)
                    p_box.paragraph_format.space_before = Pt(6)
                    p_box.paragraph_format.space_after = Pt(6)
                    try:
                        shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{bg_hex}"/>')
                        p_box._p.get_or_add_pPr().append(shd)
                        if elem.type == "callout_box":
                            bdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:left w:val="single" w:sz="18" w:space="8" w:color="{accent_hex}"/></w:pBdr>')
                            p_box._p.get_or_add_pPr().append(bdr)
                    except Exception:
                        pass
                    r_box = p_box.add_run(text)
                    DocxDocumentExporter._apply_run_style(r_box, style)
                    i += 1
                    continue

                if elem.type == "list_item":
                    list_style = "List Number" if (elem.metadata or {}).get("list_type") == "ordered" else "List Bullet"
                    clean_item = re.sub(r"^\s*(?:[•\-*]|\d+[.)])\s+", "", text)
                    try:
                        p = word_doc.add_paragraph(style=list_style)
                    except Exception:
                        p = word_doc.add_paragraph()
                    p.alignment = align_enum
                    DocxDocumentExporter._add_runs_to_paragraph(p, clean_item, style, spans)
                else:
                    p = word_doc.add_paragraph()
                    p.alignment = align_enum
                    if getattr(style, "indent", 0.0) > 0:
                        p.paragraph_format.left_indent = Pt(style.indent)
                    if getattr(style, "line_spacing", 1.15) > 0:
                        p.paragraph_format.line_spacing = style.line_spacing
                    if elem.metadata and "space_before" in elem.metadata:
                        p.paragraph_format.space_before = Pt(float(elem.metadata["space_before"]))
                    if elem.metadata and "space_after" in elem.metadata:
                        p.paragraph_format.space_after = Pt(float(elem.metadata["space_after"]))
                    DocxDocumentExporter._add_runs_to_paragraph(p, text, style, spans)
                i += 1

        stream = io.BytesIO()
        word_doc.save(stream)
        stream.seek(0)
        return stream

    @staticmethod
    def export_to_file(doc: UnifiedDocument, output_path: str):
        stream = DocxDocumentExporter.export_to_stream(doc)
        with open(output_path, "wb") as f:
            f.write(stream.getbuffer())


# Convenience standalone function
def export_docx(doc: UnifiedDocument, output_path: Optional[str] = None) -> io.BytesIO:
    if output_path:
        DocxDocumentExporter.export_to_file(doc, output_path)
    return DocxDocumentExporter.export_to_stream(doc)
