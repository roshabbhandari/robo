"""Bounded structured tool-calling for read-only assistant capabilities."""
from __future__ import annotations

import json
from typing import Awaitable, Callable

from .agentrouter import AgentRouterError, chat_completion
from .config import Settings


ToolHandler = Callable[[dict], Awaitable[dict]]

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "get_local_time",
            "description": "Read the backend clock in the configured timezone.",
            "parameters": {
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": (
                "Fetch current conditions and forecast for a location. When "
                "reporting these results, identify Open-Meteo.com as the source."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "location": {
                        "type": "string",
                        "description": "City or place name, up to 120 characters.",
                    }
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_hardware_status",
            "description": "Read configured component states and latest telemetry.",
            "parameters": {
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_system_diagnostics",
            "description": "Read current controller and sensor diagnostic status.",
            "parameters": {
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_music_status",
            "description": "Read current music player state without changing playback.",
            "parameters": {
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        },
    },
]


async def chat_with_tools(
    settings: Settings,
    messages: list[dict],
    handlers: dict[str, ToolHandler],
    *,
    max_rounds: int = 2,
    max_tool_calls_per_round: int = 4,
    timeout: int = 45,
) -> dict:
    """Run provider tool calls only against explicitly registered handlers."""
    transcript = list(messages)
    executed: list[dict] = []
    for round_index in range(max_rounds + 1):
        response = await chat_completion(
            settings,
            transcript,
            tools=TOOL_DEFINITIONS,
            temperature=0.4,
            max_tokens=300,
            timeout=timeout,
        )
        calls = response.get("tool_calls") or []
        if not isinstance(calls, list):
            raise AgentRouterError("AgentRouter returned an invalid tool-call collection.")
        if not calls:
            content = (response.get("content") or "").strip()
            if not content:
                raise AgentRouterError("AgentRouter returned no final assistant text.")
            return {"content": content, "tool_calls": executed}
        if round_index == max_rounds:
            raise AgentRouterError(
                "AgentRouter did not produce a final answer within the tool-call limit."
            )
        if len(calls) > max_tool_calls_per_round:
            raise AgentRouterError(
                f"AgentRouter requested {len(calls)} tools; the limit is "
                f"{max_tool_calls_per_round} per response."
            )
        if len(executed) + len(calls) > max_tool_calls_per_round * max_rounds:
            raise AgentRouterError("AgentRouter exceeded the total tool-call limit.")

        raw = response.get("raw") or {}
        choices = raw.get("choices") if isinstance(raw, dict) else None
        message = choices[0].get("message") if isinstance(choices, list) and choices else None
        if not isinstance(message, dict):
            raise AgentRouterError(
                "AgentRouter returned tool calls without a valid assistant message."
            )
        transcript.append(message)
        for call in calls:
            result = await _execute(call, handlers)
            executed.append(result)
            transcript.append(
                {
                    "role": "tool",
                    "tool_call_id": result["call_id"],
                    "content": json.dumps(result, ensure_ascii=False, default=str),
                }
            )
    raise AgentRouterError("AgentRouter did not produce a final answer within the tool-call limit.")


async def _execute(call: dict, handlers: dict[str, ToolHandler]) -> dict:
    if not isinstance(call, dict):
        return {
            "call_id": "",
            "name": "",
            "arguments": {},
            "ok": False,
            "error": "Malformed tool call; no action was taken.",
        }
    call_id = str(call.get("call_id") or "")
    name = str(call.get("name") or "")
    arguments = call.get("arguments")
    if not call_id or not isinstance(arguments, dict):
        return {
            "call_id": call_id,
            "name": name,
            "arguments": {},
            "ok": False,
            "error": "Malformed tool call; no action was taken.",
        }
    handler = handlers.get(name)
    if handler is None:
        return {
            "call_id": call_id,
            "name": name,
            "arguments": arguments,
            "ok": False,
            "error": "Tool is not registered; no action was taken.",
        }
    try:
        result = await handler(arguments)
    except (TypeError, ValueError, KeyError) as exc:
        return {
            "call_id": call_id,
            "name": name,
            "arguments": arguments,
            "ok": False,
            "error": str(exc),
        }
    result_ok = not (isinstance(result, dict) and result.get("ok") is False)
    response = {
        "call_id": call_id,
        "name": name,
        "arguments": arguments,
        "ok": result_ok,
        "result": result,
    }
    if not result_ok:
        response["error"] = str(result.get("error", "The requested tool failed."))
    return response
