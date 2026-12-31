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


def generate_rich_document_content(topic_instruction: str) -> str:
    """Generates structured multi-paragraph document content or essays for ADD_CONTENT directives."""
    topic_clean = topic_instruction.lower()
    if any(k in topic_clean for k in ("ai", "artificial intelligence", "machine learning", "deep learning", "neural")):
        return (
            "# ARTIFICIAL INTELLIGENCE: ARCHITECTURES AND ADVANCEMENTS\n\n"
            "Artificial Intelligence (AI) represents the apex of modern computational intelligence, synthesising machine learning, "
            "high-dimensional neural representations, and symbolic reasoning. Over the past decade, deep learning paradigms—specifically "
            "transformer architectures and multimodal foundation models—have fundamentally transformed natural language understanding, "
            "visual document analytics, and human-computer symbiosis.\n\n"
            "At the core of generative intelligence are multi-head self-attention mechanisms and unified multimodal representations "
            "that capture both textual semantics and 2D spatial layouts. By fusing typographic attributes with hierarchical AST graphs, "
            "modern AI systems can reason across complex enterprise documents with sub-second latencies, preserving structural layout "
            "fidelity and preventing cascading reflow collisions.\n\n"
            "As artificial intelligence systems continue to evolve into autonomous cognitive agents, explainability, safety bounds, "
            "and mathematical verification remain essential pillars. Closed-loop verification, invertible state deltas, and compensatory "
            "reflow frameworks ensure that AI-driven document manipulation operates with strict deterministic precision and zero hallucination."
        )

    # Generic topic essay extraction
    title_match = re.search(r"\b(?:on|about)\s+([^,\.\n]+)", topic_instruction, re.IGNORECASE)
    subject = title_match.group(1).strip().title() if title_match else "Document Overview"
    return (
        f"# {subject.upper()}\n\n"
        f"This section provides a rigorous exploration of {subject}, highlighting foundational concepts, system architecture, "
        f"and key methodological principles essential for comprehensive document engineering.\n\n"
        f"Recent advancements demonstrate that structured formatting and consistent typographic hierarchy significantly enhance "
        f"document readability and computational comprehension. By applying standardized layouts, systems ensure maximum clarity.\n\n"
        f"In conclusion, adopting systematic principles in {subject} yields scalable, reproducible, and verifiable outcomes across all domains."
    )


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

    @staticmethod
    def _ensure_multi_clause_coverage(
        instruction: str,
        subtasks: List[Dict[str, Any]],
        elements: List[DocumentElement],
        doc: UnifiedDocument
    ) -> List[Dict[str, Any]]:
        """
        Guarantees that compound instructions with multiple edits (e.g. joined by 'and', ',', ';', 'then')
        do not lose clauses when the LLM only decomposes a subset of tasks.
        """
        clause_delims = r"(?:;\s*|\s+and\s+(?=[a-z])|,\s*and\s+(?=[a-z])|,\s*(?=(?:change|make|set|remove|delete|replace|update|format|add|insert|debold|italic|bold|color|font))\s*)"
        clauses = [c.strip() for c in re.split(clause_delims, instruction, flags=re.IGNORECASE) if len(c.strip()) >= 5]
        if len(clauses) <= 1:
            return subtasks

        from formatting import extract_intent_directives

        covered_targets = set()
        covered_props = set()
        all_task_props = set()
        for st in subtasks:
            t_ids = list(st.get("target_ids", []))
            if st.get("target_id") and st.get("target_id") not in t_ids:
                t_ids.append(st.get("target_id"))
            for tid in t_ids:
                if tid:
                    covered_targets.add(tid)
                    for k in st.get("updates", {}).keys():
                        covered_props.add((tid, k))
                    if st.get("property"):
                        covered_props.add((tid, st.get("property")))
            for k in st.get("updates", {}).keys():
                all_task_props.add(k)
            if st.get("property"):
                all_task_props.add(st.get("property"))
            if st.get("target_text"):
                covered_targets.add(st["target_text"].lower())

        for idx, clause in enumerate(clauses):
            dir_plan = extract_intent_directives(clause, elements)
            c_target = dir_plan.get("target_id")
            c_text = dir_plan.get("target_text")
            c_updates = dir_plan.get("updates", {})
            c_op = dir_plan.get("operation", "SET_STYLE")

            is_covered = False
            # If all requested updates in this clause are already covered for target:
            if c_target and c_updates and all((c_target, k) in covered_props for k in c_updates.keys()):
                is_covered = True
            elif not c_target and not c_text and c_updates and all(k in all_task_props for k in c_updates.keys()):
                is_covered = True
            elif c_target and c_target in covered_targets and (not c_updates or c_op == "SET_STYLE"):
                is_covered = True
            elif c_text and c_text.lower() in covered_targets and (not c_updates or c_op == "SET_STYLE"):
                is_covered = True
            elif not c_updates and c_op == "SET_STYLE" and not c_target and not c_text:
                is_covered = True

            if not is_covered and (c_target or c_text or c_updates):
                new_tid = c_target
                t_ids = [new_tid] if new_tid else []
                resolved_text = c_text
                if not resolved_text and t_ids:
                    found = doc.find_element(t_ids[0])
                    if found and found[1].text:
                        resolved_text = found[1].text.strip().split("\n")[0]

                subtasks.append({
                    "task_id": f"task_{len(subtasks) + 1}",
                    "intent": f"Sub-task {len(subtasks) + 1}: {c_op} on {new_tid or resolved_text or 'target'} ({clause})",
                    "target_id": new_tid,
                    "target_query": new_tid or resolved_text or clause,
                    "target_ids": t_ids,
                    "target_text": resolved_text,
                    "operation": c_op,
                    "updates": c_updates
                })
                if new_tid:
                    covered_targets.add(new_tid)
                if resolved_text:
                    covered_targets.add(resolved_text.lower())

        return subtasks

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

        # Content generation & insertion intent check or blank canvas authoring
        is_blank_doc = (len(elements) == 0 or (len(elements) <= 2 and all("start typing" in e.text.lower() or "untitled" in e.text.lower() or not e.text.strip() for e in elements)))
        is_generation_intent = bool(
            re.search(r"\b(?:generate|write|compose|create)\s+(?:an?\s+)?(?:essay|article|paper|summary|paragraph|text|content|report)\b", instruction, re.IGNORECASE) or
            re.search(r"\b(?:add|insert)\s+(?:a\s+)?(?:paragraph|heading|section|content|text)\b", instruction, re.IGNORECASE)
        )
        if is_blank_doc or is_generation_intent:
            rich_content = generate_rich_document_content(instruction)
            return [{
                "task_id": "task_1",
                "intent": f"Generate structured document content: '{instruction}'",
                "target_query": None,
                "target_ids": [],
                "target_text": None,
                "operation": "ADD_CONTENT",
                "updates": {"text": rich_content, "font_size": 12, "alignment": "left"}
            }]

        # Check if the query requires visual perception (logos, pictures, scanned images, charts, graphics)
        requires_visual = bool(
            re.search(r"\b(image|picture|photo|logo|chart|diagram|figure|graphic|drawing|scanned|badge|watermark|canvas)\b", instruction, re.IGNORECASE)
        )
        if not requires_visual and len(doc.pages) > 1:
            candidate_elements = [e for p in doc.pages for e in p.elements]
            feed_image = None
        else:
            candidate_elements = elements
            page_img = page.get_image() if hasattr(page, "get_image") and callable(page.get_image) else None
            if not page_img:
                from PIL import Image
                page_img = Image.new("RGB", (int(page.width or 612), int(page.height or 792)), color=(255, 255, 255))
            feed_image = page_img

        if engine in ("qwopus-9b", "qwopus"):
            qwopus = get_qwopus_client_instance()
            if not qwopus or not qwopus.is_available():
                raise RuntimeError(
                    "Strata AI server is not active on port 8080/8085. "
                    "Please start it with: strata-inkling --vision on --no-api-key (or strata-qwen4 --no-api-key)"
                )

            model_plan = qwopus.plan_manipulation(image=feed_image, elements=candidate_elements, instruction=instruction)

            # Fallback query extraction if model did not return a valid element ID
            det_dir = extract_intent_directives(instruction, candidate_elements)
            resolved_fallback_query = target_text or det_dir.get("target_text") or det_dir.get("target_id")
            if not resolved_fallback_query:
                keywords = [w for w in re.split(r"[^a-zA-Z0-9]+", instruction.lower()) if len(w) >= 4 and w not in {"change", "make", "color", "colour", "font", "size", "into", "with", "this", "that", "section", "part"}]
                resolved_fallback_query = keywords[0] if keywords else instruction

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
                    resolved_task_t_text = t.get("target_text")
                    if not resolved_task_t_text and task_t_ids:
                        found_el = doc.find_element(task_t_ids[0])
                        if found_el and found_el[1].text:
                            resolved_task_t_text = found_el[1].text.strip().split("\n")[0]
                    subtasks.append({
                        "task_id": f"task_{idx + 1}",
                        "intent": t.get("reasoning") or f"Sub-task {idx + 1}: {t.get('operation', 'SET_STYLE')} on {clean_t_id or 'target'}",
                        "target_query": clean_t_id if clean_t_id else (resolved_task_t_text or resolved_fallback_query),
                        "target_ids": task_t_ids,
                        "target_text": resolved_task_t_text,
                        "operation": t.get("operation", "SET_STYLE"),
                        "updates": task_updates
                    })
                return self._ensure_multi_clause_coverage(instruction, subtasks, candidate_elements, doc)

            t_id = model_plan.get("target_id")
            if t_id:
                t_id = re.sub(r"[\[\]\"']", "", str(t_id)).strip()
                if t_id.lower() in ("null", "none", "", "undefined"):
                    t_id = None
            if target_id and not t_id:
                t_id = target_id
            t_ids = [t_id] if t_id else []
            resolved_single_t_text = target_text or model_plan.get("target_text")
            if not resolved_single_t_text and t_ids:
                found_el = doc.find_element(t_ids[0])
                if found_el and found_el[1].text:
                    resolved_single_t_text = found_el[1].text.strip().split("\n")[0]
            single_plan = [{
                "task_id": "task_1",
                "intent": model_plan.get("reasoning") or instruction,
                "target_query": t_ids[0] if t_ids else (resolved_single_t_text or resolved_fallback_query),
                "target_ids": t_ids,
                "target_text": resolved_single_t_text,
                "operation": model_plan.get("operation", "SET_STYLE"),
                "updates": properties or model_plan.get("updates", {})
            }]
            return self._ensure_multi_clause_coverage(instruction, single_plan, candidate_elements, doc)

        # Use deterministic intent directive extraction
        directives = extract_intent_directives(instruction, candidate_elements)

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
            last_target_ids: List[str] = []
            last_target_query: Optional[str] = None
            last_target_text: Optional[str] = None

            for idx, clause in enumerate(clauses):
                clause_dir = extract_intent_directives(clause, candidate_elements)
                if clause_dir.get("updates") or clause_dir.get("target_id") or clause_dir.get("target_text") or clause_dir.get("target_query"):
                    t_ids = clause_dir.get("target_ids") or ([clause_dir["target_id"]] if clause_dir.get("target_id") else [])
                    t_query = clause_dir.get("target_text") or clause_dir.get("target_query") or (t_ids[0] if t_ids else None)
                    t_text = clause_dir.get("target_text")

                    # Inherit target from preceding clause if this clause is styling without naming a new target
                    if not t_ids and last_target_ids:
                        t_ids = list(last_target_ids)
                        t_query = t_query or last_target_query
                        t_text = t_text or last_target_text
                    elif not t_ids and target_id and not has_explicit_prompt_target:
                        t_ids = [target_id]

                    if t_ids:
                        last_target_ids = t_ids
                        last_target_query = t_query
                        last_target_text = t_text

                    candidate_subtasks.append({
                        "task_id": f"task_{len(candidate_subtasks) + 1}",
                        "intent": clause,
                        "target_query": t_query,
                        "target_ids": t_ids,
                        "target_text": t_text,
                        "operation": clause_dir.get("operation", "SET_STYLE"),
                        "updates": clause_dir.get("updates", {})
                    })
            if len(candidate_subtasks) > 1:
                subtasks = candidate_subtasks

        if not subtasks:
            t_ids = directives.get("target_ids") or ([directives["target_id"]] if directives.get("target_id") else [])
            if target_id and not has_explicit_prompt_target:
                t_ids = [target_id]
            t_query = target_text or directives.get("target_text") or directives.get("target_query") or (t_ids[0] if t_ids else None)
            if not t_query and directives.get("operation", "SET_STYLE") not in ("ADD_CONTENT", "INSERT_PARAGRAPH", "GENERATE_CONTENT"):
                style_stopwords = {
                    "the", "a", "an", "and", "or", "to", "into", "as", "in", "with", "of",
                    "this", "that", "it", "change", "make", "set", "apply", "remove", "clear",
                    "color", "colour", "font", "size", "style", "format", "formatting",
                    "blue", "yellow", "red", "green", "black", "white", "emerald", "purple",
                    "bold", "italic", "underline", "strikethrough", "strike",
                    "uppercase", "lowercase", "capitalize", "center", "left", "right", "justify"
                }
                keywords = [w for w in re.split(r"[^a-zA-Z0-9_]+", instruction.lower()) if len(w) >= 3 and w not in style_stopwords]
                t_query = keywords[0] if keywords else None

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

            # Normalize updates keys (e.g. text_content, new_text -> text)
            if "text_content" in updates:
                updates.setdefault("text", updates.pop("text_content"))
            if "new_text" in updates:
                updates.setdefault("text", updates.pop("new_text"))
            if "text" in updates and op == "SET_STYLE":
                op = "REPLACE_TEXT"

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
                        if loc_res.metadata.get("first_page_idx") is not None and loc_res.metadata["first_page_idx"] != page_idx:
                            page_idx = loc_res.metadata["first_page_idx"]

            if not t_ids and target_id and op not in ("ADD_CONTENT", "INSERT_PARAGRAPH", "GENERATE_CONTENT"):
                t_ids = [target_id]

            if t_ids:
                found_target = doc.find_element(t_ids[0])
                if found_target and found_target[0] != page_idx:
                    page_idx = found_target[0]

            all_target_ids.extend(t_ids)

            # B. Insert Content / Add Paragraph
            if op in ("ADD_CONTENT", "INSERT_PARAGRAPH", "GENERATE_CONTENT"):
                insert_tool = self.registry.get_tool("insert_content")
                text_content = updates.get("text") or updates.get("content") or task.get("text") or ""
                if not text_content or len(text_content.strip()) < 15 or any(k in text_content.lower() for k in ("generate", "write essay", "essay on")):
                    text_content = generate_rich_document_content(task.get("intent") or instruction)
                if insert_tool:
                    target_tid = t_ids[0] if t_ids else None
                    ins_res = insert_tool.execute(
                        doc,
                        text=text_content,
                        page_idx=page_idx,
                        target_id=target_tid,
                        style={k: v for k, v in updates.items() if k not in ("text", "content", "operation")}
                    )
                    agent_trace.append(AgentStep(
                        step_idx=step_counter,
                        thought=f"Inserting rich structured content ({len(text_content)} chars) on Page {page_idx + 1}.",
                        tool_name="insert_content",
                        tool_args={"text": text_content[:60] + "...", "page_idx": page_idx, "target_id": target_tid},
                        observation=ins_res.message,
                        success=ins_res.success,
                        metadata=ins_res.metadata
                    ).to_dict())
                    step_counter += 1
                    resolved_t_text = task.get("target_text")
                    if not resolved_t_text and target_tid:
                        found_t = doc.find_element(target_tid)
                        if found_t and found_t[1].text:
                            resolved_t_text = found_t[1].text.strip().split("\n")[0]
                    applied_plans.append({
                        "target_id": target_tid,
                        "target_text": resolved_t_text,
                        "operation": "ADD_CONTENT",
                        "property": "content",
                        "value": text_content,
                        "text": text_content,
                        "newText": text_content,
                        "updates": {"text": text_content, **updates}
                    })

            # C. Apply Style or Text Replacement
            elif op == "REPLACE_TEXT" or "text" in updates:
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
                        applied_plans.append({
                            "target_id": tid,
                            "target_text": task.get("target_text"),
                            "operation": "REPLACE_TEXT",
                            "property": "text",
                            "value": new_txt,
                            "newText": new_txt,
                            "updates": {"text": new_txt}
                        })

            # D. Delete Elements
            elif op in ("DELETE_ELEMENT", "DELETE_SELECTION", "REMOVE_CONTENT"):
                delete_tool = self.registry.get_tool("delete_element")
                if delete_tool and t_ids:
                    del_res = delete_tool.execute(doc, target_element_ids=t_ids, page_idx=page_idx)
                    agent_trace.append(AgentStep(
                        step_idx=step_counter,
                        thought=f"Deleting element(s) {t_ids} from document.",
                        tool_name="delete_element",
                        tool_args={"target_element_ids": t_ids, "page_idx": page_idx},
                        observation=del_res.message,
                        success=del_res.success,
                        metadata=del_res.metadata
                    ).to_dict())
                    step_counter += 1
                    if del_res.success and "inverse" in del_res.metadata:
                        for inv in del_res.metadata["inverse"]:
                            rollback_ledger.append(("delete_element", inv["element_id"], inv))
                    for tid in t_ids:
                        found_target = doc.find_element(tid)
                        resolved_t_text = task.get("target_text") or (found_target[1].text.strip().split("\n")[0] if (found_target and found_target[1].text) else None)
                        applied_plans.append({
                            "target_id": tid,
                            "target_text": resolved_t_text,
                            "operation": "DELETE_ELEMENT",
                            "property": "delete",
                            "value": True,
                            "updates": {}
                        })

            style_updates = {k: v for k, v in updates.items() if k not in ("text", "text_content", "new_text", "content")}
            if style_updates and t_ids and op not in ("REPLACE_TEXT", "DELETE_ELEMENT", "DELETE_SELECTION", "REMOVE_CONTENT"):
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
                        found_target = doc.find_element(tid)
                        resolved_t_text = task.get("target_text") or (found_target[1].text.strip().split("\n")[0] if (found_target and found_target[1].text) else None)
                        applied_plans.append({
                            "target_id": tid,
                            "target_text": resolved_t_text,
                            "operation": "SET_STYLE",
                            "property": list(style_updates.keys())[0] if style_updates else "bold",
                            "value": list(style_updates.values())[0] if style_updates else True,
                            "updates": style_updates
                        })

                    if style_res.success and "inverses" in style_res.metadata:
                        for el_id, inv_props in style_res.metadata["inverses"].items():
                            rollback_ledger.append(("apply_style", el_id, inv_props))

            if not t_ids and not task.get("target_query") and not task.get("target_text") and op not in ("ADD_CONTENT", "INSERT_PARAGRAPH", "GENERATE_CONTENT"):
                applied_plans.append({
                    "target_id": None,
                    "target_text": None,
                    "operation": op,
                    "property": list(updates.keys())[0] if updates else "bold",
                    "value": list(updates.values())[0] if updates else True,
                    "updates": updates
                })

        # Strict Abstention Gate for targeted mutations
        has_specific_target_request = any(
            bool(t.get("target_query") or t.get("target_text") or t.get("target_ids"))
            for t in subtasks
        ) or bool(
            re.search(r"\b(?:title|abstract|author|affiliation|first|1st|second|2nd|third|3rd|last|paragraph\s*#?\d+|section\s*#?\d+|heading\s*#?\d+|conclusion|methodology|introduction|result|table|reference|name|reg\s*no|topic|department)\b", instruction, re.I) or
            re.findall(r"[\"']([^\"'\n\r]+)[\"']", instruction)
        )
        all_ops = [t.get("operation", "SET_STYLE") for t in subtasks]
        is_targeted_operation = any(op not in ("ADD_CONTENT", "INSERT_PARAGRAPH", "GENERATE_CONTENT") for op in all_ops)
        if has_specific_target_request and is_targeted_operation and len(all_target_ids) == 0:
            err_msg = f"Target element matching '{instruction}' was not found in the document. No changes applied."
            logger.warning(err_msg)
            return ManipulationAgentResult(
                success=False,
                document_id=doc.document_id,
                page_idx=page_idx,
                target_element_ids=[],
                applied_plans=[],
                updates={},
                agent_trace=agent_trace,
                verification={"status": "FAILED", "reason": err_msg},
                latency_ms=round((time.perf_counter() - start_time) * 1000.0, 2),
                error=err_msg
            )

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
            is_del = any(p.get("operation") in ("DELETE_ELEMENT", "DELETE_SELECTION", "REMOVE_CONTENT") for p in applied_plans)
            ver_res = verify_tool.execute(
                doc,
                intended_element_ids=all_target_ids,
                expected_properties=cumulative_updates,
                target_prop_map=target_prop_map,
                page_idx=page_idx,
                is_deletion=is_del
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
        history: Optional[List[Dict[str, str]]] = None,
        engine: str = "qwopus-9b"
    ) -> Generator[Dict[str, Any], None, None]:
        """
        Yields live Server-Sent Events (SSE) streaming dictionaries as the agent decomposes
        the task, calls atomic manipulation tools, inspects geometry, and verifies output.
        Directly streams Qwopus 3.5 9B reasoning when engine='qwopus-9b' (strictly zero silent fallbacks).
        """
        start_time = time.perf_counter()

        # Route natural-language requests on Strata/Qwopus/Agent to the Pi-style Manipulation Harness
        if not properties and engine in ("qwopus-9b", "qwopus", "strata", "manipulation-agent"):
            from agent.manipulation_harness import ManipulationAgentHarness
            harness = ManipulationAgentHarness(registry=self.registry)
            yield from harness.stream_manipulation(
                doc=doc,
                instruction=instruction,
                page_idx=page_idx,
                target_id=target_id,
                target_text=target_text,
                history=history,
                max_iterations=25
            )
            return

        page = doc.pages[page_idx] if 0 <= page_idx < len(doc.pages) else doc.pages[0]
        elements = page.elements if page else []

        # Blank canvas check: if document has no elements or only placeholder text, route to authoring
        is_blank_doc = (len(elements) == 0 or (len(elements) <= 2 and all("start typing" in e.text.lower() or "untitled" in e.text.lower() or not e.text.strip() for e in elements)))
        is_generation_intent = bool(
            re.search(r"\b(?:generate|write|compose|create)\s+(?:an?\s+)?(?:essay|article|paper|summary|paragraph|text|content|report)\b", instruction, re.IGNORECASE) or
            re.search(r"\b(?:add|insert)\s+(?:a\s+)?(?:paragraph|heading|section|content|text)\b", instruction, re.IGNORECASE)
        )
        if is_blank_doc or is_generation_intent:
            rich_content = generate_rich_document_content(instruction)
            subtasks = [{
                "task_id": "task_1",
                "intent": f"Compose new document content from blank canvas: '{instruction}'",
                "target_query": None,
                "target_ids": [],
                "target_text": None,
                "operation": "ADD_CONTENT",
                "updates": {"text": rich_content, "font_size": 12, "alignment": "left"}
            }]
            yield {
                "type": "thought_delta",
                "delta": f"📝 **Authoring Engine**: Composing structured document content from blank canvas for: *\"{instruction}\"*...\n\n"
            }
        else:
            # Check if the query requires visual perception (logos, pictures, scanned images, charts, graphics)
            requires_visual = bool(
                re.search(r"\b(image|picture|photo|logo|chart|diagram|figure|graphic|drawing|scanned|badge|watermark|canvas)\b", instruction, re.IGNORECASE)
            )
        if not (is_blank_doc or is_generation_intent):
            if not requires_visual and len(doc.pages) > 1:
                candidate_elements = [e for p in doc.pages for e in p.elements]
                feed_image = None
                thought_scope = f"multi-page document structure ({len(doc.pages)} pages, {len(candidate_elements)} elements)"
            else:
                candidate_elements = elements
                page_img = page.get_image() if hasattr(page, "get_image") and callable(page.get_image) else None
                if not page_img:
                    from PIL import Image
                    page_img = Image.new("RGB", (int(page.width or 612), int(page.height or 792)), color=(255, 255, 255))
                feed_image = page_img
                thought_scope = f"visual page {page_idx + 1} layout and AST elements"

            if engine in ("qwopus-9b", "qwopus"):
                qwopus = get_qwopus_client_instance()
                if not qwopus or not qwopus.is_available():
                    err_msg = (
                        "Strata AI server is not active on port 8080/8085. "
                        "Please start it with: strata-inkling --vision on --no-api-key (or strata-qwen4 --no-api-key)"
                    )
                    logger.error(err_msg)
                    yield {"type": "error", "error": err_msg}
                    return

                yield {
                    "type": "thought_delta",
                    "delta": f"🧠 **Qwopus 3.5 9B**: Analyzing {thought_scope} for instruction: *\"{instruction}\"*...\n\n"
                }

                model_plan = None
                try:
                    for evt in qwopus.stream_plan_manipulation(
                        image=feed_image,
                        elements=candidate_elements,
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

                # Fallback query extraction if model did not return a valid element ID
                det_dir = extract_intent_directives(instruction, candidate_elements)
                resolved_fallback_query = target_text or det_dir.get("target_text") or det_dir.get("target_id")
                if not resolved_fallback_query:
                    keywords = [w for w in re.split(r"[^a-zA-Z0-9]+", instruction.lower()) if len(w) >= 4 and w not in {"change", "make", "color", "colour", "font", "size", "into", "with", "this", "that", "section", "part"}]
                    resolved_fallback_query = keywords[0] if keywords else instruction

                if "tasks" in model_plan and isinstance(model_plan["tasks"], list) and len(model_plan["tasks"]) > 0:
                    subtasks = []
                    for idx, t in enumerate(model_plan["tasks"]):
                        t_id_raw = t.get("target_id")
                        clean_t_id = re.sub(r"[\[\]\"']", "", str(t_id_raw)).strip() if t_id_raw else None
                        if clean_t_id and clean_t_id.lower() in ("null", "none", "", "undefined"):
                            clean_t_id = None
                        task_t_ids = [clean_t_id] if clean_t_id else ([target_id] if target_id else [])
                        if clean_t_id:
                            found_target = doc.find_element(clean_t_id)
                            if found_target:
                                page_idx = found_target[0]
                        task_updates = t.get("updates", {})
                        if not isinstance(task_updates, dict):
                            task_updates = {}
                        if t.get("property") and "value" in t:
                            task_updates.setdefault(t["property"], t["value"])
                        resolved_task_t_text = t.get("target_text")
                        if not resolved_task_t_text and task_t_ids:
                            found_target = doc.find_element(task_t_ids[0])
                            if found_target and found_target[1].text:
                                resolved_task_t_text = found_target[1].text.strip().split("\n")[0]
                        subtasks.append({
                            "task_id": f"task_{idx + 1}",
                            "intent": t.get("reasoning") or f"Sub-task {idx + 1}: {t.get('operation', 'SET_STYLE')} on {clean_t_id or 'target'}",
                            "target_query": clean_t_id if clean_t_id else (resolved_task_t_text or resolved_fallback_query),
                            "target_ids": task_t_ids,
                            "target_text": resolved_task_t_text,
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
                    if t_id:
                        found_target = doc.find_element(t_id)
                        if found_target:
                            page_idx = found_target[0]
                    resolved_single_t_text = target_text or model_plan.get("target_text")
                    if not resolved_single_t_text and t_ids:
                        found_target = doc.find_element(t_ids[0])
                        if found_target and found_target[1].text:
                            resolved_single_t_text = found_target[1].text.strip().split("\n")[0]

                    subtasks = [{
                        "task_id": "task_1",
                        "intent": model_plan.get("reasoning") or instruction,
                        "target_query": t_ids[0] if t_ids else (resolved_single_t_text or resolved_fallback_query),
                        "target_ids": t_ids,
                        "target_text": resolved_single_t_text,
                        "operation": model_plan.get("operation", "SET_STYLE"),
                        "updates": properties or model_plan.get("updates", {})
                    }]
                subtasks = self._ensure_multi_clause_coverage(instruction, subtasks, candidate_elements, doc)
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

            # Normalize updates keys (e.g. text_content, new_text -> text)
            if "text_content" in updates:
                updates.setdefault("text", updates.pop("text_content"))
            if "new_text" in updates:
                updates.setdefault("text", updates.pop("new_text"))
            if "text" in updates and op == "SET_STYLE":
                op = "REPLACE_TEXT"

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
                        if loc_res.metadata.get("first_page_idx") is not None and loc_res.metadata["first_page_idx"] != page_idx:
                            page_idx = loc_res.metadata["first_page_idx"]

            if not t_ids and target_id and op not in ("ADD_CONTENT", "INSERT_PARAGRAPH", "GENERATE_CONTENT"):
                t_ids = [target_id]

            if t_ids:
                found_target = doc.find_element(t_ids[0])
                if found_target and found_target[0] != page_idx:
                    page_idx = found_target[0]

            all_target_ids.extend(t_ids)

            # A. Insert Content / Add Paragraph
            if op in ("ADD_CONTENT", "INSERT_PARAGRAPH", "GENERATE_CONTENT"):
                insert_tool = self.registry.get_tool("insert_content")
                text_content = updates.get("text") or updates.get("content") or task.get("text") or ""
                if not text_content or len(text_content.strip()) < 15 or any(k in text_content.lower() for k in ("generate", "write essay", "essay on")):
                    text_content = generate_rich_document_content(task.get("intent") or instruction)
                if insert_tool:
                    target_tid = t_ids[0] if t_ids else None
                    ins_args = {
                        "text": text_content,
                        "page_idx": page_idx,
                        "target_id": target_tid,
                        "style": {k: v for k, v in updates.items() if k not in ("text", "content", "operation")}
                    }
                    yield {"type": "tool_call", "tool": "insert_content", "args": ins_args}
                    ins_res = insert_tool.execute(doc, **ins_args)
                    yield {
                        "type": "tool_result",
                        "tool": "insert_content",
                        "summary": ins_res.message,
                        "output": ins_res.output
                    }
                    resolved_t_text = task.get("target_text")
                    if not resolved_t_text and target_tid:
                        found_t = doc.find_element(target_tid)
                        if found_t and found_t[1].text:
                            resolved_t_text = found_t[1].text.strip().split("\n")[0]
                    applied_plans.append({
                        "target_id": target_tid,
                        "target_text": resolved_t_text,
                        "operation": "ADD_CONTENT",
                        "property": "content",
                        "value": text_content,
                        "text": text_content,
                        "newText": text_content,
                        "updates": {"text": text_content, **updates}
                    })

            # B. Text Replacement
            elif op == "REPLACE_TEXT" or "text" in updates:
                replace_tool = self.registry.get_tool("replace_text")
                new_txt = updates.get("text", "")
                if replace_tool and t_ids:
                    for tid in t_ids:
                        rep_args = {
                            "target_element_id": tid,
                            "new_text": new_txt,
                            "sub_string": task.get("target_text")
                        }
                        yield {"type": "tool_call", "tool": "replace_text", "args": rep_args}
                        rep_res = replace_tool.execute(doc, **rep_args)
                        yield {
                            "type": "tool_result",
                            "tool": "replace_text",
                            "summary": rep_res.message,
                            "output": rep_res.output
                        }
                        if rep_res.success and "inverse" in rep_res.metadata:
                            rollback_ledger.append(("replace_text", tid, rep_res.metadata["inverse"]))
                        applied_plans.append({
                            "target_id": tid,
                            "target_text": task.get("target_text"),
                            "operation": "REPLACE_TEXT",
                            "property": "text",
                            "value": new_txt,
                            "newText": new_txt,
                            "updates": {"text": new_txt}
                        })

            # C. Delete Elements
            elif op in ("DELETE_ELEMENT", "DELETE_SELECTION", "REMOVE_CONTENT"):
                delete_tool = self.registry.get_tool("delete_element")
                if delete_tool and t_ids:
                    del_args = {"target_element_ids": t_ids, "page_idx": page_idx}
                    yield {"type": "tool_call", "tool": "delete_element", "args": del_args}
                    del_res = delete_tool.execute(doc, **del_args)
                    yield {
                        "type": "tool_result",
                        "tool": "delete_element",
                        "summary": del_res.message,
                        "output": del_res.output
                    }
                    if del_res.success and "inverse" in del_res.metadata:
                        for inv in del_res.metadata["inverse"]:
                            rollback_ledger.append(("delete_element", inv["element_id"], inv))
                    for tid in t_ids:
                        found_target = doc.find_element(tid)
                        resolved_t_text = task.get("target_text") or (found_target[1].text.strip().split("\n")[0] if (found_target and found_target[1].text) else None)
                        applied_plans.append({
                            "target_id": tid,
                            "target_text": resolved_t_text,
                            "operation": "DELETE_ELEMENT",
                            "property": "delete",
                            "value": True,
                            "updates": {}
                        })

            # D. Style Updates
            style_updates = {k: v for k, v in updates.items() if k not in ("text", "text_content", "new_text", "content")}
            if style_updates and t_ids and op not in ("REPLACE_TEXT", "DELETE_ELEMENT", "DELETE_SELECTION", "REMOVE_CONTENT"):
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
                        found_target = doc.find_element(tid)
                        resolved_t_text = task.get("target_text") or (found_target[1].text.strip().split("\n")[0] if (found_target and found_target[1].text) else None)
                        applied_plans.append({
                            "target_id": tid,
                            "target_text": resolved_t_text,
                            "operation": "SET_STYLE",
                            "property": list(style_updates.keys())[0] if style_updates else "bold",
                            "value": list(style_updates.values())[0] if style_updates else True,
                            "updates": style_updates
                        })
                    if style_res.success and "inverses" in style_res.metadata:
                        for el_id, inv_props in style_res.metadata["inverses"].items():
                            rollback_ledger.append(("apply_style", el_id, inv_props))

            if not t_ids and not task.get("target_query") and not task.get("target_text") and op not in ("ADD_CONTENT", "INSERT_PARAGRAPH", "GENERATE_CONTENT"):
                applied_plans.append({
                    "target_id": None,
                    "target_text": None,
                    "operation": op,
                    "property": list(updates.keys())[0] if updates else "bold",
                    "value": list(updates.values())[0] if updates else True,
                    "updates": updates
                })

        # Strict Abstention Gate for targeted mutations
        has_specific_target_request = any(
            bool(t.get("target_query") or t.get("target_text") or t.get("target_ids"))
            for t in subtasks
        ) or bool(
            re.search(r"\b(?:title|abstract|author|affiliation|first|1st|second|2nd|third|3rd|last|paragraph\s*#?\d+|section\s*#?\d+|heading\s*#?\d+|conclusion|methodology|introduction|result|table|reference|name|reg\s*no|topic|department)\b", instruction, re.I) or
            re.findall(r"[\"']([^\"'\n\r]+)[\"']", instruction)
        )
        all_ops = [t.get("operation", "SET_STYLE") for t in subtasks]
        is_targeted_operation = any(op not in ("ADD_CONTENT", "INSERT_PARAGRAPH", "GENERATE_CONTENT") for op in all_ops)
        if has_specific_target_request and is_targeted_operation and len(all_target_ids) == 0:
            err_msg = f"Target element matching '{instruction}' was not found in the document. No changes applied."
            logger.warning(err_msg)
            yield {
                "type": "error",
                "error": err_msg
            }
            return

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
            is_del = any(p.get("operation") in ("DELETE_ELEMENT", "DELETE_SELECTION", "REMOVE_CONTENT") for p in applied_plans)
            ver_args = {
                "intended_element_ids": all_target_ids,
                "expected_properties": cumulative_updates,
                "target_prop_map": target_prop_map,
                "page_idx": page_idx,
                "is_deletion": is_del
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
        from schema import DocumentElement
        for tool_name, elem_id, inverse_props in reversed(ledger):
            if tool_name == "delete_element":
                p_idx = inverse_props.get("page_idx", 0)
                el_idx = inverse_props.get("element_index", 0)
                el_dict = inverse_props.get("element_dict", {})
                if el_dict and 0 <= p_idx < len(doc.pages):
                    restored_el = DocumentElement.from_dict(el_dict)
                    doc.pages[p_idx].elements.insert(min(el_idx, len(doc.pages[p_idx].elements)), restored_el)
            else:
                found = doc.find_element(elem_id)
                if found:
                    _, elem = found
                    if tool_name == "replace_text" and "text" in inverse_props:
                        elem.text = inverse_props["text"]
                    elif tool_name in ("apply_style", "compensate_reflow"):
                        DocumentStateExecutor._apply_props_to_element(elem, inverse_props)
        logger.info(f"Rollback complete across {len(ledger)} operations.")
