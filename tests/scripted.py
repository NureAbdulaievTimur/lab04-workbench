"""Offline scripted BaseLlm implementations for deterministic testing and demo mode."""

from __future__ import annotations

import re
from collections.abc import AsyncGenerator, Callable
from typing import Any

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import BaseModel, PrivateAttr

SOURCE_ATTR_RE = re.compile(r'<fragment\s+source="([^"]+)"')


def _to_text(item: str | BaseModel) -> str:
    if isinstance(item, BaseModel):
        return item.model_dump_json()
    return str(item)


class ScriptedLlm(BaseLlm):
    """Deterministic BaseLlm that matches system_instruction substrings to scripted outputs."""

    model: str = "scripted-llm"
    _routes: list[tuple[str, list[str | BaseModel]]] = PrivateAttr(default_factory=list)
    _cursors: dict[int, int] = PrivateAttr(default_factory=dict)

    def __init__(
        self,
        routes: list[tuple[str, str | BaseModel | list[str | BaseModel]]],
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        normalized: list[tuple[str, list[str | BaseModel]]] = []
        for pattern, payload in routes:
            items = payload if isinstance(payload, list) else [payload]
            normalized.append((pattern, items))
        self._routes = normalized
        self._cursors = {}

    async def generate_content_async(
        self,
        llm_request: LlmRequest,
        stream: bool = False,
    ) -> AsyncGenerator[LlmResponse, None]:
        sys_instr = ""
        if llm_request.config and llm_request.config.system_instruction:
            sys_instr = str(llm_request.config.system_instruction)

        chosen = "Scripted fallback response."
        for idx, (pattern, items) in enumerate(self._routes):
            if pattern in sys_instr:
                cursor = self._cursors.get(idx, 0)
                item = items[min(cursor, len(items) - 1)]
                self._cursors[idx] = cursor + 1
                chosen = _to_text(item)
                break

        yield LlmResponse(
            content=types.Content(
                role="model",
                parts=[types.Part.from_text(text=chosen)],
            ),
            usage_metadata=types.GenerateContentResponseUsageMetadata(
                prompt_token_count=15,
                candidates_token_count=25,
                total_token_count=40,
            ),
        )


class ToolCallingLlm(BaseLlm):
    """Deterministic BaseLlm for kb_assistant that calls search_knowledge and cites sources."""

    model: str = "tool-calling-llm"
    _formatter: Callable[[str, list[str]], str] | None = PrivateAttr(default=None)

    def __init__(
        self,
        formatter: Callable[[str, list[str]], str] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self._formatter = formatter

    async def generate_content_async(
        self,
        llm_request: LlmRequest,
        stream: bool = False,
    ) -> AsyncGenerator[LlmResponse, None]:
        tool_texts: list[str] = []
        user_query = ""

        for content in llm_request.contents or []:
            for part in content.parts or []:
                if getattr(part, "text", None) and content.role == "user":
                    user_query = str(part.text)
                fr = getattr(part, "function_response", None)
                if fr is not None:
                    resp = getattr(fr, "response", None)
                    if isinstance(resp, dict):
                        tool_texts.append(str(resp.get("result") or resp))
                    else:
                        tool_texts.append(str(resp or ""))

        if not tool_texts:
            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part.from_function_call(
                            name="search_knowledge",
                            args={"query": user_query or "ink", "tag": ""},
                        )
                    ],
                ),
                usage_metadata=types.GenerateContentResponseUsageMetadata(
                    prompt_token_count=10,
                    candidates_token_count=10,
                    total_token_count=20,
                ),
            )
            return

        joined = "\n".join(tool_texts)
        sources = SOURCE_ATTR_RE.findall(joined)
        if self._formatter is not None:
            answer_text = self._formatter(joined, sources)
        elif sources:
            cite_str = ", ".join(sources[:2])
            answer_text = (
                f"Згідно з проєктною базою знань, знайдено відповідні правила у {cite_str}."
            )
        else:
            answer_text = "У базі знань не знайдено інформації за цим запитом (NOT_FOUND)."

        yield LlmResponse(
            content=types.Content(
                role="model",
                parts=[types.Part.from_text(text=answer_text)],
            ),
            usage_metadata=types.GenerateContentResponseUsageMetadata(
                prompt_token_count=20,
                candidates_token_count=20,
                total_token_count=40,
            ),
        )
