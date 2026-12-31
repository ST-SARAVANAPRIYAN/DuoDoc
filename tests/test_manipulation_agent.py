"""
Unit Tests for Autonomous DocumentManipulationAgent and Atomic Tools Subsystem.
Option B: Autonomous Agent with task decomposition, atomic tools, and self-verification loop.
"""

import os
import sys
import pytest
from typing import Dict, Any

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src")))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from schema import UnifiedDocument, DocumentPage, DocumentElement, ElementStyle
from agent.tools.manipulation.locate_element_tool import LocateElementTool
from agent.tools.manipulation.apply_style_tool import ApplyStyleTool
from agent.tools.manipulation.replace_text_tool import ReplaceTextTool
from agent.tools.manipulation.inspect_geometry_tool import InspectGeometryTool
from agent.tools.manipulation.compensatory_reflow_tool import CompensatoryReflowTool
from agent.tools.manipulation.verify_mutation_tool import VerifyMutationTool
from agent.registry import get_manipulation_tool_registry
from agent.manipulation_agent import DocumentManipulationAgent, AgentStep, ManipulationAgentResult


@pytest.fixture
def sample_test_doc():
    """Builds a test UnifiedDocument with headings and paragraphs."""
    p1 = DocumentPage(
        page_id=0,
        width=612.0,
        height=792.0,
        elements=[
            DocumentElement(
                id="title_0",
                type="heading",
                page=0,
                bbox=[50.0, 50.0, 562.0, 90.0],
                text="Autonomous Multimodal Document Processing",
                style=ElementStyle(font_family="Arial", font_size=20.0, bold=False, color="#000000")
            ),
            DocumentElement(
                id="para_0",
                type="paragraph",
                page=0,
                bbox=[50.0, 100.0, 562.0, 160.0],
                text="This document demonstrates grounded manipulation and self-verification.",
                style=ElementStyle(font_family="Arial", font_size=12.0, line_spacing=1.15)
            ),
            DocumentElement(
                id="para_1",
                type="paragraph",
                page=0,
                bbox=[50.0, 170.0, 562.0, 230.0],
                text="Detailed experiments show substantial improvements across key metrics.",
                style=ElementStyle(font_family="Arial", font_size=12.0, line_spacing=1.15)
            )
        ]
    )
    return UnifiedDocument(document_id="test_manip_doc", pages=[p1])


# 1. Atomic Tools Tests
def test_locate_element_tool(sample_test_doc):
    tool = LocateElementTool()
    
    # Locate by ID
    res = tool.execute(sample_test_doc, query="title_0")
    assert res.success is True
    assert "title_0" in res.metadata["matched_ids"]

    # Locate by text snippet
    res_text = tool.execute(sample_test_doc, query="grounded manipulation")
    assert res_text.success is True
    assert "para_0" in res_text.metadata["matched_ids"]

    # Filter by type
    res_type = tool.execute(sample_test_doc, query="", element_type="heading")
    assert res_type.success is True
    assert "title_0" in res_type.metadata["matched_ids"]


def test_apply_style_tool(sample_test_doc):
    tool = ApplyStyleTool()
    updates = {"bold": True, "font_size": 26.0, "color": "#FF0000", "alignment": "center"}

    res = tool.execute(sample_test_doc, target_element_ids=["title_0"], updates=updates)
    assert res.success is True
    assert "title_0" in res.metadata["inverses"]

    # Check inverse state captured for rollback
    inv = res.metadata["inverses"]["title_0"]
    assert inv["bold"] is False
    assert inv["font_size"] == 20.0

    # Verify document AST was updated
    elem = sample_test_doc.pages[0].elements[0]
    assert elem.style.bold is True
    assert elem.style.font_size == 26.0
    assert elem.style.color == "#FF0000"
    assert elem.style.alignment == "center"


def test_replace_text_tool(sample_test_doc):
    tool = ReplaceTextTool()

    # Substring replacement
    res = tool.execute(
        sample_test_doc,
        target_element_id="para_0",
        new_text="verified mutation",
        sub_string="grounded manipulation"
    )
    assert res.success is True
    assert res.metadata["inverse"]["text"] == "This document demonstrates grounded manipulation and self-verification."
    assert "verified mutation" in sample_test_doc.pages[0].elements[1].text


