import base64
import binascii
import json
import time
from typing import Any, AsyncIterator, Optional

import httpx

from .config import Settings


class AgentRouterError(RuntimeError):
    """Base error for the configured AgentRouter AI provider."""


class AITimeoutError(AgentRouterError):
    """The AI provider request timed out."""


class AIRateLimitError(AgentRouterError):
    """The AI provider rate-limited the request."""


class AIAuthenticationError(AgentRouterError):
    """Invalid or missing AI provider credentials."""


class AIUnavailableError(AgentRouterError):
    """The AI provider is unavailable (overloaded / maintenance)."""


class AIMalformedResponseError(AgentRouterError):
    """The AI provider returned a malformed or unexpected response."""


class ToolCallResult(dict):
    """Structured result of executing an approved robot function."""

    def __init__(self, call_id: str, name: str, arguments: dict,
                 result: Any = None, error: str | None = None,
                 ok: bool = True):
        super().__init__(
            {
                "call_id": call_id,
                "name": name,
                "arguments": arguments,
                "result": result,
                "error": error,
                "ok": ok,
            }
        )


class AIResponse(dict):
    """Structured response from the external AI provider."""

    def __init__(self, content: str | None = None,
                 tool_calls: list[dict] | None = None,
                 raw: dict | None = None,
                 error: str | None = None):
        super().__init__(
            {
                "content": content,
                "tool_calls": tool_calls,
                "raw": raw,
                "error": error,
            }
        )


def _credentials(settings: Settings) -> tuple[str, str]:
    if not settings.agentrouter_api_key:
        raise AIAuthenticationError("AGENTROUTER_API_KEY is not configured.")
    if not settings.agentrouter_base_url:
        raise AIAuthenticationError("AGENTROUTER_BASE_URL is not configured.")
    return settings.agentrouter_base_url.rstrip("/"), settings.agentrouter_api_key


def _map_provider_error(exc: httpx.RequestError | httpx.HTTPStatusError) -> AgentRouterError:
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        body = exc.response.text[:500]
        if status == 401:
            return AIAuthenticationError(f"AgentRouter invalid credentials (HTTP 401): {body}")
        if status == 429:
            return AIRateLimitError(f"AgentRouter rate limited (HTTP 429): {body}")
        if status in (502, 503, 504):
            return AIUnavailableError(f"AgentRouter unavailable (HTTP {status}): {body}")
        return AgentRouterError(f"AgentRouter returned HTTP {status}: {body}")
    if isinstance(exc, httpx.TimeoutException):
        return AITimeoutError(f"AgentRouter request timed out: {exc}")
    return AgentRouterError(f"AgentRouter request failed: {exc}")


async def _request(settings: Settings, method: str, path: str, **kwargs):
    base_url, api_key = _credentials(settings)
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    headers.update(kwargs.pop("headers", {}))
    timeout = kwargs.pop("timeout", 30)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.request(
                method,
                f"{base_url}/{path.lstrip('/')}",
                headers=headers,
                **kwargs,
            )
            response.raise_for_status()
            return response.json()
    except httpx.HTTPStatusError as exc:
        raise _map_provider_error(exc) from exc
    except httpx.TimeoutException as exc:
        raise AITimeoutError(f"AgentRouter request timed out: {exc}") from exc
    except httpx.RequestError as exc:
        raise AgentRouterError(f"AgentRouter request failed: {exc}") from exc


async def list_models(settings: Settings) -> list[dict]:
    data = await _request(settings, "GET", "/models")
    if not isinstance(data, dict) or not isinstance(data.get("data"), list):
        raise AgentRouterError("AgentRouter returned an unexpected model-catalog response.")
    return data["data"]


async def create_embedding(settings: Settings, text: str) -> list[float]:
    if not settings.memory_embedding_model:
        raise AgentRouterError("MEMORY_EMBEDDING_MODEL is not configured.")
    data = await _request(
        settings,
        "POST",
        "/embeddings",
        json={"model": settings.memory_embedding_model, "input": text},
    )
    try:
        embedding = data["data"][0]["embedding"]
        if not isinstance(embedding, list) or not embedding:
            raise TypeError("embedding must be a non-empty vector")
        vector = [float(value) for value in embedding]
        if not all(value == value for value in vector):
            raise ValueError("embedding contains a non-finite value")
        return vector
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise AgentRouterError("AgentRouter returned an invalid embedding response.") from exc


async def _completion(settings: Settings, model: str, content: str | list[dict]) -> str:
    if not model:
        raise AgentRouterError("The requested AgentRouter model is not configured.")
    data = await _request(
        settings,
        "POST",
        "/chat/completions",
        json={"model": model, "messages": [{"role": "user", "content": content}]},
    )
    try:
        response_content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise AgentRouterError("AgentRouter returned an unexpected response shape.") from exc
    if isinstance(response_content, str):
        return response_content
    if isinstance(response_content, list):
        return "\n".join(
            item["text"] for item in response_content
            if isinstance(item, dict) and isinstance(item.get("text"), str)
        )
    raise AgentRouterError("AgentRouter returned an unsupported message content type.")


async def chat(settings: Settings, message: str) -> str:
    return await _completion(settings, settings.agentrouter_model, message)


