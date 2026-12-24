"""Tests for atomic JSON storage, conversation memory, and analytics calculations."""

from __future__ import annotations

from pathlib import Path

from modules.analytics import compute_analytics
from modules.memory import ConversationMemory, PreferencesStore
from utils.storage import JSONStorage


def test_json_storage_roundtrip(tmp_path: Path) -> None:
    target = tmp_path / "items.json"
    storage = JSONStorage(target)

    assert storage.load(default=[]) == []
    payload = [{"id": "1", "title": "Alpha"}, {"id": "2", "title": "Beta"}]
    storage.save(payload)
    assert storage.load(default=[]) == payload

    storage.clear([])
    assert storage.load(default=[]) == []


def test_json_storage_recovers_from_corrupt_file(tmp_path: Path) -> None:
    target = tmp_path / "broken.json"
    target.write_text("{not valid json", encoding="utf-8")
    storage = JSONStorage(target)

    assert storage.load(default=[]) == []
    backup = tmp_path / "broken.json.bak"
    assert backup.exists()


def test_conversation_memory_lifecycle(tmp_path: Path) -> None:
    storage = JSONStorage(tmp_path / "conversations.json")
    memory = ConversationMemory(storage=storage)

    convo = memory.create_conversation(mode="Coding Assistant")
    cid = str(convo["id"])

    memory.append_message(cid, role="user", content="Write a Python binary search function")
    memory.append_message(
        cid,
        role="assistant",
        content="Here is a clean binary search implementation...",
        provider="demo",
        model="local-demo",
        is_demo=True,
    )

    loaded = memory.get_by_id(cid)
    assert loaded is not None
    assert loaded["title"] == "Write a Python binary search function"
    assert len(loaded["messages"]) == 2  # type: ignore[arg-type]

    assert memory.delete_conversation(cid) is True
    assert memory.delete_conversation(cid) is False
    assert memory.load_all() == []


def test_context_window_limits_messages_and_chars() -> None:
    messages = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"Message {i} " + ("x" * 100)} for i in range(20)]
    window = ConversationMemory.build_context_window(messages, max_messages=6, max_chars=400)

    assert 1 <= len(window) <= 6
    total_chars = sum(len(m["content"]) for m in window)
    assert total_chars <= 400
    assert window[-1]["content"].startswith("Message 19")


def test_preferences_store_never_persists_secrets(tmp_path: Path) -> None:
    store = PreferencesStore(storage=JSONStorage(tmp_path / "prefs.json"))
    store.save({"provider": "openai", "GEMINI_API_KEY": "should-never-save", "temperature": 0.4})
    loaded = store.load()
    assert "GEMINI_API_KEY" not in loaded
    assert loaded["provider"] == "openai"
    assert loaded["temperature"] == 0.4


def test_compute_analytics_uses_real_counts() -> None:
    conversations = [
        {
            "id": "c1",
            "messages": [
                {"role": "user", "content": "Hi", "timestamp": "2026-12-20T10:00:00+00:00"},
                {"role": "assistant", "content": "Hello", "timestamp": "2026-12-20T10:00:05+00:00"},
            ],
        }
    ]
    tasks = [
        {"id": "t1", "status": "Completed", "priority": "High", "created_at": "2026-12-20T11:00:00+00:00"},
        {"id": "t2", "status": "Pending", "priority": "Medium", "created_at": "2026-12-21T09:00:00+00:00"},
    ]
    activity = [
        {"type": "summary_generated", "label": "Short Summary", "module": "Text Summarizer", "timestamp": "2026-12-21T10:00:00+00:00"},
        {"type": "java_run", "label": "Java run (OK)", "module": "Learning Studio", "timestamp": "2026-12-22T09:00:00+00:00"},
        {"type": "quiz_completed", "label": "Scored 3/3", "module": "Learning Studio", "timestamp": "2026-12-22T10:00:00+00:00"},
    ]

    result = compute_analytics(conversations, tasks, activity)
    assert result["total_conversations"] == 1
    assert result["total_messages"] == 2
    assert result["total_tasks"] == 2
    assert result["completed_tasks"] == 1
    assert result["completion_pct"] == 50.0
    assert len(result["timeline"]) == 3  # type: ignore[arg-type]
    assert result["timeline"][-1] == {"date": "2026-12-22", "events": 2}  # type: ignore[index]
