"""Tests for input validators, secret masking, and demo-mode fallback integrity."""

from __future__ import annotations

from services.llm_service import LLMService
from utils.validators import (
    mask_secrets,
    validate_chat_message,
    validate_preferences,
    validate_summary_text,
    validate_task_input,
)


def test_validate_chat_message() -> None:
    ok, err = validate_chat_message("   ")
    assert not ok
    assert "enter a message" in err.lower()

    ok, clean = validate_chat_message("  Hello assistant  ")
    assert ok
    assert clean == "Hello assistant"

    ok, err = validate_chat_message("a" * 50, max_chars=20)
    assert not ok
    assert "too long" in err.lower()


def test_validate_task_input() -> None:
    assert validate_task_input("Ship v1", "High", "Pending", due_date="2026-12-31")[0] is True
    assert validate_task_input("", "High", "Pending")[0] is False
    assert validate_task_input("Bad priority", "Urgent", "Pending")[0] is False
    assert validate_task_input("Bad status", "High", "Blocked")[0] is False
    assert validate_task_input("Bad date", "High", "Pending", due_date="31-12-2026")[0] is False


def test_validate_summary_text() -> None:
    assert validate_summary_text("", "Short Summary")[0] is False
    assert validate_summary_text("Too short", "Short Summary")[0] is False
    long_valid = "Smart AI Assistant helps developers organize tasks, summarize technical notes, and chat effectively."
    assert validate_summary_text(long_valid, "Key Takeaways")[0] is True
    assert validate_summary_text(long_valid, "Unknown Mode")[0] is False


def test_validate_preferences() -> None:
    assert validate_preferences("Developer Mode", "Concise")[0] is True
    assert validate_preferences("Invalid Mode", "Concise")[0] is False
    assert validate_preferences("Tutor Mode", "Verbose")[0] is False


def test_mask_secrets_redacts_api_keys() -> None:
    sample = "Auth failed for key AIzaSyAbCdEfGhIjKlMnOpQrStUvWxYz123456 and sk-proj1234567890abcdefghijklmnop"
    masked = mask_secrets(sample)
    assert "AIzaSy" not in masked
    assert "sk-proj" not in masked
    assert masked.count("[REDACTED]") == 2


def test_demo_mode_never_claims_live_ai(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    service = LLMService(provider="gemini")
    reply = service.chat(
        messages=[{"role": "user", "content": "Hello"}],
        system_prompt="You are helpful.",
        assistant_mode="General Assistant",
    )
    assert reply.is_demo is True
    assert "Demo Mode" in reply.content
