"""
Pi-Style Autonomous Document Manipulation Harness.

Inherits Strata auto-detection, KV-prefix caching, and streaming/retry logic from
DocumentAgentHarness, running a true LLM-driven tool-calling loop over the
unified inspection + atomic manipulation tool registry.
"""

import json
import time
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, Any, List, Optional, Generator

from schema import UnifiedDocument
from agent.base import ToolResult
from agent.harness import DocumentAgentHarness
from agent.registry import DocumentToolRegistry, get_manipulation_tool_registry
from agent.tools.outline_tool import format_compact_outline

logger = logging.getLogger("ManipulationHarness")

READ_ONLY_TOOLS = frozenset({
    "get_document_outline",
    "search_document",
    "read_section",
    "inspect_page",
    "inspect_table",
    "locate_element",
})

MANIPULATION_SYSTEM_PROMPT = (
    "You are a Multimodal Document Manipulation Agent.\n"
    "You have inspection tools (`get_document_outline`, `inspect_page`, `search_document`, `read_section`, `locate_element`) "
    "and edit tools (`apply_style`, `replace_text`, `find_and_replace`, `clear_formatting`, `insert_content`, "
    "`delete_element`, `format_list`, `set_block_type`, `edit_table_cell`, `verify_mutation`).\n\n"
    "RULES:\n"
    "1. First locate the exact target element_id(s) across the document using the outline, `search_document`, or `inspect_page`.\n"
    "2. Execute the minimal, accurate edit tool(s) (`apply_style`, `replace_text`, `find_and_replace`, `clear_formatting`, etc.).\n"
    "3. For styling only a specific word/phrase inside a paragraph, pass `target_text` to `apply_style`.\n"
    "4. Do NOT repeat the same search/read call. If a requested phrase is paraphrased or not found verbatim after 1-2 searches, apply edits for all matched targets and clearly state what could not be matched.\n"
    "5. After edits succeed (or if no further edits apply), reply with a concise 1-2 sentence summary."
)


