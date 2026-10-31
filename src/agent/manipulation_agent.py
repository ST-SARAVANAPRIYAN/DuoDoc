"""
Autonomous Document Manipulation Agent (Option B)
Implements task decomposition, atomic manipulation tool execution,
closed-loop self-verification, and compensatory reflow under constraint preservation.
"""

import re
import time
import logging
from typing import Dict, Any, List, Optional, Generator, Tuple
from dataclasses import dataclass, field

from schema import UnifiedDocument, DocumentElement
from agent.base import ToolResult
from agent.registry import DocumentToolRegistry, get_manipulation_tool_registry
from formatting import extract_intent_directives

try:
    from session_store import get_qwopus_client_instance, get_vlm_engine_instance
except ImportError:
    try:
        from backend.session_store import get_qwopus_client_instance, get_vlm_engine_instance
    except ImportError:
        def get_qwopus_client_instance():
            return None
        def get_vlm_engine_instance():
            return None

logger = logging.getLogger("DocumentManipulationAgent")


@dataclass
class AgentStep:
    """Represents a single cognitive step in the agent's execution trace."""
    step_idx: int
    thought: str
    tool_name: str
    tool_args: Dict[str, Any]
    observation: str
    success: bool
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "step_idx": self.step_idx,
            "thought": self.thought,
            "tool_name": self.tool_name,
            "tool_args": self.tool_args,
            "observation": self.observation,
            "success": self.success,
            "metadata": self.metadata
        }


@dataclass
class ManipulationAgentResult:
    """Final result returned by DocumentManipulationAgent."""
    success: bool
    document_id: str
    page_idx: int
    target_element_ids: List[str]
    applied_plans: List[Dict[str, Any]]
    updates: Dict[str, Any]
    agent_trace: List[Dict[str, Any]]
    verification: Dict[str, Any]
    latency_ms: float
    mutated_document: Optional[UnifiedDocument] = None
    re_rendered_image_url: Optional[str] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "document_id": self.document_id,
            "page_idx": self.page_idx,
            "target_element_ids": self.target_element_ids,
            "applied_plans": self.applied_plans,
            "updates": self.updates,
            "agent_trace": self.agent_trace,
            "verification": self.verification,
            "latency_ms": self.latency_ms,
            "re_rendered_image_url": self.re_rendered_image_url,
            "error": self.error
        }


