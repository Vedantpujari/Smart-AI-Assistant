"""Page 5: Settings & configuration page (never exposes API keys)."""

from __future__ import annotations

import streamlit as st

from config import (
    APP_NAME,
    APP_VERSION,
    ASSISTANT_MODES,
    PAGES,
    PROVIDERS,
    RESPONSE_PREFERENCES,
    is_provider_configured,
)
from modules.memory import ConversationMemory, PreferencesStore
from modules.task_manager import TaskRepository
from services.llm_service import LLMService
from utils.helpers import clear_activity, escape_html, log_activity
from utils.validators import validate_preferences


def render_settings_page(prefs_store: PreferencesStore) -> None:
    """Render the violet-accented Settings workspace."""
    prefs = prefs_store.load()
    accent = PAGES["Settings"]["accent"]

    tab_ai, tab_app, tab_data, tab_about = st.tabs(
        ["AI Configuration", "Application Preferences", "Data Management", "About"]
    )

    # 1. AI Configuration
    with tab_ai:
        provider_keys = list(PROVIDERS.keys())
        current_provider = str(prefs["provider"])
        current_model = str(prefs["model"])

        with st.container(border=True):
            st.markdown('<div class="sai-card-title">Provider & Model</div>', unsafe_allow_html=True)
            st.markdown(
                '<div class="sai-card-subtitle" style="margin-bottom:0.9rem;">Switch AI providers or models. API keys are read strictly from environment variables and are never shown in the UI or saved to JSON.</div>',
                unsafe_allow_html=True,
            )

            col_p, col_m = st.columns(2)
            with col_p:
                selected_provider = st.selectbox(
                    "AI Provider",
                    options=provider_keys,
                    index=provider_keys.index(current_provider) if current_provider in provider_keys else 0,
                    format_func=lambda key: str(PROVIDERS[key]["label"]),
                )
            provider_meta = PROVIDERS[selected_provider]
            models = list(provider_meta["models"])  # type: ignore[arg-type]
            default_idx = models.index(current_model) if (selected_provider == current_provider and current_model in models) else 0
            with col_m:
                selected_model = st.selectbox("Model", options=models, index=default_idx)

            configured = is_provider_configured(selected_provider)
            status_color = "#36BFA1" if configured else "#E8758C"
            status_label = "API Key Detected" if configured else "Not Configured (Demo Mode)"
            env_var = str(provider_meta["env_var"])

            st.markdown(
                f"""
                <div style="margin-top:0.75rem; margin-bottom:0.9rem; display:flex; align-items:center; justify-content:space-between; padding:0.75rem 0.95rem; background:#16171C; border:1px solid #262832; border-radius:12px;">
                    <div>
                        <div style="font-size:0.72rem; text-transform:uppercase; letter-spacing:0.06em; color:#8A8E9B;">Environment variable</div>
                        <code style="font-size:0.84rem; color:#F4F4F5;">{escape_html(env_var)}</code>
                    </div>
                    <span class="sai-badge" style="color:{status_color}; background:{status_color}1A; border-color:{status_color}55;">
                        {escape_html(status_label)}
                    </span>
                </div>
                """,
                unsafe_allow_html=True,
            )

            b1, b2 = st.columns([0.28, 0.28])
            with b1:
                if st.button("Save provider settings", type="primary", width="stretch"):
                    prefs_store.save({"provider": selected_provider, "model": selected_model})
                    log_activity("settings_updated", f"Selected {selected_provider} / {selected_model}", "Settings")
                    st.success("Provider configuration saved.")
                    st.rerun()
            with b2:
                if st.button("Test connection", width="stretch"):
                    service = LLMService(provider=selected_provider, model=selected_model)
                    with st.spinner("Testing API connectivity..."):
                        ok, msg = service.test_connection()
                    if ok:
                        st.success(msg)
                    else:
                        st.warning(msg)

        with st.container(border=True):
            st.markdown('<div class="sai-card-title">API Key Setup Instructions</div>', unsafe_allow_html=True)
            st.markdown(
                f"""
1. Copy `.env.example` to `.env` in the project root directory.
2. Add your secret key (never commit `.env` to Git):
   ```env
   AI_PROVIDER={selected_provider}
   {env_var}=<your_key_here>
   ```
3. Obtain a key from the official console: [{provider_meta['label']} API Keys]({provider_meta['docs_url']}).
4. Restart the Streamlit server so updated environment variables are loaded.
                """
            )

    # 2. Application Preferences
    with tab_app:
        with st.container(border=True):
            st.markdown('<div class="sai-card-title">Assistant Defaults</div>', unsafe_allow_html=True)
            st.markdown(
                '<div class="sai-card-subtitle" style="margin-bottom:0.9rem;">Configure default behavior applied to new chats and your sidebar profile.</div>',
                unsafe_allow_html=True,
            )

            with st.form("app_prefs_form"):
                p1, p2 = st.columns(2)
                with p1:
                    default_mode = st.selectbox(
                        "Default assistant mode",
                        ASSISTANT_MODES,
                        index=ASSISTANT_MODES.index(str(prefs["assistant_mode"]))
                        if str(prefs["assistant_mode"]) in ASSISTANT_MODES
                        else 0,
                    )
                    user_name = st.text_input("Display name", value=str(prefs["user_name"]), max_chars=48)
                with p2:
                    response_pref = st.selectbox(
                        "Response preference",
                        RESPONSE_PREFERENCES,
                        index=RESPONSE_PREFERENCES.index(str(prefs["response_preference"]))
                        if str(prefs["response_preference"]) in RESPONSE_PREFERENCES
                        else 1,
                    )
                    user_role = st.text_input("Role subtitle", value=str(prefs["user_role"]), max_chars=48)

                temperature = st.slider(
                    "Model temperature (creativity vs. precision)",
                    min_value=0.0,
                    max_value=1.0,
                    value=float(prefs["temperature"]),
                    step=0.1,
                )

                if st.form_submit_button("Save preferences", type="primary"):
                    ok, err = validate_preferences(default_mode, response_pref)
                    if not ok:
                        st.error(err)
                    else:
                        prefs_store.save(
                            {
                                "assistant_mode": default_mode,
                                "response_preference": response_pref,
                                "temperature": float(temperature),
                                "user_name": user_name.strip() or "Workspace User",
                                "user_role": user_role.strip() or "Developer",
                            }
                        )
                        log_activity("settings_updated", "Updated application preferences", "Settings")
                        st.success("Preferences updated.")
                        st.rerun()

    # 3. Data Management
    with tab_data:
        memory = ConversationMemory()
        task_repo = TaskRepository()
        convo_count = len(memory.load_all())
        task_count = len(task_repo.load_all())

        st.markdown(
            '<div class="sai-danger-note"><strong>Danger Zone</strong> — Destructive actions below permanently remove local JSON data. Confirm before proceeding.</div>',
            unsafe_allow_html=True,
        )

        with st.container(border=True):
            st.markdown('<div class="sai-card-title">Clear Conversation History</div>', unsafe_allow_html=True)
            st.markdown(
                f'<div class="sai-card-subtitle" style="margin-bottom:0.7rem;">Currently storing <strong>{convo_count}</strong> conversation(s) in <code>data/conversations.json</code>.</div>',
                unsafe_allow_html=True,
            )
            confirm_chat = st.checkbox("I confirm I want to permanently delete all conversations.", key="confirm_clear_chat")
            if st.button("Clear all conversations", key="settings_clear_chat", disabled=not confirm_chat or convo_count == 0):
                memory.clear_all()
                st.session_state.pop("active_conversation_id", None)
                st.session_state.pop("draft_conversation", None)
                st.success("Conversation history cleared.")
                st.rerun()

        with st.container(border=True):
            st.markdown('<div class="sai-card-title">Clear Task Data</div>', unsafe_allow_html=True)
            st.markdown(
                f'<div class="sai-card-subtitle" style="margin-bottom:0.7rem;">Currently storing <strong>{task_count}</strong> task(s) in <code>data/tasks.json</code>.</div>',
                unsafe_allow_html=True,
            )
            confirm_tasks = st.checkbox("I confirm I want to permanently delete all tasks.", key="confirm_clear_tasks")
            if st.button("Clear all tasks", key="settings_clear_tasks", disabled=not confirm_tasks or task_count == 0):
                task_repo.clear_all()
                clear_activity()
                st.session_state.pop("editing_task_id", None)
                st.success("Task data cleared.")
                st.rerun()

    # 4. About
    with tab_about:
        with st.container(border=True):
            st.markdown(
                f"""
                <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:0.85rem;">
                    <div>
                        <div class="sai-card-title" style="font-size:1.12rem;">{escape_html(APP_NAME)}</div>
                        <div class="sai-card-subtitle">Think Smarter. Learn Deeper. Code Better.</div>
                    </div>
                    <span class="sai-badge" style="color:{accent}; background:{accent}1F; border-color:{accent}55;">v{escape_html(APP_VERSION)}</span>
                </div>
                <div style="margin-bottom:0.9rem;">
                    <span class="sai-meta-chip">Python 3.11+</span>
                    <span class="sai-meta-chip">Streamlit</span>
                    <span class="sai-meta-chip">Google Gen AI SDK</span>
                    <span class="sai-meta-chip">Function Calling</span>
                    <span class="sai-meta-chip">PDF RAG (pypdf)</span>
                    <span class="sai-meta-chip">Java Sandbox</span>
                    <span class="sai-meta-chip">Plotly</span>
                    <span class="sai-meta-chip">pytest</span>
                </div>
                <hr style="margin:0.8rem 0;"/>
                <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap:0.85rem; font-size:0.83rem;">
                    <div>
                        <div style="color:#8A8E9B; font-size:0.72rem; text-transform:uppercase; letter-spacing:0.06em;">Frontend</div>
                        <div style="color:#F4F4F5; margin-top:0.2rem;">Streamlit · Obsidian Design System · Plotly</div>
                    </div>
                    <div>
                        <div style="color:#8A8E9B; font-size:0.72rem; text-transform:uppercase; letter-spacing:0.06em;">Backend & AI</div>
                        <div style="color:#F4F4F5; margin-top:0.2rem;">Modular Services · Gemini / OpenAI Adapters</div>
                    </div>
                    <div>
                        <div style="color:#8A8E9B; font-size:0.72rem; text-transform:uppercase; letter-spacing:0.06em;">Persistence</div>
                        <div style="color:#F4F4F5; margin-top:0.2rem;">Swappable StorageBackend ABC (JSON default)</div>
                    </div>
                    <div>
                        <div style="color:#8A8E9B; font-size:0.72rem; text-transform:uppercase; letter-spacing:0.06em;">Workspace</div>
                        <div style="color:#F4F4F5; margin-top:0.2rem;">Cognix AI · Local-first Streamlit Edition</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