class ManipulationAgentHarness(DocumentAgentHarness):
    """Pi-style LLM tool-calling harness for verified document manipulation."""

    def __init__(self, registry: Optional[DocumentToolRegistry] = None, endpoint: Optional[str] = None):
        super().__init__(registry=registry or get_manipulation_tool_registry(), endpoint=endpoint)

    def build_static_system_message(self, doc: UnifiedDocument) -> Dict[str, str]:
        outline = format_compact_outline(doc)
        return {
            "role": "system",
            "content": f"{MANIPULATION_SYSTEM_PROMPT}\n\n--- DOCUMENT OUTLINE ---\n{outline}"
        }

    def stream_manipulation(
        self,
        doc: UnifiedDocument,
        instruction: str,
        page_idx: int = 0,
        target_id: Optional[str] = None,
        target_text: Optional[str] = None,
        max_iterations: int = 25
    ) -> Generator[Dict[str, Any], None, None]:
        """Executes the Pi-style manipulation tool-calling loop and yields SSE events."""
        start_time = time.perf_counter()
        avail, model_id, supports_images = self._get_server_caps()

        if not avail:
            err_msg = (
                "Strata AI server is not active on port 8080/8085. "
                "Please start it with: strata-inkling --vision on --no-api-key (or strata-qwen4 --no-api-key)"
            )
            yield {"type": "error", "error": err_msg}
            return

        tools = self.registry.get_all_schemas()
        messages: List[Dict[str, Any]] = [self.build_static_system_message(doc)]

        focus_hint = ""
        if target_id or target_text:
            focus_hint = f"\n[User Selected Context: page={page_idx + 1}, element_id={target_id}, text={target_text!r}]"
        messages.append({
            "role": "user",
            "content": f"Active Page: {page_idx + 1}{focus_hint}\nInstruction: {instruction}"
        })

        applied_plans: List[Dict[str, Any]] = []
        affected_ids: List[str] = []
        all_thoughts: List[str] = []
        final_answer = ""
        seen_read_calls: set = set()
        duplicate_hits = 0

        for iteration in range(max_iterations):
            turn_content = ""
            turn_calls: List[Dict[str, Any]] = []

            try:
                for ev in self._stream_completion(model_id, messages, tools):
                    if ev["type"] == "thought_delta":
                        all_thoughts.append(ev["delta"])
                        yield ev
                    elif ev["type"] == "content_delta":
                        yield {"type": "answer_delta", "delta": ev["delta"]}
                    elif ev["type"] == "turn_complete":
                        turn_content = ev["content"]
                        turn_calls = ev["tool_calls"]
            except Exception as ex:
                logger.error(f"Manipulation harness error on iteration {iteration + 1}: {ex}")
                yield {"type": "error", "error": f"Manipulation inference failed: {ex}"}
                return

            if not turn_calls:
                final_answer = turn_content
                break

            messages.append({
                "role": "assistant",
                "content": turn_content or None,
                "tool_calls": turn_calls
            })

            parsed_calls: List[tuple] = []
            for tc in turn_calls:
                fn_name = tc["function"]["name"]
                raw_args = tc["function"]["arguments"] or "{}"
                try:
                    fn_args = json.loads(raw_args)
                    if not isinstance(fn_args, dict):
                        fn_args = {}
                except Exception:
                    fn_args = {}
                parsed_calls.append((tc, fn_name, fn_args))
                yield {"type": "tool_call", "tool": fn_name, "args": fn_args}

            # Run read-only tool batches concurrently; keep mutating calls sequential
            can_parallel = (
                len(parsed_calls) > 1
                and all(fn_name in READ_ONLY_TOOLS for _, fn_name, _ in parsed_calls)
            )
            results_map: Dict[int, ToolResult] = {}
            to_run: List[tuple] = []

            for idx, (tc, fn_name, fn_args) in enumerate(parsed_calls):
                sig = (fn_name, json.dumps(fn_args, sort_keys=True))
                if fn_name in READ_ONLY_TOOLS and sig in seen_read_calls:
                    duplicate_hits += 1
                    results_map[idx] = ToolResult(
                        success=True,
                        output="Already executed with identical arguments. Use the previous result or proceed to edit/answer.",
                        message="Duplicate call skipped."
                    )
                else:
                    if fn_name in READ_ONLY_TOOLS:
                        seen_read_calls.add(sig)
                    to_run.append((idx, fn_name, fn_args))

            if can_parallel and len(to_run) > 1:
                with ThreadPoolExecutor(max_workers=min(4, len(to_run))) as pool:
                    futures = {
                        idx: pool.submit(self.registry.execute_tool, fn_name, doc=doc, **fn_args)
                        for idx, fn_name, fn_args in to_run
                    }
                    for idx, fut in futures.items():
                        results_map[idx] = fut.result()
            else:
                for idx, fn_name, fn_args in to_run:
                    results_map[idx] = self.registry.execute_tool(fn_name, doc=doc, **fn_args)

            for idx, (tc, fn_name, fn_args) in enumerate(parsed_calls):
                tool_res = results_map[idx]
                yield {
                    "type": "tool_result",
                    "tool": fn_name,
                    "success": tool_res.success,
                    "summary": tool_res.message,
                    "output": str(tool_res.output)[:1000]
                }

                meta = tool_res.metadata or {}
                if tool_res.success:
                    for plan in meta.get("applied_plans") or []:
                        applied_plans.append(plan)
                    for aid in meta.get("affected_ids") or []:
                        if aid not in affected_ids:
                            affected_ids.append(aid)

                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": str(tool_res.output)
                })

                cropped_img = meta.get("cropped_image")
                if supports_images and cropped_img is not None:
                    import base64
                    from io import BytesIO
                    buf = BytesIO()
                    cropped_img.convert("RGB").save(buf, format="JPEG", quality=85)
                    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
                    messages.append({
                        "role": "user",
                        "content": [
                            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                            {"type": "text", "text": f"[Visual view from {fn_name}]"}
                        ]
                    })

            if duplicate_hits >= 3:
                logger.info("Breaking manipulation loop after repeated duplicate read calls.")
                break

        if not final_answer.strip() and (applied_plans or iteration > 0):
            try:
                summary_prompt = (
                    "Summarize the applied document changes in 1-2 concise sentences."
                    if applied_plans
                    else "Provide a concise 1-2 sentence response summarizing what you found and any part of the instruction that could not be matched."
                )
                messages.append({"role": "user", "content": summary_prompt})
                for ev in self._stream_completion(model_id, messages, tools=None):
                    if ev["type"] == "thought_delta":
                        all_thoughts.append(ev["delta"])
                        yield ev
                    elif ev["type"] == "content_delta":
                        yield {"type": "answer_delta", "delta": ev["delta"]}
                    elif ev["type"] == "turn_complete":
                        final_answer = ev["content"]
            except Exception as ex:
                logger.debug(f"Final summary turn skipped: {ex}")

        latency = (time.perf_counter() - start_time) * 1000.0
        has_mutations = len(applied_plans) > 0
        primary_plan = applied_plans[0] if has_mutations else {}
        primary_tid = primary_plan.get("target_id") or (affected_ids[0] if affected_ids else None)
        primary_op = primary_plan.get("operation") if has_mutations else "CHAT"
        primary_prop = primary_plan.get("property") if has_mutations else None
        primary_val = primary_plan.get("value") if has_mutations else None
        clean_answer = final_answer.strip()
        if not clean_answer and not applied_plans:
            clean_answer = "Stopped before completing edits. Try refining your instruction or steering to a specific section."

        yield {
            "type": "done",
            "result": {
                "success": has_mutations or bool(clean_answer),
                "has_mutations": has_mutations,
                "target_element_id": primary_tid,
                "target_element_ids": affected_ids or ([primary_tid] if primary_tid else []),
                "target_text": primary_plan.get("target_text") or (target_text if has_mutations else None),
                "operation": primary_op,
                "property": primary_prop,
                "value": primary_val,
                "updates": primary_plan.get("updates") or {},
                "applied_plans": applied_plans,
                "confidence": 0.95 if has_mutations else (1.0 if clean_answer else 0.0),
                "decision": "EXECUTE" if has_mutations else ("CHAT" if clean_answer else "ABSTAIN"),
                "reasoning": clean_answer or "".join(all_thoughts).strip() or "Completed.",
                "latency_ms": round(latency, 2),
                "engine": f"Pi-Style Manipulation Harness ({model_id})",
                "verification": {"verified": has_mutations}
            }
        }
