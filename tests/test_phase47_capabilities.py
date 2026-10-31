"""
Phase 47 Verification Suite:
Tests for ADD_CONTENT / Essay Generation, Replace Text Colon-Label Preservation,
Cross-Page AST Element Locating, and ONLYOFFICE Action Deduplication.
"""

import pytest
from schema import UnifiedDocument, DocumentPage, DocumentElement, ElementStyle
from agent.tools.manipulation.insert_content_tool import InsertContentTool
from agent.tools.manipulation.locate_element_tool import LocateElementTool
from agent.tools.manipulation.replace_text_tool import ReplaceTextTool
from agent.manipulation_agent import DocumentManipulationAgent, generate_rich_document_content
from agent.registry import get_manipulation_tool_registry


@pytest.fixture
def multi_page_sample_doc():
    """Builds a realistic 4-page test document with title, form metadata, body, and conclusion."""
    p0 = DocumentPage(
        page_id=0,
        width=612.0,
        height=792.0,
        elements=[
            DocumentElement(
                id="heading_0_0",
                type="heading",
                page=0,
                bbox=[72.0, 50.0, 540.0, 90.0],
                text="M. KUMARASAMY COLLEGE OF ENGINEERING",
                style=ElementStyle(font_size=18, bold=True, alignment="center")
            ),
            DocumentElement(
                id="heading_0_1",
                type="heading",
                page=0,
                bbox=[72.0, 100.0, 540.0, 130.0],
                text="ARTIFICIAL INTELLIGENCE AND ADVANCED PROGRAMMING",
                style=ElementStyle(font_size=14, bold=True, alignment="center")
            ),
            DocumentElement(
                id="heading_0_2",
                type="heading",
                page=0,
                bbox=[72.0, 140.0, 540.0, 165.0],
                text="SELF STUDY ASSESSMENT - 2",
                style=ElementStyle(font_size=13, bold=True, alignment="center")
            ),
            DocumentElement(
                id="heading_0_3",
                type="heading",
                page=0,
                bbox=[72.0, 190.0, 540.0, 215.0],
                text="NAME : SARAVANA",
                style=ElementStyle(font_size=12, bold=True, alignment="left")
            ),
            DocumentElement(
                id="heading_0_4",
                type="heading",
                page=0,
                bbox=[72.0, 225.0, 540.0, 250.0],
                text="REG NO : 927623BAD100",
                style=ElementStyle(font_size=12, bold=True, alignment="left")
            ),
        ]
    )

    p1 = DocumentPage(
        page_id=1,
        width=612.0,
        height=792.0,
        elements=[
            DocumentElement(
                id="heading_1_0",
                type="heading",
                page=1,
                bbox=[72.0, 60.0, 540.0, 90.0],
                text="1. INTRODUCTION",
                style=ElementStyle(font_size=14, bold=True)
            ),
            DocumentElement(
                id="paragraph_1_1",
                type="paragraph",
                page=1,
                bbox=[72.0, 100.0, 540.0, 180.0],
                text="The proposed system implements deep learning architectures for multimodal document understanding.",
                style=ElementStyle(font_size=11)
            ),
        ]
    )

    p2 = DocumentPage(
        page_id=2,
        width=612.0,
        height=792.0,
        elements=[
            DocumentElement(
                id="heading_2_0",
                type="heading",
                page=2,
                bbox=[72.0, 60.0, 540.0, 90.0],
                text="2. METHODOLOGY",
                style=ElementStyle(font_size=14, bold=True)
            ),
        ]
    )

    p3 = DocumentPage(
        page_id=3,
        width=612.0,
        height=792.0,
        elements=[
            DocumentElement(
                id="heading_3_0",
                type="heading",
                page=3,
                bbox=[72.0, 120.0, 540.0, 150.0],
                text="CONCLUSION",
                style=ElementStyle(font_size=14, bold=True, color="#0F172A")
            ),
            DocumentElement(
                id="paragraph_3_1",
                type="paragraph",
                page=3,
                bbox=[72.0, 160.0, 540.0, 260.0],
                text="The system intelligence enhancements confirm that the recommendation engine is mathematically robust.",
                style=ElementStyle(font_size=11, color="#0F172A")
            ),
        ]
    )

    return UnifiedDocument(
        document_id="doc_test_phase47",
        pages=[p0, p1, p2, p3]
    )


def test_insert_content_tool():
    """Verifies InsertContentTool adds multi-paragraph and heading elements into UnifiedDocument AST."""
    doc = UnifiedDocument(
        document_id="doc_empty",
        pages=[DocumentPage(page_id=0, width=612.0, height=792.0, elements=[])]
    )
    tool = InsertContentTool()

    essay = (
        "# ARTIFICIAL INTELLIGENCE: ARCHITECTURES AND ADVANCEMENTS\n\n"
        "Artificial Intelligence represents the apex of modern computational intelligence.\n\n"
        "At the core of generative intelligence are multi-head self-attention mechanisms."
    )
    res = tool.execute(doc, text=essay, page_idx=0)
    assert res.success is True
    assert len(doc.pages[0].elements) == 3

    # Check first element is heading
    h_elem = doc.pages[0].elements[0]
    assert h_elem.type == "heading"
    assert h_elem.style.bold is True
    assert h_elem.style.font_size == 16.0
    assert "ARTIFICIAL INTELLIGENCE" in h_elem.text

    # Check paragraphs
    p1 = doc.pages[0].elements[1]
    assert p1.type == "paragraph"
    assert "computational intelligence" in p1.text


