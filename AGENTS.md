# DuoDoc Agent Harness & Tool Guidelines (`AGENTS.md`)

## 1. Runtime & Model Endpoints
* **Local AI Server (Strata):** Auto-detected on `http://127.0.0.1:8080` (default for `strata-inkling` / `strata-qwen4`) or `http://127.0.0.1:8085` (override via `LLM_ENDPOINT`).
* **Recommended Launch Commands:**
  * Fast In-RAM Mode: `strata-inkling 16k --vision on --no-api-key`
  * Deep Reasoning Mode: `strata-qwen4 16k --vision on --no-api-key`
* **Backend & Frontend Logs:**
  * Backend + MongoDB + ONLYOFFICE: `./scripts/start_backend.sh`
  * Frontend Vite Dev Server: `./scripts/start_frontend.sh`

## 2. Pi-Style Harness Architecture (`src/agent/harness.py`)
* **Prefix-Cache-Aligned Prompt:**
  1. Static prefix: `HARNESS_SYSTEM_PROMPT` + `tools` JSON schemas + `format_compact_outline(doc)`.
  2. Global prefix (`HARNESS_SYSTEM_PROMPT` + `tools`) is pre-warmed on backend startup (`backend/app.py`).
  3. Per-document prefix (`+ compact outline`) is pre-warmed when a document opens in Understanding View (`POST /api/intelligence/prefill/{doc_id}`).
* **Retry & Timeout Policy:**
  * Streaming completions allow up to `240s` per turn (accommodating `Qwen4-35B-A3B` SSD expert paging) with automatic retry on transient connection/timeout errors before any tokens are emitted.

## 3. Registered AST & Visual Tools (`src/agent/tools/`)
| Tool | Purpose | Context Optimization |
| :--- | :--- | :--- |
| `get_document_outline` | Document TOC (headings, figures, tables) | Compact 1-line-per-anchor format (`max_items=40` in prefix) |
| `search_document` | Keyword/phrase search across AST | Conversational stopword filtering + 150-char snippets |
| `read_section` | Read heading + contiguous paragraphs | Paginated via `offset` & `limit` (default 8) |
| `inspect_table` | Structured table extraction | Compact Markdown table output |
| `inspect_visual_region` | Crop & inspect figure/diagram/bbox | Attaches JPEG crop only when server `/health` reports `images: true` |
| `show_grounding_traces` | Emit 1 or more UI evidence cards + canvas highlights | Deduplicates overlapping same-page image/caption pairs (`>=70%` overlap) |
