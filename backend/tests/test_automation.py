import asyncio
from datetime import datetime, timezone

import pytest

from app.automation import AutomationStore


@pytest.fixture
def store(tmp_path):
    return AutomationStore(
        store_path=tmp_path / "automations.json",
        history_path=tmp_path / "automation_history.json",
    )


def test_create_update_delete(store):
    auto = store.create({
        "name": "test notification",
        "trigger": {"type": "manual"},
        "actions": [{"type": "notify", "params": {"message": "hello"}}],
    })
    assert auto["name"] == "test notification"

    updated = store.update(auto["id"], {"name": "updated notification", "cooldown_seconds": 5})
    assert updated["name"] == "updated notification"
    assert updated["cooldown_seconds"] == 5

    assert store.delete(auto["id"]) is True
    with pytest.raises(KeyError):
        store.get(auto["id"])


def test_first_automation_run_is_not_blocked_by_system_uptime(store, monkeypatch):
    from app import automation as automation_module

    auto = store.create({
        "name": "first run",
        "trigger": {"type": "manual"},
        "actions": [{"type": "notify", "params": {"message": "ready"}}],
        "cooldown_seconds": 30,
    })
    monkeypatch.setattr(automation_module.time, "monotonic", lambda: 5.0)
    assert store.can_run(auto["id"]) is True


def test_conditions_and_cooldown(store):
    auto = store.create({
        "name": "temperature notice",
        "trigger": {"type": "manual"},
        "conditions": [{"field": "temp", "op": ">", "value": 20}],
        "actions": [{"type": "notify", "params": {"message": "It is hot."}}],
        "cooldown_seconds": 30,
    })

    class DummyState:
        def add_log(self, *args, **kwargs):
            return None

    skipped = store.execute(auto["id"], "manual", {"temp": 10}, DummyState(), None)
    assert skipped["status"] == "skipped"

    partial = store.execute(auto["id"], "manual", {"temp": 30}, DummyState(), None)
    assert partial["status"] == "partial"
    assert "Notification delivery is unavailable" in partial["errors"][0]
    assert store.can_run(auto["id"]) is False


def test_daily_time_trigger_matches_configured_timezone(store):
    auto = store.create({
        "name": "daily",
        "trigger": {"type": "daily_time", "at": "12:00", "timezone": "Asia/Kathmandu"},
        "actions": [{"type": "notify", "params": {"message": "Hello"}}],
    })
    instant = datetime(2026, 12, 1, 6, 15, tzinfo=timezone.utc)
    assert auto["id"] in [item["id"] for item in store.due_daily_automations(instant)]

    before = datetime(2026, 12, 1, 6, 14, tzinfo=timezone.utc)
    assert auto["id"] not in [item["id"] for item in store.due_daily_automations(before)]


def test_notification_action_is_delivered_and_logged(store):
    messages = []

    class DummyState:
        def add_log(self, kind, message):
            messages.append({"log": message})

    async def collect(message):
        messages.append(message)

    async def run():
        auto = store.create({
            "name": "notify",
            "trigger": {"type": "manual"},
            "actions": [{"type": "notify", "params": {"message": "Test notification"}}],
        })
        result = store.execute(
            auto["id"],
            "manual",
            {},
            DummyState(),
            lambda payload: collect(payload),
        )
        await asyncio.sleep(0)
        return result

    result = asyncio.run(run())
    assert result["status"] == "success"
    assert any(item.get("type") == "automation" for item in messages)
    assert any("Test notification" in item.get("log", "") for item in messages)


def test_automation_rejects_unsupported_triggers_and_actions(store):
    with pytest.raises(ValueError, match="Trigger type"):
        store.create({
            "name": "unknown trigger",
            "trigger": {},
            "actions": [{"type": "notify", "params": {"message": "test"}}],
        })

    with pytest.raises(ValueError, match="only notification"):
        store.create({
            "name": "unsupported action",
            "trigger": {"type": "manual"},
            "actions": [{"type": "speak", "params": {"message": "hello"}}],
        })


def test_automation_rejects_malformed_conditions(store):
    with pytest.raises(ValueError, match="Condition"):
        store.create({
            "name": "bad conditions",
            "trigger": {"type": "manual"},
            "conditions": ["not-an-object"],
            "actions": [{"type": "notify", "params": {"message": "test"}}],
        })

    with pytest.raises(ValueError, match="logic"):
        store.create({
            "name": "bad logic",
            "trigger": {"type": "manual"},
            "conditions": [{"field": "temp", "op": ">", "value": 20, "logic": "XOR"}],
            "actions": [{"type": "notify", "params": {"message": "test"}}],
        })


def test_automation_rejects_unhashable_condition_operators_and_logic(store):
    valid_action = [{"type": "notify", "params": {"message": "test"}}]

    with pytest.raises(ValueError, match="unsupported operator"):
        store.create({
            "name": "bad operator type",
            "trigger": {"type": "manual"},
            "conditions": [{"field": "temp", "op": ["<"], "value": 20}],
            "actions": valid_action,
        })

    with pytest.raises(ValueError, match="logic"):
        store.create({
            "name": "bad logic type",
            "trigger": {"type": "manual"},
            "conditions": [{"field": "temp", "op": ">", "value": 20, "logic": ["OR"]}],
            "actions": valid_action,
        })


def test_and_or_logic(store):
    conditions = [
        {"field": "a", "op": ">", "value": 5},
        {"field": "b", "op": "<", "value": 10, "logic": "OR"},
    ]
    assert store.eval_conditions(conditions, {"a": 1, "b": 1}) is True
    assert store.eval_conditions([{"field": "a", "op": ">", "value": 5}], {"a": 1}) is False


def test_invalid_sensor_value_returns_false(store):
    conditions = [{"field": "distance", "op": "<", "value": 10}]
    assert store.eval_conditions(conditions, {"distance": None}) is False
