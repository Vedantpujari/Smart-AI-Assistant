"""Cognix AI configuration, brand tokens, 7 assistant modes, and environment loading."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

from dotenv import load_dotenv

# Paths
BASE_DIR: Path = Path(__file__).resolve().parent
DATA_DIR: Path = BASE_DIR / "data"
ASSETS_DIR: Path = BASE_DIR / "assets"
STYLES_PATH: Path = ASSETS_DIR / "styles.css"

CONVERSATIONS_FILE: Path = DATA_DIR / "conversations.json"
TASKS_FILE: Path = DATA_DIR / "tasks.json"
PREFERENCES_FILE: Path = DATA_DIR / "preferences.json"
ACTIVITY_FILE: Path = DATA_DIR / "activity.json"
LEARNING_FILE: Path = DATA_DIR / "learning.json"
KNOWLEDGE_FILE: Path = DATA_DIR / "knowledge.json"

# Load environment variables from .env without overriding shell vars
load_dotenv(BASE_DIR / ".env", override=False)

# Brand identity
APP_NAME: str = "Cognix AI"
APP_SHORT_NAME: str = "Cognix"
APP_TAGLINE: str = "Think Smarter. Learn Deeper. Code Better."
APP_VERSION: str = "2.0.0"

# Futuristic dark design system tokens
COLORS: Dict[str, str] = {
    "bg": "#080A0F",
    "sidebar": "#0C0F16",
    "card": "#111622",
    "card_secondary": "#161D2C",
    "border": "#20283A",
    "text_primary": "#F1F5F9",
    "text_secondary": "#8B95A8",
    "primary": "#38BDF8",
    "secondary": "#818CF8",
    "success": "#34D399",
    "warning": "#FBBF24",
    "alerts": "#FB7185",
}

# Workspace pages & restrained per-module accents
PAGES: Dict[str, Dict[str, str]] = {
    "Chat Home": {
        "key": "chat",
        "accent": "#38BDF8",
        "accent_soft": "rgba(56, 189, 248, 0.14)",
        "accent_border": "rgba(56, 189, 248, 0.35)",
        "description": "Streaming Gemini chat with 7 adaptive modes, function-calling tools, slash commands, and file context.",
    },
    "Learning Studio": {
        "key": "studio",
        "accent": "#818CF8",
        "accent_soft": "rgba(129, 140, 248, 0.14)",
        "accent_border": "rgba(129, 140, 248, 0.35)",
        "description": "Java runner & debugger, PDF RAG knowledge base, quizzes, AI memory, and personalized study planner.",
    },
    "Task Manager": {
        "key": "tasks",
        "accent": "#4D91FF",
        "accent_soft": "rgba(77, 145, 255, 0.14)",
        "accent_border": "rgba(77, 145, 255, 0.35)",
        "description": "Kanban board, List & Due views for projects and study plans with atomic JSON persistence.",
    },
    "Text Summarizer": {
        "key": "summarizer",
        "accent": "#34D399",
        "accent_soft": "rgba(52, 211, 153, 0.14)",
        "accent_border": "rgba(52, 211, 153, 0.35)",
        "description": "Condense notes, lectures, and documentation into structured summaries and actionable tasks.",
    },
    "Analytics": {
        "key": "analytics",
        "accent": "#F59E0B",
        "accent_soft": "rgba(245, 158, 11, 0.14)",
        "accent_border": "rgba(245, 158, 11, 0.35)",
        "description": "Live metrics computed from conversations, tasks, learning progress, and knowledge documents.",
    },
    "Settings": {
        "key": "settings",
        "accent": "#A78BFA",
        "accent_soft": "rgba(167, 139, 250, 0.14)",
        "accent_border": "rgba(167, 139, 250, 0.35)",
        "description": "Configure AI providers, model selection, learning defaults, and local data management.",
    },
    "Project Guide": {
        "key": "showcase",
        "accent": "#38BDF8",
        "accent_soft": "rgba(56, 189, 248, 0.14)",
        "accent_border": "rgba(56, 189, 248, 0.35)",
        "description": "Recruiter tour: architecture overview, engineering decisions, and live interactive demos (no API key required).",
    },
}

PAGE_ORDER: List[str] = [
    "Chat Home",
    "Learning Studio",
    "Task Manager",
    "Text Summarizer",
    "Analytics",
    "Settings",
    "Project Guide",
]

# AI Provider definitions
PROVIDERS: Dict[str, Dict[str, object]] = {
    "gemini": {
        "label": "Google Gemini",
        "env_var": "GEMINI_API_KEY",
        "default_model": os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        "models": ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.8-flash"],
        "docs_url": "https://aistudio.google.com/apikey",
        "package": "google-genai",
    },
    "openai": {
        "label": "OpenAI",
        "env_var": "OPENAI_API_KEY",
        "default_model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        "models": ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini"],
        "docs_url": "https://platform.openai.com/api-keys",
        "package": "openai",
    },
}

# Context window limits for chat memory safety
MAX_CONTEXT_MESSAGES: int = 20
MAX_CONTEXT_CHARS: int = 16000
MAX_INPUT_CHARS: int = 14000
MAX_SUMMARIZER_CHARS: int = 30000

# Task Manager constants
TASK_PRIORITIES: List[str] = ["High", "Medium", "Low"]
TASK_STATUSES: List[str] = ["Pending", "In Progress", "Completed"]

PRIORITY_COLORS: Dict[str, str] = {
    "High": "#FB7185",
    "Medium": "#FBBF24",
    "Low": "#8B95A8",
}

STATUS_COLORS: Dict[str, str] = {
    "Pending": "#8B95A8",
    "In Progress": "#38BDF8",
    "Completed": "#34D399",
}

# Summarizer options
SUMMARY_MODES: List[str] = [
    "Short Summary",
    "Detailed Summary",
    "Bullet Point Summary",
    "Key Takeaways",
]

# 7 Cognix AI adaptive assistant modes
ASSISTANT_MODES: List[str] = [
    "Tutor Mode",
    "Developer Mode",
    "Exam Mode",
    "Interview Mode",
    "Practice Mode",
    "Research Mode",
    "Project Mode",
]

RESPONSE_PREFERENCES: List[str] = ["Concise", "Balanced", "Detailed"]


@dataclass(frozen=True)
class AppSettings:
    """Resolved environment configuration (never serialized with secrets)."""

    default_provider: str
    default_user_name: str
    default_user_role: str


_SECRETS_CACHE: Dict[str, str] | None = None


def _get_setting(name: str, default: str = "") -> str:
    """Read a setting from environment variables, falling back to cached Streamlit secrets."""
    global _SECRETS_CACHE
    val = os.getenv(name)
    if val is not None and val.strip():
        return val.strip()
    if _SECRETS_CACHE is None:
        loaded: Dict[str, str] = {}
        try:
            import streamlit as st

            for k, v in st.secrets.items():
                if v is not None:
                    loaded[str(k)] = str(v).strip()
        except Exception:  # noqa: BLE001 — secrets may be absent outside Streamlit Cloud
            pass
        _SECRETS_CACHE = loaded
    secret_val = _SECRETS_CACHE.get(name)
    return secret_val if secret_val else default


def get_app_settings() -> AppSettings:
    """Read non-secret application defaults from environment variables or Streamlit secrets."""
    env_provider = _get_setting("AI_PROVIDER", "gemini").lower()
    if env_provider not in PROVIDERS:
        env_provider = "gemini"
    return AppSettings(
        default_provider=env_provider,
        default_user_name=_get_setting("APP_USER_NAME", "Workspace User") or "Workspace User",
        default_user_role=_get_setting("APP_USER_ROLE", "Learner & Developer") or "Learner & Developer",
    )


def get_api_key(provider: str) -> str:
    """Return the API key for a provider from env vars or Streamlit secrets, or empty string."""
    meta = PROVIDERS.get(provider)
    if not meta:
        return ""
    env_var = str(meta["env_var"])
    raw = _get_setting(env_var, "")
    if raw.lower().startswith("your_") and raw.lower().endswith("_here"):
        return ""
    return raw


def is_provider_configured(provider: str) -> bool:
    """Check whether an API key is configured for the specified provider without exposing it."""
    return bool(get_api_key(provider))
