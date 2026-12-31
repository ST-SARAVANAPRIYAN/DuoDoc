"""
Pi-Style Autonomous Document Agent Harness.

Runs a true LLM-driven tool-calling ReAct loop (OpenAI `tools` + `tool_calls`)
with a byte-for-byte static prefix (System Prompt + Tool Schemas + Compact Outline)
so early KV-cache prefill hits on every tool step and follow-up turn.
"""

import json
import time
import logging
import urllib.request
from typing import Dict, Any, List, Optional, Generator, Tuple

from schema import UnifiedDocument
from agent.registry import DocumentToolRegistry, get_default_tool_registry
from agent.tools.outline_tool import format_compact_outline

logger = logging.getLogger("DocumentHarness")

HARNESS_SYSTEM_PROMPT = (
    "You are a Multimodal Document Intelligence Agent.\n"
    "Tools: `get_document_outline`, `inspect_page`, `search_document`, `read_section` (offset/limit), "
    "`inspect_table`, `inspect_visual_region`, `show_grounding_traces`.\n\n"
    "RULES:\n"
    "1. Check the Document Outline below. Use `inspect_page(page)` for overall summaries or page-wide questions; "
    "use targeted tools (`search_document`, `read_section`, `inspect_table`, `inspect_visual_region`) for specific queries.\n"
    "2. Before your final answer, call `show_grounding_traces` with ALL key `element_id`s (or `page_N` for full pages) "
    "you inspected.\n"
    "3. Ground every number/fact in tool outputs or visual crops. If a target does not exist in the document, say so without calling `show_grounding_traces`.\n"
    "4. Reply concisely in Markdown. End with: Grounded: [element_id]"
)


