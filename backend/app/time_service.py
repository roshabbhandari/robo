import platform
import re
import subprocess
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


_SYNC_CACHE_TTL_SECONDS = 30.0
_sync_cache: tuple[float, dict] | None = None


def host_time_sync_status() -> dict:
    global _sync_cache
    now = time.monotonic()
    if _sync_cache and now - _sync_cache[0] < _SYNC_CACHE_TTL_SECONDS:
        return dict(_sync_cache[1])

    system = platform.system()
    if system == "Windows":
        command = ["w32tm", "/query", "/status"]
    elif system == "Linux":
        command = ["timedatectl", "show", "--property=NTPSynchronized", "--value"]
    else:
        result = {
            "status": "not_supported",
            "last_successful_sync": None,
            "source": None,
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "detail": f"Time synchronization status is not implemented for {system}.",
        }
        _sync_cache = (now, result)
        return dict(result)

    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        result = {
            "status": "unknown",
            "last_successful_sync": None,
            "source": None,
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "detail": f"Could not query host time synchronization: {exc}",
        }
    else:
        output = completed.stdout.strip()
        if completed.returncode != 0:
            result = {
                "status": "unknown",
                "last_successful_sync": None,
                "source": None,
                "checked_at": datetime.now(timezone.utc).isoformat(),
                "detail": completed.stderr.strip() or "Host time-sync query failed.",
            }
        elif system == "Windows":
            leap = re.search(r"Leap Indicator:\s*(\d+)", output, re.IGNORECASE)
            source_match = re.search(r"^Source:\s*(.+)$", output, re.IGNORECASE | re.MULTILINE)
            sync_match = re.search(
                r"^Last Successful Sync Time:\s*(.+)$",
                output,
                re.IGNORECASE | re.MULTILINE,
            )
            source = source_match.group(1).strip() if source_match else None
            last_sync = sync_match.group(1).strip() if sync_match else None
            if last_sync and last_sync.casefold() in {"unspecified", "n/a", "unknown"}:
                last_sync = None
            if not leap or not source:
                status = "unknown"
                detail = "Host time-sync output did not include a parseable source and leap indicator."
            elif int(leap.group(1)) == 3 or source.casefold() in {
                "local cmos clock",
                "local cmos clock,",
                "free-running system clock",
            }:
                status = "unsynchronized"
                detail = "Host time service does not report a synchronized network source."
            else:
                status = "synchronized"
                detail = "Host time service reports a synchronized source."
            result = {
                "status": status,
                "last_successful_sync": last_sync,
                "source": source,
                "checked_at": datetime.now(timezone.utc).isoformat(),
                "detail": detail,
            }
        else:
            value = output.casefold()
            status = "synchronized" if value == "yes" else "unsynchronized" if value == "no" else "unknown"
            result = {
                "status": status,
                "last_successful_sync": None,
                "source": "systemd-timesyncd",
                "checked_at": datetime.now(timezone.utc).isoformat(),
                "detail": (
                    "Host reports NTP synchronization."
                    if status == "synchronized"
                    else "Host reports NTP is not synchronized."
                    if status == "unsynchronized"
                    else "Host returned an unrecognized synchronization state."
                ),
            }

    _sync_cache = (now, result)
    return dict(result)


def local_time_report(
    timezone_name: str,
    now: datetime | None = None,
) -> dict:
    instant = now or datetime.now(timezone.utc)
    if instant.tzinfo is None:
        raise ValueError("The clock instant must include a timezone.")
    try:
        local = instant.astimezone(ZoneInfo(timezone_name))
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Unknown timezone: {timezone_name}") from exc
    synchronization = host_time_sync_status()
    return {
        "datetime": local.isoformat(),
        "date": local.date().isoformat(),
        "time": local.strftime("%H:%M:%S"),
        "day_of_week": local.strftime("%A"),
        "timezone": timezone_name,
        "utc_offset": local.strftime("%z"),
        **synchronization,
        "synchronization": synchronization["status"],
        "synchronization_note": synchronization["detail"],
        "clock_source": "backend system clock",
    }
