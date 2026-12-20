"""
Grounding Target & Text Replacement Handler
Identifies target AST elements (quoted phrases, titles, abstracts, authors, form fields,
ordinals, numeric paragraphs) and text replacement operations.
"""

import re
from typing import Dict, Any, Optional, List
from schema import DocumentElement
from .base import BaseFormatDirective


class GroundingTargetHandler(BaseFormatDirective):
    """Grounds user intent to specific AST document elements and text spans."""

    def extract(
        self,
        instruction: str,
        inst_lower: str,
        elements: Optional[List[DocumentElement]] = None,
        current_directives: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        if current_directives is None:
            return {}

        collected_target_ids: List[str] = []

        # A. Document Title Grounding
        if any(term in inst_lower for term in ("title", "paper title", "document title", "article title", "main title")):
            if elements:
                title_candidates = [
                    el for el in elements
                    if el.page == 0 and (el.bbox[1] < 240 or getattr(el.style, "font_size", 0) >= 16) and el.type == "heading"
                ]
                if not title_candidates:
                    # Fallback to the first heading element on Page 0
                    p0_headings = [el for el in elements if el.page == 0 and el.type == "heading"]
                    if p0_headings:
                        title_candidates = [p0_headings[0]]
                if title_candidates:
                    collected_target_ids.extend([el.id for el in title_candidates])

        # B. Abstract Section Grounding
        if "abstract" in inst_lower:
            if elements:
                abs_cand = [
                    el for el in elements
                    if "abstract" in el.text.lower() or (el.page == 0 and 270 <= el.bbox[1] <= 450 and "abstract" in el.text.lower())
                ]
                if not abs_cand:
                    for el in elements:
                        if "abstract" in el.text.lower():
                            abs_cand.append(el)
                if abs_cand:
                    collected_target_ids.extend([el.id for el in abs_cand])

        # C. Author Block Grounding
        if any(term in inst_lower for term in ("author", "authors", "affiliation", "affiliations", "professor", "college")):
            if elements:
                author_cand = [
                    el for el in elements
                    if el.page == 0 and 110 <= el.bbox[1] <= 320 and "abstract" not in el.text.lower()
                ]
                if author_cand:
                    collected_target_ids.extend([el.id for el in author_cand])

        # D. Target ID and Target Substring via exact quoted text match
        quoted = re.findall(r"[\"']([^\"'\n\r]+)[\"']", instruction)
        if quoted and elements:
            for q in quoted:
                q_clean = q.strip().lower()
                if len(q_clean) >= 2:
                    for el in elements:
                        if q_clean in el.text.lower():
                            if el.id not in collected_target_ids:
                                collected_target_ids.append(el.id)
                            if not current_directives.get("target_text"):
                                match_idx = el.text.lower().find(q_clean)
                                if match_idx != -1:
                                    current_directives["target_text"] = el.text[match_idx : match_idx + len(q_clean)]
                                else:
                                    current_directives["target_text"] = q.strip()
                            break

        # Also detect unquoted phrase: "color of <phrase> into/to" or "make <phrase> blue"
        if not current_directives.get("target_text") and elements:
            phrase_match = re.search(r"(?:color|style|font)\s+of\s+(?:the\s+)?([a-zA-Z0-9_\-]+)\s+(?:into|to|in|as)\s+", instruction, re.IGNORECASE)
            if not phrase_match:
                phrase_match = re.search(r"make\s+(?:the\s+)?([a-zA-Z0-9_\-]+)\s+(?:blue|yellow|red|green|emerald|purple|black|white)", instruction, re.IGNORECASE)
            if phrase_match:
                cand = phrase_match.group(1).strip()
                for el in elements:
                    if cand.lower() in el.text.lower():
                        if el.id not in collected_target_ids:
                            collected_target_ids.append(el.id)
                        match_idx = el.text.lower().find(cand.lower())
                        current_directives["target_text"] = el.text[match_idx : match_idx + len(cand)]
                        break
                if not current_directives.get("target_text"):
                    current_directives["target_text"] = cand

        # E. Form Field & Document Label Grounding with Disambiguation Scoring & Section Scoping
        label_keywords = [
            "registration number", "register number", "reg no", "reg_no", "regno",
            "name", "department", "dept", "topic", "date", "problem statement",
            "proposed solution", "methodology", "conclusion", "threats to validity"
        ]
        if elements:
            is_heading_req = any(h in inst_lower for h in ("heading", "header", "title"))
            is_section_req = "section" in inst_lower

            for kw in label_keywords:
                if re.search(r"\b" + re.escape(kw) + r"\b", inst_lower):
                    best_el = None
                    best_score = -100
                    best_idx = -1
                    for idx, el in enumerate(elements):
                        el_text = el.text.strip()
                        el_lower = el_text.lower()
                        clean_el_lower = re.sub(r"[^a-z0-9\s]", "", el_lower).strip()

                        if kw in el_lower or (kw == "name" and re.search(r"\bname\b", el_lower)):
                            score = 10
                            if el_lower == kw or clean_el_lower == kw:
                                score += 100
                            if el.type == "heading":
                                score += 50
                            if is_heading_req:
                                if el.type == "heading":
                                    score += 60
                                else:
                                    score -= 80
                            if score > best_score:
                                best_score = score
                                best_el = el
                                best_idx = idx

                    if best_el and best_score > 0:
                        if is_section_req and not is_heading_req and best_el.type == "heading":
                            sec_ids = [best_el.id]
                            for next_el in elements[best_idx + 1:]:
                                if next_el.type == "heading":
                                    break
                                sec_ids.append(next_el.id)
                            collected_target_ids.extend(sec_ids)
                        else:
                            collected_target_ids.append(best_el.id)
                        if not current_directives.get("target_text"):
                            current_directives["target_text"] = best_el.text.strip().split("\n")[0]
                        current_directives["target_index"] = best_idx
                        break

        # F. Target ID via numeric or ordinal paragraph matching
        if not collected_target_ids and elements:
            ordinals = {
                "first": 0, "1st": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2,
                "fourth": 3, "4th": 3, "fifth": 4, "5th": 4, "sixth": 5, "6th": 5,
                "seventh": 6, "7th": 6, "eighth": 7, "8th": 7, "ninth": 8, "9th": 8,
                "tenth": 9, "10th": 9, "last": -1
            }
            para_num_match = re.search(
                r"\b(?:paragraph|para|section)\s*#?\s*(\d+)\b|\b(\d+)(?:st|nd|rd|th)?\s+(?:paragraph|para|section)\b",
                inst_lower
            )
            if para_num_match:
                p_num = int(para_num_match.group(1) or para_num_match.group(2))
                p_idx = max(0, p_num - 1)
                current_directives["target_index"] = p_idx
                current_directives["target_id"] = f"paragraph_0_{p_idx}"
                if p_idx < len(elements):
                    current_directives["target_text"] = elements[p_idx].text
                    collected_target_ids.append(elements[p_idx].id)
            else:
                for ord_word, ord_idx in ordinals.items():
                    if re.search(r"\b" + re.escape(ord_word) + r"\s+(?:paragraph|para|section|heading)\b", inst_lower):
                        if ord_idx == -1 and elements:
                            ord_idx = len(elements) - 1
                        current_directives["target_index"] = ord_idx
                        current_directives["target_id"] = f"paragraph_0_{ord_idx}"
                        if ord_idx < len(elements):
                            current_directives["target_text"] = elements[ord_idx].text
                            collected_target_ids.append(elements[ord_idx].id)
                        break

            if not collected_target_ids:
                is_heading_req = any(h in inst_lower for h in ("heading", "header", "title"))
                is_section_req = "section" in inst_lower
                for kw in (
                    "problem statement", "threats to validity", "threat to validity",
                    "ethical consideration", "ethical considerations", "introduction",
                    "literature survey", "related work", "proposed system", "methodology",
                    "result", "results", "conclusion", "table", "references", "evaluation",
                    "discussion", "future scope", "future work"
                ):
                    if kw in inst_lower:
                        best_el = None
                        best_score = -100
                        best_idx = -1
                        for idx, el in enumerate(elements):
                            el_text = el.text.strip()
                            el_lower = el_text.lower()
                            clean_el_lower = re.sub(r"[^a-z0-9\s]", "", el_lower).strip()

                            if kw in el_lower:
                                score = 10
                                if el_lower == kw or clean_el_lower == kw:
                                    score += 100
                                if el.type == "heading":
                                    score += 50
                                if is_heading_req:
                                    if el.type == "heading": score += 60
                                    else: score -= 80
                                if score > best_score:
                                    best_score = score
                                    best_el = el
                                    best_idx = idx

                        if best_el and best_score > 0:
                            if is_section_req and not is_heading_req and best_el.type == "heading":
                                sec_ids = [best_el.id]
                                for next_el in elements[best_idx + 1:]:
                                    if next_el.type == "heading":
                                        break
                                    sec_ids.append(next_el.id)
                                collected_target_ids.extend(sec_ids)
                            else:
                                collected_target_ids.append(best_el.id)
                            current_directives["target_index"] = best_idx
                            current_directives["target_text"] = best_el.text.strip().split("\n")[0]
                            break

        # Consolidate target IDs
        unique_target_ids = list(dict.fromkeys(collected_target_ids))
        if unique_target_ids:
            current_directives["target_id"] = unique_target_ids[0]
            current_directives["target_ids"] = unique_target_ids
            current_directives["confidence"] = 0.99

        # Unquoted keyword matching fallback (strict stopword filtering to prevent false positive element hijacking)
        if not current_directives.get("target_id") and elements:
            stopwords = {
                "make", "change", "set", "the", "a", "an", "into", "to", "as", "with", "from", "for", "on", "in", "of", "at", "by",
                "color", "colour", "font", "size", "style", "format", "formatting", "bold", "italic", "underline", "underlined", "strikethrough",
                "center", "centre", "left", "right", "justify", "align", "alignment", "alginment", "algined",
                "yellow", "red", "blue", "green", "emerald", "purple", "white", "black", "orange",
                "remove", "clear", "delete", "turn", "off", "on", "disable", "enable", "add", "put", "apply", "please", "can", "you",
                "this", "that", "these", "those", "it", "its", "all", "any", "some", "every",
                "text", "element", "word", "words", "line", "lines", "paragraph", "heading", "content", "document", "page", "section",
                "increase", "decrease", "bigger", "smaller", "larger", "pt", "px", "points", "pixels", "now", "dont", "not", "without"
            }
            words = [
                w for w in re.findall(r"\b[a-zA-Z0-9_\-]+\b", inst_lower)
                if w not in stopwords and len(w) >= 3 and not w.isdigit()
            ]
            if words:
                best_el = None
                best_score = 0
                for el in elements:
                    t_lower = el.text.lower()
                    score = sum(2 if re.search(r"\b" + re.escape(w) + r"\b", t_lower) else (1 if w in t_lower else 0) for w in words)
                    if score > best_score:
                        best_score = score
                        best_el = el
                if best_el and (best_score >= 3 or (len(words) == 1 and best_score >= 2)):
                    current_directives["target_id"] = best_el.id
                    current_directives["target_ids"] = [best_el.id]

        # Text Replacement Directives
        rep_match = re.search(
            r"(?:change|replace|set)\s+(?:text|heading|title|paragraph)?\s*(?:to|with|into|as)\s+[\"']([^\"'\n\r]+)[\"']",
            instruction,
            re.IGNORECASE
        )
        if rep_match:
            current_directives["operation"] = "REPLACE_TEXT"
            return {"text": rep_match.group(1).strip()}
        else:
            field_rep = re.search(
                r"(?:change|replace|set)\s+(?:the\s+)?(.+?)\s+(?:as|to|with|into)\s+[\"']?([^\"'\n\r]+)[\"']?$",
                instruction,
                re.IGNORECASE
            )
            if field_rep:
                target_cand = field_rep.group(1).strip().lower()
                new_val = field_rep.group(2).strip()
                style_keywords = {
                    "color", "colour", "font", "size", "style", "alignment", "align",
                    "background", "highlight", "italic", "bold"
                }
                if not any(k in target_cand for k in style_keywords) and len(new_val) >= 1:
                    if elements:
                        clean_cand = re.sub(r"[^a-z0-9]", "", target_cand)
                        for idx, el in enumerate(elements):
                            clean_el = re.sub(r"[^a-z0-9]", "", el.text.lower())
                            if clean_cand in clean_el:
                                current_directives["target_id"] = el.id
                                current_directives["target_index"] = idx
                                current_directives["operation"] = "REPLACE_TEXT"
                                if ":" in el.text:
                                    parts = el.text.split(":", 1)
                                    current_directives["target_text"] = parts[1].strip()
                                else:
                                    current_directives["target_text"] = el.text.strip()
                                return {"text": new_val}

        # Ensure target_index is always synchronized with target_id
        if current_directives.get("target_id") and elements:
            found_idx = next((i for i, e in enumerate(elements) if e.id == current_directives["target_id"]), None)
            if found_idx is not None:
                current_directives["target_index"] = found_idx

        return {}
