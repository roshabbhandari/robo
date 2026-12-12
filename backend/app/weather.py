import asyncio
from copy import deepcopy
from datetime import datetime, timezone
import time

import httpx

from .config import Settings, get_settings


class WeatherProviderError(RuntimeError):
    """The weather provider could not return a usable forecast."""


class WeatherLocationNotFoundError(ValueError):
    """The requested location was not found by the geocoding provider."""


_weather_cache: dict[str, dict] = {}
_weather_cache_lock = asyncio.Lock()
_WEATHER_CODE_DESCRIPTIONS = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snowfall",
    73: "Moderate snowfall",
    75: "Heavy snowfall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


def _describe_weather_code(code: int) -> str:
    return _WEATHER_CODE_DESCRIPTIONS.get(code, f"Unknown WMO weather code {code}")


async def _fetch_weather_uncached(location: str, settings: Settings) -> dict:
    async with httpx.AsyncClient(timeout=10) as client:
        geo = await client.get(
            settings.weather_geocoding_url,
            params={"name": location, "count": 1},
        )
        geo.raise_for_status()
        results = (geo.json() or {}).get("results") or []
        if not results:
            raise WeatherLocationNotFoundError(
                f"Weather location was not found: {location}"
            )
        place = results[0]
        latitude, longitude = place["latitude"], place["longitude"]
        response = await client.get(
            settings.weather_forecast_url,
            params={
                "latitude": latitude,
                "longitude": longitude,
                "current": (
                    "temperature_2m,relative_humidity_2m,weather_code,"
                    "wind_speed_10m"
                ),
                "daily": (
                    "weather_code,temperature_2m_max,temperature_2m_min,"
                    "precipitation_probability_max"
                ),
                "timezone": "auto",
            },
        )
        response.raise_for_status()
        data = response.json()
        current = data.get("current") or {}
        if current.get("weather_code") is not None:
            current["condition"] = _describe_weather_code(current["weather_code"])
        daily = data.get("daily") or {}
        if daily.get("weather_code") is not None:
            daily["condition"] = [
                _describe_weather_code(code) for code in daily["weather_code"]
            ]
        return {
            "location": place.get("name", location),
            "latitude": latitude,
            "longitude": longitude,
            "data": data,
            "provider": "Open-Meteo",
            "attribution": "Weather data by Open-Meteo.com",
            "attribution_url": "https://open-meteo.com/",
            "license_url": "https://creativecommons.org/licenses/by/4.0/",
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }


async def fetch_weather(location: str, settings: Settings | None = None) -> dict:
    settings = settings or get_settings()
    normalized_location = location.strip()
    if not normalized_location:
        raise WeatherLocationNotFoundError("A weather location is required.")
    cache_key = normalized_location.casefold()
    ttl = settings.weather_cache_ttl_seconds
    now = time.monotonic()

    async with _weather_cache_lock:
        cached = _weather_cache.get(cache_key)
        age = now - cached["cached_monotonic"] if cached else None
        if cached and age is not None and age < ttl:
            result = deepcopy(cached["payload"])
            result.update(
                stale=False,
                cache_age_seconds=int(age),
                cache_ttl_seconds=ttl,
            )
            return result

        try:
            payload = await _fetch_weather_uncached(normalized_location, settings)
        except WeatherLocationNotFoundError:
            raise
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            if cached:
                result = deepcopy(cached["payload"])
                result.update(
                    stale=True,
                    cache_age_seconds=int(age or 0),
                    cache_ttl_seconds=ttl,
                    refresh_error=f"Weather provider refresh failed: {exc}",
                )
                return result
            raise WeatherProviderError(
                f"Weather provider request failed: {exc}"
            ) from exc

        _weather_cache[cache_key] = {
            "payload": deepcopy(payload),
            "cached_monotonic": time.monotonic(),
        }
        payload.update(
            stale=False,
            cache_age_seconds=0,
            cache_ttl_seconds=ttl,
        )
        return payload
