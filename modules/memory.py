"""Conversation memory, preference storage, and context-window trimming."""

from __future__ import annotations

from typing import Dict, List, Optional

from config import (
    ASSISTANT_MODES,
    CONVERSATIONS_FILE,
    MAX_CONTEXT_CHARS,
    MAX_CONTEXT_MESSAGES,
    PREFERENCES_FILE,
    PROVIDERS,
    get_app_settings,
)
from utils.helpers import extract_conversation_title, generate_id, utc_now_iso
from utils.storage import JSONStorage, StorageBackend


class ConversationMemory:
    """Manages persistent conversation threads and safe LLM context windows."""

    def __init__(self, storage: Optional[StorageBackend] = None) -> None:
        self.storage = storage or JSONStorage(CONVERSATIONS_FILE)

    def load_all(self) -> List[Dict[str, object]]:
        """Load all conversations sorted newest-updated first."""
        raw = self.storage.load(default=[])
        if not isinstance(raw, list):
            return []
        valid = [c for c in raw if isinstance(c, dict) and c.get("id")]
        valid.sort(key=lambda c: str(c.get("updated_at", "")), reverse=True)
        return valid

    def save_all(self, conversations: List[Dict[str, object]]) -> None:
        """Persist the full conversation list."""
        self.storage.save(conversations)

    def get_by_id(self, conversation_id: str) -> Optional[Dict[str, object]]:
        """Find a single conversation by ID."""
        for convo in self.load_all():
            if convo.get("id") == conversation_id:
                return convo
        return None

    def create_conversation(self, mode: str = "General Assistant", title: str = "New conversation") -> Dict[str, object]:
        """Create and persist a new empty conversation thread."""
        now = utc_now_iso()
        convo: Dict[str, object] = {
            "id": generate_id("conv"),
            "title": title,
            "mode": mode,
            "created_at": now,
            "updated_at": now,
            "messages": [],
        }
        conversations = self.load_all()
        conversations.insert(0, convo)
        self.save_all(conversations)
        return convo

    def append_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        provider: str = "",
        model: str = "",
        is_demo: bool = False,
        mode: Optional[str] = None,
        tool_calls: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, object]:
        """Append a message to a conversation, auto-creating title from first user turn."""
        conversations = self.load_all()
        now = utc_now_iso()
        message: Dict[str, object] = {
            "id": generate_id("msg"),
            "role": role,
            "content": content,
            "timestamp": now,
        }
        if provider:
            message["provider"] = provider
        if model:
            message["model"] = model
        if is_demo:
            message["is_demo"] = True
        if tool_calls:
            message["tool_calls"] = tool_calls

        target: Optional[Dict[str, object]] = None
        for convo in conversations:
            if convo.get("id") == conversation_id:
                target = convo
                break

        if target is None:
            target = {
                "id": conversation_id,
                "title": extract_conversation_title(content) if role == "user" else "New conversation",
                "mode": mode or "General Assistant",
                "created_at": now,
                "updated_at": now,
                "messages": [],
            }
            conversations.insert(0, target)

        messages = target.setdefault("messages", [])
        if isinstance(messages, list):
            # Auto-title from the first user prompt
            if role == "user" and not any(m.get("role") == "user" for m in messages):
                target["title"] = extract_conversation_title(content)
            messages.append(message)

        if mode:
            target["mode"] = mode
        target["updated_at"] = now
        self.save_all(conversations)
        return target

    def delete_conversation(self, conversation_id: str) -> bool:
        """Delete a conversation by ID. Returns True if removed."""
        conversations = self.load_all()
        remaining = [c for c in conversations if c.get("id") != conversation_id]
        if len(remaining) == len(conversations):
            return False
        self.save_all(remaining)
        return True

    def clear_all(self) -> None:
        """Delete all saved conversations."""
        self.storage.clear([])

    @staticmethod
    def build_context_window(
        messages: List[Dict[str, object]],
        max_messages: int = MAX_CONTEXT_MESSAGES,
        max_chars: int = MAX_CONTEXT_CHARS,
    ) -> List[Dict[str, str]]:
        """Trim history from the oldest end while keeping total messages/chars safe."""
        if not messages or max_messages <= 0 or max_chars <= 0:
            return []

        selected: List[Dict[str, str]] = []
        total_chars = 0
        for msg in reversed(messages):
            role = str(msg.get("role", "user"))
            if role not in {"user", "assistant"}:
                continue
            content = str(msg.get("content", "")).strip()
            if not content:
                continue
            msg_len = len(content)
            if selected and (len(selected) >= max_messages or total_chars + msg_len > max_chars):
                break
            if not selected and msg_len > max_chars:
                # Always keep at least the latest message, safely truncated
                selected.append({"role": role, "content": content[:max_chars]})
                break
            selected.append({"role": role, "content": content})
            total_chars += msg_len

        selected.reverse()
        return selected


class PreferencesStore:
    """Persists non-secret workspace preferences (never stores API keys)."""

    def __init__(self, storage: Optional[StorageBackend] = None) -> None:
        self.storage = storage or JSONStorage(PREFERENCES_FILE)

    def defaults(self) -> Dict[str, object]:
        app = get_app_settings()
        provider = app.default_provider
        return {
            "provider": provider,
            "model": str(PROVIDERS[provider]["default_model"]),
            "assistant_mode": ASSISTANT_MODES[0],
            "response_preference": "Balanced",
            "temperature": 0.6,
            "user_name": app.default_user_name,
            "user_role": app.default_user_role,
        }

    def load(self) -> Dict[str, object]:
        base = self.defaults()
        stored = self.storage.load(default={})
        if isinstance(stored, dict):
            # Explicitly copy only allowed non-secret keys
            for key in base:
                if key in stored and stored[key] is not None:
                    base[key] = stored[key]
        if base["provider"] not in PROVIDERS:
            base["provider"] = "gemini"
        provider_models = list(PROVIDERS[str(base["provider"])]["models"])  # type: ignore[arg-type]
        if base["model"] not in provider_models:
            base["model"] = str(PROVIDERS[str(base["provider"])]["default_model"])
        if base["assistant_mode"] not in ASSISTANT_MODES:
            legacy_map = {
                "General Assistant": "Tutor Mode",
                "Coding Assistant": "Developer Mode",
                "Learning Assistant": "Tutor Mode",
                "Productivity Assistant": "Project Mode",
            }
            base["assistant_mode"] = legacy_map.get(str(base["assistant_mode"]), ASSISTANT_MODES[0])
        return base

    def save(self, updates: Dict[str, object]) -> Dict[str, object]:
        current = self.load()
        allowed = set(self.defaults().keys())
        for key, value in updates.items():
            if key in allowed:
                current[key] = value
        self.storage.save(current)
        return current
