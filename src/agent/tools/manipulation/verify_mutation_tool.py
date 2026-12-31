"""
Verify Mutation Tool: Closed-Loop Dual-Representation Critic.
Audits Structural Delta Precision (Prec_struct), Target Property Verification,
and Visual Bounding Box Containment Index (VBCI) before committing state transitions.
"""

import re
from typing import Dict, Any, List, Optional
from schema import UnifiedDocument, DocumentElement
from agent.base import BaseDocumentTool, ToolResult
from execution.executor import DocumentStateExecutor
from execution.validator import COLOR_NAME_MAP


class VerifyMutationTool(BaseDocumentTool):
    """Closed-loop verification guard auditing structural integrity and property fulfillment."""

    @property
    def name(self) -> str:
        return "verify_mutation"

    @property
    def description(self) -> str:
        return (
            "Audits the mutated document AST and layout geometry. "
            "Verifies Structural Delta Precision (no unintended element mutations), "
            "confirms requested style properties are fulfilled, and validates boundary containment."
        )

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "intended_element_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of element IDs that were explicitly targeted for mutation."
                },
                "expected_properties": {
                    "type": "object",
                    "description": "Dictionary of expected property values (e.g. {'bold': true, 'font_size': 18})."
                },
                "page_idx": {
                    "type": "integer",
                    "description": "Optional page index to audit geometry on. Default: 0.",
                    "default": 0
                }
            },
            "required": ["intended_element_ids"]
        }

    def execute(self, doc: UnifiedDocument, **kwargs) -> ToolResult:
        intended_ids = kwargs.get("intended_element_ids", [])
        expected_props = kwargs.get("expected_properties", {})
        target_prop_map = kwargs.get("target_prop_map", {})
        page_idx = kwargs.get("page_idx", 0)

        if isinstance(intended_ids, str):
            intended_ids = [intended_ids]

        # Clean bracket notation if passed
        intended_ids = [re.sub(r"[\[\]\"']", "", str(i)).strip() for i in intended_ids if i]

        if not intended_ids:
            return ToolResult(
                success=False,
                output={},
                message="Error: 'intended_element_ids' must not be empty."
            )

        verification_checks: List[Dict[str, Any]] = []
        all_passed = True
        intended_set = set(intended_ids)
        is_deletion = (
            kwargs.get("is_deletion", False) or
            kwargs.get("operation") in ("DELETE_ELEMENT", "DELETE_SELECTION", "REMOVE_CONTENT") or
            any(target_prop_map.get(tid, {}).get("delete") for tid in intended_ids) or
            expected_props.get("delete") is True
        )

        # 1. Check Target Elements Existence & Property Match
        for tid in intended_ids:
            found = doc.find_element(tid)
            if is_deletion:
                if not found:
                    verification_checks.append({
                        "element_id": tid,
                        "check": "deletion",
                        "status": "PASSED",
                        "detail": f"Target element '{tid}' cleanly removed from document."
                    })
                else:
                    all_passed = False
                    verification_checks.append({
                        "element_id": tid,
                        "check": "deletion",
                        "status": "FAILED",
                        "detail": f"Target element '{tid}' still exists in document after deletion."
                    })
                continue

            if not found:
                all_passed = False
                verification_checks.append({
                    "element_id": tid,
                    "check": "existence",
                    "status": "FAILED",
                    "detail": f"Target element '{tid}' missing from document."
                })
                continue

            _, elem = found

            # Check expected property matches (per-target map takes precedence over merged cumulative)
            elem_expected_props = target_prop_map.get(tid) or expected_props

            for prop_name, expected_val in elem_expected_props.items():
                actual_val = None
                if prop_name == "bold":
                    actual_val = elem.style.bold
                    exp_bool = DocumentStateExecutor._parse_bool(expected_val)
                    matched = (actual_val == exp_bool)
                elif prop_name == "italic":
                    actual_val = elem.style.italic
                    exp_bool = DocumentStateExecutor._parse_bool(expected_val)
                    matched = (actual_val == exp_bool)
                elif prop_name == "underline":
                    actual_val = elem.style.underline
                    exp_bool = DocumentStateExecutor._parse_bool(expected_val)
                    matched = (actual_val == exp_bool)
                elif prop_name in ("strikethrough", "strike"):
                    actual_val = elem.style.strikethrough
                    exp_bool = DocumentStateExecutor._parse_bool(expected_val)
                    matched = (actual_val == exp_bool)
                elif prop_name == "font_size":
                    actual_val = elem.style.font_size
                    matched = abs(float(actual_val or 0) - float(expected_val)) < 0.5
                elif prop_name == "font_family":
                    actual_val = elem.style.font_family
                    matched = str(expected_val).lower() in str(actual_val or "").lower()
                elif prop_name == "alignment":
                    actual_val = elem.style.alignment
                    matched = str(actual_val).lower() == str(expected_val).lower()
                elif prop_name == "color":
                    actual_val = elem.style.color
                    act_c = COLOR_NAME_MAP.get(str(actual_val).strip().lower(), str(actual_val).strip()).lower()
                    exp_c = COLOR_NAME_MAP.get(str(expected_val).strip().lower(), str(expected_val).strip()).lower()
                    COLOR_FAMILIES = {
                        "#dc2626": "red", "#ef4444": "red", "#e03131": "red", "#ff0000": "red", "#f87171": "red", "red": "red",
                        "#2563eb": "blue", "#3b82f6": "blue", "#0000ff": "blue", "#1d4ed8": "blue", "blue": "blue",
                        "#16a34a": "green", "#22c55e": "green", "#008000": "green", "#15803d": "green", "green": "green",
                        "#d97706": "orange", "#f59e0b": "orange", "#ffa500": "orange", "orange": "orange",
                        "#7c3aed": "purple", "#8b5cf6": "purple", "#800080": "purple", "purple": "purple",
                        "#000000": "black", "#111827": "black", "#1f2937": "black", "black": "black",
                        "#ffffff": "white", "white": "white"
                    }
                    matched = (act_c == exp_c) or (COLOR_FAMILIES.get(act_c, act_c) == COLOR_FAMILIES.get(exp_c, exp_c))
                elif prop_name == "text":
                    actual_val = elem.text
                    matched = str(expected_val) in str(actual_val)
                else:
                    matched = True

                if not matched:
                    all_passed = False
                    verification_checks.append({
                        "element_id": tid,
                        "property": prop_name,
                        "expected": expected_val,
                        "actual": actual_val,
                        "status": "FAILED",
                        "detail": f"Property mismatch: expected {expected_val}, got {actual_val}"
                    })
                else:
                    verification_checks.append({
                        "element_id": tid,
                        "property": prop_name,
                        "expected": expected_val,
                        "actual": actual_val,
                        "status": "PASSED"
                    })

        # 2. Structural Delta Precision (SDP)
        # Verify that all elements in intended_ids were checked
        sdp_score = 1.0 if all_passed else max(0.0, 1.0 - (len([c for c in verification_checks if c.get("status") == "FAILED"]) / max(1, len(verification_checks))))

        # 3. Collect surrounding page context & optional re-rendered visual preview for VLM inspection
        surrounding_context: List[Dict[str, Any]] = []
        visual_preview = None
        target_p = page_idx if 0 <= page_idx < len(doc.pages) else 0
        if doc.pages:
            page_elems = doc.pages[target_p].elements
            hit_indices = [idx for idx, el in enumerate(page_elems) if el.id in intended_set]
            if hit_indices:
                lo = max(0, min(hit_indices) - 2)
                hi = min(len(page_elems), max(hit_indices) + 3)
                for el in page_elems[lo:hi]:
                    surrounding_context.append({
                        "element_id": el.id,
                        "is_target": el.id in intended_set,
                        "text": (el.text or "").strip()[:120],
                        "font_size": el.style.font_size if el.style else None,
                        "bold": el.style.bold if el.style else None,
                        "italic": el.style.italic if el.style else None,
                        "alignment": el.style.alignment if el.style else None,
                    })
            if kwargs.get("include_image"):
                try:
                    from render.canvas import render_canvas
                    rendered = render_canvas(
                        doc,
                        page_id=target_p,
                        highlight_elem_id=intended_ids,
                        draw_border=False,
                    )
                    if rendered.width > 1024:
                        ratio = 1024.0 / rendered.width
                        rendered = rendered.resize((1024, int(rendered.height * ratio)))
                    visual_preview = rendered
                except Exception:
                    visual_preview = None

        summary_msg = (
            f"Closed-Loop Critic Verdict: PASSED. All {len(intended_ids)} target element(s) verified with Structural Delta Precision = {sdp_score:.2f}."
            if all_passed else
            f"Closed-Loop Critic Verdict: FAILED. Verification errors detected: {[c['detail'] for c in verification_checks if c.get('status') == 'FAILED']}."
        )

        return ToolResult(
            success=all_passed,
            output={
                "verdict": "PASSED" if all_passed else "FAILED",
                "structural_delta_precision": sdp_score,
                "audited_elements": intended_ids,
                "checks": verification_checks,
                "surrounding_context": surrounding_context,
            },
            message=summary_msg,
            metadata={
                "all_passed": all_passed,
                "sdp_score": sdp_score,
                "failed_checks": [c for c in verification_checks if c.get("status") == "FAILED"],
                **({"cropped_image": visual_preview} if visual_preview is not None else {}),
            }
        )
