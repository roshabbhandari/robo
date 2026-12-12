import asyncio
import sys
from types import SimpleNamespace

import pytest

from app import web_search


def test_search_web_normalizes_results_and_uses_worldwide_default(monkeypatch):
    web_search._cache.clear()
    calls = []

    class FakeDDGS:
        def __init__(self, timeout):
            assert timeout == 8

        def text(self, query, **kwargs):
            calls.append((query, kwargs))
            return [
                {"title": "Example", "href": "https://example.test/page", "body": "Summary"},
                {"title": "Insecure", "href": "http://example.test/page", "body": "Not HTTPS"},
            ]

    monkeypatch.setitem(sys.modules, "ddgs", SimpleNamespace(DDGS=FakeDDGS))
    result = asyncio.run(web_search.search_web("  rover AI  "))

    assert calls == [("rover AI", {"region": "wt-wt", "safesearch": "on", "max_results": 8})]
    assert result == [{
        "title": "Example",
        "url": "https://example.test/page",
        "snippet": "Summary",
        "source": "",
        "category": "web",
    }]

def test_search_web_cache_avoids_repeated_provider_calls(monkeypatch):
    web_search._cache.clear()
    calls = []

    def fake_search(query, category, region, limit):
        calls.append(query)
        return [{"title": "Cached", "url": "https://example.test", "body": "Result"}]

    monkeypatch.setattr(web_search, "_run_search", fake_search)
    first = asyncio.run(web_search.search_web("GORKHE"))
    second = asyncio.run(web_search.search_web("gorkhe"))

    assert first == second
    assert calls == ["GORKHE"]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"query": ""},
        {"query": "a" * 181},
        {"query": "test", "category": "unsafe"},
        {"query": "test", "region": "np-en"},
        {"query": "test", "limit": 0},
        {"query": "test", "limit": 11},
        {"query": "test", "limit": True},
    ],
)
def test_search_web_rejects_invalid_inputs(kwargs):
    query = kwargs.pop("query")
    with pytest.raises(ValueError):
        asyncio.run(web_search.search_web(query, **kwargs))


@pytest.mark.parametrize("category", ["web", "news", "images", "videos"])
def test_run_search_enforces_strict_safesearch(monkeypatch, category):
    calls = []

    class FakeDDGS:
        def __init__(self, timeout):
            assert timeout == 8

        def __getattr__(self, method_name):
            def fake_search(query, **kwargs):
                calls.append((method_name, query, kwargs))
                return [{
                    "title": "Safe result",
                    "href": "https://example.test/safe",
                    "body": "Safe summary",
                }]
            return fake_search

    monkeypatch.setitem(sys.modules, "ddgs", SimpleNamespace(DDGS=FakeDDGS))
    result = web_search._run_search("safe search", category, "wt-wt", 5)

    assert calls[0][0] == ("text" if category == "web" else category)
    assert calls[0][2]["safesearch"] == "on"
    assert result[0]["url"] == "https://example.test/safe"


@pytest.mark.parametrize(
    "query",
    [
        "find me porn videos",
        "where can I watch onlyfans leaks",
        "how to make a bomb",
        "how to buy a gun",
        "suicide method",
        "where to buy a vape",
    ],
)
def test_search_web_blocks_unsafe_search_intent(query):
    with pytest.raises(ValueError, match="not available"):
        asyncio.run(web_search.search_web(query))
