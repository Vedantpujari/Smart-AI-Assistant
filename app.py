"""Cognix AI — Streamlit application entry point, lazy router, and branded layout shell."""

from __future__ import annotations

import re

import streamlit as st

from config import (
    APP_NAME,
    PAGE_ORDER,
    PAGES,
    PROVIDERS,
    STYLES_PATH,
    is_provider_configured,
)
from modules.memory import PreferencesStore
from utils.helpers import escape_html, get_icon_svg, get_initials

PRIMARY_NAV = [
    ("Chat Home", "nav_btn_chat"),
    ("Learning Studio", "nav_btn_studio"),
    ("Task Manager", "nav_btn_tasks"),
    ("Text Summarizer", "nav_btn_summarizer"),
    ("Analytics", "nav_btn_analytics"),
]

# Crisp Cognix AI geometric hexagonal-spark logo SVG (exact previous UI)
COGNIX_LOGO_SVG = """
<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">
  <polygon points="12 2 21 7 21 17 12 22 3 17 3 7 12 2"/>
  <circle cx="12" cy="12" r="2.6" fill="currentColor" stroke="none"/>
  <path d="M12 2v7.4M21 7l-6.4 3.7M3 7l6.4 3.7M12 22v-7.4M21 17l-6.4-3.7M3 17l6.4-3.7" opacity="0.65"/>
</svg>
"""


@st.cache_data(show_spinner=False)
def _load_css_cached(mtime: float) -> str:
    del mtime
    if not STYLES_PATH.exists():
        return ""
    raw = STYLES_PATH.read_text(encoding="utf-8")
    # Strip CSS comments and collapse excess whitespace to shrink per-rerun DOM payload
    compact = re.sub(r"/\*.*?\*/", "", raw, flags=re.DOTALL)
    compact = re.sub(r"\s*\n\s*", " ", compact)
    compact = re.sub(r"\s{2,}", " ", compact)
    return compact.strip()


@st.cache_data(show_spinner=False)
def _build_style_tag(mtime: float, active_page: str) -> str:
    css = _load_css_cached(mtime)
    page_meta = PAGES[active_page]
    tm_override = ""
    if active_page == "Task Manager":
        tm_override = (
            '.stMainBlockContainer div.stButton > button[kind="primary"],'
            '.stMainBlockContainer div.stFormSubmitButton > button[kind="primary"]{'
            'background:linear-gradient(135deg,#38BDF8 0%,#2563EB 100%)!important;'
            'color:#FFFFFF!important;border:1px solid #38BDF8!important;border-radius:8px!important;}'
        )
    dynamic_vars = (
        f":root{{--accent:{page_meta['accent']};"
        f"--accent-soft:{page_meta['accent_soft']};"
        f"--accent-border:{page_meta['accent_border']};}}{tm_override}"
    )
    return f"<style>{css}{dynamic_vars}</style>"


def _inject_styles(active_page: str) -> None:
    mtime = STYLES_PATH.stat().st_mtime if STYLES_PATH.exists() else 0.0
    st.markdown(_build_style_tag(mtime, active_page), unsafe_allow_html=True)


