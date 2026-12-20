"""
Search Tool: Semantic & keyword search across all document AST elements.
Equivalent to a human using Ctrl+F to find relevant text passages.
"""

import re
from typing import Dict, Any, List
from schema import UnifiedDocument
from agent.base import BaseDocumentTool, ToolResult


class SearchDocumentTool(BaseDocumentTool):
    """Tool to search across document text and layout tokens."""

    @property
    def name(self) -> str:
        return "search_document"

    @property
    def description(self) -> str:
        return (
            "Searches across all document pages using multi-keyword + stem matching. "
            "Pass 2 to 4 relevant keywords (e.g. 'feature importance recommendation') rather than a single word. "
            "Returns top matching snippets, element IDs, page numbers, and bounding boxes."
        )

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "2-4 relevant keywords or phrase to search for (e.g. 'feature importance figure 5', 'conclusion accuracy')."
                },
                "page": {
                    "type": "integer",
                    "description": "Optional page number (1-indexed) to restrict the search to. Omit to search whole document.",
                    "default": None
                },
                "max_results": {
                    "type": "integer",
                    "description": "Maximum number of matching snippets to return (default 5).",
                    "default": 5
                }
            },
            "required": ["query"]
        }

    def execute(self, doc: UnifiedDocument, **kwargs) -> ToolResult:
        query = kwargs.get("query", "").strip()
        target_page = kwargs.get("page")
        max_results = kwargs.get("max_results", 5)

        if not query:
            return ToolResult(
                success=False,
                output="Search query cannot be empty.",
                message="Empty query parameter provided."
            )

        q_lower = query.lower()
        stopwords = {
            "the", "and", "for", "with", "that", "this", "from", "into", "what", "how",
            "why", "who", "when", "where", "which", "explain", "describe", "tell", "show",
            "give", "about", "please", "can", "you", "are", "was", "were", "have", "has",
            "had", "does", "did", "not", "but", "all", "any", "me", "my", "our", "your"
        }
        raw_terms = [t for t in re.findall(r"\w+", q_lower) if len(t) > 2]
        terms = [t for t in raw_terms if t not in stopwords] or raw_terms or [q_lower]
        stems = [self._stem_token(t) for t in terms]

        scored_matches: List[Dict[str, Any]] = []

        pages_to_search = (
            [(target_page - 1, doc.pages[target_page - 1])]
            if (target_page and 1 <= target_page <= len(doc.pages))
            else list(enumerate(doc.pages))
        )

        for p_idx, page in pages_to_search:
            for el in page.elements:
                t_lower = el.text.lower()
                if not t_lower.strip():
                    continue

                score = 0.0
                # Exact phrase match bonus
                if q_lower in t_lower:
                    score += 15.0

                # Term overlap + lightweight morphological stem & prefix matching
                matched_distinct = 0
                for term, stem in zip(terms, stems):
                    if re.search(r"\b" + re.escape(term) + r"\b", t_lower):
                        score += 5.0
                        matched_distinct += 1
                    elif term in t_lower:
                        score += 3.0
                        matched_distinct += 1
                    elif len(stem) >= 4 and stem in t_lower:
                        score += 2.5
                        matched_distinct += 1
                    elif len(term) >= 5 and term[:5] in t_lower:
                        score += 2.0
                        matched_distinct += 1

                # Multi-term coverage bonus so elements matching more distinct keywords win
                if len(terms) > 1 and matched_distinct > 0:
                    score += (matched_distinct / len(terms)) * 12.0

                # Heading / structure weighting
                if el.type == "heading" and score > 0:
                    score *= 1.5

                if score > 0:
                    scored_matches.append({
                        "score": score,
                        "page": p_idx + 1,
                        "element_id": el.id,
                        "type": el.type,
                        "text": el.text.strip(),
                        "bbox": el.bbox
                    })

        scored_matches.sort(key=lambda x: x["score"], reverse=True)
        top_matches = scored_matches[:max_results]

        if not top_matches:
            return ToolResult(
                success=True,
                output=f"No direct text matches found for query: '{query}'. Try searching for broader terms or use get_document_outline.",
                message=f"Zero matches found for '{query}'.",
                metadata={"query": query, "matches_count": 0}
            )

        markdown_lines = [f"Search '{query}' ({len(top_matches)} hits):"]
        for idx, m in enumerate(top_matches, start=1):
            snippet = self._extract_match_snippet(m["text"], q_lower, terms, stems, window=220)
            markdown_lines.append(
                f"{idx}. [Page {m['page']} | #{m['element_id']} | {m['type']} | {m['score']:.0f}] {snippet}"
            )

        return ToolResult(
            success=True,
            output="\n".join(markdown_lines),
            message=f"Found {len(top_matches)} matches for '{query}'.",
            metadata={
                "query": query,
                "matches_count": len(top_matches),
                "top_matches": top_matches
            }
        )

    @staticmethod
    def _stem_token(word: str) -> str:
        """Lightweight morphological stemmer for matching related word forms."""
        for suffix in (
            "ibility", "ability", "ation", "ition", "ments", "ment",
            "ness", "able", "ible", "tion", "sion", "ings", "ing",
            "ies", "ers", "ed", "es", "ly", "s"
        ):
            if word.endswith(suffix) and len(word) - len(suffix) >= 4:
                return word[: -len(suffix)]
        return word

    @staticmethod
    def _extract_match_snippet(
        text: str, q_lower: str, terms: List[str], stems: List[str], window: int = 220
    ) -> str:
        """Extracts a contextual snippet centered around the best keyword match."""
        if len(text) <= window:
            return text
        t_lower = text.lower()
        match_pos = t_lower.find(q_lower)
        if match_pos == -1:
            positions = [t_lower.find(t) for t in terms + stems if len(t) >= 3]
            valid = [p for p in positions if p != -1]
            match_pos = min(valid) if valid else 0

        half = window // 2
        start = max(0, match_pos - half)
        end = min(len(text), start + window)
        if end == len(text):
            start = max(0, end - window)
        snippet = text[start:end].strip()
        if start > 0:
            snippet = "..." + snippet
        if end < len(text):
            snippet = snippet + "..."
        return snippet