class DocumentAgentHarness:
    """Pi-style LLM tool-calling harness with prefix-cache-aligned prefill."""

    def __init__(
        self,
        registry: Optional[DocumentToolRegistry] = None,
        endpoint: Optional[str] = None
    ):
        import os
        self.registry = registry or get_default_tool_registry()
        self.endpoint = endpoint or os.getenv("LLM_ENDPOINT", "http://127.0.0.1:8080/v1/chat/completions")

    def _get_server_caps(self) -> Tuple[bool, str, bool]:
        """Returns (available, model_id, supports_images) from /health on port 8080 or 8085."""
        import os
        candidates = [os.getenv("LLM_ENDPOINT")] if os.getenv("LLM_ENDPOINT") else [
            "http://127.0.0.1:8080/v1/chat/completions",
            "http://127.0.0.1:8085/v1/chat/completions",
        ]
        for ep in candidates:
            try:
                health_url = ep.replace("/v1/chat/completions", "/health")
                req = urllib.request.Request(health_url, headers={"User-Agent": "DocumentHarness"})
                with urllib.request.urlopen(req, timeout=1.0) as resp:
                    if resp.status == 200:
                        self.endpoint = ep
                        data = json.loads(resp.read().decode("utf-8"))
                        return (
                            True,
                            str(data.get("model") or "inkling-2-mini-sq-10"),
                            bool(data.get("images", True))
                        )
            except Exception:
                continue
        return False, "inkling-2-mini-sq-10", False

    def build_static_system_message(self, doc: UnifiedDocument) -> Dict[str, str]:
        """
        Builds the deterministic static system message (System Prompt + Compact Outline)
        kept byte-identical between prefill and live turns for KV-cache hits.
        """
        outline = format_compact_outline(doc)
        return {
            "role": "system",
            "content": f"{HARNESS_SYSTEM_PROMPT}\n\n--- DOCUMENT OUTLINE ---\n{outline}"
        }

    def prefill_global_prefix(self) -> bool:
        """
        Warms up Strata's KV prefix cache on backend startup with the static
        system prompt and tool schemas before any document is even opened.
        """
        avail, model_id, _ = self._get_server_caps()
        if not avail:
            return False

        payload = {
            "model": model_id,
            "messages": [{"role": "system", "content": HARNESS_SYSTEM_PROMPT}],
            "tools": self.registry.get_all_schemas(),
            "temperature": 0.0,
            "max_tokens": 1,
            "stream": False
        }
        try:
            req = urllib.request.Request(
                self.endpoint,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=60.0) as resp:
                return resp.status == 200
        except Exception as ex:
            logger.debug(f"Global prefix prefill skipped: {ex}")
            return False

    def prefill_document(self, doc: UnifiedDocument) -> bool:
        """
        Warms up the LLM server's KV prefix cache with the static system prompt,
        tool schemas, and compact document outline.
        """
        avail, model_id, _ = self._get_server_caps()
        if not avail:
            return False

        payload = {
            "model": model_id,
            "messages": [self.build_static_system_message(doc)],
            "tools": self.registry.get_all_schemas(),
            "temperature": 0.0,
            "max_tokens": 1,
            "stream": False
        }
        try:
            req = urllib.request.Request(
                self.endpoint,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=60.0) as resp:
                return resp.status == 200
        except Exception as ex:
            logger.debug(f"Harness prefill skipped/failed: {ex}")
            return False

    def _stream_completion(
        self,
        model_id: str,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        max_retries: int = 2
    ) -> Generator[Dict[str, Any], None, None]:
        """Streams one chat completion turn with automatic retry on transient connection/timeout errors."""
        payload: Dict[str, Any] = {
            "model": model_id,
            "messages": messages,
            "temperature": 0.15,
            "max_tokens": 1024,
            "stream": True
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        last_err = None
        for attempt in range(max_retries):
            content_parts: List[str] = []
            thought_parts: List[str] = []
            tool_calls_acc: Dict[int, Dict[str, Any]] = {}
            req = urllib.request.Request(
                self.endpoint,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"}
            )
            try:
                with urllib.request.urlopen(req, timeout=240.0) as resp:
                    for raw_line in resp:
                        line = raw_line.decode("utf-8").strip()
                        if not line or not line.startswith("data: "):
                            continue
                        data_str = line[6:].strip()
                        if data_str == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data_str)
                        except Exception:
                            continue

                        choice = (chunk.get("choices") or [{}])[0]
                        delta = choice.get("delta") or {}

                        r_tok = delta.get("reasoning_content")
                        if r_tok:
                            thought_parts.append(r_tok)
                            yield {"type": "thought_delta", "delta": r_tok}

                        c_tok = delta.get("content")
                        if c_tok:
                            content_parts.append(c_tok)
                            joined_so_far = "".join(content_parts)
                            if "<|message_model|>" not in joined_so_far and "<|content_invoke_tool_json|>" not in joined_so_far:
                                yield {"type": "content_delta", "delta": c_tok}

                        for tc in delta.get("tool_calls") or []:
                            idx = int(tc.get("index", 0))
                            entry = tool_calls_acc.setdefault(idx, {
                                "id": tc.get("id") or f"call_{idx}",
                                "type": "function",
                                "function": {"name": "", "arguments": ""}
                            })
                            if tc.get("id"):
                                entry["id"] = tc["id"]
                            fn = tc.get("function") or {}
                            if fn.get("name"):
                                entry["function"]["name"] += fn["name"]
                            if fn.get("arguments"):
                                entry["function"]["arguments"] += fn["arguments"]

                ordered_calls = [tool_calls_acc[k] for k in sorted(tool_calls_acc.keys())]
                full_content = "".join(content_parts)

                # Fallback parser for raw Strata/Qwen tool-call tags emitted inside content
                if not ordered_calls and "<|content_invoke_tool_json|>" in full_content:
                    import re as _re
                    tag_matches = _re.findall(
                        r"(?:<\|message_model\|>\s*([A-Za-z0-9_]+)\s*)?<\|content_invoke_tool_json\|>\s*(\{.*?\})(?=\s*(?:<\||$))",
                        full_content,
                        flags=_re.DOTALL,
                    )
                    for m_idx, (hint_name, json_blob) in enumerate(tag_matches):
                        try:
                            parsed = json.loads(json_blob)
                            fn_name = parsed.get("name") or hint_name
                            fn_args = parsed.get("args") if isinstance(parsed.get("args"), dict) else parsed.get("arguments")
                            if isinstance(fn_args, str):
                                fn_args = json.loads(fn_args)
                            if fn_name:
                                ordered_calls.append({
                                    "id": f"call_fallback_{m_idx}",
                                    "type": "function",
                                    "function": {
                                        "name": fn_name,
                                        "arguments": json.dumps(fn_args if isinstance(fn_args, dict) else {}),
                                    },
                                })
                        except Exception:
                            continue
                    if ordered_calls:
                        full_content = _re.sub(
                            r"(?:<\|message_model\|>.*?<\|content_invoke_tool_json\|>\s*\{.*?\})",
                            "",
                            full_content,
                            flags=_re.DOTALL,
                        ).strip()

                yield {
                    "type": "turn_complete",
                    "content": full_content,
                    "thought": "".join(thought_parts),
                    "tool_calls": ordered_calls
                }
                return
            except Exception as ex:
                last_err = ex
                if content_parts or thought_parts or attempt + 1 >= max_retries:
                    raise
                logger.warning(f"Transient stream error (attempt {attempt + 1}/{max_retries}): {ex}. Retrying...")
                time.sleep(0.8)

        if last_err:
            raise last_err

    def stream_execution(
        self,
        doc: UnifiedDocument,
        query: str,
        target_page_idx: int = 0,
        scope_mode: str = "whole_doc",
        region_bbox: Optional[List[float]] = None,
        max_iterations: int = 5
    ) -> Generator[Dict[str, Any], None, None]:
        """Executes the Pi-style autonomous tool-calling loop and streams SSE events."""
        start_time = time.perf_counter()
        avail, model_id, supports_images = self._get_server_caps()

        if not avail:
            latency = (time.perf_counter() - start_time) * 1000.0
            msg = "Local Strata AI server is offline on port 8080/8085. Start it with: strata-inkling --vision on --no-api-key (or strata-qwen4 --no-api-key)"
            yield {"type": "answer_delta", "delta": msg}
            yield {
                "type": "done",
                "result": {
                    "answer": msg,
                    "grounded_element_id": None,
                    "grounded_bbox": None,
                    "page_idx": target_page_idx,
                    "confidence": 0.0,
                    "reasoning": msg,
                    "citation_label": "Server Offline",
                    "latency_ms": round(latency, 2),
                    "engine": f"Pi-Style Document Harness ({model_id})"
                }
            }
            return

        tools = self.registry.get_all_schemas()
        messages: List[Dict[str, Any]] = [self.build_static_system_message(doc)]

        user_prompt = query
        if scope_mode == "selected_region" and region_bbox:
            user_prompt = (
                f"[User selected region on Page {target_page_idx + 1}, bbox={region_bbox}]\n"
                f"Question: {query}"
            )
        messages.append({"role": "user", "content": user_prompt})

        active_page_idx = target_page_idx
        active_grounded_id: Optional[str] = None
        active_evidence_bbox: Optional[List[float]] = region_bbox
        collected_traces: List[Dict[str, Any]] = []
        inspected_anchors: List[Dict[str, Any]] = []
        all_thoughts: List[str] = []
        logged_steps: List[Dict[str, Any]] = []
        final_answer = ""

        for iteration in range(max_iterations):
            turn_content = ""
            turn_calls: List[Dict[str, Any]] = []

            try:
                for ev in self._stream_completion(model_id, messages, tools):
                    if ev["type"] == "thought_delta":
                        all_thoughts.append(ev["delta"])
                        yield ev
                    elif ev["type"] == "content_delta":
                        # Stream content live; if model ends up calling tools, this is brief preamble
                        yield {"type": "answer_delta", "delta": ev["delta"]}
                    elif ev["type"] == "turn_complete":
                        turn_content = ev["content"]
                        turn_calls = ev["tool_calls"]
            except Exception as ex:
                logger.error(f"Harness inference error on iteration {iteration + 1}: {ex}")
                err_msg = f"Inference error: {ex}"
                yield {"type": "answer_delta", "delta": err_msg}
                final_answer = err_msg
                break

            if not turn_calls:
                final_answer = turn_content
                break

            # Record assistant tool call turn
            messages.append({
                "role": "assistant",
                "content": turn_content or None,
                "tool_calls": turn_calls
            })

            for tc in turn_calls:
                fn_name = tc["function"]["name"]
                raw_args = tc["function"]["arguments"] or "{}"
                try:
                    fn_args = json.loads(raw_args)
                    if not isinstance(fn_args, dict):
                        fn_args = {}
                except Exception:
                    fn_args = {}

                yield {"type": "tool_call", "tool": fn_name, "args": fn_args}
                tool_res = self.registry.execute_tool(fn_name, doc=doc, **fn_args)
                logged_steps.append({
                    "iteration": iteration + 1,
                    "tool": fn_name,
                    "args": fn_args,
                    "success": tool_res.success,
                    "summary": tool_res.message,
                    "output_preview": str(tool_res.output)[:400],
                })
                yield {
                    "type": "tool_result",
                    "tool": fn_name,
                    "success": tool_res.success,
                    "summary": tool_res.message,
                    "output": str(tool_res.output)[:1200]
                }

                # Track best grounding metadata from tool observations
                meta = tool_res.metadata or {}
                if meta.get("grounding_traces"):
                    for tr in meta["grounding_traces"]:
                        if not any(existing["element_id"] == tr["element_id"] for existing in collected_traces):
                            collected_traces.append(tr)
                if meta.get("page") is not None:
                    active_page_idx = max(0, int(meta["page"]) - 1)
                elif meta.get("page_idx") is not None:
                    active_page_idx = int(meta["page_idx"])

                gid = (
                    meta.get("primary_grounded_element_id")
                    or meta.get("heading_id")
                    or meta.get("element_id")
                )
                if not gid and meta.get("top_matches"):
                    m0 = meta["top_matches"][0]
                    gid = m0.get("element_id")
                    active_page_idx = max(0, int(m0.get("page", active_page_idx + 1)) - 1)
                    active_evidence_bbox = m0.get("bbox") or active_evidence_bbox
                if gid:
                    active_grounded_id = gid

                bbox = meta.get("composite_bbox") or meta.get("bbox")
                if bbox:
                    active_evidence_bbox = bbox

                if fn_name in ("inspect_visual_region", "inspect_table", "read_section") and gid:
                    if not any(a["element_id"] == gid for a in inspected_anchors):
                        inspected_anchors.append({
                            "element_id": gid,
                            "page": active_page_idx + 1,
                            "reason": tool_res.message or f"Inspected via {fn_name}"
                        })

                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": str(tool_res.output)
                })

                # Attach cropped visual image if vision is enabled on the server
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
                            {"type": "text", "text": f"[Visual crop from {fn_name}]"}
                        ]
                    })

        # Guarantee a written final answer if the loop exhausted max_iterations on a tool call
        if not final_answer.strip():
            try:
                messages.append({
                    "role": "user",
                    "content": "Now provide your final Markdown answer based strictly on the tool observations above."
                })
                for ev in self._stream_completion(model_id, messages, tools=None):
                    if ev["type"] == "thought_delta":
                        all_thoughts.append(ev["delta"])
                        yield ev
                    elif ev["type"] == "content_delta":
                        yield {"type": "answer_delta", "delta": ev["delta"]}
                    elif ev["type"] == "turn_complete":
                        final_answer = ev["content"]
            except Exception as ex:
                logger.error(f"Final synthesis turn error: {ex}")

        from models.vlm_engine import QwopusVLMClient
        if not collected_traces and inspected_anchors:
            from agent.tools.grounding_trace_tool import ShowGroundingTracesTool
            auto_res = ShowGroundingTracesTool().execute(doc, traces=inspected_anchors)
            if auto_res.success and auto_res.metadata.get("grounding_traces"):
                collected_traces = auto_res.metadata["grounding_traces"]

        page_elems = doc.pages[active_page_idx].elements if 0 <= active_page_idx < len(doc.pages) else []
        clean_answer, parsed_gid = QwopusVLMClient._parse_answer_and_grounding(final_answer, page_elems)
        if parsed_gid:
            active_grounded_id = parsed_gid
            for el in page_elems:
                if el.id == parsed_gid:
                    active_evidence_bbox = el.metadata.get("composite_bbox") or el.bbox
                    break

        citation_label = f"Page {active_page_idx + 1}"
        if active_grounded_id:
            citation_label += f", Block #{active_grounded_id}"

        latency = (time.perf_counter() - start_time) * 1000.0
        from agent.trace_logger import log_agent_trace
        log_agent_trace(
            mode="understanding",
            document_id=doc.document_id,
            model_id=model_id,
            prompt=query,
            thoughts="".join(all_thoughts).strip(),
            steps=logged_steps,
            final_answer=clean_answer or final_answer,
            latency_ms=latency,
            extra={"traces_count": len(collected_traces)},
        )
        yield {
            "type": "done",
            "result": {
                "answer": clean_answer or final_answer,
                "grounded_element_id": active_grounded_id,
                "grounded_bbox": active_evidence_bbox,
                "grounding_traces": collected_traces,
                "page_idx": active_page_idx,
                "confidence": 0.94 if active_grounded_id else 0.85,
                "reasoning": "".join(all_thoughts).strip() or "Synthesized via Pi-style autonomous tool harness.",
                "citation_label": citation_label,
                "latency_ms": round(latency, 2),
                "engine": f"Pi-Style Document Harness ({model_id})"
            }
        }