def _render_sidebar(prefs: dict[str, object]) -> str:
    default_mode = str(prefs["assistant_mode"])
    active_page = str(st.session_state.get("nav_page", PAGE_ORDER[0]))

    with st.sidebar:
        st.markdown(
            f"""
            <div class="ref-brand">
                <div class="ref-brand-mark cognix-mark">{COGNIX_LOGO_SVG}</div>
                <div class="ref-brand-copy">
                    <span class="ref-brand-name">Cognix <span class="cognix-ai-tag">AI</span></span>
                    <span class="ref-brand-tag">Think · Learn · Code</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if st.button("＋  New chat", type="primary", width="stretch", key="sidebar_new_chat_cta"):
            st.session_state["active_conversation_id"] = "__new__"
            st.session_state["draft_conversation"] = {
                "id": None, "title": "New conversation", "mode": default_mode, "messages": [],
            }
            st.session_state.pop("chat_error", None)
            st.session_state["nav_page"] = "Chat Home"
            st.rerun()

        for label, btn_key in PRIMARY_NAV:
            is_active = active_page == label
            if st.button(label, key=btn_key, type="primary" if is_active else "secondary", width="stretch"):
                st.session_state["nav_page"] = label
                st.rerun()

    return str(st.session_state.get("nav_page", PAGE_ORDER[0]))


def _render_sidebar_footer(prefs: dict[str, object]) -> None:
    user_name = str(prefs["user_name"])
    user_role = str(prefs["user_role"])
    initials = get_initials(user_name)
    active_page = str(st.session_state.get("nav_page", PAGE_ORDER[0]))
    provider = str(prefs["provider"])
    model = str(prefs["model"])
    is_live = is_provider_configured(provider)

    with st.sidebar:
        st.markdown('<div class="ref-sidebar-sep"></div>', unsafe_allow_html=True)

        if st.button("Project Guide", key="nav_btn_showcase", type="primary" if active_page == "Project Guide" else "secondary", width="stretch"):
            st.session_state["nav_page"] = "Project Guide"
            st.rerun()

        if st.button("Settings", key="nav_btn_settings", type="primary" if active_page == "Settings" else "secondary", width="stretch"):
            st.session_state["nav_page"] = "Settings"
            st.rerun()

        dot_cls = "ref-status-dot" if is_live else "ref-status-dot demo"
        status_text = model if is_live else "Demo Mode"
        st.markdown(
            f"""
            <div class="ref-status-row">
                <span class="{dot_cls}"></span>
                <span>{escape_html(status_text)}</span>
            </div>
            <div class="ref-footer-card">
                <div class="ref-footer-avatar">{escape_html(initials)}</div>
                <div style="min-width:0;">
                    <div class="ref-footer-name">{escape_html(user_name)}</div>
                    <div class="ref-footer-role">{escape_html(user_role)}</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def _render_page_header(active_page: str, prefs: dict[str, object]) -> None:
    provider = str(prefs["provider"])
    provider_label = str(PROVIDERS[provider]["label"])
    model = str(prefs["model"])
    is_live = is_provider_configured(provider)

    if active_page == "Chat Home":
        dot_cls = "ref-status-dot" if is_live else "ref-status-dot demo"
        label = f"Cognix AI · {model}" if is_live else f"Demo Mode · Add {PROVIDERS[provider]['env_var']}"
        st.markdown(
            f'<div class="ref-topbar"><span class="{dot_cls}"></span><span>{escape_html(label)}</span></div>',
            unsafe_allow_html=True,
        )
        return

    page_meta = PAGES[active_page]
    status_label = f"{provider_label} Live" if is_live else "Demo Mode"
    status_class = "sai-pill sai-pill-accent" if is_live else "sai-pill"
    initials = get_initials(str(prefs["user_name"]))
    sub_crumb = (
        "Board" if active_page == "Task Manager"
        else ("Lab" if active_page == "Learning Studio"
              else ("Tour & Demos" if active_page == "Project Guide" else "Overview"))
    )

    st.markdown(
        f"""
        <div class="sai-breadcrumb">
            <span style="display:inline-flex; align-items:center; color:#8B95A8;">{get_icon_svg(page_meta['key'])}</span>
            <span class="sai-breadcrumb-sep">›</span>
            <span>{escape_html(active_page)}</span>
            <span class="sai-breadcrumb-sep">›</span>
            <span class="sai-breadcrumb-active">{escape_html(sub_crumb)}</span>
        </div>
        <div class="sai-header">
            <div>
                <h1 class="sai-page-title">{escape_html(active_page)}</h1>
                <p class="sai-page-desc">{escape_html(page_meta['description'])}</p>
            </div>
            <div class="sai-header-right">
                <span class="{status_class}">
                    <span class="sai-pill-dot"></span>
                    {escape_html(status_label)}
                </span>
                <div class="sai-avatar" title="{escape_html(str(prefs['user_name']))}">{escape_html(initials)}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def main() -> None:
    st.set_page_config(
        page_title=f"{APP_NAME} — Think Smarter. Learn Deeper. Code Better.",
        page_icon="⬡",
        layout="wide",
        initial_sidebar_state="locked",
    )

    prefs_store = PreferencesStore()

    qp_page = st.query_params.get("page")
    if qp_page:
        if qp_page in PAGES:
            st.session_state["nav_page"] = qp_page
        qp_prompt = st.query_params.get("q")
        if qp_prompt:
            st.session_state["pending_composer_text"] = str(qp_prompt)
            st.session_state["active_conversation_id"] = "__new__"
        st.query_params.clear()

    if "pending_nav_page" in st.session_state:
        target_page = str(st.session_state.pop("pending_nav_page"))
        if target_page in PAGES:
            st.session_state["nav_page"] = target_page

    if "nav_page" not in st.session_state or st.session_state["nav_page"] not in PAGES:
        st.session_state["nav_page"] = PAGE_ORDER[0]

    current_page = str(st.session_state["nav_page"])
    prefs = prefs_store.load()
    _inject_styles(current_page)

    active_page = _render_sidebar(prefs)
    _render_page_header(active_page, prefs)

    if active_page == "Chat Home":
        from modules.chat import render_chat_page
        render_chat_page(prefs_store)
    elif active_page == "Learning Studio":
        from modules.learning_studio import render_learning_studio_page
        render_learning_studio_page(prefs_store)
    elif active_page == "Task Manager":
        from modules.task_manager import render_task_manager_page
        render_task_manager_page()
    elif active_page == "Text Summarizer":
        from modules.summarizer import render_summarizer_page
        render_summarizer_page(prefs_store)
    elif active_page == "Analytics":
        from modules.analytics import render_analytics_page
        render_analytics_page()
    elif active_page == "Settings":
        from modules.settings import render_settings_page
        render_settings_page(prefs_store)
    elif active_page == "Project Guide":
        from modules.showcase import render_showcase_page
        render_showcase_page()

    _render_sidebar_footer(prefs)


if __name__ == "__main__":
    main()
