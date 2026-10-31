"""
Delete Element Directive Handler
Handles directives that delete, remove, or erase AST elements, headings, paragraphs, or entire sections.
"""

import re
from typing import Dict, Any, Optional, List
from schema import DocumentElement
from .base import BaseFormatDirective


class DeleteDirectiveHandler(BaseFormatDirective):
    """Extracts element and section deletion operations."""

    def extract(
        self,
        instruction: str,
        inst_lower: str,
        elements: Optional[List[DocumentElement]] = None,
        current_directives: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        # Exclude style clear directives like "remove formatting", "remove bold", "remove color", "remove italics"
        if re.search(r"\b(?:remove|clear|strip)\s+(?:all\s+)?(?:format|formatting|styles?|styling)\b", inst_lower):
            return {}
        if re.search(r"^(?:remove|clear|strip|un[\s\-]*)?\s*(?:the\s+)?(?:bold|italic|underline|color|highlight|font\s*size)\b", inst_lower):
            return {}

        del_patterns = [
            r"\b(?:delete|remove|eliminate|erase|purge|drop|strip\s+out)\s+(?:the\s+)?(.+?)(?:\s+(?:completely|completly|entirely|all|from\s+document))?$",
            r"\b(?:get\s+rid\s+of)\s+(?:the\s+)?(.+?)(?:\s+(?:completely|completly|entirely|all))?$",
        ]

        target_phrase = None
        for pat in del_patterns:
            m = re.search(pat, instruction, re.IGNORECASE)
            if m:
                cand = m.group(1).strip()
                cand_words = set(re.findall(r"\b[a-z]+\b", cand.lower()))
                style_kw = {"bold", "italic", "underline", "font", "size", "color", "formatting", "format", "style", "highlight"}
                # If the candidate target is purely about styles and doesn't mention structural elements, ignore
                if cand_words.intersection(style_kw) and not any(k in cand.lower() for k in ("section", "paragraph", "heading", "table", "row", "item", "page", "element")):
                    continue
                target_phrase = cand
                break

        if target_phrase:
            if current_directives is not None:
                current_directives["operation"] = "DELETE_ELEMENT"
                current_directives["updates"] = {}
                clean_target = re.sub(r"\b(?:completely|completly|entirely|please|now)\b", "", target_phrase, flags=re.I).strip()
                current_directives["target_query"] = clean_target

                if elements:
                    is_section = "section" in inst_lower
                    is_heading_only = any(h in inst_lower for h in ("heading", "header", "title"))

                    kw_clean = re.sub(r"\b(?:section|paragraph|heading|part|block|the|a|an)\b", "", clean_target, flags=re.I).strip().lower()
                    if kw_clean:
                        target_elements = []
                        for idx, el in enumerate(elements):
                            el_lower = el.text.lower()
                            if kw_clean in el_lower:
                                if is_section and el.type == "heading":
                                    # Collect this heading AND all following non-heading elements until next heading
                                    target_elements.append(el.id)
                                    for next_el in elements[idx + 1:]:
                                        if next_el.type == "heading":
                                            break
                                        target_elements.append(next_el.id)
                                    break
                                else:
                                    target_elements.append(el.id)
                                    if is_heading_only:
                                        break
                        if target_elements:
                            current_directives["target_ids"] = target_elements
                            current_directives["target_id"] = target_elements[0]
                            for el in elements:
                                if el.id == target_elements[0]:
                                    current_directives["target_text"] = el.text.strip().split("\n")[0]
                                    break

        return {}
