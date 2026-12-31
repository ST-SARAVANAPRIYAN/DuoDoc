"""
Chart & Graph Visualization Tool: Generates bar, line, or pie charts via Pillow
and inserts them as grounded image elements (+ optional caption) into UnifiedDocument.
"""

import math
import time
from pathlib import Path
from typing import Dict, Any, List
from PIL import Image, ImageDraw, ImageFont

from schema import UnifiedDocument, DocumentElement, ElementStyle
from agent.base import BaseDocumentTool, ToolResult

PALETTE = ["#2563EB", "#059669", "#D97706", "#DC2626", "#7C3AED", "#0891B2", "#DB2777"]


class InsertChartTool(BaseDocumentTool):
    """Tool to generate and insert data visualization charts (bar, line, pie) into a page."""

    @property
    def name(self) -> str:
        return "insert_chart"

    @property
    def description(self) -> str:
        return (
            "Generates a clean bar, line, or pie chart from labels and numeric values "
            "and inserts it as a figure on the target page (with optional caption)."
        )

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "chart_type": {
                    "type": "string",
                    "enum": ["bar", "line", "pie", "scatter", "area"],
                    "description": "Type of chart to render."
                },
                "title": {
                    "type": "string",
                    "description": "Chart title shown at the top of the figure."
                },
                "labels": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Category labels (x-axis or pie slices)."
                },
                "values": {
                    "type": "array",
                    "items": {"type": "number"},
                    "description": "Numeric values corresponding to labels."
                },
                "page_idx": {
                    "type": "integer",
                    "description": "0-indexed page number to insert the chart onto (default 0).",
                    "default": 0
                },
                "caption": {
                    "type": "string",
                    "description": "Optional figure caption text inserted below the chart."
                }
            },
            "required": ["chart_type", "title", "labels", "values"]
        }

    @staticmethod
    def _load_font(size: int = 16, bold: bool = False):
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
        for path in candidates:
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
        return ImageFont.load_default()

    def _render_chart_image(self, chart_type: str, title: str, labels: List[str], values: List[float]) -> Image.Image:
        w, h = 760, 420
        img = Image.new("RGB", (w, h), "#FFFFFF")
        draw = ImageDraw.Draw(img)
        title_font = self._load_font(20, bold=True)
        label_font = self._load_font(13, bold=False)

        draw.rectangle([0, 0, w - 1, h - 1], outline="#E2E8F0", width=2)
        draw.text((28, 18), title, fill="#0F172A", font=title_font)

        if chart_type == "pie":
            total = sum(max(0.0, float(v)) for v in values) or 1.0
            cx, cy, r = 230, 230, 145
            start_angle = -90.0
            for idx, (lbl, val) in enumerate(zip(labels, values)):
                v = max(0.0, float(val))
                sweep = (v / total) * 360.0
                col = PALETTE[idx % len(PALETTE)]
                draw.pieslice([cx - r, cy - r, cx + r, cy + r], start=start_angle, end=start_angle + sweep, fill=col, outline="#FFFFFF", width=2)
                start_angle += sweep
                ly = 85 + idx * 28
                draw.rectangle([430, ly, 448, ly + 16], fill=col)
                pct = (v / total) * 100.0
                draw.text((456, ly), f"{lbl}: {v:g} ({pct:.1f}%)", fill="#1E293B", font=label_font)
            return img

        # Bar / Line chart axes
        ax_l, ax_t, ax_r, ax_b = 75, 70, w - 35, h - 65
        draw.line([(ax_l, ax_t), (ax_l, ax_b), (ax_r, ax_b)], fill="#64748B", width=2)
        max_val = max([float(v) for v in values] + [1.0])
        min_val = min([float(v) for v in values] + [0.0])
        span = max(1e-6, max_val - min_val)

        # Horizontal gridlines
        for g in range(5):
            gy = ax_b - int((g / 4.0) * (ax_b - ax_t))
            gv = min_val + (g / 4.0) * span
            draw.line([(ax_l, gy), (ax_r, gy)], fill="#F1F5F9", width=1)
            draw.text((14, gy - 8), f"{gv:.1f}", fill="#64748B", font=label_font)

        n = max(1, len(values))
        slot_w = (ax_r - ax_l) / n
        pts = []
        for idx, (lbl, val) in enumerate(zip(labels, values)):
            v = float(val)
            norm = (v - min_val) / span
            px = int(ax_l + (idx + 0.5) * slot_w)
            py = int(ax_b - norm * (ax_b - ax_t))
            pts.append((px, py))

            if chart_type == "bar":
                bw = max(14, int(slot_w * 0.55))
                col = PALETTE[idx % len(PALETTE)]
                draw.rectangle([px - bw // 2, py, px + bw // 2, ax_b - 1], fill=col)
                draw.text((px - 14, max(ax_t - 16, py - 18)), f"{v:g}", fill="#0F172A", font=label_font)

            short_lbl = lbl[:12] + (".." if len(lbl) > 12 else "")
            draw.text((px - min(36, len(short_lbl) * 3), ax_b + 10), short_lbl, fill="#334155", font=label_font)

        if chart_type == "area" and len(pts) > 1:
            poly_pts = [(pts[0][0], ax_b)] + pts + [(pts[-1][0], ax_b)]
            draw.polygon(poly_pts, fill="#DBEAFE")
            draw.line(pts, fill=PALETTE[0], width=3)
            for (px, py), val in zip(pts, values):
                draw.ellipse([px - 4, py - 4, px + 4, py + 4], fill=PALETTE[0], outline="#FFFFFF", width=1)
                draw.text((px - 12, max(ax_t - 16, py - 20)), f"{float(val):g}", fill="#0F172A", font=label_font)
        elif chart_type == "scatter":
            for idx_p, ((px, py), val) in enumerate(zip(pts, values)):
                col = PALETTE[idx_p % len(PALETTE)]
                draw.ellipse([px - 7, py - 7, px + 7, py + 7], fill=col, outline="#FFFFFF", width=2)
                draw.text((px - 12, max(ax_t - 16, py - 22)), f"{float(val):g}", fill="#0F172A", font=label_font)
        elif chart_type == "line":
            if len(pts) > 1:
                draw.line(pts, fill=PALETTE[0], width=3)
            for (px, py), val in zip(pts, values):
                draw.ellipse([px - 5, py - 5, px + 5, py + 5], fill=PALETTE[0], outline="#FFFFFF", width=2)
                draw.text((px - 12, max(ax_t - 16, py - 20)), f"{float(val):g}", fill="#0F172A", font=label_font)

        return img

    def execute(self, doc: UnifiedDocument, **kwargs) -> ToolResult:
        chart_type = (kwargs.get("chart_type") or "bar").lower()
        title = (kwargs.get("title") or "Chart").strip()
        labels = [str(x) for x in (kwargs.get("labels") or [])]
        values = [float(x) for x in (kwargs.get("values") or [])]
        page_idx = int(kwargs.get("page_idx", 0) or 0)
        caption = (kwargs.get("caption") or "").strip()

        if not labels or len(labels) != len(values):
            return ToolResult(success=False, output={}, message="Error: 'labels' and 'values' must be non-empty and equal length.")
        if page_idx < 0 or page_idx >= len(doc.pages):
            return ToolResult(success=False, output={}, message=f"Invalid page_idx: {page_idx}.")

        page = doc.pages[page_idx]
        renders_dir = Path(__file__).resolve().parents[4] / "uploads" / "renders" / doc.document_id / "charts"
        renders_dir.mkdir(parents=True, exist_ok=True)
        fname = f"chart_{page_idx}_{int(time.time() * 1000)}.png"
        out_path = renders_dir / fname

        chart_img = self._render_chart_image(chart_type, title, labels, values)
        chart_img.save(out_path)
        rel_url = f"/uploads/renders/{doc.document_id}/charts/{fname}"

        max_y = max([el.bbox[3] for el in page.elements if len(el.bbox) == 4] + [80.0])
        y0 = min(max_y + 18.0, max(100.0, page.height - 250.0))
        chart_w = min(440.0, max(260.0, page.width - 120.0))
        x0 = (page.width - chart_w) / 2.0
        x1 = x0 + chart_w
        chart_bbox = [x0, y0, x1, min(page.height - 40.0, y0 + 210.0)]

        img_id = f"image_{page_idx}_{len(page.elements)}"
        img_el = DocumentElement(
            id=img_id,
            type="image",
            page=page_idx,
            text=f"[Chart: {title}]",
            bbox=chart_bbox,
            style=ElementStyle(alignment="center"),
            metadata={"image_url": rel_url, "image_path": str(out_path), "chart_type": chart_type, "title": title},
        )
        page.elements.append(img_el)
        affected_ids = [img_id]

        if caption:
            cap_id = f"paragraph_{page_idx}_{len(page.elements)}"
            cap_el = DocumentElement(
                id=cap_id,
                type="paragraph",
                page=page_idx,
                text=caption,
                bbox=[x0, chart_bbox[3] + 6.0, x1, chart_bbox[3] + 24.0],
                style=ElementStyle(font_size=11.0, italic=True, alignment="center"),
            )
            page.elements.append(cap_el)
            affected_ids.append(cap_id)

        applied_plans = [{"target_id": tid, "operation": "INSERT_CHART", "property": chart_type, "value": title} for tid in affected_ids]
        return ToolResult(
            success=True,
            output={"element_id": img_id, "chart_type": chart_type, "image_url": rel_url, "page_idx": page_idx},
            message=f"Inserted {chart_type} chart '{title}' as #{img_id} on page {page_idx + 1}.",
            metadata={"affected_ids": affected_ids, "applied_plans": applied_plans},
        )
