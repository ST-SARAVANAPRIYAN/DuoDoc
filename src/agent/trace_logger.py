"""
Structured JSONL trace logger for Understanding and Manipulation agent runs.
Records prompts, thinking text, tool calls/results, final answers, and latency
to logs/agent_traces.jsonl and emits a concise summary line to the backend logger.
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("AgentTrace")

TRACE_LOG_PATH = Path(__file__).resolve().parents[2] / "logs" / "agent_traces.jsonl"


def log_agent_trace(
    mode: str,
    document_id: str,
    model_id: str,
    prompt: str,
    thoughts: str,
    steps: List[Dict[str, Any]],
    final_answer: str,
    latency_ms: float,
    extra: Optional[Dict[str, Any]] = None,
) -> None:
    """Appends a structured JSONL trace record and logs a concise terminal summary."""
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "mode": mode,
        "document_id": document_id,
        "model_id": model_id,
        "prompt": prompt,
        "thoughts": thoughts,
        "steps": steps,
        "final_answer": final_answer,
        "latency_ms": round(latency_ms, 2),
    }
    if extra:
        record.update(extra)

    try:
        TRACE_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with TRACE_LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception as ex:
        logger.debug(f"Failed to write agent trace log: {ex}")

    tool_names = [s.get("tool") for s in steps if s.get("tool")]
    logger.info(
        f"[{mode}] doc={document_id} model={model_id} tools={tool_names} "
        f"thought_chars={len(thoughts)} answer_chars={len(final_answer)} ({latency_ms:.0f}ms)"
    )
