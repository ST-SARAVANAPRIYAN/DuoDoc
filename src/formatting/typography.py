"""
Typography Directive Handler
Handles font size, font family, character weights (bold/debold), styles (italic, underline,
strikethrough), tracking/letter spacing, text case transformations, and scripts.
"""

import re
from typing import Dict, Any, Optional, List
from schema import DocumentElement
from .base import BaseFormatDirective


class TypographyDirectiveHandler(BaseFormatDirective):
    """Extracts character typography and text casing mutations."""

    def extract(
        self,
        instruction: str,
        inst_lower: str,
        elements: Optional[List[DocumentElement]] = None,
        current_directives: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        updates: Dict[str, Any] = {}

        # 1. Font Size (handles points, pixels, explicit targets like "size of title to 24", "make font 16", etc.)
        size_patterns = [
            r"\b(\d+)\s*(?:pt|px|points?)\b",
            r"\b(?:font\s*size|font|size)\s*(?:of\s+(?:the\s+)?[a-zA-Z0-9_\-]+)?\s*(?:to|is|as|=|:)?\s*(\d+)\b",
            r"\b(?:set|make|change)\s+(?:the\s+)?(?:font|size|font\s*size)\s*(?:to|is|as|=|:)?\s*(\d+)\b",
            r"\b(?:set|make|change)\s+(?:the\s+)?(?:title|heading|header|subtitle|abstract)\s*(?:size)?\s*(?:to|is|as|=|:)?\s*(\d+)\b",
            r"\b(?:resize|scale)\s*(?:(?:the\s+)?[a-zA-Z0-9_\-]+)?\s*(?:to|as|=|:)?\s*(\d+)\b",
        ]
        for pat in size_patterns:
            size_match = re.search(pat, instruction, re.IGNORECASE)
            if size_match:
                val = int(size_match.group(size_match.lastindex))
                if 6 <= val <= 120:
                    updates["font_size"] = val
                    break

        # 2. Bold (handles debold, unbold, non-bold, not bold, remove the bold, don't bold, bold as false)
        neg_bold = re.search(
            r"\b(?:de[\s\-]*bold|un[\s\-]*bold|"
            r"(?:remove|no|non|not|don't|do\s+not|without|disable|turn\s+off|clear|get\s+rid\s+of)\s+(?:the\s+|all\s+|any\s+|this\s+|that\s+|make\s+)?bold|"
            r"bold[\s\-_]*(?:as|to|=|:)?[\s\-_]*false|"
            r"make\s+(?:it\s+|the\s+.*?\s+)?not\s+bold)\b",
            instruction,
            re.IGNORECASE
        )
        pos_bold = re.search(r"\bbold\b", instruction, re.IGNORECASE)
        if neg_bold:
            updates["bold"] = False
        elif pos_bold:
            updates["bold"] = True

        # 3. Italic (handles deitalic, unitalic, non-italic, not italic, remove italics, don't italicize, upright, roman)
        neg_italic = re.search(
            r"\b(?:de[\s\-]*italic|un[\s\-]*italic|"
            r"(?:remove|no|non|not|don't|do\s+not|without|disable|turn\s+off|clear|get\s+rid\s+of)\s+(?:the\s+|all\s+|any\s+|this\s+|that\s+|make\s+)?(?:italic(?:s)?|italicize|italicise)|"
            r"(?:italic(?:s)?|italicize|italicise)[\s\-_]*(?:as|to|=|:)?[\s\-_]*false|"
            r"make\s+(?:it\s+|the\s+.*?\s+)?not\s+italic(?:s)?|upright|roman)\b",
            instruction,
            re.IGNORECASE
        )
        pos_italic = re.search(r"\b(?:italic(?:s)?|italicize|italicise)\b", instruction, re.IGNORECASE)
        if neg_italic:
            updates["italic"] = False
        elif pos_italic:
            updates["italic"] = True

        # 4. Underline (handles deunderline, ununderline, non-underline, remove the underline, don't underline, underline as false)
        neg_underline = re.search(
            r"\b(?:de[\s\-]*underline(?:d|s)?|un[\s\-]*underline(?:d|s)?|"
            r"(?:remove|no|non|not|don't|do\s+not|without|disable|turn\s+off|clear|get\s+rid\s+of)\s+(?:the\s+|all\s+|any\s+|this\s+|that\s+|make\s+)?underline(?:d|s)?|"
            r"underline(?:d|s)?[\s\-_]*(?:as|to|=|:)?[\s\-_]*false|"
            r"make\s+(?:it\s+|the\s+.*?\s+)?not\s+underline(?:d|s)?)\b",
            instruction,
            re.IGNORECASE
        )
        pos_underline = re.search(r"\bunderline(?:d|s)?\b", instruction, re.IGNORECASE)
        if neg_underline:
            updates["underline"] = False
        elif pos_underline:
            updates["underline"] = True

        # 5. Strikethrough (handles destrike, unstrike, remove the strikethrough, cross out, don't strike)
        neg_strike = re.search(
            r"\b(?:de[\s\-]*strike|un[\s\-]*strike|"
            r"(?:remove|no|non|not|don't|do\s+not|without|disable|turn\s+off|clear|get\s+rid\s+of)\s+(?:the\s+|all\s+|any\s+|this\s+|that\s+|make\s+)?(?:strikethrough|strike-through|cross\s*out|strike)|"
            r"(?:strikethrough|strike)[\s\-_]*(?:as|to|=|:)?[\s\-_]*false)\b",
            instruction,
            re.IGNORECASE
        )
        pos_strike = re.search(r"\b(?:strikethrough|strike-through|cross\s*out|strike)\b", instruction, re.IGNORECASE)
        if neg_strike:
            updates["strikethrough"] = False
        elif pos_strike:
            updates["strikethrough"] = True

        # 6. Letter Spacing / Character Tracking
        ltr_match = re.search(
            r"\b(?:letter|character)\s*spac(?:e|ing)(?:\s*(?:to|of|by))?\s*(\d+(?:\.\d+)?)(?:\s*pt|\s*px)?\b",
            instruction,
            re.IGNORECASE
        )
        if ltr_match:
            updates["letter_spacing"] = float(ltr_match.group(1))
        elif re.search(r"\b(?:wide|expanded)\s*(?:letter|character)\s*spac(?:e|ing)\b|\bexpanded\s*tracking\b", instruction, re.IGNORECASE):
            updates["letter_spacing"] = 3.0
        elif re.search(r"\b(?:tight|condensed)\s*(?:letter|character)\s*spac(?:e|ing)\b|\bcondensed\s*tracking\b", instruction, re.IGNORECASE):
            updates["letter_spacing"] = -1.0

        # 7. Font Family (Strict Whitelist & Lookahead Guards)
        matched_font = None
        known_fonts = (
            "times new roman", "times", "arial", "calibri", "courier new", "courier",
            "georgia", "dejavu sans", "dejavu serif", "liberation serif", "liberation sans",
            "noto sans", "verdana", "helvetica", "jetbrains mono", "inter", "roboto"
        )
        for cand in known_fonts:
            if re.search(r"\b" + re.escape(cand) + r"\b", instruction, re.IGNORECASE):
                matched_font = cand.title()
                break
        if matched_font:
            updates["font_family"] = matched_font
        else:
            font_fam_match = re.search(
                r"\b(?:font\s*family|typeface)\s*(?:to|as|is|=)?\s*[\"']?([A-Za-z0-9\s\-]+)[\"']?",
                instruction,
                re.IGNORECASE
            )
            if font_fam_match:
                cand_fam = font_fam_match.group(1).strip().title()
                non_font_terms = {"Color", "Size", "Bold", "Italic", "Yellow", "Red", "Blue", "Green", "Title", "Heading", "Into"}
                if not any(t in cand_fam for t in non_font_terms) and len(cand_fam) >= 3:
                    updates["font_family"] = cand_fam

        # 8. Subscript & Superscript
        if re.search(r"\b(?:subscript|sub-script)\b", instruction, re.IGNORECASE):
            updates["subscript"] = True
        elif re.search(r"\b(?:remove|un)\s*(?:subscript|sub-script)\b", instruction, re.IGNORECASE):
            updates["subscript"] = False

        if re.search(r"\b(?:superscript|super-script)\b", instruction, re.IGNORECASE):
            updates["superscript"] = True
        elif re.search(r"\b(?:remove|un)\s*(?:superscript|super-script)\b", instruction, re.IGNORECASE):
            updates["superscript"] = False

        # 9. Text Case Transformation
        if re.search(r"\b(?:small\s*caps|small-caps|smallcaps)\b", instruction, re.IGNORECASE):
            updates["text_case"] = "small-caps"
        elif re.search(r"\b(?:uppercase|upper\s*case|all\s*caps|all-caps)\b", instruction, re.IGNORECASE):
            updates["text_case"] = "uppercase"
        elif re.search(r"\b(?:lowercase|lower\s*case)\b", instruction, re.IGNORECASE):
            updates["text_case"] = "lowercase"
        elif re.search(r"\b(?:titlecase|title\s*case|capitalize)\b", instruction, re.IGNORECASE):
            updates["text_case"] = "capitalize"
        elif re.search(r"\b(?:sentence\s*case|sentencecase)\b", instruction, re.IGNORECASE):
            updates["text_case"] = "sentence-case"

        return updates
