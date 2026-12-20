"""
Phase 48 Verification Suite:
Tests for DELETE_ELEMENT Tool, Reversible Rollback, Smart Section Scoping vs Heading Scoping,
and Multi-Match Keyword Disambiguation.
"""

import pytest
from schema import UnifiedDocument, DocumentPage, DocumentElement, ElementStyle
from agent.tools.manipulation.delete_element_tool import DeleteElementTool
from agent.tools.manipulation.locate_element_tool import LocateElementTool
from agent.manipulation_agent import DocumentManipulationAgent
from formatting import extract_intent_directives


@pytest.fixture
def realistic_multipage_doc():
    """Builds a realistic document mimicking doc_78da003f55 with cross-page ambiguous keywords."""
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
                style=ElementStyle(font_size=18, bold=True)
            ),
            DocumentElement(
                id="heading_0_11",
                type="heading",
                page=0,
                bbox=[72.0, 300.0, 300.0, 325.0],
                text="PROBLEM STATEMENT",
                style=ElementStyle(font_size=14, bold=True)
            ),
            DocumentElement(
                id="paragraph_0_12",
                type="paragraph",
                page=0,
                bbox=[72.0, 330.0, 540.0, 360.0],
                text="While developing a baseline machine learning recommendation model provides initial predictive capability...",
                style=ElementStyle(font_size=12, bold=False)
            ),
            DocumentElement(
                id="paragraph_0_13",
                type="paragraph",
                page=0,
                bbox=[72.0, 365.0, 540.0, 395.0],
                text="This assessment focuses on improving system intelligence by conducting comprehensive residual error analysis...",
                style=ElementStyle(font_size=12, bold=False)
            ),
            DocumentElement(
                id="heading_0_19",
                type="heading",
                page=0,
                bbox=[72.0, 420.0, 300.0, 445.0],
                text="PROPOSED SOLUTION",
                style=ElementStyle(font_size=14, bold=True)
            ),
        ]
    )

    p1 = DocumentPage(
        page_id=1,
        width=612.0,
        height=792.0,
        elements=[
            DocumentElement(
                id="paragraph_1_13",
                type="paragraph",
                page=1,
                bbox=[72.0, 200.0, 540.0, 250.0],
                text="In conclusion, adopting systematic principles in Target yields scalable, reproducible outcomes across all domains.",
                style=ElementStyle(font_size=12, bold=False)
            )
        ]
    )

    p3 = DocumentPage(
        page_id=3,
        width=612.0,
        height=792.0,
        elements=[
            DocumentElement(
                id="heading_3_5",
                type="heading",
                page=3,
                bbox=[72.0, 200.0, 250.0, 225.0],
                text="CONCLUSION",
                style=ElementStyle(font_size=14, bold=True, italic=False, color="#0F172A")
            ),
            DocumentElement(
                id="paragraph_3_6",
                type="paragraph",
                page=3,
                bbox=[72.0, 235.0, 540.0, 280.0],
                text="The system intelligence enhancements confirm that the recommendation engine is mathematically robust.",
                style=ElementStyle(font_size=12, bold=False, color="#0F172A")
            ),
            DocumentElement(
                id="paragraph_3_7",
                type="paragraph",
                page=3,
                bbox=[72.0, 285.0, 540.0, 330.0],
                text="The model achieves high reliability across all accommodation categories.",
                style=ElementStyle(font_size=12, bold=False, color="#0F172A")
            ),
        ]
    )

    return UnifiedDocument(
        document_id="doc_test_disambiguation",
        pages=[p0, p1, DocumentPage(page_id=2, width=612.0, height=792.0, elements=[]), p3]
    )


def test_delete_element_tool_and_rollback(realistic_multipage_doc):
    """Verifies DeleteElementTool correctly deletes elements from AST and captures invertible state."""
    tool = DeleteElementTool()
    res = tool.execute(realistic_multipage_doc, target_element_ids=["heading_0_11", "paragraph_0_12"])
    assert res.success is True
    assert res.metadata["deleted_ids"] == ["heading_0_11", "paragraph_0_12"]

    # Verify elements are gone
    assert realistic_multipage_doc.find_element("heading_0_11") is None
    assert realistic_multipage_doc.find_element("paragraph_0_12") is None

    # Test rollback
    agent = DocumentManipulationAgent()
    ledger = [("delete_element", inv["element_id"], inv) for inv in res.metadata["inverse"]]
    agent._rollback(realistic_multipage_doc, ledger)

    # Verify elements restored in correct positions
    restored_h = realistic_multipage_doc.find_element("heading_0_11")
    assert restored_h is not None
    assert restored_h[1].text == "PROBLEM STATEMENT"


