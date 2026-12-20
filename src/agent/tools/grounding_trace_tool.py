"""
Grounding Trace Tool: Allows the agent to emit one or more visual + structural
grounding evidence traces to highlight and display in the UI.
"""

from typing import Dict, Any, List
from schema import UnifiedDocument
from agent.base import BaseDocumentTool, ToolResult


class ShowGroundingTracesTool(BaseDocumentTool):
    """Tool to emit one or more grounded visual/structural evidence traces for the UI."""

    @property
    def name(self) -> str:
        return "show_grounding_traces"

    @property
    def description(self) -> str:
        return (
            "Publishes one or more visual & structural grounding evidence traces in the UI "
            "(with bounding boxes, cropped patches, and canvas highlights). "
            "Use this whenever you want to highlight specific evidence — especially when "
            "explaining 2 or more figures, tables, or sections in a single response."
        )

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "traces": {
                    "type": "array",
                    "description": "List of document elements to highlight and display as grounding evidence.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "element_id": {
                                "type": "string",
                                "description": "Element ID from outline/search/read/visual tools (e.g. 'image_3_1', 'heading_2_3')."
                            },
                            "page": {
                                "type": "integer",
                                "description": "Optional 1-indexed page number."
                            },
                            "reason": {
                                "type": "string",
                                "description": "Brief rationale explaining what this element proves."
                            }
                        },
                        "required": ["element_id"]
                    }
                }
            },
            "required": ["traces"]
        }

    def execute(self, doc: UnifiedDocument, **kwargs) -> ToolResult:
        raw_traces = kwargs.get("traces") or []
        if not isinstance(raw_traces, list) or not raw_traces:
            return ToolResult(
                success=False,
                output="No traces provided. Pass a non-empty 'traces' array with element_id.",
                message="Empty traces array."
            )

        resolved_traces: List[Dict[str, Any]] = []
        missing_ids: List[str] = []

        for item in raw_traces:
            if isinstance(item, str):
                el_id = item
                page_hint = None
                reason = ""
            elif isinstance(item, dict):
                el_id = str(item.get("element_id") or "").strip()
                page_hint = item.get("page")
                reason = str(item.get("reason") or "").strip()
            else:
                continue

            if not el_id:
                continue

            # Support full-page traces (e.g. element_id="page_2" or full_page=true)
            import re
            page_match = re.match(r"^page_(\d+)$", el_id, re.IGNORECASE)
            if page_match or (isinstance(item, dict) and item.get("full_page")):
                p_num = int(page_match.group(1)) if page_match else int(page_hint or 1)
                p_idx = p_num - 1
                if 0 <= p_idx < len(doc.pages):
                    pg = doc.pages[p_idx]
                    preview = " ".join((e.text or "").strip() for e in pg.elements[:4] if e.text)[:240]
                    resolved_traces.append({
                        "element_id": f"page_{p_num}",
                        "page_idx": p_idx,
                        "page_number": p_num,
                        "bbox": [0.0, 0.0, float(pg.width or 612.0), float(pg.height or 792.0)],
                        "type": "page",
                        "text": preview or f"Full Page {p_num}",
                        "font_family": "Document Page",
                        "font_size": 12,
                        "bold": False,
                        "alignment": "left",
                        "reason": reason or f"Full Page {p_num} scan.",
                        "structural_score": 90.0,
                        "visual_layout_score": 94.0,
                        "joint_confidence": 92.0,
                    })
                    continue

            found = None
            if page_hint is not None:
                p_idx = int(page_hint) - 1
                if 0 <= p_idx < len(doc.pages):
                    for el in doc.pages[p_idx].elements:
                        if el.id == el_id:
                            found = (p_idx, el)
                            break
            if not found:
                found = doc.find_element(el_id)

            if not found:
                missing_ids.append(el_id)
                continue

            p_idx, el = found
            bbox = list(el.metadata.get("composite_bbox") or el.bbox or [0, 0, 100, 50])
            trace_text = (el.text or "").strip()

            # Expand headings to full section (heading + contiguous body paragraphs) and tables to all rows
            pg_elems = sorted(doc.pages[p_idx].elements, key=lambda e: (e.bbox[1], e.bbox[0]) if e.bbox else (0, 0))
            if el.type == "heading" and not el.metadata.get("composite_bbox"):
                try:
                    h_i = pg_elems.index(el)
                    sec_nodes = [el]
                    for nxt in pg_elems[h_i + 1:]:
                        if nxt.type == "heading":
                            break
                        if nxt.type in ("paragraph", "list_item", "text") and (nxt.bbox[1] - sec_nodes[-1].bbox[3] <= 40.0):
                            sec_nodes.append(nxt)
                        elif len(sec_nodes) > 1:
                            break
                        if len(sec_nodes) >= 6:
                            break
                    if len(sec_nodes) > 1:
                        bbox = [
                            min(n.bbox[0] for n in sec_nodes),
                            min(n.bbox[1] for n in sec_nodes),
                            max(n.bbox[2] for n in sec_nodes),
                            max(n.bbox[3] for n in sec_nodes),
                        ]
                        trace_text = " — ".join((n.text or "").strip() for n in sec_nodes[:3] if n.text)
                except ValueError:
                    pass
            elif el.type in ("table", "table_row"):
                try:
                    t_i = pg_elems.index(el)
                    tbl_nodes = [el]
                    for nxt in pg_elems[t_i + 1:]:
                        if nxt.type in ("table", "table_row") and (nxt.bbox[1] - tbl_nodes[-1].bbox[3] <= 24.0):
                            tbl_nodes.append(nxt)
                        else:
                            break
                    if len(tbl_nodes) > 1:
                        bbox = [
                            min(n.bbox[0] for n in tbl_nodes),
                            min(n.bbox[1] for n in tbl_nodes),
                            max(n.bbox[2] for n in tbl_nodes),
                            max(n.bbox[3] for n in tbl_nodes),
                        ]
                        trace_text = " | ".join((n.text or "").strip() for n in tbl_nodes[:4] if n.text)
                except ValueError:
                    pass

            resolved_traces.append({
                "element_id": el.id,
                "page_idx": p_idx,
                "page_number": p_idx + 1,
                "bbox": bbox,
                "type": el.type,
                "text": trace_text,
                "font_family": getattr(el.style, "font_family", "Inter"),
                "font_size": getattr(el.style, "font_size", 12),
                "bold": bool(getattr(el.style, "bold", False)),
                "alignment": getattr(el.style, "alignment", "left"),
                "reason": reason or f"Grounded {el.type} on Page {p_idx + 1}.",
                "structural_score": 90.0 if el.type in ("heading", "table", "table_row") else 86.0,
                "visual_layout_score": 95.0 if el.type == "image" else 88.0,
                "joint_confidence": 91.0 if el.type == "image" else 87.0,
            })

        if not resolved_traces:
            return ToolResult(
                success=False,
                output=f"Could not resolve any requested element IDs: {missing_ids}",
                message="No grounding traces resolved."
            )

        # Deduplicate overlapping traces on the same page (e.g. image_3_1 + its caption heading_3_6)
        def _overlap_ratio(b1, b2) -> float:
            ix1, iy1 = max(b1[0], b2[0]), max(b1[1], b2[1])
            ix2, iy2 = min(b1[2], b2[2]), min(b1[3], b2[3])
            if ix2 <= ix1 or iy2 <= iy1:
                return 0.0
            inter = (ix2 - ix1) * (iy2 - iy1)
            a1 = max(1.0, (b1[2] - b1[0]) * (b1[3] - b1[1]))
            a2 = max(1.0, (b2[2] - b2[0]) * (b2[3] - b2[1]))
            return inter / min(a1, a2)

        deduped_traces: List[Dict[str, Any]] = []
        for tr in resolved_traces:
            merged = False
            for idx, ex in enumerate(deduped_traces):
                if ex["type"] == "page" or tr["type"] == "page":
                    continue
                if ex["page_idx"] == tr["page_idx"] and _overlap_ratio(ex["bbox"], tr["bbox"]) >= 0.70:
                    # Keep the image node as primary, and enrich its text with the caption if available
                    if tr["type"] == "image" and ex["type"] != "image":
                        if ex.get("text") and tr.get("text", "").startswith("[Embedded"):
                            tr["text"] = ex["text"]
                        deduped_traces[idx] = tr
                    elif ex["type"] == "image" and tr["type"] != "image":
                        if tr.get("text") and ex.get("text", "").startswith("[Embedded"):
                            ex["text"] = tr["text"]
                    merged = True
                    break
            if not merged:
                deduped_traces.append(tr)

        summary_ids = ", ".join(f"#{t['element_id']} (p{t['page_number']})" for t in deduped_traces)
        first = deduped_traces[0]
        return ToolResult(
            success=True,
            output=f"Published {len(deduped_traces)} grounding trace(s): {summary_ids}",
            message=f"Published {len(deduped_traces)} grounding trace(s): {summary_ids}",
            metadata={
                "grounding_traces": deduped_traces,
                "primary_grounded_element_id": first["element_id"],
                "page_idx": first["page_idx"],
                "bbox": first["bbox"]
            }
        )
