import asyncio
from datetime import datetime, timezone
import time
from types import SimpleNamespace

import httpx
import pytest

from app import time_service, weather
from app.time_service import local_time_report


def test_local_time_report_converts_timezone_and_discloses_sync_boundary(monkeypatch):
    monkeypatch.setattr(
        "app.time_service.host_time_sync_status",
        lambda: {
            "status": "not_checked",
            "last_successful_sync": None,
            "source": None,
            "checked_at": "test",
            "detail": "sync not checked",
        },
    )
    report = local_time_report(
        "Asia/Kathmandu",
        datetime(2026, 12, 1, 12, 6, tzinfo=timezone.utc),
    )

    assert report["time"] == "17:51:00"
    assert report["date"] == "2026-12-01"
    assert report["day_of_week"] == "Tuesday"
    assert report["utc_offset"] == "+0545"
    assert report["synchronization"] == "not_checked"


def test_local_time_report_rejects_naive_clock_values():
    with pytest.raises(ValueError, match="include a timezone"):
        local_time_report("Asia/Kathmandu", datetime(2026, 12, 1, 12))


def test_host_time_sync_status_reports_systemd_state(monkeypatch):
    monkeypatch.setattr("app.time_service._sync_cache", None)
    monkeypatch.setattr("app.time_service.platform.system", lambda: "Linux")
    monkeypatch.setattr(
        "app.time_service.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=0,
            stdout="yes\n",
            stderr="",
        ),
    )

    assert time_service.host_time_sync_status()["status"] == "synchronized"


def test_host_time_sync_status_does_not_call_local_clock_synchronized(monkeypatch):
    monkeypatch.setattr(time_service, "_sync_cache", None)
    monkeypatch.setattr(time_service.platform, "system", lambda: "Windows")
    monkeypatch.setattr(
        time_service.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=0,
            stdout=(
                "Leap Indicator: 0(no warning)\n"
                "Last Successful Sync Time: unspecified\n"
                "Source: Local CMOS Clock\n"
            ),
            stderr="",
        ),
    )

    status = time_service.host_time_sync_status()
    assert status["status"] == "unsynchronized"
    assert status["last_successful_sync"] is None


def test_weather_fetch_uses_cache_and_marks_stale_fallback(monkeypatch):
    monkeypatch.setattr(weather, "_weather_cache", {})
    calls = []

    async def successful_fetch(location, settings):
        calls.append(location)
        return {
            "location": location,
            "data": {"current": {"temperature_2m": 22}},
            "fetched_at": "2026-12-01T12:00:00+00:00",
            "provider": "Open-Meteo",
        }

    monkeypatch.setattr(weather, "_fetch_weather_uncached", successful_fetch)
    settings = SimpleNamespace(weather_cache_ttl_seconds=60)

    async def run():
        fresh = await weather.fetch_weather("Kathmandu", settings)
        cached = await weather.fetch_weather(" kathmandu ", settings)
        return fresh, cached

    fresh, cached = asyncio.run(run())
    assert calls == ["Kathmandu"]
    assert fresh["stale"] is False
    assert cached["stale"] is False
    assert cached["cache_age_seconds"] >= 0

    weather._weather_cache["kathmandu"]["cached_monotonic"] = time.monotonic() - 61

    async def failed_fetch(location, settings):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(weather, "_fetch_weather_uncached", failed_fetch)
    stale = asyncio.run(weather.fetch_weather("Kathmandu", settings))
    assert stale["stale"] is True
    assert "offline" in stale["refresh_error"]
    assert stale["data"]["current"]["temperature_2m"] == 22


def test_weather_failure_without_cache_is_explicit(monkeypatch):
    monkeypatch.setattr(weather, "_weather_cache", {})

    async def failed_fetch(location, settings):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(weather, "_fetch_weather_uncached", failed_fetch)
    settings = SimpleNamespace(weather_cache_ttl_seconds=60)
    with pytest.raises(weather.WeatherProviderError, match="offline"):
        asyncio.run(weather.fetch_weather("Kathmandu", settings))


def test_weather_provider_response_includes_required_attribution(monkeypatch):
    class Response:
        def __init__(self, data):
            self.data = data

        def raise_for_status(self):
            return None

        def json(self):
            return self.data

    class Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_value, traceback):
            return None

        async def get(self, url, params):
            if "geocoding" in url:
                return Response(
                    {"results": [{"name": "Kathmandu", "latitude": 27.7, "longitude": 85.3}]}
                )
            return Response(
                {
                    "current": {"temperature_2m": 14.9, "weather_code": 0},
                    "daily": {"weather_code": [0, 61]},
                }
            )

    monkeypatch.setattr(weather.httpx, "AsyncClient", lambda **kwargs: Client())
    settings = SimpleNamespace(
        weather_geocoding_url="https://geocoding.example/v1/search",
        weather_forecast_url="https://forecast.example/v1/forecast",
    )

    result = asyncio.run(weather._fetch_weather_uncached("Kathmandu", settings))

    assert result["attribution"] == "Weather data by Open-Meteo.com"
    assert result["attribution_url"] == "https://open-meteo.com/"
    assert result["license_url"] == "https://creativecommons.org/licenses/by/4.0/"
    assert result["data"]["current"]["condition"] == "Clear sky"
    assert result["data"]["daily"]["condition"] == ["Clear sky", "Slight rain"]
