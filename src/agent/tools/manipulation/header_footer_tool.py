"""
Header & Footer Tool: Manages running page headers, footers, and page numbering
across the document, synced to both Classic Canvas and native .docx export.
"""

from typing import Dict, Any
from schema import UnifiedDocument
from agent.base import BaseDocumentTool, ToolResult


class HeaderFooterTool(BaseDocumentTool):
    """Tool to set or clear document headers, footers, and page numbers."""

    @property
    def name(self) -> str:
        return "manage_headers_footers"

    @property
    def description(self) -> str:
        return (
            "Sets or clears running page headers, footers, and page numbers "
            "(e.g. 'Page 1 of 3') across all pages."
        )

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "header_text": {
                    "type": "string",
                    "description": "Running header text shown at the top of pages (pass '' to clear)."
                },
                "footer_text": {
                    "type": "string",
                    "description": "Running footer text shown at the bottom of pages (pass '' to clear)."
                },
                "page_numbers": {
                    "type": "boolean",
                    "description": "Whether to display 'Page X of Y' in the footer."
                }
            }
        }

    def execute(self, doc: UnifiedDocument, **kwargs) -> ToolResult:
        if doc.metadata is None:
            doc.metadata = {}
        hf = dict(doc.metadata.get("header_footer") or {})

        if "header_text" in kwargs and kwargs["header_text"] is not None:
            hf["header_text"] = str(kwargs["header_text"]).strip()
        if "footer_text" in kwargs and kwargs["footer_text"] is not None:
            hf["footer_text"] = str(kwargs["footer_text"]).strip()
        if "page_numbers" in kwargs and kwargs["page_numbers"] is not None:
            hf["page_numbers"] = bool(kwargs["page_numbers"])

        doc.metadata["header_footer"] = hf
        affected = [f"page_{p.page_id}" for p in doc.pages]
        first_elem_ids = [p.elements[0].id for p in doc.pages if p.elements]

        return ToolResult(
            success=True,
            output={"header_footer": hf, "pages_updated": len(doc.pages)},
            message=f"Updated document headers/footers: {hf}.",
            metadata={
                "affected_ids": first_elem_ids or affected,
                "applied_plans": [
                    {
                        "target_id": tid,
                        "operation": "MANAGE_HEADERS_FOOTERS",
                        "property": "header_footer",
                        "value": True,
                        "updates": hf,
                    }
                    for tid in (first_elem_ids or affected)
                ],
            },
        )
