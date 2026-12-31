"""
Modular Tool Registry for Autonomous Document Agents.
Supports runtime tool registration, OpenAI function-calling export,
and safe dispatched execution.
"""

import json
import logging
from typing import Dict, List, Any, Optional, Type
from schema import UnifiedDocument
from agent.base import BaseDocumentTool, ToolResult

logger = logging.getLogger("ToolRegistry")


class DocumentToolRegistry:
    """Central registry and execution dispatcher for all Document Agent tools."""

    def __init__(self):
        self._tools: Dict[str, BaseDocumentTool] = {}

    def register(self, tool: BaseDocumentTool) -> None:
        """Registers a tool instance in the registry."""
        if tool.name in self._tools:
            logger.warning(f"Overwriting previously registered tool: '{tool.name}'")
        self._tools[tool.name] = tool
        logger.debug(f"Registered tool: '{tool.name}'")

    def get_tool(self, name: str) -> Optional[BaseDocumentTool]:
        """Retrieves a registered tool by name."""
        return self._tools.get(name)

    def list_tools(self) -> List[BaseDocumentTool]:
        """Returns all registered tool instances."""
        return list(self._tools.values())

    def get_all_schemas(self) -> List[Dict[str, Any]]:
        """Returns schemas for all registered tools in OpenAI/Qwen function calling format."""
        return [tool.to_schema() for tool in self._tools.values()]

    def format_tools_system_prompt(self) -> str:
        """
        Formats all registered tools into clean markdown specifications
        for models without native structured tool calling APIs.
        """
        lines = ["You have access to the following document inspection tools:\n"]
        for tool in self._tools.values():
            lines.append(f"### Tool: `{tool.name}`")
            lines.append(f"- **Description**: {tool.description}")
            lines.append(f"- **Parameters**: `{json.dumps(tool.parameters)}`\n")
        return "\n".join(lines)

    def execute_tool(self, name: str, doc: UnifiedDocument, **kwargs) -> ToolResult:
        """
        Safely executes a registered tool with argument isolation and exception handling.
        """
        tool = self.get_tool(name)
        if not tool:
            return ToolResult(
                success=False,
                output=None,
                message=f"Error: Tool '{name}' is not registered in the system.",
                metadata={"available_tools": list(self._tools.keys())}
            )

        try:
            return tool.execute(doc, **kwargs)
        except Exception as ex:
            logger.error(f"Execution error in tool '{name}': {ex}", exc_info=True)
            return ToolResult(
                success=False,
                output=None,
                message=f"Exception executing tool '{name}': {str(ex)}",
                metadata={"exception": str(ex)}
            )


# Global singleton instance
_GLOBAL_REGISTRY: Optional[DocumentToolRegistry] = None
_MANIPULATION_REGISTRY: Optional[DocumentToolRegistry] = None


def get_default_tool_registry() -> DocumentToolRegistry:
    """Returns the default global tool registry populated with core inspection tools."""
    global _GLOBAL_REGISTRY
    if _GLOBAL_REGISTRY is None:
        _GLOBAL_REGISTRY = DocumentToolRegistry()
        from agent.tools.outline_tool import GetDocumentOutlineTool
        from agent.tools.search_tool import SearchDocumentTool
        from agent.tools.read_section_tool import ReadSectionTool
        from agent.tools.visual_inspector_tool import InspectVisualRegionTool
        from agent.tools.table_inspector_tool import InspectTableTool
        from agent.tools.grounding_trace_tool import ShowGroundingTracesTool
        from agent.tools.page_inspector_tool import InspectPageTool

        _GLOBAL_REGISTRY.register(GetDocumentOutlineTool())
        _GLOBAL_REGISTRY.register(SearchDocumentTool())
        _GLOBAL_REGISTRY.register(ReadSectionTool())
        _GLOBAL_REGISTRY.register(InspectVisualRegionTool())
        _GLOBAL_REGISTRY.register(InspectTableTool())
        _GLOBAL_REGISTRY.register(InspectPageTool())
        _GLOBAL_REGISTRY.register(ShowGroundingTracesTool())

    return _GLOBAL_REGISTRY