def test_inspect_geometry_tool(sample_test_doc):
    tool = InspectGeometryTool()

    # Baseline audit: valid layout
    res = tool.execute(sample_test_doc, page_idx=0)
    assert res.success is True
    assert res.metadata["collision_count"] == 0

    # Create artificial collision
    sample_test_doc.pages[0].elements[1].bbox = [50.0, 60.0, 562.0, 110.0]  # Overlaps title_0
    res_collision = tool.execute(sample_test_doc, page_idx=0)
    assert res_collision.metadata["collision_count"] > 0
    assert len(res_collision.output["collisions"]) > 0


def test_compensatory_reflow_tool(sample_test_doc):
    tool = CompensatoryReflowTool()

    # Apply compensatory reflow to tighten line spacing and tracking
    res = tool.execute(sample_test_doc, page_idx=0, target_element_ids=["para_1"], strategy="balanced")
    assert res.success is True
    assert "para_1" in res.metadata["inverses"]

    elem = sample_test_doc.pages[0].elements[2]
    assert elem.style.line_spacing < 1.15
    assert elem.style.letter_spacing is not None


def test_verify_mutation_tool(sample_test_doc):
    tool = VerifyMutationTool()

    # Setup element state
    sample_test_doc.pages[0].elements[0].style.bold = True
    sample_test_doc.pages[0].elements[0].style.color = "#FF0000"

    # Verify matching properties
    res_pass = tool.execute(
        sample_test_doc,
        intended_element_ids=["title_0"],
        expected_properties={"bold": True, "color": "#FF0000"},
        page_idx=0
    )
    assert res_pass.success is True
    assert res_pass.output["verdict"] == "PASSED"
    assert res_pass.output["structural_delta_precision"] == 1.0

    # Verify failing properties (expected bold=False when it is True)
    res_fail = tool.execute(
        sample_test_doc,
        intended_element_ids=["title_0"],
        expected_properties={"bold": False},
        page_idx=0
    )
    assert res_fail.success is False
    assert res_fail.output["verdict"] == "FAILED"


# 2. DocumentManipulationAgent Decomposition & Planning Tests
def test_agent_decomposition_single_clause(sample_test_doc):
    agent = DocumentManipulationAgent()
    tasks = agent.decompose_instruction(sample_test_doc, "Make the title bold and 24pt")
    assert len(tasks) >= 1
    assert any("bold" in t.get("updates", {}) or t.get("operation") == "SET_STYLE" for t in tasks)


def test_agent_decomposition_multi_clause(sample_test_doc):
    agent = DocumentManipulationAgent()
    tasks = agent.decompose_instruction(
        sample_test_doc,
        "Make the title 28pt bold and make the first paragraph italic"
    )
    assert len(tasks) >= 2


# 3. DocumentManipulationAgent End-to-End Execution
def test_agent_execute_end_to_end(sample_test_doc):
    agent = DocumentManipulationAgent()
    result = agent.execute_manipulation(
        doc=sample_test_doc,
        instruction="Make the title bold and red",
        page_idx=0,
        target_id="title_0",
        properties={"bold": True, "color": "#FF0000"}
    )

    assert result.success is True
    assert "title_0" in result.target_element_ids
    assert result.verification["verdict"] == "PASSED"
    assert len(result.agent_trace) >= 3  # inspect_geometry, apply_style, verify_mutation
    assert len(result.applied_plans) >= 1

    # Check updated style
    title = sample_test_doc.pages[0].elements[0]
    assert title.style.bold is True
    assert title.style.color == "#FF0000"


