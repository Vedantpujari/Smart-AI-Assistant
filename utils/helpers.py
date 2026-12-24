"""Reusable formatting, timestamp, icon, and activity-logging helpers."""

from __future__ import annotations

import html
import re
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional

from config import ACTIVITY_FILE
from utils.storage import JSONStorage

_activity_storage = JSONStorage(ACTIVITY_FILE)


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def generate_id(prefix: str = "id") -> str:
    """Generate a short, readable unique identifier."""
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def format_timestamp(iso_ts: Optional[str], include_date: bool = True) -> str:
    """Format an ISO timestamp into a clean local display string."""
    if not iso_ts:
        return "—"
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
        local_dt = dt.astimezone()
        if include_date:
            return local_dt.strftime("%b %d, %H:%M")
        return local_dt.strftime("%H:%M")
    except ValueError:
        return str(iso_ts)


def format_short_date(iso_date: Optional[str]) -> str:
    """Format YYYY-MM-DD into a compact label such as 'Dec 24'."""
    if not iso_date:
        return "No due date"
    try:
        dt = datetime.fromisoformat(iso_date)
        return dt.strftime("%b %d, %Y")
    except ValueError:
        return str(iso_date)


def truncate_text(text: str, limit: int = 44) -> str:
    """Truncate text cleanly at a character boundary with ellipsis."""
    cleaned = " ".join((text or "").split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: max(1, limit - 1)].rstrip() + "…"


def escape_html(text: str) -> str:
    """Escape text for safe interpolation inside custom HTML snippets."""
    return html.escape(str(text or ""), quote=True)


def extract_conversation_title(first_message: str) -> str:
    """Create a concise conversation title from the user's opening prompt."""
    cleaned = re.sub(r"\s+", " ", (first_message or "").strip())
    if not cleaned:
        return "New conversation"
    return truncate_text(cleaned, 38)


def get_initials(name: str) -> str:
    """Return 1–2 uppercase initials from a user display name."""
    parts = [p for p in (name or "").strip().split() if p]
    if not parts:
        return "U"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def log_activity(event_type: str, label: str, module: str) -> None:
    """Append a lightweight timestamped activity record for Analytics."""
    events: List[Dict[str, str]] = _activity_storage.load(default=[])
    if not isinstance(events, list):
        events = []
    events.append(
        {
            "id": generate_id("act"),
            "type": event_type,
            "label": truncate_text(label, 90),
            "module": module,
            "timestamp": utc_now_iso(),
        }
    )
    # Keep last 250 entries to prevent unbounded file growth
    _activity_storage.save(events[-250:])


def load_activity() -> List[Dict[str, str]]:
    """Return stored activity events newest first."""
    events = _activity_storage.load(default=[])
    if not isinstance(events, list):
        return []
    return list(reversed(events))


def clear_activity() -> None:
    """Clear stored activity records."""
    _activity_storage.clear([])


# Official Cognix Split Aperture brand symbol (Concept A)
COGNIX_SYMBOL_SVG = (
    '<svg viewBox="0 0 128 128" fill="none" xmlns="http://www.w3.org/2000/svg" aria-label="Cognix">'
    '<path fill="currentColor" d="M 64 14 C 83.2 14 99.9 24.8 108.3 40.6 L 88.2 51.6 '
    'C 83.5 42.3 74.4 36 64 36 C 48.5 36 36 48.5 36 64 C 36 79.5 48.5 92 64 92 '
    'C 74.4 92 83.5 85.7 88.2 76.4 L 108.3 87.4 C 99.9 103.2 83.2 114 64 114 '
    'C 36.4 114 14 91.6 14 64 C 14 36.4 36.4 14 64 14 Z"/>'
    '<circle cx="96.5" cy="64" r="9.2" fill="#2F6BFF"/>'
    '</svg>'
)

# Minimal crisp Lucide-style inline SVGs (16px, stroke icons — no emojis/cartoons)
ICONS: Dict[str, str] = {
    "logo": f'<span style="display:inline-flex;width:20px;height:20px;">{COGNIX_SYMBOL_SVG}</span>',
    "chat": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>',
    "tasks": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 11l2 2 4-4"/><path d="M8 16h8"/></svg>',
    "summarizer": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="13" y2="17"/></svg>',
    "analytics": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>',
    "settings": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.77 1.02 1.51 1H21a2 2 0 1 1 0 4h-.09c-.74 0-1.25.4-1.51 1z"/></svg>',
    "code": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>',
    "book": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>',
    "calendar": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>',
    "lightbulb": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6"/><path d="M10 22h4"/><path d="M12 2a7 7 0 0 0-4 12.7c.6.5 1 1.3 1 2.1V17h6v-.2c0-.8.4-1.6 1-2.1A7 7 0 0 0 12 2z"/></svg>',
}


def get_icon_svg(name: str) -> str:
    """Return an inline SVG icon string by logical name."""
    return ICONS.get(name, ICONS["logo"])