async def verify_vision_model(settings: Settings) -> str:
    if not settings.agentrouter_vision_model:
        raise AgentRouterError("AGENTROUTER_VISION_MODEL is not configured.")
    # A fixed, public 1x1 PNG is used only to verify image-input acceptance.
    sample_png = (
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4"
        "z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC"
    )
    try:
        base64.b64decode(sample_png, validate=True)
    except binascii.Error as exc:
        raise AgentRouterError("Internal vision verification image is invalid.") from exc
    answer = await _completion(
        settings,
        settings.agentrouter_vision_model,
        [
            {"type": "text", "text": "Describe the image in a few words."},
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/png;base64,{sample_png}"},
            },
        ],
    )
    if not answer.strip():
        raise AgentRouterError("Vision verification received an empty model response.")
    return answer


async def analyze_image(settings: Settings, prompt: str, media_type: str, image_b64: str) -> str:
    if media_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise AgentRouterError("Supported image types are JPEG, PNG, and WebP.")
    try:
        base64.b64decode(image_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise AgentRouterError("image_base64 must contain valid base64 data.") from exc
    return await _completion(
        settings,
        settings.agentrouter_vision_model,
        [
            {"type": "text", "text": prompt},
            {
                "type": "image_url",
                "image_url": {
                    "url": f"data:{media_type};base64,{image_b64}",
                },
            },
        ],
    )


def _extract_tool_calls(message: dict) -> list[dict]:
    calls: list[dict] = []
    tool_calls = message.get("tool_calls")
    if not isinstance(tool_calls, list):
        return calls
    for call in tool_calls:
        if not isinstance(call, dict):
            continue
        call_id = call.get("id")
        fn = call.get("function", {})
        if not call_id or not isinstance(fn, dict):
            continue
        name = fn.get("name")
        arguments_raw = fn.get("arguments", "{}")
        try:
            arguments = json.loads(arguments_raw) if isinstance(arguments_raw, str) else arguments_raw
        except (json.JSONDecodeError, TypeError):
            arguments = {"_raw": arguments_raw}
        if not isinstance(arguments, dict):
            arguments = {"_raw": str(arguments_raw)}
        calls.append({"call_id": str(call_id), "name": name or "", "arguments": arguments})
    return calls


async def _completion_full(settings: Settings, model: str,
                           content: str | list[dict]) -> str:
    """Preserve the original single-turn completion behaviour."""
    return await _completion(settings, model, content)


async def chat_completion(
    settings: Settings,
    messages: list[dict],
    *,
    model: str | None = None,
    tools: list[dict] | None = None,
    tool_choice: str | dict | None = None,
    temperature: float = 0.7,
    max_tokens: int | None = None,
    stream: bool = False,
    timeout: int = 30,
) -> AIResponse:
    """Send a conversation to the configured external AI provider.

    Returns an AIResponse with content and/or structured tool_calls. The
    provider must remain AgentRouter (OpenAI-compatible chat/completions).
    No local model is substituted for the configured provider.
    """
    if not model:
        model = settings.agentrouter_model
    if not model:
        raise AgentRouterError("The requested AgentRouter model is not configured.")

    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "stream": stream,
    }
    if max_tokens:
        payload["max_tokens"] = max_tokens
    if tools:
        payload["tools"] = tools
    if tool_choice is not None:
        payload["tool_choice"] = tool_choice

    try:
        data = await _request(
            settings,
            "POST",
            "/chat/completions",
            json=payload,
            timeout=timeout,
        )
    except AgentRouterError:
        raise

    try:
        choices = data["choices"]
        if not isinstance(choices, list) or not choices:
            raise AIMalformedResponseError("AgentRouter returned an empty choices list.")
        message = choices[0].get("message", {})
        if not isinstance(message, dict):
            raise AIMalformedResponseError("AgentRouter returned an invalid message object.")
        content = message.get("content")
        tool_calls = _extract_tool_calls(message)
        return AIResponse(
            content=content if isinstance(content, str) else None,
            tool_calls=tool_calls or None,
            raw=data,
        )
    except (KeyError, IndexError, TypeError) as exc:
        raise AIMalformedResponseError("AgentRouter returned an unexpected response shape.") from exc


async def chat_completion_stream(
    settings: Settings,
    messages: list[dict],
    *,
    model: str | None = None,
    tools: list[dict] | None = None,
    tool_choice: str | dict | None = None,
    temperature: float = 0.7,
    max_tokens: int | None = None,
    timeout: int = 60,
) -> AsyncIterator[str]:
    """Stream text deltas from the external AI provider.

    Yields content delta strings. Tool calls are not streamed; use
    chat_completion for structured tool invocation.
    """
    if not model:
        model = settings.agentrouter_model
    if not model:
        raise AgentRouterError("The requested AgentRouter model is not configured.")

    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "stream": True,
    }
    if max_tokens:
        payload["max_tokens"] = max_tokens
    if tools:
        payload["tools"] = tools
    if tool_choice is not None:
        payload["tool_choice"] = tool_choice

    try:
        data = await _request(
            settings,
            "POST",
            "/chat/completions",
            json=payload,
            timeout=timeout,
        )
    except AgentRouterError:
        raise

    # _request fully reads the JSON body. For true token streaming the provider
    # must expose an SSE/text event stream; AgentRouter's aggregate endpoint
    # returns a complete JSON object, so we yield the full content once.
    try:
        choices = data["choices"]
        message = choices[0].get("message", {})
        content = message.get("content")
        if isinstance(content, str):
            yield content
    except (KeyError, IndexError, TypeError) as exc:
        raise AIMalformedResponseError("AgentRouter streaming returned an unexpected response shape.") from exc