def test_agent_auto_rollback_on_failure(sample_test_doc):
    agent = DocumentManipulationAgent()

    # Pre-state: title is not bold
    assert sample_test_doc.pages[0].elements[0].style.bold is False

    # Force verification failure by providing an unreachable expected property
    def failing_verify(*args, **kwargs):
        from agent.base import ToolResult
        return ToolResult(
            success=False,
            output={"verdict": "FAILED", "structural_delta_precision": 0.0},
            message="Verification artificially failed for testing rollback ledger."
        )

    # Monkey-patch verify tool to force failure
    verify_tool = agent.registry.get_tool("verify_mutation")
    original_exec = verify_tool.execute
    verify_tool.execute = failing_verify

    try:
        result = agent.execute_manipulation(
            doc=sample_test_doc,
            instruction="Make the title bold",
            page_idx=0,
            target_id="title_0",
            properties={"bold": True},
            auto_rollback_on_failure=True
        )

        assert result.success is False
        assert "Self-verification failed" in result.error
        # Check that title was rolled back to bold=False
        assert sample_test_doc.pages[0].elements[0].style.bold is False
    finally:
        verify_tool.execute = original_exec


# 4. DocumentManipulationAgent SSE Generator Streaming
def test_agent_stream_manipulation(sample_test_doc):
    agent = DocumentManipulationAgent()
    events = list(agent.stream_manipulation(
        doc=sample_test_doc,
        instruction="Make the title bold",
        page_idx=0,
        target_id="title_0",
        properties={"bold": True},
        engine="deterministic"
    ))

    event_types = [e["type"] for e in events]
    assert "thought_delta" in event_types
    assert "task_decomposition" in event_types
    assert "tool_call" in event_types
    assert "tool_result" in event_types
    assert "done" in event_types

    done_event = next(e for e in events if e["type"] == "done")
    assert done_event["result"]["success"] is True
    assert "title_0" in done_event["result"]["target_element_ids"]


# 5. FastAPI Endpoints Integration Tests
def test_backend_manipulate_endpoint_agent_engine(sample_test_doc):
    from fastapi.testclient import TestClient
    from backend.app import app
    from session_store import store_document

    client = TestClient(app)
    store_document(sample_test_doc.document_id, sample_test_doc)

    res = client.post(
        "/api/intelligence/manipulate",
        json={
            "document_id": sample_test_doc.document_id,
            "page_idx": 0,
            "instruction": "Set title bold and red",
            "target_id": "title_0",
            "properties": {"bold": True, "color": "#FF0000"},
            "engine": "manipulation-agent",
            "render_engine": "canvas"
        }
    )

    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    assert data["engine"] == "manipulation-agent"
    assert data["decision"] == "EXECUTE"
    assert "title_0" == data["target_element_id"]
    assert data["verification"]["verdict"] == "PASSED"
    assert len(data["agent_trace"]) >= 3


def test_backend_manipulate_stream_endpoint(sample_test_doc):
    from fastapi.testclient import TestClient
    from backend.app import app
    from session_store import store_document
    import json

    client = TestClient(app)
    store_document(sample_test_doc.document_id, sample_test_doc)

    res = client.post(
        "/api/intelligence/manipulate/stream",
        json={
            "document_id": sample_test_doc.document_id,
            "page_idx": 0,
            "instruction": "Make the title bold",
            "target_id": "title_0",
            "properties": {"bold": True},
            "engine": "manipulation-agent",
            "render_engine": "canvas"
        }
    )

    assert res.status_code == 200
    assert "text/event-stream" in res.headers["content-type"]

    lines = res.text.split("\n")
    data_lines = [l[6:].strip() for l in lines if l.startswith("data: ") and l[6:].strip() != "[DONE]"]
    events = [json.loads(d) for d in data_lines if d]
    event_types = [e["type"] for e in events]

    assert "thought_delta" in event_types
    assert "task_decomposition" in event_types
    assert "done" in event_types
    done_evt = next(e for e in events if e["type"] == "done")
    assert done_evt["result"]["success"] is True


def test_negation_directives_underline_bold_italic():
    from formatting import extract_intent_directives

    d_underline = extract_intent_directives("remove the underline")
    assert d_underline["updates"].get("underline") is False

    d_dont_underline = extract_intent_directives("don't underline")
    assert d_dont_underline["updates"].get("underline") is False

    d_clear_underline = extract_intent_directives("clear the underline")
    assert d_clear_underline["updates"].get("underline") is False

    d_bold = extract_intent_directives("remove the bold")
    assert d_bold["updates"].get("bold") is False

    d_italic = extract_intent_directives("remove italics")
    assert d_italic["updates"].get("italic") is False