def test_section_scoping_vs_heading_scoping(realistic_multipage_doc):
    """Verifies that 'conclusion section heading' targets ONLY the heading, while 'conclusion section' includes child paragraphs."""
    locator = LocateElementTool()

    # 1. Heading only query: must disambiguate against page 1 body paragraph and pick Page 3 heading ONLY
    res_heading = locator.execute(realistic_multipage_doc, query="conclusion section heading", page_idx=0)
    assert res_heading.success is True
    assert res_heading.metadata["matched_ids"] == ["heading_3_5"]
    assert res_heading.metadata["first_page_idx"] == 3

    # 2. Section query: must locate Page 3 heading AND its contiguous body paragraphs, ignoring Page 1 body paragraph
    res_section = locator.execute(realistic_multipage_doc, query="conclusion section", page_idx=0)
    assert res_section.success is True
    matched = res_section.metadata["matched_ids"]
    assert matched == ["heading_3_5", "paragraph_3_6", "paragraph_3_7"]
    assert "paragraph_1_13" not in matched


def test_delete_section_intent_extraction(realistic_multipage_doc):
    """Verifies extract_intent_directives correctly recognizes deletion and maps section scope."""
    directive = extract_intent_directives("remove the problem statement section completly", elements=realistic_multipage_doc.pages[0].elements)
    assert directive["operation"] == "DELETE_ELEMENT"
    assert directive["target_ids"] == ["heading_0_11", "paragraph_0_12", "paragraph_0_13"]


def test_execute_delete_section_end_to_end(realistic_multipage_doc):
    """Verifies end-to-end execution of 'remove the problem statement section completly'."""
    agent = DocumentManipulationAgent()
    res = agent.execute_manipulation(
        doc=realistic_multipage_doc,
        instruction="remove the problem statement section completly",
        page_idx=0
    )
    assert res.success is True
    assert res.applied_plans[0]["operation"] == "DELETE_ELEMENT"
    assert realistic_multipage_doc.find_element("heading_0_11") is None
    assert realistic_multipage_doc.find_element("paragraph_0_12") is None
    assert realistic_multipage_doc.find_element("paragraph_0_13") is None
    # Verify PROPOSED SOLUTION was NOT deleted
    assert realistic_multipage_doc.find_element("heading_0_19") is not None


def test_execute_conclusion_heading_italic_debold_19(realistic_multipage_doc):
    """Verifies end-to-end execution of 'change the conclusion section heading as italic and remove the bold and font size as 19'."""
    agent = DocumentManipulationAgent()
    res = agent.execute_manipulation(
        doc=realistic_multipage_doc,
        instruction="change the conclusion section heading as italic and remove the bold and font size as 19",
        page_idx=0
    )
    assert res.success is True
    assert "heading_3_5" in res.target_element_ids
    assert res.page_idx == 3
    _, elem = realistic_multipage_doc.find_element("heading_3_5")
    assert elem.style.italic is True
    assert elem.style.bold is False
    assert elem.style.font_size == 19
    # Verify child paragraphs were NOT mutated since query specified 'heading'
    _, p_child = realistic_multipage_doc.find_element("paragraph_3_6")
    assert p_child.style.font_size == 12


def test_execute_conclusion_section_color_yellow(realistic_multipage_doc):
    """Verifies 'change the conclusion section color to yellow' colors BOTH the heading and the child paragraphs."""
    agent = DocumentManipulationAgent()
    res = agent.execute_manipulation(
        doc=realistic_multipage_doc,
        instruction="change the conclusion section color to yellow",
        page_idx=0
    )
    assert res.success is True
    assert "heading_3_5" in res.target_element_ids
    assert "paragraph_3_6" in res.target_element_ids
    assert "paragraph_3_7" in res.target_element_ids
    _, h_elem = realistic_multipage_doc.find_element("heading_3_5")
    _, p1_elem = realistic_multipage_doc.find_element("paragraph_3_6")
    _, p2_elem = realistic_multipage_doc.find_element("paragraph_3_7")
    assert h_elem.style.color == "#EAB308"
    assert p1_elem.style.color == "#EAB308"
    assert p2_elem.style.color == "#EAB308"


def test_insert_content_under_target_heading(realistic_multipage_doc):
    """Verifies that inserting content under a heading places it directly after the heading without concatenating."""
    from agent.tools.manipulation.insert_content_tool import InsertContentTool
    tool = InsertContentTool()
    res = tool.execute(
        realistic_multipage_doc,
        text="1. First supplementary point.\n\n2. Second supplementary point.",
        page_idx=3,
        target_id="heading_3_5"
    )
    assert res.success is True
    # Verify elements on Page 3
    page3 = realistic_multipage_doc.pages[3]
    h_idx = next(i for i, el in enumerate(page3.elements) if el.id == "heading_3_5")
    # Elements directly after heading_3_5 must be the inserted paragraphs
    assert page3.elements[h_idx].text == "CONCLUSION"
    assert "First supplementary point" in page3.elements[h_idx + 1].text
    assert "Second supplementary point" in page3.elements[h_idx + 2].text


