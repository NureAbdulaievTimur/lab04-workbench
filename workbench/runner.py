"""ADK runner wrappers for executing single agents and workflows."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from time import perf_counter
from typing import Any

from google.adk.agents.base_agent import BaseAgent
from google.adk.runners import InMemoryRunner
from google.genai import types


@dataclass
class RunResult:
    """Captured result and telemetry from an ADK agent or workflow run."""

    state: dict[str, Any]
    trace: list[dict[str, Any]]
    final_text: str
    tool_outputs: list[dict[str, Any]]
    llm_calls: int
    tokens: int
    seconds: float


def _extract_event_details(event: Any) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]], bool]:
    """Extracts text, function calls, function responses, and LLM-response flag from an event."""
    content = getattr(event, "content", None)
    author = str(getattr(event, "author", None) or "")
    parts = getattr(content, "parts", None) or []

    texts: list[str] = []
    fn_calls: list[dict[str, Any]] = []
    fn_responses: list[dict[str, Any]] = []

    for part in parts:
        text = getattr(part, "text", None)
        if text:
            texts.append(str(text))
        fc = getattr(part, "function_call", None)
        if fc is not None:
            fn_calls.append({"name": getattr(fc, "name", ""), "args": getattr(fc, "args", {})})
        fr = getattr(part, "function_response", None)
        if fr is not None:
            fn_responses.append(
                {
                    "name": getattr(fr, "name", ""),
                    "response": getattr(fr, "response", None),
                    "author": author,
                }
            )

    has_llm_output = author != "user" and (bool(texts) or bool(fn_calls))
    return "\n".join(texts).strip(), fn_calls, fn_responses, has_llm_output


async def run_agent_async(
    agent: BaseAgent,
    prompt: str,
    *,
    app_name: str = "workbench",
    user_id: str = "user",
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> RunResult:
    """Executes an ADK agent or workflow asynchronously and captures trace and metrics."""
    start = perf_counter()
    runner = InMemoryRunner(agent=agent, app_name=app_name)
    session = await runner.session_service.create_session(app_name=app_name, user_id=user_id)
    new_message = types.Content(role="user", parts=[types.Part.from_text(text=prompt)])

    trace: list[dict[str, Any]] = []
    tool_outputs: list[dict[str, Any]] = []
    final_text = ""
    llm_calls = 0
    tokens = 0

    async for event in runner.run_async(
        user_id=user_id,
        session_id=session.id,
        new_message=new_message,
    ):
        author = str(getattr(event, "author", None) or "")
        text, fn_calls, fn_responses, has_llm_output = _extract_event_details(event)

        usage = getattr(event, "usage_metadata", None)
        event_tokens = 0
        if usage is not None:
            total = getattr(usage, "total_token_count", None)
            if total is not None:
                event_tokens = int(total)
            else:
                prompt_t = int(getattr(usage, "prompt_token_count", 0) or 0)
                cand_t = int(getattr(usage, "candidates_token_count", 0) or 0)
                event_tokens = prompt_t + cand_t
            tokens += event_tokens
            llm_calls += 1
        elif has_llm_output:
            llm_calls += 1

        if fn_responses:
            tool_outputs.extend(fn_responses)

        if author != "user" and text:
            final_text = text

        node = (event.node_info.path or "").split("/")[-1] if getattr(event, "node_info", None) else ""
        record: dict[str, Any] = {
            "author": author,
            "node": node,
            "text": text,
            "function_calls": [fc["name"] for fc in fn_calls],
            "function_responses": [fr["name"] for fr in fn_responses],
            "tokens": event_tokens,
        }
        trace.append(record)
        if on_event is not None:
            on_event(record)

    final_session = await runner.session_service.get_session(
        app_name=app_name,
        user_id=user_id,
        session_id=session.id,
    )
    state = dict(final_session.state) if final_session and final_session.state else {}
    if not final_text and state.get("report"):
        final_text = str(state["report"])

    elapsed = perf_counter() - start
    return RunResult(
        state=state,
        trace=trace,
        final_text=final_text,
        tool_outputs=tool_outputs,
        llm_calls=llm_calls,
        tokens=tokens,
        seconds=elapsed,
    )


def run_agent(
    agent: BaseAgent,
    prompt: str,
    *,
    app_name: str = "workbench",
    user_id: str = "user",
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> RunResult:
    """Synchronous wrapper around `run_agent_async`."""
    coro = run_agent_async(
        agent,
        prompt,
        app_name=app_name,
        user_id=user_id,
        on_event=on_event,
    )
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()