def get_manipulation_tool_registry() -> DocumentToolRegistry:
    """Returns the dedicated tool registry populated with inspection + atomic manipulation tools."""
    global _MANIPULATION_REGISTRY
    if _MANIPULATION_REGISTRY is None:
        _MANIPULATION_REGISTRY = DocumentToolRegistry()
        from agent.tools.outline_tool import GetDocumentOutlineTool
        from agent.tools.search_tool import SearchDocumentTool
        from agent.tools.read_section_tool import ReadSectionTool
        from agent.tools.page_inspector_tool import InspectPageTool
        from agent.tools.manipulation.locate_element_tool import LocateElementTool
        from agent.tools.manipulation.apply_style_tool import ApplyStyleTool
        from agent.tools.manipulation.replace_text_tool import ReplaceTextTool
        from agent.tools.manipulation.find_and_replace_tool import FindAndReplaceTool
        from agent.tools.manipulation.clear_formatting_tool import ClearFormattingTool
        from agent.tools.manipulation.insert_content_tool import InsertContentTool
        from agent.tools.manipulation.delete_element_tool import DeleteElementTool
        from agent.tools.manipulation.format_list_tool import FormatListTool
        from agent.tools.manipulation.set_block_type_tool import SetBlockTypeTool
        from agent.tools.manipulation.edit_table_cell_tool import EditTableCellTool
        from agent.tools.manipulation.table_structure_tool import TableStructureTool
        from agent.tools.manipulation.page_manipulation_tool import PageManipulationTool
        from agent.tools.manipulation.insert_chart_tool import InsertChartTool
        from agent.tools.manipulation.insert_rich_section_tool import InsertRichSectionTool
        from agent.tools.manipulation.header_footer_tool import HeaderFooterTool
        from agent.tools.manipulation.inspect_geometry_tool import InspectGeometryTool
        from agent.tools.manipulation.compensatory_reflow_tool import CompensatoryReflowTool
        from agent.tools.manipulation.verify_mutation_tool import VerifyMutationTool

        _MANIPULATION_REGISTRY.register(GetDocumentOutlineTool())
        _MANIPULATION_REGISTRY.register(SearchDocumentTool())
        _MANIPULATION_REGISTRY.register(ReadSectionTool())
        _MANIPULATION_REGISTRY.register(InspectPageTool())
        _MANIPULATION_REGISTRY.register(LocateElementTool())
        _MANIPULATION_REGISTRY.register(ApplyStyleTool())
        _MANIPULATION_REGISTRY.register(ReplaceTextTool())
        _MANIPULATION_REGISTRY.register(FindAndReplaceTool())
        _MANIPULATION_REGISTRY.register(ClearFormattingTool())
        _MANIPULATION_REGISTRY.register(InsertContentTool())
        _MANIPULATION_REGISTRY.register(DeleteElementTool())
        _MANIPULATION_REGISTRY.register(TableStructureTool())
        _MANIPULATION_REGISTRY.register(PageManipulationTool())
        _MANIPULATION_REGISTRY.register(InsertChartTool())
        _MANIPULATION_REGISTRY.register(InsertRichSectionTool())
        _MANIPULATION_REGISTRY.register(HeaderFooterTool())
        _MANIPULATION_REGISTRY.register(FormatListTool())
        _MANIPULATION_REGISTRY.register(SetBlockTypeTool())
        _MANIPULATION_REGISTRY.register(EditTableCellTool())
        _MANIPULATION_REGISTRY.register(InspectGeometryTool())
        _MANIPULATION_REGISTRY.register(CompensatoryReflowTool())
        _MANIPULATION_REGISTRY.register(VerifyMutationTool())

    return _MANIPULATION_REGISTRY

