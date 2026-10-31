"""
Formatting Registry & Multi-Directive Orchestrator
Coordinates domain-specific handlers (grounding, typography, paragraph layout, colors, clear)
into a unified, deterministic intent extraction pipeline.
"""

from typing import Dict, Any, Optional, List
from schema import DocumentElement
from .base import BaseFormatDirective
from .grounding import GroundingTargetHandler
from .typography import TypographyDirectiveHandler
from .paragraph import ParagraphDirectiveHandler
from .colors import ColorDirectiveHandler, COLOR_DIRECTIVE_MAP
from .clear import ClearFormatDirectiveHandler
from .delete import DeleteDirectiveHandler


class FormattingRegistry:
    """Central registry and execution coordinator for all document formatting directives."""

    def __init__(self):
        self.grounding_handler = GroundingTargetHandler()
        self.handlers: List[BaseFormatDirective] = [
            DeleteDirectiveHandler(),
            TypographyDirectiveHandler(),
            ParagraphDirectiveHandler(),
            ColorDirectiveHandler(),
            ClearFormatDirectiveHandler(),
        ]

    def register_handler(self, handler: BaseFormatDirective):
        """Allows dynamic registration of future formatting extensions (lists, tables, sections)."""
        self.handlers.append(handler)

    def extract(
        self,
        instruction: str,
        elements: Optional[List[DocumentElement]] = None
    ) -> Dict[str, Any]:
        """
        Executes full grounding and formatting extraction chain across all registered domains.
        """
        inst_lower = instruction.lower().strip()
        directives: Dict[str, Any] = {
            "target_id": None,
            "target_ids": None,
            "target_text": None,
            "target_index": None,
            "operation": "SET_STYLE",
            "updates": {},
            "confidence": 0.95
        }

        # 1. Execute grounding to locate targets and replacements
        grounding_updates = self.grounding_handler.extract(
            instruction=instruction,
            inst_lower=inst_lower,
            elements=elements,
            current_directives=directives
        )
        if grounding_updates:
            directives["updates"].update(grounding_updates)

        # 2. Execute domain format handlers in sequential priority
        for handler in self.handlers:
            domain_updates = handler.extract(
                instruction=instruction,
                inst_lower=inst_lower,
                elements=elements,
                current_directives=directives
            )
            if domain_updates:
                directives["updates"].update(domain_updates)

        return directives


# Global singleton instance
_GLOBAL_FORMATTING_REGISTRY = FormattingRegistry()


def extract_intent_directives(
    instruction: str,
    elements: Optional[List[DocumentElement]] = None
) -> Dict[str, Any]:
    """Public functional API mirroring legacy vlm_engine.extract_intent_directives for 100% backward compatibility."""
    return _GLOBAL_FORMATTING_REGISTRY.extract(instruction, elements)