def test_font_size_extraction_variations():
    from formatting import extract_intent_directives

    d_title_size = extract_intent_directives("change size of title to 24")
    assert d_title_size["updates"].get("font_size") == 24

    d_font_16 = extract_intent_directives("make font 16")
    assert d_font_16["updates"].get("font_size") == 16

    d_font_18 = extract_intent_directives("change font to 18")
    assert d_font_18["updates"].get("font_size") == 18

    d_make_24 = extract_intent_directives("make the title 24")
    assert d_make_24["updates"].get("font_size") == 24

    d_resize_28 = extract_intent_directives("resize title to 28")
    assert d_resize_28["updates"].get("font_size") == 28


def test_target_resolution_preserves_selection_and_avoids_hijacking(sample_test_doc):
    agent = DocumentManipulationAgent()

    # 1. Generic prompt with no target should not hijack title_0
    res_generic = agent.execute_manipulation(sample_test_doc, "remove the underline")
    assert res_generic.target_element_ids == []
    assert res_generic.applied_plans[0]["target_id"] is None
    assert res_generic.applied_plans[0]["updates"]["underline"] is False
    assert sample_test_doc.pages[0].elements[0].id == "title_0"

    # 2. Targeted prompt should correctly mutate only the targeted element
    res_target = agent.execute_manipulation(sample_test_doc, "change size of title to 24")
    assert "title_0" in res_target.target_element_ids
    assert sample_test_doc.pages[0].elements[0].style.font_size == 24

    # 3. Explicit target_id parameter from active selection takes precedence
    sample_test_doc.pages[0].elements[1].style.underline = True
    res_selected = agent.execute_manipulation(sample_test_doc, "remove the underline", target_id="para_0")
    assert res_selected.target_element_ids == ["para_0"]
    assert sample_test_doc.pages[0].elements[1].style.underline is False


def test_qwopus_strict_no_fallback_when_offline(sample_test_doc, monkeypatch):
    from agent.manipulation_harness import ManipulationAgentHarness
    monkeypatch.setattr(ManipulationAgentHarness, "_get_server_caps", lambda self: (False, "strata", False))

    agent = DocumentManipulationAgent()
    events = list(agent.stream_manipulation(sample_test_doc, "remove the underline", engine="qwopus-9b"))

    assert len(events) == 1
    assert events[0]["type"] == "error"
    assert "Strata AI server is not active" in events[0]["error"]


def test_qwopus_multi_task_stream_decomposition(sample_test_doc, monkeypatch):
    from agent.manipulation_harness import ManipulationAgentHarness
    monkeypatch.setattr(ManipulationAgentHarness, "_get_server_caps", lambda self: (True, "strata", False))

    call_count = {"n": 0}

    def mock_stream_completion(self, model_id, messages, tools):
        call_count["n"] += 1
        if call_count["n"] == 1:
            yield {"type": "thought_delta", "delta": "Thinking through multi-step instruction..."}
            yield {
                "type": "turn_complete",
                "content": "",
                "tool_calls": [
                    {
                        "id": "call_1",
                        "function": {
                            "name": "apply_style",
                            "arguments": '{"target_element_ids": ["title_0"], "updates": {"font_size": 15, "color": "red", "underline": true}}'
                        }
                    },
                    {
                        "id": "call_2",
                        "function": {
                            "name": "apply_style",
                            "arguments": '{"target_element_ids": ["para_0"], "updates": {"italic": true, "bold": false}}'
                        }
                    }
                ]
            }
        else:
            yield {"type": "content_delta", "delta": "Updated title and paragraph styles."}
            yield {
                "type": "turn_complete",
                "content": "Updated title and paragraph styles.",
                "tool_calls": []
            }

    monkeypatch.setattr(ManipulationAgentHarness, "_stream_completion", mock_stream_completion)

    agent = DocumentManipulationAgent()
    events = list(agent.stream_manipulation(
        doc=sample_test_doc,
        instruction="change the name size to 15 an color as red , underline and make the reg no as italic and remove the bold",
        engine="qwopus-9b"
    ))

    tool_calls = [e for e in events if e["type"] == "tool_call"]
    assert len(tool_calls) == 2
    assert tool_calls[0]["tool"] == "apply_style"
    assert tool_calls[1]["tool"] == "apply_style"

    done_evt = next(e for e in events if e["type"] == "done")
    assert done_evt["result"]["success"] is True
    assert "title_0" in done_evt["result"]["target_element_ids"]
    assert "para_0" in done_evt["result"]["target_element_ids"]
    assert sample_test_doc.pages[0].elements[0].style.font_size == 15
    assert sample_test_doc.pages[0].elements[1].style.italic is True
    assert sample_test_doc.pages[0].elements[1].style.bold is False


