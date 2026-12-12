import asyncio
from datetime import datetime, timezone

import pytest
from backend.app.automation import AutomationStore


def test_create_update_delete():
    store = AutomationStore()
    auto = store.create({"name": "t", "trigger": {"type": "manual"}, "actions": [{"type": "speak", "params": {"message": "hi"}}]})
    assert auto["name"] == "t"
    updated = store.update(auto["id"], {"name": "t2", "cooldown_seconds": 5})
    assert updated["name"] == "t2"
    assert store.delete(auto["id"]) is True
    with pytest.raises(KeyError):
        store.get(auto["id"])


def test_conditions_and_cooldown():
    store = AutomationStore()
    auto = store.create({"name": "c", "trigger": {}, "conditions": [{"field": "temp", "op": ">", "value": 20}], "actions": [{"type": "speak", "params": {"message": "hot"}}], "cooldown_seconds": 0})
    # condition false
    class DummyState:
        def add_log(self, *a, **k): pass
    res = store.execute(auto["id"], "manual", {"temp": 10}, DummyState(), None)
    assert res["status"] == "skipped"
    # condition true first run
    res2 = store.execute(auto["id"], "manual", {"temp": 30}, DummyState(), None)
    assert res2["status"] == "partial"
    assert "not currently supported" in res2["errors"][0]


def test_daily_time_trigger_matches_configured_timezone():
    store = AutomationStore()
    auto = store.create({
        "name": "daily",
        "trigger": {"type": "daily_time", "at": "12:00", "timezone": "Asia/Kathmandu"},
        "actions": [{"type": "notify", "params": {"message": "Hello"}}],
    })
    try:
        instant = datetime(2026, 12, 1, 6, 15, tzinfo=timezone.utc)
        assert auto["id"] in [item["id"] for item in store.due_daily_automations(instant)]
        before = datetime(2026, 12, 1, 6, 14, tzinfo=timezone.utc)
        assert auto["id"] not in [item["id"] for item in store.due_daily_automations(before)]
    finally:
        store.delete(auto["id"])


def test_notification_action_is_delivered_and_logged():
    store = AutomationStore()
    auto = store.create({
        "name": "notify",
        "trigger": {"type": "manual"},
        "actions": [{"type": "notify", "params": {"message": "Test notification"}}],
    })
    messages = []

    class DummyState:
        def add_log(self, kind, message):
            messages.append({"log": message})

    async def run():
        result = store.execute(auto["id"], "manual", {}, DummyState(), lambda message: collect(message))
        await asyncio.sleep(0)
        return result

    async def collect(message):
        messages.append(message)

    try:
        result = asyncio.run(run())
        assert result["status"] == "success"
        assert any(item.get("type") == "automation" for item in messages)
        assert any("Test notification" in item.get("log", "") for item in messages)
    finally:
        store.delete(auto["id"])


def test_and_or_logic():
    store = AutomationStore()
    conds = [
        {"field": "a", "op": ">", "value": 5, "logic": "AND"},
        {"field": "b", "op": "<", "value": 10, "logic": "OR"},
    ]
    # adjust first without logic override? eval uses first as base
    conds = [{"field": "a", "op": ">", "value": 5}, {"field": "b", "op": "<", "value": 10, "logic": "OR"}]
    assert store.eval_conditions(conds, {"a": 1, "b": 1}) is True
    assert store.eval_conditions([{"field": "a", "op": ">", "value": 5}], {"a": 1}) is False


def test_invalid_sensor_value():
    store = AutomationStore()
    conds = [{"field": "distance", "op": "<", "value": 10}]
    assert store.eval_conditions(conds, {"distance": None}) is False

