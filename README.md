# DuoDoc — Autonomous Document Understanding & Manipulation System

**DuoDoc** is a local-first, multimodal AI workspace for **deep document understanding** and **verified document manipulation**. It pairs a unified structural Document AST (`UnifiedDocument`) with visual page/region rendering and a Pi-style OpenAI tool-calling agent harness powered by local LLMs (**Strata**).

---

## Key Capabilities

### 1. Document Understanding (`UnderstandingView`)
- **Dual-Representation Reasoning:** Combines parsed structural AST nodes (`heading`, `paragraph`, `table_row`, `list_item`, `image` with bounding boxes and typography) with live visual inspection (`inspect_page`, `inspect_visual_region`).
- **Pi-Style ReAct Agent (`src/agent/harness.py`):**
  - Prefix-cache-aligned system prompt with compact document outline pre-warming (`POST /api/intelligence/prefill/{doc_id}`).
  - Chronological, unboxed Antigravity-style `Thinking` + tool execution timeline with auto-collapsing step details.
- **Visual Grounding Traces (`show_grounding_traces`):** Emits interactive evidence cards linking answers directly to page crops, bounding boxes, and AST nodes on the document canvas.

### 2. Document Manipulation (`ManipulationView`)
- **Pi-Style Manipulation Harness (`src/agent/manipulation_harness.py`):**
  - Multi-turn `tools` + `tool_calls` execution with duplicate-call loop guards and concurrent read-only tool execution (`ThreadPoolExecutor`).
  - **Stop & Steer Controls:** Cancel an active run or steer the agent mid-execution with an updated instruction.
- **Multiple Editor Engines:**
  - **TipTap Live** (`tiptap` branch default): Zero-Docker rich-text editor (`frontend/src/components/TipTapDocumentEditor.jsx`) with 1:1 `UnifiedDocument` `element_id` parity, live substring selection, and instant AST sync.
  - **Classic Canvas:** LibreOffice + PyMuPDF page-accurate raster preview with spotlight change highlighting.
  - **ONLYOFFICE Native:** Optional Docker-based ONLYOFFICE Document Server (`port 9000`) via OneScript Bridge.
- **Invertible State Execution:** Atomic `DocumentStateExecutor` snapshots with Undo/Redo and `.docx` export.

---

## Registered Agent Tools

| Category | Tools |
| :--- | :--- |
| **Inspection & Grounding** | `get_document_outline`, `search_document` (morphological stemming + match-centered snippets), `read_section`, `inspect_page`, `inspect_table`, `inspect_visual_region`, `locate_elements`, `show_grounding_traces` |
| **Manipulation & Layout** | `apply_style` (supports `target_text` substring styling, `subscript`, `superscript`, `indent_first_line`, colors, alignment), `replace_text`, `find_and_replace`, `clear_formatting`, `insert_content`, `delete_element`, `format_list`, `set_block_type`, `edit_table_cell`, `inspect_geometry`, `compensate_reflow`, `verify_mutation` |

---

## Project Structure

```text
├── backend/
│   ├── app.py                   # FastAPI server + global prefix pre-warming
│   ├── routes/                  # Upload, intelligence, streaming, manipulation & export routes
│   └── static/plugins/          # ONLYOFFICE OneScript Bridge plugin
├── src/
│   ├── schema.py                # UnifiedDocument, DocumentPage, DocumentElement AST models
│   ├── parser/                  # LibreOffice + PyMuPDF + python-docx dual parser
│   ├── agent/
│   │   ├── harness.py           # Pi-style Understanding Agent Harness
│   │   ├── manipulation_harness.py  # Pi-style Manipulation Agent Harness
│   │   ├── registry.py          # Understanding & Manipulation tool registries
│   │   └── tools/               # Inspection & atomic manipulation tools
│   └── execution/               # DocumentStateExecutor, safety validator & undo/redo
├── frontend/
│   └── src/
│       ├── views/               # UnderstandingView, ManipulationView, LibraryView
│       └── components/          # TipTapDocumentEditor, ScrollableDocumentViewer, OnlyOfficeDocumentViewer
├── scripts/
│   ├── start_backend.sh         # Starts MongoDB, ONLYOFFICE (optional), and FastAPI (port 8000)
│   └── start_frontend.sh        # Starts React Vite dev server (port 5173)
└── tests/                       # Pytest suite for agent, manipulation & execution
```

---

## Quick Start

### 1. Start the Local AI Server (Strata)
Auto-detected on `http://127.0.0.1:8080` (or override via `LLM_ENDPOINT`):
```bash
# Fast In-RAM Mode
strata-inkling 16k --vision on --no-api-key

# Or Deep Reasoning Mode
strata-qwen4 16k --vision on --no-api-key
```

### 2. Start Backend & Frontend (Separate Terminals for Live Logs)
```bash
# Terminal 1: MongoDB + FastAPI Backend (http://localhost:8000)
./scripts/start_backend.sh

# Terminal 2: React Vite Frontend (http://localhost:5173)
./scripts/start_frontend.sh
```
*(Or run `./start.sh` to launch all services together.)*

---

## Verification & Testing

```bash
# Run backend unit & integration tests
PYTHONPATH=.:src .venv/bin/pytest tests/test_agent.py tests/test_manipulation_agent.py tests/test_execution.py

# Build production frontend bundle
cd frontend && npm run build
```