def test_cross_page_locate_elements(multi_page_sample_doc):
    """Verifies LocateElementTool finds elements on later pages when searched from page_idx=0."""
    tool = LocateElementTool()

    # Search for 'conclusion section' while initial page_idx is 0
    res = tool.execute(multi_page_sample_doc, query="conclusion section", page_idx=0)
    assert res.success is True
    assert len(res.output) >= 1
    first_match = res.output[0]
    assert first_match["element_id"] == "heading_3_0"
    assert first_match["page_idx"] == 3
    assert res.metadata["first_page_idx"] == 3


def test_replace_text_colon_preservation(multi_page_sample_doc):
    """Verifies ReplaceTextTool preserves label prefix 'NAME : ' when renaming to 'sardheesh m'."""
    tool = ReplaceTextTool()

    res = tool.execute(multi_page_sample_doc, target_element_id="heading_0_3", new_text="sardheesh m")
    assert res.success is True

    _, elem = multi_page_sample_doc.find_element("heading_0_3")
    assert elem.text == "NAME : sardheesh m"
    # Ensure it did NOT produce duplicate repetitions
    assert elem.text.count("sardheesh m") == 1
    assert elem.text.count("NAME") == 1


def test_agent_decomposition_add_content(multi_page_sample_doc):
    """Verifies DocumentManipulationAgent decomposes 'generate a essay on ai using proper fromat style' into ADD_CONTENT."""
    agent = DocumentManipulationAgent()
    subtasks = agent.decompose_instruction(
        doc=multi_page_sample_doc,
        instruction="generate a essay on ai using proper fromat style",
        page_idx=0,
        engine="deterministic"
    )

    assert len(subtasks) >= 1
    first_task = subtasks[0]
    assert first_task["operation"] == "ADD_CONTENT"
    assert "text" in first_task["updates"]
    assert "ARTIFICIAL INTELLIGENCE" in first_task["updates"]["text"]


def test_agent_execute_add_content_and_replace():
    """Verifies end-to-end execute_manipulation runs ADD_CONTENT and REPLACE_TEXT cleanly."""
    doc = UnifiedDocument(
        document_id="doc_e2e",
        pages=[DocumentPage(
            page_id=0,
            width=612.0,
            height=792.0,
            elements=[
                DocumentElement(
                    id="heading_0_0",
                    type="heading",
                    page=0,
                    bbox=[72.0, 50.0, 540.0, 80.0],
                    text="NAME : OLD_NAME",
                    style=ElementStyle(font_size=12, bold=True)
                )
            ]
        )]
    )

    agent = DocumentManipulationAgent()

    # 1. Test replace text
    res = agent.execute_manipulation(
        doc=doc,
        instruction="change the name as sardheesh m",
        page_idx=0
    )
    assert res.success is True
    _, elem = doc.find_element("heading_0_0")
    assert elem.text == "NAME : sardheesh m"

    # 2. Test generate essay
    res2 = agent.execute_manipulation(
        doc=doc,
        instruction="generate a essay on ai using proper fromat style",
        page_idx=0
    )
    assert res2.success is True
    assert len(doc.pages[0].elements) > 1
    heading_created = any("ARTIFICIAL INTELLIGENCE" in e.text for e in doc.pages[0].elements)
    assert heading_created is True


def test_cross_page_conclusion_color_mutation(multi_page_sample_doc):
    """Verifies agent locates conclusion on page 3 from page_idx=0, applies color, and syncs page_idx."""
    agent = DocumentManipulationAgent()
    res = agent.execute_manipulation(
        doc=multi_page_sample_doc,
        instruction="change the font color of conclusion into yellow",
        page_idx=0
    )
    assert res.success is True
    assert "heading_3_0" in res.target_element_ids
    assert res.page_idx == 3
    _, elem = multi_page_sample_doc.find_element("heading_3_0")
    assert elem.style.color == "#EAB308"


def test_strict_abstention_on_unmatched_target(multi_page_sample_doc):
    """Verifies agent abstains with success=False when a specific target does not exist in the document."""
    agent = DocumentManipulationAgent()
    res = agent.execute_manipulation(
        doc=multi_page_sample_doc,
        instruction="change the font color of non_existent_topic_section to yellow",
        page_idx=0
    )
    assert res.success is False
    assert "not found" in res.error.lower()
    assert res.target_element_ids == []
