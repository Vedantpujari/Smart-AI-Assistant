"""Input validation and secret-sanitization helpers."""

from __future__ import annotations

import re
from datetime import date
from typing import Optional, Tuple

from config import (
    ASSISTANT_MODES,
    MAX_INPUT_CHARS,
    MAX_SUMMARIZER_CHARS,
    RESPONSE_PREFERENCES,
    SUMMARY_MODES,
    TASK_PRIORITIES,
    TASK_STATUSES,
)

# Generic patterns for API keys that must never leak into logs or UI messages
_SECRET_PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"sk-[0-9A-Za-z_\-]{20,}"),
    re.compile(r"Bearer\s+[0-9A-Za-z_\-\.]{16,}", re.IGNORECASE),
]


def mask_secrets(text: str) -> str:
    """Redact potential API key tokens from error strings or logs."""
    if not text:
        return ""
    sanitized = str(text)
    for pattern in _SECRET_PATTERNS:
        sanitized = pattern.sub("[REDACTED]", sanitized)
    return sanitized


def validate_chat_message(message: str, max_chars: int = MAX_INPUT_CHARS) -> Tuple[bool, str]:
    """Validate a user chat message before calling the LLM service."""
    cleaned = (message or "").strip()
    if not cleaned:
        return False, "Please enter a message before sending."
    if len(cleaned) > max_chars:
        return False, f"Message is too long ({len(cleaned):,} chars). Maximum allowed is {max_chars:,} characters."
    return True, cleaned


def validate_task_input(
    title: str,
    priority: str,
    status: str = "Pending",
    description: str = "",
    due_date: Optional[str] = None,
) -> Tuple[bool, str]:
    """Validate fields for creating or updating a task."""
    cleaned_title = (title or "").strip()
    if not cleaned_title:
        return False, "Task title is required."
    if len(cleaned_title) > 140:
        return False, "Task title must be 140 characters or fewer."
    if len(description or "") > 1500:
        return False, "Task description must be 1,500 characters or fewer."
    if priority not in TASK_PRIORITIES:
        return False, f"Invalid priority. Choose one of: {', '.join(TASK_PRIORITIES)}."
    if status not in TASK_STATUSES:
        return False, f"Invalid status. Choose one of: {', '.join(TASK_STATUSES)}."
    if due_date:
        try:
            date.fromisoformat(due_date)
        except ValueError:
            return False, "Due date must be a valid ISO date (YYYY-MM-DD)."
    return True, ""


def validate_summary_text(
    text: str,
    summary_mode: str,
    min_chars: int = 40,
    max_chars: int = MAX_SUMMARIZER_CHARS,
) -> Tuple[bool, str]:
    """Validate input text and selected mode for the Text Summarizer."""
    cleaned = (text or "").strip()
    if not cleaned:
        return False, "Please paste or enter text to summarize."
    if len(cleaned) < min_chars:
        return False, f"Please provide at least {min_chars} characters for a meaningful summary."
    if len(cleaned) > max_chars:
        return False, f"Input exceeds the {max_chars:,}-character limit ({len(cleaned):,} chars)."
    if summary_mode not in SUMMARY_MODES:
        return False, f"Invalid summary mode: {summary_mode}."
    return True, cleaned


def validate_preferences(mode: str, preference: str) -> Tuple[bool, str]:
    """Validate assistant mode and response preference selections."""
    if mode not in ASSISTANT_MODES:
        return False, f"Invalid assistant mode: {mode}."
    if preference not in RESPONSE_PREFERENCES:
        return False, f"Invalid response preference: {preference}."
    return True, ""
