import json
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .config import get_settings


PROJECT_ROOT = Path(__file__).resolve().parents[2]
_configured_memory_path = Path(get_settings().memory_db_path)
if not _configured_memory_path.is_absolute():
    _configured_memory_path = PROJECT_ROOT / _configured_memory_path
_DATA_DIR = _configured_memory_path.resolve().parent
_STORE_PATH = _DATA_DIR / "automations.json"
_HISTORY_PATH = _DATA_DIR / "automation_history.json"

_ALLOWED_CONDITION_OPERATORS = {"==", "!=", "<", "<=", ">", ">=", "in"}
_ALLOWED_CONDITION_KEYS = {"field", "op", "value", "logic"}
_ALLOWED_ACTION_KEYS = {"type", "params"}


def _load(path: Path) -> list:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return [item for item in data if isinstance(item, dict)] if isinstance(data, list) else []


def _save(path: Path, data: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(data, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    temporary.replace(path)


class AutomationStore:
    def __init__(
        self,
        store_path: Path | None = None,
        history_path: Path | None = None,
    ) -> None:
        self.store_path = Path(store_path) if store_path is not None else _STORE_PATH
        self.history_path = Path(history_path) if history_path is not None else _HISTORY_PATH
        self.automations: List[Dict[str, Any]] = _load(self.store_path)
        self.history: List[Dict[str, Any]] = _load(self.history_path)[-1000:]
        self._last_run: Dict[str, float] = {}
        self._running: set[str] = set()

    def _save_automations(self) -> None:
        _save(self.store_path, self.automations)

    def _record_history(self, entry: dict[str, Any]) -> None:
        self.history.append(entry)
        self.history = self.history[-1000:]
        _save(self.history_path, self.history)

    def list(self) -> List[Dict[str, Any]]:
        return list(self.automations)

    def _validate_trigger(self, trigger: Any) -> None:
        if not isinstance(trigger, dict):
            raise ValueError("Automation trigger must be an object.")

        trigger_type = trigger.get("type")
        if trigger_type == "manual":
            if set(trigger) != {"type"}:
                raise ValueError("Manual triggers accept only the 'type' field.")
            return

        if trigger_type != "daily_time":
            raise ValueError("Trigger type must be 'manual' or 'daily_time'.")
        if set(trigger) - {"type", "at", "timezone"}:
            raise ValueError("Daily-time trigger contains unsupported fields.")

        at = trigger.get("at")
        if not isinstance(at, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", at):
            raise ValueError("Daily time trigger requires an HH:MM 24-hour time.")

        timezone_name = trigger.get("timezone") or get_settings().timezone_name
        if not isinstance(timezone_name, str) or not timezone_name.strip():
            raise ValueError("Daily time trigger timezone must be a valid IANA timezone.")
        try:
            ZoneInfo(timezone_name)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"Unknown automation timezone: {timezone_name}") from exc

    def _validate_conditions(self, conditions: Any) -> None:
        if not isinstance(conditions, list) or len(conditions) > 20:
            raise ValueError("Automation conditions must be a list containing at most 20 items.")

        for index, condition in enumerate(conditions):
            if not isinstance(condition, dict) or set(condition) - _ALLOWED_CONDITION_KEYS:
                raise ValueError(f"Condition {index} has an invalid structure.")
            field = condition.get("field")
            operator = condition.get("op", "==")
            if not isinstance(field, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", field):
                raise ValueError(f"Condition {index} requires a valid field name.")
            if "value" not in condition:
                raise ValueError(f"Condition {index} requires a comparison value.")
            if not isinstance(operator, str) or operator not in _ALLOWED_CONDITION_OPERATORS:
                raise ValueError(f"Condition {index} uses an unsupported operator.")
            if "logic" in condition and (not isinstance(condition["logic"], str) or condition["logic"] not in {"AND", "OR"}):
                raise ValueError(f"Condition {index} logic must be AND or OR.")

            value = condition.get("value")
            if operator in {"<", "<=", ">", ">="}:
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ValueError(f"Condition {index} requires a numeric comparison value.")
            elif operator == "in":
                if not isinstance(value, (str, list)):
                    raise ValueError(f"Condition {index} 'in' value must be text or a list.")
            elif value is not None and not isinstance(value, (str, int, float, bool)):
                raise ValueError(f"Condition {index} value must be a simple JSON value.")

    def _validate_actions(self, actions: Any) -> None:
        if not isinstance(actions, list) or not 1 <= len(actions) <= 10:
            raise ValueError("Automation must contain between 1 and 10 actions.")

        for index, action in enumerate(actions):
            if not isinstance(action, dict) or set(action) - _ALLOWED_ACTION_KEYS:
                raise ValueError(f"Automation action {index} has an invalid structure.")
            if action.get("type") != "notify":
                raise ValueError(
                    f"Automation action {index} is unsupported; only notification actions are enabled."
                )
            params = action.get("params")
            if not isinstance(params, dict) or set(params) != {"message"}:
                raise ValueError(f"Automation action {index} requires only a message parameter.")
            message = params.get("message")
            if not isinstance(message, str) or not message.strip() or len(message) > 300:
                raise ValueError(f"Automation action {index} message must contain 1 to 300 characters.")

    def _validate_name(self, name: Any) -> str:
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 80:
            raise ValueError("Automation name must contain 1 to 80 characters.")
        return name.strip()

    def _validate_enabled(self, enabled: Any) -> bool:
        if not isinstance(enabled, bool):
            raise ValueError("Automation enabled must be true or false.")
        return enabled

    def _validate_cooldown(self, cooldown: Any) -> int:
        if isinstance(cooldown, bool) or not isinstance(cooldown, int) or not 0 <= cooldown <= 86400:
            raise ValueError("Automation cooldown must be an integer from 0 to 86400 seconds.")
        return cooldown

    def due_daily_automations(self, instant: datetime | None = None) -> List[Dict[str, Any]]:
        now = instant or datetime.now(timezone.utc)
        if now.tzinfo is None:
            raise ValueError("Scheduled automation checks require a timezone-aware instant.")
        due = []
        for auto in self.automations:
            trigger = auto.get("trigger", {})
            if not auto.get("enabled", True) or not isinstance(trigger, dict) or trigger.get("type") != "daily_time":
                continue
            at = trigger.get("at", "")
            if not isinstance(at, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", at):
                continue
            timezone_name = trigger.get("timezone") or get_settings().timezone_name
            try:
                local_now = now.astimezone(ZoneInfo(timezone_name))
            except (ZoneInfoNotFoundError, TypeError, ValueError):
                continue
            if local_now.strftime("%H:%M") == at:
                due.append(auto)
        return due

    def create(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValueError("Automation payload must be an object.")
        allowed = {"name", "enabled", "trigger", "conditions", "actions", "cooldown_seconds"}
        if set(payload) - allowed:
            raise ValueError("Automation contains unsupported fields.")

        name = self._validate_name(payload.get("name", "Unnamed"))
        enabled = self._validate_enabled(payload.get("enabled", True))
        trigger = payload.get("trigger", {"type": "manual"})
        conditions = payload.get("conditions", [])
        actions = payload.get("actions", [])
        cooldown = self._validate_cooldown(payload.get("cooldown_seconds", 0))

        self._validate_trigger(trigger)
        self._validate_conditions(conditions)
        self._validate_actions(actions)

        auto = {
            "id": str(uuid.uuid4()),
            "name": name,
            "enabled": enabled,
            "trigger": trigger,
            "conditions": conditions,
            "actions": actions,
            "cooldown_seconds": cooldown,
            "created_at": time.time(),
        }
        self.automations.append(auto)
        self._save_automations()
        return auto

    def get(self, aid: str) -> Dict[str, Any]:
        for automation in self.automations:
            if automation.get("id") == aid:
                return automation
        raise KeyError(aid)

    def update(self, aid: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValueError("Automation update must be an object.")
        allowed = {"name", "enabled", "trigger", "conditions", "actions", "cooldown_seconds"}
        if set(payload) - allowed:
            raise ValueError("Automation update contains unsupported fields.")

        automation = self.get(aid)
        changes: dict[str, Any] = {}
        if "name" in payload:
            changes["name"] = self._validate_name(payload["name"])
        if "enabled" in payload:
            changes["enabled"] = self._validate_enabled(payload["enabled"])
        if "trigger" in payload:
            self._validate_trigger(payload["trigger"])
            changes["trigger"] = payload["trigger"]
        if "conditions" in payload:
            self._validate_conditions(payload["conditions"])
            changes["conditions"] = payload["conditions"]
        if "actions" in payload:
            self._validate_actions(payload["actions"])
            changes["actions"] = payload["actions"]
        if "cooldown_seconds" in payload:
            changes["cooldown_seconds"] = self._validate_cooldown(payload["cooldown_seconds"])

        automation.update(changes)
        self._save_automations()
        return automation

    def delete(self, aid: str) -> bool:
        before = len(self.automations)
        self.automations = [automation for automation in self.automations if automation.get("id") != aid]
        self._save_automations()
        return len(self.automations) < before

    def set_enabled(self, aid: str, enabled: bool) -> Dict[str, Any]:
        return self.update(aid, {"enabled": enabled})

    def can_run(self, aid: str) -> bool:
        automation = self.get(aid)
        if not automation.get("enabled", True) or aid in self._running:
            return False
        cooldown = automation.get("cooldown_seconds", 0)
        last = self._last_run.get(aid)
        return last is None or time.monotonic() - last >= cooldown

    def _eval_condition(self, condition: Dict[str, Any], context: Dict[str, Any]) -> bool:
        if not isinstance(condition, dict):
            return False
        field = condition.get("field")
        if not isinstance(field, str):
            return False
        actual = context.get(field)
        if actual is None:
            return False

        operator = condition.get("op", "==")
        value = condition.get("value")
        try:
            if operator == "==":
                return actual == value
            if operator == "!=":
                return actual != value
            if operator == "<":
                return float(actual) < float(value)
            if operator == "<=":
                return float(actual) <= float(value)
            if operator == ">":
                return float(actual) > float(value)
            if operator == ">=":
                return float(actual) >= float(value)
            if operator == "in" and isinstance(value, (str, list)):
                return actual in value
        except (TypeError, ValueError, OverflowError):
            return False
        return False

    def eval_conditions(self, conditions: List[Dict[str, Any]], context: Dict[str, Any]) -> bool:
        if not isinstance(conditions, list):
            return False
        if not conditions:
            return True
        if not isinstance(conditions[0], dict):
            return False
        result = self._eval_condition(conditions[0], context)
        for condition in conditions[1:]:
            if not isinstance(condition, dict):
                return False
            logic = condition.get("logic", "AND")
            value = self._eval_condition(condition, context)
            if logic == "OR":
                result = result or value
            elif logic == "AND":
                result = result and value
            else:
                return False
        return result

    def execute(self, aid: str, trigger_event: str, context: Dict[str, Any], state, broadcast) -> Dict[str, Any]:
        automation = self.get(aid)
        if not self.can_run(aid):
            entry = {
                "automation_id": aid,
                "name": automation.get("name"),
                "trigger": trigger_event,
                "time": time.time(),
                "status": "skipped",
                "reason": "disabled/cooldown/running",
            }
            self._record_history(entry)
            return entry

        self._running.add(aid)
        status = "success"
        errors = []
        performed = []
        action_attempted = False
        try:
            if not self.eval_conditions(automation.get("conditions", []), context):
                status = "skipped"
            elif not automation.get("actions"):
                status = "partial"
                errors.append("Automation has no actions configured.")
            else:
                for action in automation.get("actions", []):
                    action_attempted = True
                    try:
                        self._run_action(action, context, state, broadcast)
                        performed.append(action)
                    except (RuntimeError, TypeError, ValueError) as exc:
                        errors.append(str(exc))
                        status = "partial"
        finally:
            self._running.discard(aid)
            if action_attempted:
                self._last_run[aid] = time.monotonic()

        entry = {
            "automation_id": aid,
            "name": automation.get("name"),
            "trigger": trigger_event,
            "time": time.time(),
            "status": status,
            "actions": performed,
            "errors": errors,
        }
        self._record_history(entry)
        return entry

    def _run_action(self, action: Dict[str, Any], context, state, broadcast) -> None:
        action_type = action.get("type")
        params = action.get("params", {})
        if action_type != "notify":
            raise ValueError(f"Automation action '{action_type}' is not currently supported.")
        if not isinstance(params, dict):
            raise ValueError("Notification parameters must be an object.")
        message = params.get("message")
        if not isinstance(message, str) or not message.strip() or len(message) > 300:
            raise ValueError("Notification action requires a message of 1 to 300 characters.")
        if broadcast is None:
            raise RuntimeError("Notification delivery is unavailable.")

        import asyncio

        asyncio.get_running_loop().create_task(
            broadcast({"type": "automation", "data": {"message": message}})
        )
        state.add_log("automation", f"Notification requested: {message}")

    def history_list(self, limit: int = 50) -> List[Dict[str, Any]]:
        bounded_limit = max(1, min(int(limit), 500))
        return list(self.history[-bounded_limit:])

    def cancel(self, aid: str) -> None:
        self._running.discard(aid)


automation_store = AutomationStore()