def test_resilient_json_repair_cuts():
    from models.vlm_engine import DualLayerVLMSystem
    # Truncated exact payload from the user's screenshot
    raw_truncated = '```json { "target_id": "[heading_0_3]", "operation": "SET_STYLE", "property": "font_size", "value": 15, "updates": { "bold": false,'
    parsed = DualLayerVLMSystem._extract_json_payload(raw_truncated)
    assert parsed is not None
    assert "target_id" in parsed
    assert parsed["property"] == "font_size"
    assert parsed["value"] == 15
    assert parsed["updates"]["bold"] is False


def test_multi_target_verification_with_target_prop_map(sample_test_doc):
    from agent.tools.manipulation.verify_mutation_tool import VerifyMutationTool
    tool = VerifyMutationTool()

    # Set up styles on elements
    sample_test_doc.pages[0].elements[0].style.font_size = 15.0
    sample_test_doc.pages[0].elements[0].style.color = "#E03131"  # red
    sample_test_doc.pages[0].elements[0].style.underline = True

    sample_test_doc.pages[0].elements[1].style.italic = True
    sample_test_doc.pages[0].elements[1].style.bold = False

    target_prop_map = {
        "title_0": {"font_size": 15, "color": "red", "underline": True},
        "para_0": {"italic": True, "bold": False}
    }

    res = tool.execute(
        sample_test_doc,
        intended_element_ids=["title_0", "para_0"],
        expected_properties={},
        target_prop_map=target_prop_map
    )

    assert res.success is True
    assert res.output["verdict"] == "PASSED"






def test_table_structure_page_and_chart_tools(sample_test_doc, tmp_path):
    from schema import DocumentElement, ElementStyle
    from agent.tools.manipulation import TableStructureTool, PageManipulationTool, InsertChartTool

    # 1. TableStructureTool
    sample_test_doc.pages[0].elements.append(
        DocumentElement(
            id="table_row_0_0",
            type="table_row",
            page=0,
            text="Model | MAE",
            bbox=[72.0, 400.0, 500.0, 422.0],
            style=ElementStyle(),
            metadata={"cells": ["Model", "MAE"]},
        )
    )
    tbl_tool = TableStructureTool()
    res_row = tbl_tool.execute(sample_test_doc, action="add_row", page_idx=0, values=["XGBoost", "0.14"])
    assert res_row.success is True
    assert len([e for e in sample_test_doc.pages[0].elements if e.type == "table_row"]) == 2

    res_col = tbl_tool.execute(sample_test_doc, action="add_column", page_idx=0, values=["R2", "0.92"])
    assert res_col.success is True
    assert "R2" in sample_test_doc.pages[0].elements[-2].metadata["cells"]

    # 2. PageManipulationTool
    pg_tool = PageManipulationTool()
    res_pg = pg_tool.execute(sample_test_doc, action="add_page", initial_title="Appendix")
    assert res_pg.success is True
    assert len(sample_test_doc.pages) == 2

    res_orient = pg_tool.execute(sample_test_doc, action="set_orientation", page_idx=1, orientation="landscape")
    assert res_orient.success is True
    assert sample_test_doc.pages[1].width > sample_test_doc.pages[1].height

    # 3. InsertChartTool
    chart_tool = InsertChartTool()
    res_chart = chart_tool.execute(
        sample_test_doc,
        chart_type="bar",
        title="Model MAE Comparison",
        labels=["Baseline", "XGBoost"],
        values=[0.28, 0.14],
        page_idx=1,
        caption="Figure 1: MAE Comparison",
    )
    assert res_chart.success is True
    assert any(e.type == "image" and e.metadata.get("chart_type") == "bar" for e in sample_test_doc.pages[1].elements)


