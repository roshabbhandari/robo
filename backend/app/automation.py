import json
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .config import get_settings

_STORE_PATH = Path(get_settings().memory_db_path).resolve().parent / "automations.json"
_HISTORY_PATH = Path(get_settings().memory_db_path).resolve().parent / "automation_history.json"


def _load(path: Path) -> list:
    if path.exists():
        try:
            return json.loads(path.read_text())
        except Exception:
            return []
    return []


def _save(path: Path, data: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, default=str))


class AutomationStore:
    def __init__(self):
        self.automations: List[Dict[str, Any]] = _load(_STORE_PATH)
        self.history: List[Dict[str, Any]] = _load(_HISTORY_PATH)
        self._last_run: Dict[str, float] = {}
        self._running: set = set()

    def list(self) -> List[Dict[str, Any]]:
        return list(self.automations)

    def _validate_trigger(self, trigger: Any) -> None:
        if not isinstance(trigger, dict):
            raise ValueError("Automation trigger must be an object.")
        if trigger.get("type") != "daily_time":
            return
        at = trigger.get("at")
        if not isinstance(at, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", at):
            raise ValueError("Daily time trigger requires an HH:MM 24-hour time.")
        timezone_name = trigger.get("timezone") or get_settings().timezone_name
        if not isinstance(timezone_name, str):
            raise ValueError("Daily time trigger timezone must be a string.")
        try:
            ZoneInfo(timezone_name)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unknown automation timezone: {timezone_name}") from exc

    def _validate_actions(self, actions: Any) -> None:
        if not isinstance(actions, list):
            raise ValueError("Automation actions must be a list.")
        for index, action in enumerate(actions):
            if not isinstance(action, dict) or not isinstance(action.get("type"), str):
                raise ValueError(f"Automation action {index} must have a string type.")
            if not isinstance(action.get("params", {}), dict):
                raise ValueError(f"Automation action {index} params must be an object.")

    def due_daily_automations(self, instant: datetime | None = None) -> List[Dict[str, Any]]:
        now = instant or datetime.now(timezone.utc)
        if now.tzinfo is None:
            raise ValueError("Scheduled automation checks require a timezone-aware instant.")
        due = []
        for auto in self.automations:
            trigger = auto.get("trigger", {})
            if not auto.get("enabled", True) or trigger.get("type") != "daily_time":
                continue
            at = trigger.get("at", "")
            if not isinstance(at, str) or len(at) != 5 or at[2] != ":":
                continue
            timezone_name = trigger.get("timezone") or get_settings().timezone_name
            try:
                local_now = now.astimezone(ZoneInfo(timezone_name))
            except (ZoneInfoNotFoundError, TypeError):
                continue
            if local_now.strftime("%H:%M") == at:
                due.append(auto)
        return due

    def create(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        trigger = payload.get("trigger", {})
        actions = payload.get("actions", [])
        self._validate_trigger(trigger)
        self._validate_actions(actions)
        auto = {
            "id": str(uuid.uuid4()),
            "name": payload.get("name", "Unnamed"),
            "enabled": bool(payload.get("enabled", True)),
            "trigger": trigger,
            "conditions": payload.get("conditions", []),
            "actions": actions,
            "cooldown_seconds": int(payload.get("cooldown_seconds", 0)),
            "created_at": time.time(),
        }
        self.automations.append(auto)
        _save(_STORE_PATH, self.automations)
        return auto

    def get(self, aid: str) -> Dict[str, Any]:
        for a in self.automations:
            if a["id"] == aid:
                return a
        raise KeyError(aid)

    def update(self, aid: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        auto = self.get(aid)
        if "trigger" in payload:
            self._validate_trigger(payload["trigger"])
        if "actions" in payload:
            self._validate_actions(payload["actions"])
        for k in ("name", "enabled", "trigger", "conditions", "actions", "cooldown_seconds"):
            if k in payload:
                auto[k] = payload[k]
        _save(_STORE_PATH, self.automations)
        return auto

    def delete(self, aid: str) -> bool:
        before = len(self.automations)
        self.automations = [a for a in self.automations if a["id"] != aid]
        _save(_STORE_PATH, self.automations)
        return len(self.automations) < before

    def set_enabled(self, aid: str, enabled: bool) -> Dict[str, Any]:
        return self.update(aid, {"enabled": enabled})

    def can_run(self, aid: str) -> bool:
        auto = self.get(aid)
        if not auto.get("enabled", True):
            return False
        if aid in self._running:
            return False
        cooldown = auto.get("cooldown_seconds", 0)
        last = self._last_run.get(aid, 0)
        return (time.time() - last) >= cooldown

    def _eval_condition(self, cond: Dict[str, Any], context: Dict[str, Any]) -> bool:
        field = cond.get("field")
        op = cond.get("op", "==")
        value = cond.get("value")
        actual = context.get(field)
        if actual is None:
            return False
        try:
            if op == "==":
                return actual == value
            if op == "!=":
                return actual != value
            if op == "<":
                return float(actual) < float(value)
            if op == "<=":
                return float(actual) <= float(value)
            if op == ">":
                return float(actual) > float(value)
            if op == ">=":
                return float(actual) >= float(value)
            if op == "in":
                return actual in value
        except (TypeError, ValueError):
            return False
        return False

    def eval_conditions(self, conditions: List[Dict[str, Any]], context: Dict[str, Any]) -> bool:
        if not conditions:
            return True
        # group by logic: each condition may have logic 'AND'/'OR' relative to previous
        result = self._eval_condition(conditions[0], context)
        for cond in conditions[1:]:
            logic = cond.get("logic", "AND")
            val = self._eval_condition(cond, context)
            if logic == "OR":
                result = result or val
            else:
                result = result and val
        return result

    def execute(self, aid: str, trigger_event: str, context: Dict[str, Any], state, broadcast) -> Dict[str, Any]:
        auto = self.get(aid)
        if not self.can_run(aid):
            entry = {"automation_id": aid, "name": auto.get("name"), "trigger": trigger_event,
                     "time": time.time(), "status": "skipped", "reason": "disabled/cooldown/running"}
            self.history.append(entry)
            _save(_HISTORY_PATH, self.history)
            return entry
        self._running.add(aid)
        status = "success"
        errors = []
        performed = []
        try:
            if not self.eval_conditions(auto.get("conditions", []), context):
                status = "skipped"
            elif not auto.get("actions"):
                status = "partial"
                errors.append("Automation has no actions configured.")
            else:
                for action in auto.get("actions", []):
                    try:
                        self._run_action(action, context, state, broadcast)
                        performed.append(action)
                    except (RuntimeError, TypeError, ValueError) as e:
                        errors.append(str(e))
                        status = "partial"
        finally:
            self._running.discard(aid)
            self._last_run[aid] = time.time()
        entry = {
            "automation_id": aid,
            "name": auto.get("name"),
            "trigger": trigger_event,
            "time": time.time(),
            "status": status,
            "actions": performed,
            "errors": errors,
        }
        self.history.append(entry)
        _save(_HISTORY_PATH, self.history)
        return entry

    def _run_action(self, action: Dict[str, Any], context, state, broadcast) -> None:
        atype = action.get("type")
        params = action.get("params", {})
        if atype != "notify":
            raise ValueError(f"Automation action '{atype}' is not currently supported.")
        message = params.get("message")
        if not isinstance(message, str) or not message.strip():
            raise ValueError("Notification action requires a non-empty message.")
        if broadcast is None:
            raise RuntimeError("Notification delivery is unavailable.")
        import asyncio

        asyncio.get_running_loop().create_task(
            broadcast({"type": "automation", "data": {"message": message}})
        )
        state.add_log("automation", f"Notification requested: {message}")

    def history_list(self, limit: int = 50) -> List[Dict[str, Any]]:
        return list(self.history[-limit:])

    def cancel(self, aid: str) -> None:
        self._running.discard(aid)


automation_store = AutomationStore()
