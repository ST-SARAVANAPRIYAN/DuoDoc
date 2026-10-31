"""
Modular Document Formatting System
Provides domain-separated, extensible handlers for typography, colors, layout, and document structure.
"""

from .base import BaseFormatDirective
from .colors import COLOR_DIRECTIVE_MAP, ColorDirectiveHandler
from .typography import TypographyDirectiveHandler
from .paragraph import ParagraphDirectiveHandler
from .clear import ClearFormatDirectiveHandler
from .delete import DeleteDirectiveHandler
from .grounding import GroundingTargetHandler
from .registry import FormattingRegistry, extract_intent_directives

__all__ = [
    "BaseFormatDirective",
    "COLOR_DIRECTIVE_MAP",
    "ColorDirectiveHandler",
    "TypographyDirectiveHandler",
    "ParagraphDirectiveHandler",
    "ClearFormatDirectiveHandler",
    "DeleteDirectiveHandler",
    "GroundingTargetHandler",
    "FormattingRegistry",
    "extract_intent_directives"
]
