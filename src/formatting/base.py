"""
Base Format Directive Interface
Defines the contract for pluggable, domain-specific formatting extractors.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from schema import DocumentElement


class BaseFormatDirective(ABC):
    """
    Abstract base class for all domain-specific formatting directive extractors.
    Each domain (Typography, Colors, Paragraph, Lists, Tables) implements this interface.
    """

    @abstractmethod
    def extract(
        self,
        instruction: str,
        inst_lower: str,
        elements: Optional[List[DocumentElement]] = None,
        current_directives: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Extracts domain-specific property updates from the instruction.
        
        Args:
            instruction: The original natural language instruction.
            inst_lower: Lowercased instruction string for fast lookups.
            elements: Optional list of document elements on the target page.
            current_directives: Dictionary of directives accumulated so far.
            
        Returns:
            Dictionary of property updates, e.g. {"bold": True, "font_size": 18}.
        """
        pass
