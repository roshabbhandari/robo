import importlib.util
from typing import Any

from .agentrouter import AgentRouterError, create_embedding
from .config import Settings
from .memory import MemoryStore


async def add_memory(
    store: MemoryStore,
    settings: Settings,
    content: str,
    memory_type: str,
    source: str,
    verified: bool = False,
    related_id: str | None = None,
) -> dict[str, Any]:
    result = store.add_memory(content, memory_type, source, verified, related_id)
    memory = result["memory"]
    result["semantic_index"] = "not_configured"
    result["semantic_error"] = None
    if not settings.memory_embedding_model:
        return result
    try:
        vector = await create_embedding(settings, memory["content"])
        store.add_vector(memory["id"], memory["content"], vector)
        result["semantic_index"] = "indexed"
    except (AgentRouterError, ImportError, RuntimeError, ValueError, OSError) as exc:
        result["semantic_index"] = "unavailable"
        result["semantic_error"] = str(exc)
    result["memory"] = store.get_memory(memory["id"])
    return result


async def index_existing_memory(
    store: MemoryStore,
    settings: Settings,
    memory: dict[str, Any],
) -> dict[str, Any]:
    result = {"semantic_index": "not_configured", "semantic_error": None}
    if not settings.memory_embedding_model:
        return result
    try:
        vector = await create_embedding(settings, memory["content"])
        store.add_vector(memory["id"], memory["content"], vector)
        result["semantic_index"] = "indexed"
    except (AgentRouterError, ImportError, RuntimeError, ValueError, OSError) as exc:
        result["semantic_index"] = "unavailable"
        result["semantic_error"] = str(exc)
    return result


async def search_memories(
    store: MemoryStore,
    settings: Settings,
    query: str,
    limit: int,
) -> dict[str, Any]:
    if settings.memory_embedding_model and importlib.util.find_spec("chromadb"):
        try:
            vector = await create_embedding(settings, query)
            return {
                "memories": store.semantic_search(vector, limit),
                "retrieval": "chroma_vector",
                "semantic_error": None,
            }
        except (AgentRouterError, RuntimeError, ValueError, OSError) as exc:
            return {
                "memories": store.search(query, limit),
                "retrieval": "sqlite_fts_fallback",
                "semantic_error": str(exc),
            }
    return {
        "memories": store.search(query, limit),
        "retrieval": "sqlite_fts",
        "semantic_error": None,
    }


def memory_capabilities(store: MemoryStore, settings: Settings) -> dict[str, Any]:
    chroma_installed = importlib.util.find_spec("chromadb") is not None
    return {
        **store.stats(),
        "chroma_installed": chroma_installed,
        "chroma_configured": bool(settings.memory_embedding_model),
        "embedding_model": settings.memory_embedding_model or None,
        "semantic_ready": chroma_installed
        and bool(settings.memory_embedding_model)
        and bool(settings.agentrouter_api_key),
        "semantic_status": (
            "configured_not_api_verified"
            if chroma_installed and settings.memory_embedding_model and settings.agentrouter_api_key
            else "unavailable"
        ),
    }
