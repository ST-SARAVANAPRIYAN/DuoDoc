"""
Apply Style Tool: Applies validated typographic and paragraph formatting
properties to target AST elements, recording atomic state transitions.
"""

import re
from typing import Dict, Any, List, Optional
from schema import UnifiedDocument, DocumentElement, normalize_font_family_and_style
from agent.base import BaseDocumentTool, ToolResult
from execution.executor import DocumentStateExecutor
from execution.validator import ActionSafetyValidator, COLOR_NAME_MAP


class ApplyStyleTool(BaseDocumentTool):
    """Tool to apply typography, color, and layout styles to document elements."""

    @property
    def name(self) -> str:
        return "apply_style"

    @property
    def description(self) -> str:
        return (
            "Applies typographic or layout styles (bold, italic, font_size, font_family, "
            "color, alignment, line_spacing, letter_spacing, underline, strikethrough, highlight) "
            "to one or more target element IDs. Validates values and captures pre-mutation snapshots."
        )

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "target_element_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of element IDs to style (e.g. ['heading_0_0'])."
                },
                "updates": {
                    "type": "object",
                    "description": "Dictionary of style properties and values to apply.",
                    "properties": {
                        "bold": {"type": "boolean"},
                        "italic": {"type": "boolean"},
                        "underline": {"type": "boolean"},
                        "strikethrough": {"type": "boolean"},
                        "font_size": {"type": "number"},
                        "font_family": {"type": "string"},
                        "color": {"type": "string"},
                        "alignment": {"type": "string", "enum": ["left", "center", "right", "justify"]},
                        "line_spacing": {"type": "number"},
                        "letter_spacing": {"type": "number"},
                        "indent": {"type": "number"},
                        "indent_first_line": {"type": "number"},
                        "space_before": {"type": "number"},
                        "space_after": {"type": "number"},
                        "highlight": {"type": "boolean"},
                        "subscript": {"type": "boolean"},
                        "superscript": {"type": "boolean"},
                        "text_case": {"type": "string", "enum": ["uppercase", "lowercase", "capitalize", "titlecase", "none"]}
                    }
                },
                "target_text": {
                    "type": "string",
                    "description": "Optional specific word/substring inside the element to style instead of the full block."
                }
            },
            "required": ["target_element_ids", "updates"]
        }

    def execute(self, doc: UnifiedDocument, **kwargs) -> ToolResult:
        target_ids = kwargs.get("target_element_ids", [])
        updates = kwargs.get("updates", {})
        target_text = kwargs.get("target_text")

        if isinstance(target_ids, str):
            target_ids = [target_ids]

        if not target_ids:
            return ToolResult(
                success=False,
                output={},
                message="Error: 'target_element_ids' must contain at least one element ID."
            )

        if not updates or not isinstance(updates, dict):
            return ToolResult(
                success=False,
                output={},
                message="Error: 'updates' must be a non-empty dictionary of style properties."
            )

        # Normalize colors in updates
        normalized_updates = dict(updates)
        if "color" in normalized_updates:
            c_val = str(normalized_updates["color"]).strip().lower()
            normalized_updates["color"] = COLOR_NAME_MAP.get(c_val, normalized_updates["color"])

        applied_diffs: Dict[str, Dict[str, Any]] = {}
        inverses: Dict[str, Dict[str, Any]] = {}
        applied_plans: List[Dict[str, Any]] = []
        missing_ids: List[str] = []

        for raw_tid in target_ids:
            tid = re.sub(r"[\[\]\"']", "", str(raw_tid)).strip()
            found = doc.find_element(tid)
            if not found:
                missing_ids.append(tid)
                continue

            page_idx, elem = found

            # Capture snapshot before mutation for auditing & rollback
            before_style = {
                "font_family": elem.style.font_family,
                "font_size": elem.style.font_size,
                "bold": elem.style.bold,
                "italic": elem.style.italic,
                "underline": elem.style.underline,
                "strikethrough": elem.style.strikethrough,
                "color": elem.style.color,
                "alignment": elem.style.alignment,
                "line_spacing": elem.style.line_spacing,
                "letter_spacing": elem.style.letter_spacing,
                "highlight": elem.style.highlight,
                "indent": elem.style.indent,
                "subscript": elem.style.subscript,
                "superscript": elem.style.superscript,
            }

            inverse_props = {k: before_style.get(k) for k in normalized_updates.keys()}
            inverses[tid] = inverse_props

            # Substring / span-level styling when target_text is a strict substring
            if target_text and target_text.strip() and target_text.strip().lower() in elem.text.lower() and len(target_text.strip()) < int(0.8 * len(elem.text)):
                spans = elem.metadata.setdefault("spans", [])
                existing = next((s for s in spans if s.get("text", "").lower() == target_text.strip().lower()), None)
                if existing:
                    existing.setdefault("style", {}).update(normalized_updates)
                else:
                    spans.append({"text": target_text.strip(), "style": dict(normalized_updates)})
            else:
                DocumentStateExecutor._apply_props_to_element(elem, normalized_updates)

            if "space_before" in normalized_updates or "space_after" in normalized_updates:
                if elem.metadata is None:
                    elem.metadata = {}
                if "space_before" in normalized_updates:
                    elem.metadata["space_before"] = float(normalized_updates["space_before"])
                if "space_after" in normalized_updates:
                    elem.metadata["space_after"] = float(normalized_updates["space_after"])

            after_style = {
                "font_family": elem.style.font_family,
                "font_size": elem.style.font_size,
                "bold": elem.style.bold,
                "italic": elem.style.italic,
                "underline": elem.style.underline,
                "strikethrough": elem.style.strikethrough,
                "color": elem.style.color,
                "alignment": elem.style.alignment,
                "line_spacing": elem.style.line_spacing,
                "letter_spacing": elem.style.letter_spacing,
                "highlight": elem.style.highlight,
                "indent": elem.style.indent,
                "subscript": elem.style.subscript,
                "superscript": elem.style.superscript,
            }

            applied_diffs[tid] = {
                "before": before_style,
                "after": after_style,
                "applied": normalized_updates
            }
            primary_prop = list(normalized_updates.keys())[0]
            applied_plans.append({
                "target_id": tid,
                "page_idx": page_idx,
                "target_text": target_text.strip() if target_text else (elem.text or "").strip(),
                "operation": "SET_STYLE",
                "property": primary_prop,
                "value": normalized_updates[primary_prop],
                "updates": dict(normalized_updates),
            })

        success = len(applied_diffs) > 0
        summary_msg = (
            f"Successfully applied styles {normalized_updates} to {len(applied_diffs)} element(s): {list(applied_diffs.keys())}."
            if success else f"Failed to apply styles. Elements not found: {missing_ids}"
        )

        return ToolResult(
            success=success,
            output={
                "applied_elements": list(applied_diffs.keys()),
                "updates": normalized_updates,
                "diffs": applied_diffs
            },
            message=summary_msg,
            metadata={
                "affected_ids": list(applied_diffs.keys()),
                "missing_ids": missing_ids,
                "inverses": inverses,
                "updates": normalized_updates,
                "applied_plans": applied_plans,
            }
        )