def test_replace_text_preserves_tabs_and_colons():
    """Verifies that replacing a form field retains leading tabs and key-value colon prefix."""
    from agent.tools.manipulation.replace_text_tool import ReplaceTextTool

    p0 = DocumentPage(
        page_id=0,
        width=612.0,
        height=792.0,
        elements=[
            DocumentElement(
                id="heading_0_7",
                type="heading",
                page=0,
                bbox=[72.0, 400.0, 300.0, 420.0],
                text="\tDATE\t: 15/09/2026",
                style=ElementStyle(font_size=12, bold=True, alignment="left")
            )
        ]
    )
    doc = UnifiedDocument(document_id="test_tabs_doc", pages=[p0])
    tool = ReplaceTextTool()
    res = tool.execute(doc, target_element_id="heading_0_7", new_text="01-11-2026")
    assert res.success is True
    found = doc.find_element("heading_0_7")
    assert found is not None
    assert found[1].text.startswith("\tDATE\t:")
    assert "01-11-2026" in found[1].text


def test_ensure_multi_clause_coverage():
    """Verifies that compound instructions with multiple clauses (e.g. date, debold title, department) cover all actions."""
    from agent.manipulation_agent import DocumentManipulationAgent
    agent = DocumentManipulationAgent()

    instruction = "change the date as 01-11-2026, debold the title, and change department to AI&DS"
    initial_tasks = [
        {"target_id": "heading_0_7", "operation": "REPLACE_TEXT", "newText": "01-11-2026", "property": "text"}
    ]
    p0 = DocumentPage(
        page_id=0,
        width=612.0,
        height=792.0,
        elements=[
            DocumentElement(id="heading_0_0", type="heading", page=0, bbox=[72, 50, 500, 80], text="AGI1401 TITLE", style=ElementStyle(bold=True)),
            DocumentElement(id="heading_0_5", type="heading", page=0, bbox=[72, 200, 300, 220], text="DEPARTMENT : AI&DS - B", style=ElementStyle(bold=True)),
            DocumentElement(id="heading_0_7", type="heading", page=0, bbox=[72, 300, 300, 320], text="DATE : 15/09/2026", style=ElementStyle(bold=True)),
        ]
    )
    doc = UnifiedDocument(document_id="multi_clause_doc", pages=[p0])
    final_tasks = agent._ensure_multi_clause_coverage(instruction, initial_tasks, p0.elements, doc)
    assert len(final_tasks) >= 3
    targets = [t.get("target_id") for t in final_tasks]
    assert "heading_0_7" in targets
    # Either heading_0_0 or title target for debold
    has_title_or_debold = any(t.get("property") == "bold" or t.get("target_id") == "heading_0_0" for t in final_tasks)
    assert has_title_or_debold
    # Department replacement target
    has_dept = any(t.get("target_id") == "heading_0_5" or "department" in str(t).lower() for t in final_tasks)
    assert has_dept


def test_docx_exporter_form_fields_align_left():
    """Verifies that key-value fields with colons or tabs default to left alignment during docx export."""
    from export.docx_exporter import DocxDocumentExporter
    import docx

    p0 = DocumentPage(
        page_id=0,
        width=612.0,
        height=792.0,
        elements=[
            DocumentElement(
                id="heading_0_2",
                type="heading",
                page=0,
                bbox=[72.0, 100.0, 300.0, 120.0],
                text="NAME\t: SARAVANA PRIYAN S T",
                style=ElementStyle(font_size=12, bold=True, alignment="center")  # Falsely marked center in AST
            ),
            DocumentElement(
                id="heading_0_6",
                type="heading",
                page=0,
                bbox=[72.0, 200.0, 300.0, 220.0],
                text="DATE : 01-11-2026",
                style=ElementStyle(font_size=12, bold=True, alignment="center")  # Falsely marked center in AST
            ),
            DocumentElement(
                id="heading_0_0",
                type="heading",
                page=0,
                bbox=[72.0, 40.0, 540.0, 80.0],
                text="MAIN DOCUMENT TITLE",
                style=ElementStyle(font_size=18, bold=True, alignment="center")
            )
        ]
    )
    doc = UnifiedDocument(document_id="export_align_test", pages=[p0])
    stream = DocxDocumentExporter.export_to_stream(doc)
    wdoc = docx.Document(stream)
    # Paragraph 0: NAME form field should be LEFT despite style.alignment='center'
    assert wdoc.paragraphs[0].alignment == docx.enum.text.WD_ALIGN_PARAGRAPH.LEFT
    # Paragraph 1: DATE form field should be LEFT despite style.alignment='center'
    assert wdoc.paragraphs[1].alignment == docx.enum.text.WD_ALIGN_PARAGRAPH.LEFT
    # Paragraph 2: Real title should be CENTER
    assert wdoc.paragraphs[2].alignment == docx.enum.text.WD_ALIGN_PARAGRAPH.CENTER


