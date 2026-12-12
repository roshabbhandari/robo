import asyncio

from app.ai_tools import TOOL_DEFINITIONS, chat_with_tools


def _tool_response(name, arguments):
    call = {
        "call_id": "call-1",
        "name": name,
        "arguments": arguments,
    }
    return {
        "content": None,
        "tool_calls": [call],
        "raw": {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call-1",
                                "type": "function",
                                "function": {
                                    "name": name,
                                    "arguments": "{}",
                                },
                            }
                        ],
                    }
                }
            ]
        },
    }


def test_chat_with_tools_executes_only_registered_handler(monkeypatch):
    calls = []

    async def handler(arguments):
        calls.append(arguments)
        return {"temperature": 22.5}

    responses = [
        _tool_response("read_temperature", {}),
        {"content": "The room is 22.5 degrees.", "tool_calls": None},
    ]

    async def fake_completion(settings, messages, **kwargs):
        return responses.pop(0)

    monkeypatch.setattr("app.ai_tools.chat_completion", fake_completion)
    result = asyncio.run(
        chat_with_tools(
            object(),
            [{"role": "user", "content": "What's the temperature?"}],
            {"read_temperature": handler},
        )
    )

    assert result["content"] == "The room is 22.5 degrees."
    assert result["tool_calls"][0]["ok"] is True
    assert calls == [{}]


def test_unknown_ai_tool_is_rejected_without_execution(monkeypatch):
    responses = [
        _tool_response("move_motors", {"action": "FORWARD"}),
        {"content": "I cannot execute that tool.", "tool_calls": None},
    ]

    async def fake_completion(settings, messages, **kwargs):
        if len(responses) == 1:
            tool_messages = [message for message in messages if message.get("role") == "tool"]
            assert tool_messages
            assert '"ok": false' in tool_messages[0]["content"]
        return responses.pop(0)

    monkeypatch.setattr("app.ai_tools.chat_completion", fake_completion)
    result = asyncio.run(
        chat_with_tools(object(), [{"role": "user", "content": "Move forward"}], {})
    )

    assert result["content"] == "I cannot execute that tool."
    assert result["tool_calls"][0]["ok"] is False
    assert "not registered" in result["tool_calls"][0]["error"]


def test_chat_with_tools_rejects_excessive_tool_requests(monkeypatch):
    response = _tool_response("read_temperature", {})
    response["tool_calls"] = response["tool_calls"] * 6

    async def fake_completion(settings, messages, **kwargs):
        return response

    monkeypatch.setattr("app.ai_tools.chat_completion", fake_completion)
    try:
        asyncio.run(
            chat_with_tools(
                object(),
                [{"role": "user", "content": "Read everything"}],
                {},
            )
        )
    except RuntimeError as exc:
        assert "limit is 5" in str(exc)
    else:
        raise AssertionError("Excessive tool calls must be rejected.")



def test_ai_tool_registry_includes_web_music_and_display_but_not_raw_hardware():
    names = {
        item["function"]["name"]
        for item in TOOL_DEFINITIONS
    }

    assert {
        "get_hardware_status",
        "search_web",
        "search_music",
        "play_music_result",
        "queue_music_result",
        "control_music",
        "set_display_expression",
        "set_display_screen",
    }.issubset(names)
    assert not {
        "write_gpio",
        "move_motors",
        "control_servo",
        "run_firmware_code",
    }.intersection(names)
