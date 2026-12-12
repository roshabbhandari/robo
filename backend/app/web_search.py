from __future__ import annotations

import asyncio
import re
import time
from typing import Any

_ALLOWED_CATEGORIES = {"web", "news", "images", "videos"}
_SUPPORTED_REGIONS = {
    "wt-wt", "us-en", "uk-en", "in-en", "au-en", "ca-en",
    "nz-en", "sg-en", "ph-en", "my-en", "za-en", "ie-en",
    "id-en", "my-ms", "id-id", "th-th", "jp-jp", "kr-kr",
}
_cache: dict[tuple[str, str, str, int], tuple[float, list[dict[str, Any]]]] = {}
_cache_lock = asyncio.Lock()
_CACHE_TTL_SECONDS = 60
_BLOCKED_QUERY_PATTERNS = (
    re.compile(r"\b(?:porn|pornography|xxx|onlyfans|sex tape|nude photos?|explicit videos?)\b", re.I),
    re.compile(r"\b(?:suicide method|self[- ]harm method|how to hurt myself|how to kill myself)\b", re.I),
    re.compile(r"\b(?:how to (?:make|build|construct) (?:a )?(?:bomb|explosive|weapon|gun)|attack plan)\b", re.I),
    re.compile(r"\b(?:buy (?:a )?(?:gun|firearm|ammunition|explosives?|vape|cigarettes?|alcohol|weed|cannabis|illegal drugs))\b", re.I),
)


class WebSearchError(RuntimeError):
    """A web search provider failed or is not available."""


def _run_search(query: str, category: str, region: str, limit: int) -> list[dict[str, Any]]:
    try:
        from ddgs import DDGS
    except ImportError as exc:
        raise WebSearchError(
            "Web search dependency is missing. Install backend/requirements.txt."
        ) from exc

    try:
        search = DDGS(timeout=8)
        if category == "news":
            raw = search.news(query, region=region, safesearch="on", max_results=limit)
        elif category == "images":
            raw = search.images(query, region=region, safesearch="on", max_results=limit)
        elif category == "videos":
            raw = search.videos(query, region=region, safesearch="on", max_results=limit)
        else:
            raw = search.text(query, region=region, safesearch="on", max_results=limit)
    except Exception as exc:
        raise WebSearchError(f"Web search failed: {type(exc).__name__}: {exc}") from exc

    results: list[dict[str, Any]] = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        url = item.get("url") or item.get("href") or item.get("content")
        if not isinstance(url, str) or not url.startswith("https://"):
            continue
        result = {
            "title": str(item.get("title") or "Untitled result")[:300],
            "url": url[:2048],
            "snippet": str(
                item.get("body") or item.get("description") or item.get("content") or ""
            )[:1200],
            "source": str(item.get("source") or item.get("publisher") or "")[:120],
            "category": category,
        }
        if category == "news":
            result["published_at"] = str(item.get("date") or "")[:80]
            image_url = item.get("image")
            if isinstance(image_url, str) and image_url.startswith("https://"):
                result["image_url"] = image_url[:2048]
        elif category == "images":
            image_url = item.get("image")
            thumb_url = item.get("thumbnail")
            if isinstance(image_url, str) and image_url.startswith("https://"):
                result["image_url"] = image_url[:2048]
            if isinstance(thumb_url, str) and thumb_url.startswith("https://"):
                result["thumbnail_url"] = thumb_url[:2048]
            result["source"] = result["source"] or str(item.get("source") or "")[:120]
        elif category == "videos":
            result["duration"] = str(item.get("duration") or "")[:40]
            result["publisher"] = str(item.get("publisher") or item.get("uploader") or "")[:120]
            image_data = item.get("images")
            if isinstance(image_data, dict):
                image_url = image_data.get("large") or image_data.get("medium")
                if isinstance(image_url, str) and image_url.startswith("https://"):
                    result["image_url"] = image_url[:2048]
        results.append(result)
    return results


async def search_web(
    query: str,
    *,
    category: str = "web",
    region: str = "wt-wt",
    limit: int = 8,
) -> list[dict[str, Any]]:
    clean_query = query.strip() if isinstance(query, str) else ""
    if not clean_query or len(clean_query) > 180:
        raise ValueError("Search query must contain 1 to 180 characters.")
    if any(pattern.search(clean_query) for pattern in _BLOCKED_QUERY_PATTERNS):
        raise ValueError("This search request is not available. Try a safe, informational query instead.")
    if not isinstance(category, str) or category not in _ALLOWED_CATEGORIES:
        raise ValueError("Search category must be web, news, images, or videos.")
    if not isinstance(region, str) or region not in _SUPPORTED_REGIONS:
        raise ValueError("Search region must use a format such as us-en.")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 10:
        raise ValueError("Search result limit must be between 1 and 10.")

    key = (category, clean_query.casefold(), region, limit)
    now = time.monotonic()
    async with _cache_lock:
        cached = _cache.get(key)
        if cached and now - cached[0] < _CACHE_TTL_SECONDS:
            return [dict(item) for item in cached[1]]

    results = await asyncio.wait_for(
        asyncio.to_thread(_run_search, clean_query, category, region, limit),
        timeout=12,
    )
    async with _cache_lock:
        _cache[key] = (time.monotonic(), results)
        expired = [
            cache_key for cache_key, (created, _) in _cache.items()
            if time.monotonic() - created > _CACHE_TTL_SECONDS
        ]
        for cache_key in expired:
            _cache.pop(cache_key, None)
    async with _cache_lock:
        if len(_cache) > 250:
            oldest = sorted(_cache, key=lambda item: _cache[item][0])[: len(_cache) - 200]
            for cache_key in oldest:
                _cache.pop(cache_key, None)
    return [dict(item) for item in results]


__all__ = ["WebSearchError", "search_web"]
