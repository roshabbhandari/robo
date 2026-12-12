from app.memory import MemoryStore


def test_memory_persists_deduplicates_and_redacts_secrets(tmp_path):
    database = tmp_path / "memories.sqlite3"
    first_store = MemoryStore(str(database), str(tmp_path / "chroma"))
    stored = first_store.add_memory(
        "WiFi setup uses password=supersecret",
        "troubleshooting",
        "test",
    )
    memory_id = stored["memory"]["id"]
    assert stored["redactions"] == 1
    assert "supersecret" not in stored["memory"]["content"]
    duplicate = first_store.add_memory(
        "wifi setup uses [redacted]",
        "troubleshooting",
        "test",
    )
    assert duplicate["created"] is False

    restarted_store = MemoryStore(str(database), str(tmp_path / "chroma"))
    matches = restarted_store.search("WiFi setup", limit=3)
    assert len(matches) == 1
    assert matches[0]["id"] == memory_id
    assert restarted_store.delete_memory(memory_id) is True
    assert restarted_store.get_memory(memory_id) is None


def test_user_correction_is_linked_and_unverified_by_default(tmp_path):
    store = MemoryStore(str(tmp_path / "learning.sqlite3"), str(tmp_path / "chroma"))
    store.set_memory_enabled(True)
    command_id = store.record_command(
        "turn left",
        {"intent": "move", "action": "LEFT"},
        "rejected",
        "controller disconnected",
        {"distance_cm": None},
    )
    feedback = store.add_feedback(
        command_id,
        "correction",
        "I meant to look left with the scanner",
        verified=False,
    )
    memory = feedback["memory"]["memory"]
    assert memory["memory_type"] == "learning"
    assert memory["related_id"] == command_id
    assert memory["verified"] is False
    assert store.command_history()[0]["feedback"][0]["outcome"] == "correction"


def test_memory_setting_persists_and_edit_updates_fts(tmp_path):
    database = str(tmp_path / "memory-edit.sqlite3")
    vector_path = str(tmp_path / "chroma")
    store = MemoryStore(database, vector_path)
    assert store.memory_enabled() is False
    store.set_memory_enabled(True)
    memory = store.add_memory("Preferred language is English", "robot", "test")["memory"]

    updated = store.update_memory(memory["id"], "Preferred language is Nepali")
    assert updated["content"] == "Preferred language is Nepali"
    assert store.search("English", limit=3) == []
    assert store.search("Nepali", limit=3)[0]["id"] == memory["id"]

    reopened = MemoryStore(database, vector_path)
    assert reopened.memory_enabled() is True
    reopened.set_memory_enabled(False)
    assert MemoryStore(database, vector_path).memory_enabled() is False


def test_memory_edit_rejects_duplicate_content(tmp_path):
    store = MemoryStore(str(tmp_path / "memory-duplicate.sqlite3"), str(tmp_path / "chroma"))
    first = store.add_memory("First preference", "robot", "test")["memory"]
    store.add_memory("Second preference", "robot", "test")
    try:
        store.update_memory(first["id"], "Second preference")
    except ValueError as exc:
        assert "equivalent memory" in str(exc)
    else:
        raise AssertionError("Edits must preserve memory uniqueness.")


def test_memory_clear_removes_commands_and_feedback(tmp_path):
    store = MemoryStore(str(tmp_path / "clear.sqlite3"), str(tmp_path / "chroma"))
    store.add_memory("Keep this", "robot", "test")
    store.record_command("stop", {"action": "STOP"}, "queued", None, {})
    assert store.clear() == 1
    assert store.stats()["total_memories"] == 0
    assert store.stats()["commands"] == 0


def test_chroma_persistence_and_semantic_lookup_when_installed(tmp_path):
    import pytest

    pytest.importorskip("chromadb")
    database = str(tmp_path / "vector.sqlite3")
    vector_path = str(tmp_path / "chroma")
    store = MemoryStore(database, vector_path)
    memory = store.add_memory("Verified motor driver wiring note", "robot", "test")["memory"]
    store.add_vector(memory["id"], memory["content"], [1.0, 0.0, 0.0])

    reopened = MemoryStore(database, vector_path)
    matches = reopened.semantic_search([0.98, 0.02, 0.0], limit=2)
    assert matches[0]["id"] == memory["id"]
    assert matches[0]["vector_indexed"] is True
    assert reopened.clear() == 1
    assert reopened.stats()["vector_indexed_memories"] == 0