class DocumentManipulationAgent:
    """
    Autonomous Document Manipulation Agent featuring:
    1. Multi-clause Task Decomposition
    2. Atomic Tool Execution (locate, style, replace, geometry, reflow)
    3. Closed-Loop Dual-Representation Self-Verification
    4. Automatic Rollback on Uncorrectable Violations
    """

    def __init__(self, registry: Optional[DocumentToolRegistry] = None):
        self.registry = registry or get_manipulation_tool_registry()

    def decompose_instruction(
        self,
        doc: UnifiedDocument,
        instruction: str,
        page_idx: int = 0,
        target_id: Optional[str] = None,
        target_text: Optional[str] = None,
        properties: Optional[Dict[str, Any]] = None,
        engine: str = "deterministic"
    ) -> List[Dict[str, Any]]:
        """
        Decomposes a user natural language directive into an ordered plan of sub-tasks.
        Supports Qwopus 3.5 9B cognitive model or deterministic AST grounding.
        """
        page = doc.pages[page_idx] if 0 <= page_idx < len(doc.pages) else doc.pages[0]
        elements = page.elements if page else []

        # If explicit target_id and properties are provided (e.g. from toolbar or direct selection)
        if target_id and properties:
            return [{
                "task_id": "task_1",
                "intent": f"Directly format element '{target_id}' with specified properties.",
                "target_query": target_id,
                "target_ids": [target_id],
                "target_text": target_text,
                "operation": "SET_STYLE",
                "updates": properties
            }]

        if engine in ("qwopus-9b", "qwopus"):
            qwopus = get_qwopus_client_instance()
            if not qwopus or not qwopus.is_available():
                raise RuntimeError(
                    "Qwopus 3.5 9B server is not active on port 8085. "
                    "Please start it with: ./scripts/start_qwopus_server.sh"
                )
            page_img = page.get_image() if hasattr(page, "get_image") and callable(page.get_image) else None
            if not page_img:
                from PIL import Image
                page_img = Image.new("RGB", (int(page.width or 612), int(page.height or 792)), color=(255, 255, 255))

            model_plan = qwopus.plan_manipulation(image=page_img, elements=elements, instruction=instruction)
            if "tasks" in model_plan and isinstance(model_plan["tasks"], list) and len(model_plan["tasks"]) > 0:
                subtasks = []
                for idx, t in enumerate(model_plan["tasks"]):
                    t_id_raw = t.get("target_id")
                    clean_t_id = re.sub(r"[\[\]\"']", "", str(t_id_raw)).strip() if t_id_raw else None
                    if clean_t_id and clean_t_id.lower() in ("null", "none", "", "undefined"):
                        clean_t_id = None
                    task_t_ids = [clean_t_id] if clean_t_id else ([target_id] if target_id else [])
                    task_updates = t.get("updates", {})
                    if not isinstance(task_updates, dict):
                        task_updates = {}
                    if t.get("property") and "value" in t:
                        task_updates.setdefault(t["property"], t["value"])
                    subtasks.append({
                        "task_id": f"task_{idx + 1}",
                        "intent": t.get("reasoning") or f"Sub-task {idx + 1}: {t.get('operation', 'SET_STYLE')} on {clean_t_id or 'target'}",
                        "target_query": task_t_ids[0] if task_t_ids else None,
                        "target_ids": task_t_ids,
                        "target_text": t.get("target_text"),
                        "operation": t.get("operation", "SET_STYLE"),
                        "updates": task_updates
                    })
                return subtasks

            t_id = model_plan.get("target_id")
            if t_id:
                t_id = re.sub(r"[\[\]\"']", "", str(t_id)).strip()
                if t_id.lower() in ("null", "none", "", "undefined"):
                    t_id = None
            if target_id and not t_id:
                t_id = target_id
            t_ids = [t_id] if t_id else []
            return [{
                "task_id": "task_1",
                "intent": model_plan.get("reasoning") or instruction,
                "target_query": t_ids[0] if t_ids else None,
                "target_ids": t_ids,
                "target_text": target_text or model_plan.get("target_text"),
                "operation": model_plan.get("operation", "SET_STYLE"),
                "updates": properties or model_plan.get("updates", {})
            }]

        # Use deterministic intent directive extraction
        directives = extract_intent_directives(instruction, elements)

        # Check if the instruction explicitly named a structural/content target
        has_explicit_prompt_target = bool(
            re.search(r"\b(?:title|paper\s*title|abstract|author|affiliation|first|1st|second|2nd|third|3rd|last|paragraph\s*#?\d+|section\s*#?\d+|heading\s*#?\d+)\b", instruction, re.I) or
            re.findall(r"[\"']([^\"'\n\r]+)[\"']", instruction)
        )

        # Check for multi-clause directives (e.g. "and", "also", ",")
        clauses = [c.strip() for c in re.split(r"\b(?:and also|additionally|and then|and)\b|;", instruction, flags=re.IGNORECASE) if c.strip()]

        subtasks: List[Dict[str, Any]] = []

        if len(clauses) > 1:
            candidate_subtasks = []
            for idx, clause in enumerate(clauses):
                clause_dir = extract_intent_directives(clause, elements)
                if clause_dir.get("updates") or clause_dir.get("target_id") or clause_dir.get("target_text"):
                    t_ids = clause_dir.get("target_ids") or ([clause_dir["target_id"]] if clause_dir.get("target_id") else [])
                    if not t_ids and target_id and not has_explicit_prompt_target:
                        t_ids = [target_id]
                    t_query = clause_dir.get("target_text") or (t_ids[0] if t_ids else None)
                    candidate_subtasks.append({
                        "task_id": f"task_{len(candidate_subtasks) + 1}",
                        "intent": clause,
                        "target_query": t_query,
                        "target_ids": t_ids,
                        "target_text": clause_dir.get("target_text"),
                        "operation": clause_dir.get("operation", "SET_STYLE"),
                        "updates": clause_dir.get("updates", {})
                    })
            if len(candidate_subtasks) > 1:
                subtasks = candidate_subtasks

        if not subtasks:
            t_ids = directives.get("target_ids") or ([directives["target_id"]] if directives.get("target_id") else [])
            if target_id and not has_explicit_prompt_target:
                t_ids = [target_id]
            t_query = target_text or directives.get("target_text") or (t_ids[0] if t_ids else None)

            subtasks.append({
                "task_id": "task_1",
                "intent": instruction,
                "target_query": t_query,
                "target_ids": t_ids,
                "target_text": target_text or directives.get("target_text"),
                "operation": directives.get("operation", "SET_STYLE"),
                "updates": properties or directives.get("updates", {})
            })

        return subtasks

    def execute_manipulation(
        self,
        doc: UnifiedDocument,
        instruction: str,
        page_idx: int = 0,
        target_id: Optional[str] = None,
        target_text: Optional[str] = None,
        properties: Optional[Dict[str, Any]] = None,
        auto_rollback_on_failure: bool = True
    ) -> ManipulationAgentResult:
        """
        Executes the autonomous manipulation agent loop synchronously.
        """
        start_time = time.perf_counter()
        agent_trace: List[Dict[str, Any]] = []
        applied_plans: List[Dict[str, Any]] = []
        cumulative_updates: Dict[str, Any] = {}
        target_prop_map: Dict[str, Dict[str, Any]] = {}
        all_target_ids: List[str] = []
        rollback_ledger: List[Tuple[str, str, Dict[str, Any]]] = []  # (tool_name, element_id, inverse_data)

        # 1. Task Decomposition
        subtasks = self.decompose_instruction(
            doc=doc,
            instruction=instruction,
            page_idx=page_idx,
            target_id=target_id,
            target_text=target_text,
            properties=properties
        )

        step_counter = 1

        # Baseline Geometry Audit
        geom_tool = self.registry.get_tool("inspect_geometry")
        if geom_tool:
            baseline_geom = geom_tool.execute(doc, page_idx=page_idx)
            agent_trace.append(AgentStep(
                step_idx=step_counter,
                thought=f"Auditing pre-mutation layout geometry for Page {page_idx + 1}.",
                tool_name="inspect_geometry",
                tool_args={"page_idx": page_idx},
                observation=baseline_geom.message,
                success=baseline_geom.success,
                metadata=baseline_geom.metadata
            ).to_dict())
            step_counter += 1

        # 2. Sequential Sub-Task Execution
        for task in subtasks:
            t_ids = task.get("target_ids", [])
            updates = task.get("updates", {})
            op = task.get("operation", "SET_STYLE")

            # A. Locate elements if not explicitly resolved and target_query is provided
            if not t_ids and task.get("target_query"):
                locate_tool = self.registry.get_tool("locate_elements")
                if locate_tool:
                    loc_res = locate_tool.execute(
                        doc,
                        query=task["target_query"],
                        page_idx=page_idx
                    )
                    agent_trace.append(AgentStep(
                        step_idx=step_counter,
                        thought=f"Locating target AST elements for sub-task: '{task['intent']}'.",
                        tool_name="locate_elements",
                        tool_args={"query": task["target_query"], "page_idx": page_idx},
                        observation=loc_res.message,
                        success=loc_res.success,
                        metadata=loc_res.metadata
                    ).to_dict())
                    step_counter += 1

                    if loc_res.success and loc_res.metadata.get("matched_ids"):
                        t_ids = loc_res.metadata["matched_ids"]

            if not t_ids and target_id:
                t_ids = [target_id]

            all_target_ids.extend(t_ids)

            # B. Apply Style or Text Replacement
            if op == "REPLACE_TEXT" or "text" in updates:
                replace_tool = self.registry.get_tool("replace_text")
                new_txt = updates.get("text", "")
                if replace_tool and t_ids:
                    for tid in t_ids:
                        rep_res = replace_tool.execute(
                            doc,
                            target_element_id=tid,
                            new_text=new_txt,
                            sub_string=task.get("target_text")
                        )
                        agent_trace.append(AgentStep(
                            step_idx=step_counter,
                            thought=f"Replacing text in element '{tid}'.",
                            tool_name="replace_text",
                            tool_args={"target_element_id": tid, "new_text": new_txt, "sub_string": task.get("target_text")},
                            observation=rep_res.message,
                            success=rep_res.success,
                            metadata=rep_res.metadata
                        ).to_dict())
                        step_counter += 1
                        if rep_res.success and "inverse" in rep_res.metadata:
                            rollback_ledger.append(("replace_text", tid, rep_res.metadata["inverse"]))

            style_updates = {k: v for k, v in updates.items() if k != "text"}
            if style_updates and t_ids:
                style_tool = self.registry.get_tool("apply_style")
                if style_tool:
                    style_res = style_tool.execute(
                        doc,
                        target_element_ids=t_ids,
                        updates=style_updates
                    )
                    agent_trace.append(AgentStep(
                        step_idx=step_counter,
                        thought=f"Applying style properties {style_updates} to target elements {t_ids}.",
                        tool_name="apply_style",
                        tool_args={"target_element_ids": t_ids, "updates": style_updates},
                        observation=style_res.message,
                        success=style_res.success,
                        metadata=style_res.metadata
                    ).to_dict())
                    step_counter += 1
                    cumulative_updates.update(style_updates)
                    for tid in t_ids:
                        if tid not in target_prop_map:
                            target_prop_map[tid] = {}
                        target_prop_map[tid].update(style_updates)

                    if style_res.success and "inverses" in style_res.metadata:
                        for el_id, inv_props in style_res.metadata["inverses"].items():
                            rollback_ledger.append(("apply_style", el_id, inv_props))

            if t_ids:
                for tid in t_ids:
                    applied_plans.append({
                        "target_id": tid,
                        "target_text": task.get("target_text"),
                        "operation": op,
                        "property": list(updates.keys())[0] if updates else "bold",
                        "value": list(updates.values())[0] if updates else True,
                        "updates": updates
                    })
            else:
                applied_plans.append({
                    "target_id": None,
                    "target_text": task.get("target_text"),
                    "operation": op,
                    "property": list(updates.keys())[0] if updates else "bold",
                    "value": list(updates.values())[0] if updates else True,
                    "updates": updates
                })

        # 3. Post-Mutation Geometric Audit & Compensatory Reflow
        geom_tool = self.registry.get_tool("inspect_geometry")
        collision_detected = False
        if geom_tool:
            post_geom = geom_tool.execute(doc, page_idx=page_idx, target_element_ids=all_target_ids)
            agent_trace.append(AgentStep(
                step_idx=step_counter,
                thought=f"Verifying post-mutation geometry & layout collision constraints on Page {page_idx + 1}.",
                tool_name="inspect_geometry",
                tool_args={"page_idx": page_idx, "target_element_ids": all_target_ids},
                observation=post_geom.message,
                success=post_geom.success,
                metadata=post_geom.metadata
            ).to_dict())
            step_counter += 1

            if post_geom.metadata.get("collision_count", 0) > 0 or post_geom.metadata.get("overflow_count", 0) > 0:
                collision_detected = True
                # Compensatory Reflow Trigger
                reflow_tool = self.registry.get_tool("compensate_reflow")
                if reflow_tool:
                    reflow_res = reflow_tool.execute(
                        doc,
                        page_idx=page_idx,
                        target_element_ids=all_target_ids,
                        strategy="balanced"
                    )
                    agent_trace.append(AgentStep(
                        step_idx=step_counter,
                        thought="Layout collision or margin overflow detected. Applying CP-GRE compensatory micro-typography reflow.",
                        tool_name="compensate_reflow",
                        tool_args={"page_idx": page_idx, "strategy": "balanced"},
                        observation=reflow_res.message,
                        success=reflow_res.success,
                        metadata=reflow_res.metadata
                    ).to_dict())
                    step_counter += 1

                    if reflow_res.success and "inverses" in reflow_res.metadata:
                        for el_id, inv_props in reflow_res.metadata["inverses"].items():
                            rollback_ledger.append(("apply_style", el_id, inv_props))

        # 4. Closed-Loop Dual-Representation Self-Verification
        verify_tool = self.registry.get_tool("verify_mutation")
        verification_result = {"verdict": "PASSED", "structural_delta_precision": 1.0, "checks": []}
        verification_passed = True

        if verify_tool and all_target_ids:
            ver_res = verify_tool.execute(
                doc,
                intended_element_ids=all_target_ids,
                expected_properties=cumulative_updates,
                target_prop_map=target_prop_map,
                page_idx=page_idx
            )
            verification_result = ver_res.output
            verification_passed = ver_res.success

            agent_trace.append(AgentStep(
                step_idx=step_counter,
                thought=f"Auditing structural precision and property fulfillment on {len(all_target_ids)} target element(s).",
                tool_name="verify_mutation",
                tool_args={"intended_element_ids": all_target_ids, "expected_properties": cumulative_updates},
                observation=ver_res.message,
                success=verification_passed,
                metadata=ver_res.metadata
            ).to_dict())
            step_counter += 1

        # 5. Handle Rollback if Verification Failed
        if not verification_passed and auto_rollback_on_failure:
            logger.warning("Verification failed. Executing automatic rollback from transaction ledger.")
            self._rollback(doc, rollback_ledger)
            latency = (time.perf_counter() - start_time) * 1000.0
            return ManipulationAgentResult(
                success=False,
                document_id=doc.document_id,
                page_idx=page_idx,
                target_element_ids=all_target_ids,
                applied_plans=applied_plans,
                updates=cumulative_updates,
                agent_trace=agent_trace,
                verification=verification_result,
                latency_ms=round(latency, 2),
                error=f"Self-verification failed: {verification_result.get('verdict')}. Document rolled back."
            )

        latency = (time.perf_counter() - start_time) * 1000.0
        return ManipulationAgentResult(
            success=True,
            document_id=doc.document_id,
            page_idx=page_idx,
            target_element_ids=all_target_ids,
            applied_plans=applied_plans,
            updates=cumulative_updates,
            agent_trace=agent_trace,
            verification=verification_result,
            latency_ms=round(latency, 2),
            mutated_document=doc
        )

    def stream_manipulation(
        self,
        doc: UnifiedDocument,
        instruction: str,
        page_idx: int = 0,
        target_id: Optional[str] = None,
        target_text: Optional[str] = None,
        properties: Optional[Dict[str, Any]] = None,
        engine: str = "qwopus-9b"
    ) -> Generator[Dict[str, Any], None, None]:
        """
        Yields live Server-Sent Events (SSE) streaming dictionaries as the agent decomposes
        the task, calls atomic manipulation tools, inspects geometry, and verifies output.
        Directly streams Qwopus 3.5 9B reasoning when engine='qwopus-9b' (strictly zero silent fallbacks).
        """
        start_time = time.perf_counter()

        page = doc.pages[page_idx] if 0 <= page_idx < len(doc.pages) else doc.pages[0]
        elements = page.elements if page else []

        if engine in ("qwopus-9b", "qwopus"):
            qwopus = get_qwopus_client_instance()
            if not qwopus or not qwopus.is_available():
                err_msg = (
                    "Qwopus 3.5 9B server is not active on port 8085. "
                    "Please start it with: ./scripts/start_qwopus_server.sh"
                )
                logger.error(err_msg)
                yield {"type": "error", "error": err_msg}
                return

            yield {
                "type": "thought_delta",
                "delta": f"🧠 **Qwopus 3.5 9B**: Analyzing visual page {page_idx + 1} layout and AST elements for instruction: *\"{instruction}\"*...\n\n"
            }

            page_img = page.get_image() if hasattr(page, "get_image") and callable(page.get_image) else None
            if not page_img:
                from PIL import Image
                page_img = Image.new("RGB", (int(page.width or 612), int(page.height or 792)), color=(255, 255, 255))

            model_plan = None
            try:
                for evt in qwopus.stream_plan_manipulation(
                    image=page_img,
                    elements=elements,
                    instruction=instruction,
                    target_id=target_id
                ):
                    if evt["type"] == "thought_delta":
                        yield evt
                    elif evt["type"] == "plan":
                        model_plan = evt["plan"]
            except Exception as e:
                err_msg = f"Qwopus 3.5 9B model inference failed: {str(e)}"
                logger.error(err_msg)
                yield {"type": "error", "error": err_msg}
                return

            if not model_plan:
                err_msg = "Qwopus 3.5 9B did not return a valid manipulation plan."
                logger.error(err_msg)
                yield {"type": "error", "error": err_msg}
                return

            if "tasks" in model_plan and isinstance(model_plan["tasks"], list) and len(model_plan["tasks"]) > 0:
                subtasks = []
                for idx, t in enumerate(model_plan["tasks"]):
                    t_id_raw = t.get("target_id")
                    clean_t_id = re.sub(r"[\[\]\"']", "", str(t_id_raw)).strip() if t_id_raw else None
                    if clean_t_id and clean_t_id.lower() in ("null", "none", "", "undefined"):
                        clean_t_id = None
                    task_t_ids = [clean_t_id] if clean_t_id else ([target_id] if target_id else [])
                    task_updates = t.get("updates", {})
                    if not isinstance(task_updates, dict):
                        task_updates = {}
                    if t.get("property") and "value" in t:
                        task_updates.setdefault(t["property"], t["value"])
                    subtasks.append({
                        "task_id": f"task_{idx + 1}",
                        "intent": t.get("reasoning") or f"Sub-task {idx + 1}: {t.get('operation', 'SET_STYLE')} on {clean_t_id or 'target'}",
                        "target_query": task_t_ids[0] if task_t_ids else None,
                        "target_ids": task_t_ids,
                        "target_text": t.get("target_text"),
                        "operation": t.get("operation", "SET_STYLE"),
                        "updates": task_updates
                    })
            else:
                t_id = model_plan.get("target_id")
                if t_id:
                    t_id = re.sub(r"[\[\]\"']", "", str(t_id)).strip()
                    if t_id.lower() in ("null", "none", "", "undefined"):
                        t_id = None
                if target_id and not t_id:
                    t_id = target_id
                t_ids = [t_id] if t_id else []

                subtasks = [{
                    "task_id": "task_1",
                    "intent": model_plan.get("reasoning") or instruction,
                    "target_query": t_ids[0] if t_ids else None,
                    "target_ids": t_ids,
                    "target_text": target_text or model_plan.get("target_text"),
                    "operation": model_plan.get("operation", "SET_STYLE"),
                    "updates": properties or model_plan.get("updates", {})
                }]
        else:
            yield {
                "type": "thought_delta",
                "delta": f"⚙️ **Deterministic Engine**: Decomposing instruction: *\"{instruction}\"*...\n"
            }
            subtasks = self.decompose_instruction(
                doc=doc,
                instruction=instruction,
                page_idx=page_idx,
                target_id=target_id,
                target_text=target_text,
                properties=properties,
                engine="deterministic"
            )

        yield {
            "type": "task_decomposition",
            "tasks": subtasks,
            "delta": f"\n📋 **Task Decomposition Plan** ({len(subtasks)} sub-task(s)):\n" + "\n".join([f"- **Sub-task {s['task_id']}**: {s['intent']}" for s in subtasks]) + "\n\n"
        }

        all_target_ids: List[str] = []
        applied_plans: List[Dict[str, Any]] = []
        cumulative_updates: Dict[str, Any] = {}
        target_prop_map: Dict[str, Dict[str, Any]] = {}
        rollback_ledger: List[Tuple[str, str, Dict[str, Any]]] = []

        # 2. Baseline Geometry Check
        geom_tool = self.registry.get_tool("inspect_geometry")
        if geom_tool:
            yield {
                "type": "tool_call",
                "tool": "inspect_geometry",
                "args": {"page_idx": page_idx}
            }
            baseline_geom = geom_tool.execute(doc, page_idx=page_idx)
            yield {
                "type": "tool_result",
                "tool": "inspect_geometry",
                "summary": baseline_geom.message,
                "output": baseline_geom.output
            }

        # 3. Sub-Task Execution
        for task in subtasks:
            t_ids = task.get("target_ids", [])
            updates = task.get("updates", {})
            op = task.get("operation", "SET_STYLE")

            if not t_ids and task.get("target_query"):
                locate_tool = self.registry.get_tool("locate_elements")
                if locate_tool:
                    loc_args = {"query": task["target_query"], "page_idx": page_idx}
                    yield {"type": "tool_call", "tool": "locate_elements", "args": loc_args}
                    loc_res = locate_tool.execute(doc, **loc_args)
                    yield {
                        "type": "tool_result",
                        "tool": "locate_elements",
                        "summary": loc_res.message,
                        "output": loc_res.output
                    }
                    if loc_res.success and loc_res.metadata.get("matched_ids"):
                        t_ids = loc_res.metadata["matched_ids"]

            if not t_ids and target_id:
                t_ids = [target_id]

            all_target_ids.extend(t_ids)

            # Apply style tool
            style_updates = {k: v for k, v in updates.items() if k != "text"}
            if style_updates and t_ids:
                style_tool = self.registry.get_tool("apply_style")
                if style_tool:
                    style_args = {"target_element_ids": t_ids, "updates": style_updates}
                    yield {"type": "tool_call", "tool": "apply_style", "args": style_args}
                    style_res = style_tool.execute(doc, **style_args)
                    yield {
                        "type": "tool_result",
                        "tool": "apply_style",
                        "summary": style_res.message,
                        "output": style_res.output
                    }
                    cumulative_updates.update(style_updates)
                    for tid in t_ids:
                        if tid not in target_prop_map:
                            target_prop_map[tid] = {}
                        target_prop_map[tid].update(style_updates)
                    if style_res.success and "inverses" in style_res.metadata:
                        for el_id, inv_props in style_res.metadata["inverses"].items():
                            rollback_ledger.append(("apply_style", el_id, inv_props))

            if t_ids:
                for tid in t_ids:
                    applied_plans.append({
                        "target_id": tid,
                        "target_text": task.get("target_text"),
                        "operation": op,
                        "property": list(updates.keys())[0] if updates else "bold",
                        "value": list(updates.values())[0] if updates else True,
                        "updates": updates
                    })
            else:
                applied_plans.append({
                    "target_id": None,
                    "target_text": task.get("target_text"),
                    "operation": op,
                    "property": list(updates.keys())[0] if updates else "bold",
                    "value": list(updates.values())[0] if updates else True,
                    "updates": updates
                })

        # 4. Geometry and Reflow Check
        if geom_tool:
            post_args = {"page_idx": page_idx, "target_element_ids": all_target_ids}
            yield {"type": "tool_call", "tool": "inspect_geometry", "args": post_args}
            post_geom = geom_tool.execute(doc, **post_args)
            yield {
                "type": "tool_result",
                "tool": "inspect_geometry",
                "summary": post_geom.message,
                "output": post_geom.output
            }

            if post_geom.metadata.get("collision_count", 0) > 0 or post_geom.metadata.get("overflow_count", 0) > 0:
                reflow_tool = self.registry.get_tool("compensate_reflow")
                if reflow_tool:
                    reflow_args = {"page_idx": page_idx, "strategy": "balanced"}
                    yield {"type": "tool_call", "tool": "compensate_reflow", "args": reflow_args}
                    reflow_res = reflow_tool.execute(doc, **reflow_args)
                    yield {
                        "type": "tool_result",
                        "tool": "compensate_reflow",
                        "summary": reflow_res.message,
                        "output": reflow_res.output
                    }

        # 5. Closed-Loop Verification
        verify_tool = self.registry.get_tool("verify_mutation")
        verification_passed = True
        verification_data = {"verdict": "PASSED", "structural_delta_precision": 1.0}

        if verify_tool and all_target_ids:
            ver_args = {
                "intended_element_ids": all_target_ids,
                "expected_properties": cumulative_updates,
                "target_prop_map": target_prop_map,
                "page_idx": page_idx
            }
            yield {"type": "tool_call", "tool": "verify_mutation", "args": ver_args}
            ver_res = verify_tool.execute(doc, **ver_args)
            verification_passed = ver_res.success
            verification_data = ver_res.output
            yield {
                "type": "tool_result",
                "tool": "verify_mutation",
                "summary": ver_res.message,
                "output": ver_res.output
            }

        latency = (time.perf_counter() - start_time) * 1000.0

        yield {
            "type": "done",
            "result": {
                "success": verification_passed,
                "document_id": doc.document_id,
                "page_idx": page_idx,
                "target_element_ids": all_target_ids,
                "applied_plans": applied_plans,
                "updates": cumulative_updates,
                "verification": verification_data,
                "latency_ms": round(latency, 2)
            }
        }

    def _rollback(self, doc: UnifiedDocument, ledger: List[Tuple[str, str, Dict[str, Any]]]):
        """Restores elements to their pre-mutation states using inverse deltas."""
        from execution.executor import DocumentStateExecutor
        for tool_name, elem_id, inverse_props in reversed(ledger):
            found = doc.find_element(elem_id)
            if found:
                _, elem = found
                if tool_name == "replace_text" and "text" in inverse_props:
                    elem.text = inverse_props["text"]
                elif tool_name in ("apply_style", "compensate_reflow"):
                    DocumentStateExecutor._apply_props_to_element(elem, inverse_props)
        logger.info(f"Rollback complete across {len(ledger)} operations.")