def test_rich_section_blocks_and_create_table(sample_test_doc):
    from agent.tools.manipulation import InsertContentTool, TableStructureTool, InsertRichSectionTool
    from export.docx_exporter import DocxDocumentExporter

    # 1. InsertContentTool with structured blocks
    ins = InsertContentTool()
    r_blk = ins.execute(
        sample_test_doc,
        page_idx=0,
        blocks=[
            {"type": "heading", "text": "MoE Overview"},
            {"type": "paragraph", "text": "Sparse gating activates top-k experts per token."},
            {"type": "bullet", "text": "Lower FLOPs per token"},
        ],
    )
    assert r_blk.success is True
    assert len(r_blk.metadata["affected_ids"]) == 3

    # 2. TableStructureTool create_table
    tbl = TableStructureTool()
    r_tbl = tbl.execute(
        sample_test_doc,
        action="create_table",
        page_idx=0,
        headers=["Model", "Active Params"],
        rows=[["Dense 7B", "7B"], ["Mixtral 8x7B", "13B"]],
    )
    assert r_tbl.success is True
    assert len(r_tbl.metadata["affected_ids"]) == 3

    # 3. InsertRichSectionTool (callout_box, code_block, equation, toc, divider)
    rich = InsertRichSectionTool()
    for sec, kw in [
        ("callout_box", {"title": "Note", "text": "Load balancing loss prevents router collapse."}),
        ("code_block", {"text": "y = sum(g_i * E_i(x))"}),
        ("equation", {"text": "y = \\sum_{i \\in TopK} G(x)_i E_i(x)"}),
        ("toc", {"title": "Contents"}),
        ("divider", {}),
    ]:
        res = rich.execute(sample_test_doc, section_type=sec, page_idx=0, **kw)
        assert res.success is True

    # 4. Verify DocxDocumentExporter serializes all new element types cleanly
    stream = DocxDocumentExporter.export_to_stream(sample_test_doc)
    assert stream.getbuffer().nbytes > 1000


def test_headers_footers_scatter_area_and_paragraph_spacing(sample_test_doc):
    from agent.tools.manipulation import HeaderFooterTool, InsertChartTool, ApplyStyleTool
    from export.docx_exporter import DocxDocumentExporter
    from render.canvas import render_canvas

    # 1. HeaderFooterTool
    hf_tool = HeaderFooterTool()
    res_hf = hf_tool.execute(
        sample_test_doc,
        header_text="DuoDoc Technical Report",
        footer_text="Confidential",
        page_numbers=True,
    )
    assert res_hf.success is True
    assert sample_test_doc.metadata["header_footer"]["page_numbers"] is True

    # 2. Scatter and Area charts
    chart_tool = InsertChartTool()
    for ctype in ("scatter", "area"):
        rc = chart_tool.execute(
            sample_test_doc,
            chart_type=ctype,
            title=f"{ctype.title()} Metric",
            labels=["Q1", "Q2", "Q3"],
            values=[10, 24, 18],
            page_idx=0,
        )
        assert rc.success is True

    # 3. ApplyStyleTool space_before / space_after
    st_tool = ApplyStyleTool()
    rs = st_tool.execute(
        sample_test_doc,
        target_element_ids=["title_0"],
        updates={"space_before": 12, "space_after": 8},
    )
    assert rs.success is True
    assert sample_test_doc.pages[0].elements[0].metadata["space_before"] == 12.0

    # 4. Render canvas & export docx cleanly
    img = render_canvas(sample_test_doc, page_id=0)
    assert img.width > 0
    stream = DocxDocumentExporter.export_to_stream(sample_test_doc)
    assert stream.getbuffer().nbytes > 1000
