"""Cognix AI Chat: 7 adaptive modes, Gemini tool-calling agent, streaming, RAG files, and voice."""

from __future__ import annotations

from typing import Dict, List

import streamlit as st

from config import ASSISTANT_MODES, PROVIDERS
from modules.memory import ConversationMemory, PreferencesStore
from services.agent_tools import LearningMemoryStore
from services.ai_prompts import MODE_COLORS, build_chat_system_prompt
from services.llm_service import LLMService, LLMServiceError
from utils.helpers import escape_html, format_timestamp, log_activity, truncate_text
from utils.validators import validate_chat_message

HOME_HERO_BANNER_HTML = (
    '<div class="home-hero-banner">'
    '<div class="home-hero-beams" aria-hidden="true">'
    '<span></span><span></span><span></span><span></span><span></span><span></span>'
    '</div>'
    '<div class="home-hero-content">'
    '<div class="home-hero-kicker"><span class="home-kicker-dot"></span> Cognix AI · Gemini Workspace</div>'
    '<h1 class="home-hero-title"><span class="home-hero-accent">Think Smarter. Learn Deeper.</span><br />Code Better.</h1>'
    '<p class="home-hero-sub">7 adaptive AI modes, safe Java sandbox execution, PDF RAG knowledge base, quizzes, and study planning — all in one glass workspace.</p>'
    '</div></div>'
)

MODE_PILLS: List[tuple[str, str]] = [
    ("Tutor Mode", "Tutor"),
    ("Developer Mode", "Developer"),
    ("Exam Mode", "Exam"),
    ("Interview Mode", "Interview"),
    ("Practice Mode", "Practice"),
    ("Research Mode", "Research"),
    ("Project Mode", "Project"),
]

ALLOWED_FILE_TYPES: List[str] = [
    "pdf", "txt", "md", "py", "java", "json", "csv", "js", "ts", "html", "css", "sql"
]
MAX_ATTACHED_FILES: int = 3
MAX_FILE_BYTES: int = 2_000_000
MAX_ATTACHMENT_CHARS: int = 6500

SLASH_COMMANDS: Dict[str, Dict[str, str]] = {
    "/tutor": {"desc": "Step-by-step teaching with analogies", "mode": "Tutor Mode", "prefix": "Teach me step by step with simple analogies:\n"},
    "/java": {"desc": "Generate runnable Java code & explanation", "mode": "Developer Mode", "prefix": "Write clean, runnable Java code with explanation and complexity for:\n"},
    "/debug": {"desc": "Diagnose bug, give hint & fix", "mode": "Developer Mode", "prefix": "Diagnose the root cause, give a hint, and provide the minimal fix for:\n"},
    "/review": {"desc": "Code review & refactoring suggestions", "mode": "Developer Mode", "prefix": "Review this code for bugs, security risks, and refactoring ideas:\n"},
    "/exam": {"desc": "Exam-ready answer, table & viva Q&A", "mode": "Exam Mode", "prefix": "Write an exam-ready answer with definitions, comparisons, and 3 viva questions on:\n"},
    "/interview": {"desc": "Start a mock technical interview", "mode": "Interview Mode", "prefix": "Interview me on the following topic (one question at a time):\n"},
    "/practice": {"desc": "Coding challenge with hints & test cases", "mode": "Practice Mode", "prefix": "Give me a coding exercise with constraints, hints, and edge-case tests on:\n"},
    "/plan": {"desc": "Analyze progress & build a study plan", "mode": "Project Mode", "prefix": "Analyze my stored progress/weak topics using your tools and build a 7-day study plan for:\n"},
    "/summarize": {"desc": "Concise structured summary", "mode": "Research Mode", "prefix": "Summarize the key points concisely:\n"},
}

PROMPT_CATEGORIES: Dict[str, List[str]] = {
    "Popular": [
        "Analyze my progress and create a 7-day revision plan",
        "Explain Java OOP & polymorphism with real analogies",
        "Run a quick Java factorial program and explain the stack",
        "Interview me on Python data structures & Big-O",
        "Give me exam-ready notes on DBMS normalization",
        "List safe files in this project and explain the architecture",
    ],
    "Java & Code": [
        "/java Implement binary search cleanly with edge cases",
        "/debug Fix a NullPointerException when iterating a HashMap",
        "/review Check my loop complexity and suggest cleaner code",
        "Explain recursion call stack step by step with an example",
    ],
    "Exam & Study": [
        "/exam Compare TCP vs UDP with a table and viva questions",
        "/exam Explain ACID properties in SQL databases",
        "/practice Give me a Medium array problem with hints",
        "/tutor Teach REST APIs and HTTP status codes simply",
    ],
}

THINKING_PARTICLES_MARKDOWN = (
    '<div class="sai-thinking-pill">'
    '<span class="sai-orb-wrap">'
    '<span class="sai-orb-core"></span>'
    '<span class="sai-orbit sai-orbit-1"><span class="sai-spark"></span></span>'
    '<span class="sai-orbit sai-orbit-2"><span class="sai-spark sai-spark-warm"></span></span>'
    '<span class="sai-orbit sai-orbit-3"><span class="sai-spark sai-spark-white"></span></span>'
    '</span>'
    '<span class="sai-thinking-copy">'
    '<strong>Cognix is thinking<span class="sai-thinking-dots"><span>.</span><span>.</span><span>.</span></span></strong>'
    '<small>Orchestrating mode &amp; tools</small>'
    '</span></div>'
)


def _resolve_slash_command(raw_prompt: str, fallback_mode: str) -> tuple[str, str]:
    stripped = (raw_prompt or "").strip()
    if not stripped.startswith("/"):
        return stripped, fallback_mode
    parts = stripped.split(None, 1)
    meta = SLASH_COMMANDS.get(parts[0].lower())
    if not meta:
        return stripped, fallback_mode
    body = parts[1].strip() if len(parts) > 1 else ""
    return (f"{meta['prefix']}{body}" if body else meta["prefix"].strip()), meta["mode"]


def _format_attachments(uploaded_files: object) -> tuple[str, List[Dict[str, str]], str]:
    if not uploaded_files or not isinstance(uploaded_files, list):
        return "", [], ""
    if len(uploaded_files) > MAX_ATTACHED_FILES:
        return "", [], f"Please attach at most {MAX_ATTACHED_FILES} files."

    from utils.rag_engine import extract_pages_from_bytes

    chips: List[Dict[str, str]] = []
    blocks: List[str] = []
    used = 0
    for f in uploaded_files:
        name = str(getattr(f, "name", "file"))
        raw = f.getvalue() if hasattr(f, "getvalue") else b""
        if len(raw) > MAX_FILE_BYTES:
            return "", [], f"'{name}' exceeds the 2 MB per-file limit."
        try:
            pages = extract_pages_from_bytes(name, raw)
            text = "\n".join(f"[p.{p['page']}] {p['text']}" for p in pages)
        except Exception as exc:  # noqa: BLE001
            return "", [], f"Could not read '{name}': {exc}"
        chips.append({"name": name, "size": f"{max(0.1, round(len(raw)/1024, 1))} KB"})
        if used < MAX_ATTACHMENT_CHARS and text:
            snippet = text[: MAX_ATTACHMENT_CHARS - used]
            blocks.append(f"### Attached file: {name}\n```\n{snippet}\n```")
            used += len(snippet)
    return "\n\n".join(blocks), chips, ""


def _render_voice_input_helper() -> None:
    """Optional browser Web Speech API helper (copies recognized speech cleanly)."""
    st.iframe(
        """<!DOCTYPE html><html><head><style>
        *{box-sizing:border-box;margin:0;padding:0;font-family:Inter,sans-serif;}
        body{background:#111622;color:#F1F5F9;display:flex;align-items:center;gap:8px;padding:4px;}
        button{background:#1C2436;color:#38BDF8;border:1px solid #2A3550;border-radius:8px;padding:6px 12px;font-size:12px;cursor:pointer;}
        button:hover{border-color:#38BDF8;}
        #out{font-size:11.5px;color:#9BA6BA;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
        </style></head><body>
        <button id="mic">🎙 Speak</button><span id="out">Browser voice dictation (click &amp; speak)</span>
        <script>
        const btn=document.getElementById('mic'),out=document.getElementById('out');
        const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
        if(!SR){out.textContent='Speech API not supported in this browser.';btn.disabled=true;}
        else{
          const rec=new SR();rec.lang='en-US';
          rec.onresult=(e)=>{const t=e.results[0][0].transcript;navigator.clipboard?.writeText(t);out.textContent='Copied: '+t;};
          rec.onerror=()=>{out.textContent='Mic permission denied or unavailable.';};
          btn.onclick=()=>{out.textContent='Listening...';rec.start();};
        }
        </script></body></html>""",
        height=40,
    )


def _get_active_conversation(
    conversations: List[Dict[str, object]],
    default_mode: str,
) -> Dict[str, object]:
    active_id = st.session_state.get("active_conversation_id")
    if active_id and active_id != "__new__":
        for convo in conversations:
            if convo.get("id") == active_id:
                return convo
    if "draft_conversation" not in st.session_state:
        st.session_state["draft_conversation"] = {
            "id": None, "title": "New conversation", "mode": default_mode, "messages": [],
        }
    return st.session_state["draft_conversation"]


def _start_new_chat(default_mode: str) -> None:
    st.session_state["active_conversation_id"] = "__new__"
    st.session_state["draft_conversation"] = {
        "id": None, "title": "New conversation", "mode": default_mode, "messages": [],
    }
    st.session_state.pop("chat_error", None)


def _submit_prompt(
    prompt: str,
    memory: ConversationMemory,
    llm_service: LLMService,
    mode: str,
    response_preference: str,
    temperature: float,
    use_agent_tools: bool = False,
) -> None:
    expanded_prompt, effective_mode = _resolve_slash_command(prompt, mode)
    ok, result = validate_chat_message(expanded_prompt)
    if not ok:
        st.session_state["chat_error"] = result
        return

    st.session_state.pop("chat_error", None)
    active_id = st.session_state.get("active_conversation_id")
    if not active_id or active_id == "__new__":
        created = memory.create_conversation(mode=effective_mode)
        active_id = str(created["id"])
        st.session_state["active_conversation_id"] = active_id
        st.session_state.pop("draft_conversation", None)

    convo = memory.append_message(active_id, role="user", content=result, mode=effective_mode)
    log_activity("chat_message", f"[{effective_mode}] {truncate_text(result, 48)}", "Chat Home")

    history = convo.get("messages", [])
    context_messages = memory.build_context_window(history if isinstance(history, list) else [])
    learner_ctx = LearningMemoryStore().build_context_summary()
    system_prompt = build_chat_system_prompt(effective_mode, response_preference, learner_ctx)

    thinking_slot = st.empty()
    stream_slot = st.empty()
    try:
        thinking_slot.markdown(THINKING_PARTICLES_MARKDOWN, unsafe_allow_html=True)

        if use_agent_tools and llm_service.provider == "gemini" and llm_service.is_live_configured():
            reply, trace = llm_service.run_agent(
                messages=context_messages,
                system_prompt=system_prompt,
                assistant_mode=effective_mode,
                temperature=temperature,
            )
            memory.append_message(
                active_id,
                role="assistant",
                content=reply.content,
                provider=reply.provider,
                model=reply.model,
                is_demo=reply.is_demo,
                mode=effective_mode,
                tool_calls=trace,
            )
        else:
            chunks: List[str] = []
            is_demo = False
            for piece, demo_flag in llm_service.chat_stream(
                messages=context_messages,
                system_prompt=system_prompt,
                assistant_mode=effective_mode,
                temperature=temperature,
            ):
                if not chunks:
                    thinking_slot.empty()
                is_demo = demo_flag
                chunks.append(piece)
                stream_slot.markdown("".join(chunks))

            memory.append_message(
                active_id,
                role="assistant",
                content="".join(chunks).strip(),
                provider="demo" if is_demo else llm_service.provider,
                model="local-demo" if is_demo else llm_service.model,
                is_demo=is_demo,
                mode=effective_mode,
            )
    except LLMServiceError as exc:
        st.session_state["chat_error"] = str(exc)
    finally:
        thinking_slot.empty()
        stream_slot.empty()


def _render_message(msg: Dict[str, object]) -> None:
    role = str(msg.get("role", "user"))
    content = str(msg.get("content", ""))
    ts = format_timestamp(str(msg.get("timestamp", "")), include_date=False)
    is_demo = bool(msg.get("is_demo", False))
    model = str(msg.get("model", ""))
    tool_calls = msg.get("tool_calls", [])

    if role == "user":
        safe = escape_html(content).replace("\n", "<br>")
        st.markdown(
            f'<div class="sai-msg-row sai-msg-row-user"><div class="sai-msg-meta"><span>{escape_html(ts)}</span><strong>You</strong></div><div class="sai-bubble-user">{safe}</div></div>',
            unsafe_allow_html=True,
        )
        return

    left_col, _ = st.columns([0.93, 0.07])
    with left_col:
        badge_html = (
            '<span class="sai-badge" style="color:#FBBF24; background:rgba(251,191,36,0.12); border-color:rgba(251,191,36,0.35);">Demo Mode</span>'
            if is_demo
            else (
                f'<span class="sai-badge" style="color:#38BDF8; background:rgba(56,189,248,0.1); border-color:rgba(56,189,248,0.32);">{escape_html(model)}</span>'
                if model
                else ""
            )
        )
        with st.container(border=True):
            st.markdown(
                f'<div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.45rem; padding-bottom:0.38rem; border-bottom:1px solid #20283A;">'
                f'<div style="display:flex; align-items:center; gap:0.5rem;">'
                f'<span style="width:7px; height:7px; border-radius:50%; background:#38BDF8; box-shadow:0 0 8px #38BDF8; display:inline-block;"></span>'
                f'<strong style="font-size:0.8rem; color:#F1F5F9;">Cognix AI</strong>{badge_html}</div>'
                f'<span style="font-size:0.69rem; color:#64748B;">{escape_html(ts)}</span></div>',
                unsafe_allow_html=True,
            )
            if isinstance(tool_calls, list) and tool_calls:
                chips = "".join(
                    f'<span class="sai-meta-chip" style="color:#818CF8; border-color:rgba(129,140,248,0.35);">⚙ {escape_html(str(t.get("tool")))} · {escape_html(str(t.get("status", "ok")))}</span>'
                    for t in tool_calls
                )
                st.markdown(f'<div style="margin-bottom:0.5rem;">{chips}</div>', unsafe_allow_html=True)
            st.markdown(content)


def _render_sidebar_history(
    memory: ConversationMemory,
    conversations: List[Dict[str, object]],
    default_mode: str,
) -> None:
    if not conversations:
        return
    with st.sidebar:
        with st.expander(f"Recent chats ({len(conversations)})", expanded=False):
            active_id = st.session_state.get("active_conversation_id")
            for convo in conversations[:8]:
                cid = str(convo["id"])
                title = truncate_text(str(convo.get("title", "New conversation")), 19)
                c1, c2 = st.columns([0.80, 0.20])
                with c1:
                    if st.button(f"• {title}" if cid == active_id else title, key=f"sel_conv_{cid}", width="stretch"):
                        st.session_state["active_conversation_id"] = cid
                        st.session_state.pop("draft_conversation", None)
                        st.rerun()
                with c2:
                    if st.button("×", key=f"del_conv_{cid}", width="stretch"):
                        memory.delete_conversation(cid)
                        if active_id == cid:
                            _start_new_chat(default_mode)
                        st.rerun()


def render_chat_page(prefs_store: PreferencesStore) -> None:
    prefs = prefs_store.load()
    memory = ConversationMemory()
    provider = str(prefs["provider"])
    model = str(prefs["model"])
    default_mode = str(prefs["assistant_mode"])
    response_pref = str(prefs["response_preference"])
    temperature = float(prefs["temperature"])
    llm_service = LLMService(provider=provider, model=model)

    conversations = memory.load_all()
    _render_sidebar_history(memory, conversations, default_mode)

    active_convo = _get_active_conversation(conversations, default_mode)
    if "chat_selected_mode" not in st.session_state or st.session_state["chat_selected_mode"] not in ASSISTANT_MODES:
        st.session_state["chat_selected_mode"] = default_mode
    selected_mode = str(st.session_state["chat_selected_mode"])
    use_tools = bool(st.session_state.get("cognix_agent_tools", False))

    messages = active_convo.get("messages", [])
    if not isinstance(messages, list):
        messages = []

    if st.session_state.get("chat_error"):
        _, err_col, _ = st.columns([0.08, 0.84, 0.08])
        with err_col:
            st.error(str(st.session_state["chat_error"]))

    if not messages:
        _, center, _ = st.columns([0.04, 0.92, 0.04])
        with center:
            st.markdown(HOME_HERO_BANNER_HTML, unsafe_allow_html=True)
            st.markdown("<div style='height:0.7rem;'></div>", unsafe_allow_html=True)

            with st.container(border=True, key="home_composer_box"):
                if "pending_composer_text" in st.session_state:
                    st.session_state["home_composer_draft"] = str(st.session_state.pop("pending_composer_text"))
                if "home_composer_draft" not in st.session_state:
                    st.session_state["home_composer_draft"] = ""

                attach_ctx, file_chips, file_err = _format_attachments(st.session_state.get("composer_files", []))
                if file_err:
                    st.warning(file_err)
                elif file_chips:
                    chips_html = "".join(
                        f'<span class="sai-meta-chip">📄 {escape_html(c["name"])} <span style="color:#8B95A8;">{escape_html(c["size"])}</span></span>'
                        for c in file_chips
                    )
                    st.markdown(f'<div style="margin-bottom:0.4rem;">{chips_html}</div>', unsafe_allow_html=True)

                with st.form("home_composer_form", clear_on_submit=False, border=False):
                    draft_prompt = st.text_area(
                        "Prompt",
                        key="home_composer_draft",
                        placeholder="Ask Cognix anything, or type / (/java, /tutor, /exam, /interview, /plan, /debug)...",
                        height=82,
                        label_visibility="collapsed",
                    )
                    info_col, send_col = st.columns([0.86, 0.14], vertical_alignment="center")
                    with info_col:
                        mcol = MODE_COLORS.get(selected_mode, "#38BDF8")
                        st.markdown(
                            f'<div style="font-size:0.76rem; color:#8B95A8;">'
                            f'<span style="color:{mcol};">●</span> <strong style="color:#F1F5F9;">{escape_html(selected_mode)}</strong>'
                            f' &nbsp;·&nbsp; {"Agent tools ON" if use_tools else "Direct stream"} &nbsp;·&nbsp; Ctrl+Enter or ↑</div>',
                            unsafe_allow_html=True,
                        )
                    with send_col:
                        send_clicked = st.form_submit_button("↑", type="primary", width="stretch")

                tb_files, tb_cmds, tb_voice, tb_agent = st.columns([0.19, 0.23, 0.28, 0.30], vertical_alignment="center")
                with tb_files:
                    with st.popover("＋ Files / PDF", width="stretch"):
                        st.file_uploader("PDF, code, or notes (max 3)", type=ALLOWED_FILE_TYPES, accept_multiple_files=True, key="composer_files")
                with tb_cmds:
                    with st.popover("/ Commands", width="stretch"):
                        for cmd, meta in SLASH_COMMANDS.items():
                            if st.button(f"{cmd} — {meta['desc']}", key=f"cmd_pick_{cmd}", width="stretch"):
                                cur = str(st.session_state.get("home_composer_draft", "")).strip()
                                st.session_state["pending_composer_text"] = f"{cmd} {cur}".strip() + " "
                                st.session_state["chat_selected_mode"] = meta["mode"]
                                st.rerun()
                with tb_voice:
                    with st.popover("🎙 Voice", width="stretch"):
                        if st.checkbox("Enable browser mic", key="cognix_voice_enabled", value=False):
                            _render_voice_input_helper()
                        else:
                            st.caption("Toggle to load Web Speech dictation on demand.")
                with tb_agent:
                    new_agent = st.toggle("Tool Agent", value=use_tools, key="cognix_agent_tools", help="Allow Cognix to call safe backend tools (progress, Java, RAG).")
                    use_tools = bool(new_agent)

                if send_clicked:
                    if file_err:
                        st.session_state["chat_error"] = file_err
                        st.rerun()
                    combined = str(draft_prompt or "").strip()
                    if attach_ctx:
                        combined = f"{combined}\n\n{attach_ctx}".strip() if combined else f"Analyze the attached file(s):\n\n{attach_ctx}"
                    if combined:
                        st.session_state["pending_composer_text"] = ""
                        _submit_prompt(combined, memory, llm_service, selected_mode, response_pref, temperature, use_tools)
                        st.rerun()
                    st.session_state["chat_error"] = "Enter a prompt, pick a /command, or attach a file."
                    st.rerun()

                # 7 Cognix AI Mode pills inside the composer box
                p_cols = st.columns(len(MODE_PILLS))
                for col, (mode_key, short_lbl) in zip(p_cols, MODE_PILLS):
                    with col:
                        if st.button(short_lbl, key=f"mode_pill_{mode_key}", type="primary" if selected_mode == mode_key else "secondary", width="stretch"):
                            st.session_state["chat_selected_mode"] = mode_key
                            st.rerun()

            st.markdown("<div style='height:1rem;'></div>", unsafe_allow_html=True)
            active_tab = st.pills("Categories", options=list(PROMPT_CATEGORIES.keys()), default="Popular", label_visibility="collapsed") or "Popular"
            left_s, right_s = st.columns(2, gap="medium")
            for idx, text in enumerate(PROMPT_CATEGORIES.get(str(active_tab), PROMPT_CATEGORIES["Popular"])):
                with (left_s if idx % 2 == 0 else right_s):
                    if st.button(f"↳   {text}", key=f"sug_{active_tab}_{idx}", width="stretch"):
                        _submit_prompt(text, memory, llm_service, selected_mode, response_pref, temperature, use_tools)
                        st.rerun()

            st.markdown("<div style='height:1.15rem;'></div>", unsafe_allow_html=True)
            sec_l, sec_r = st.columns([0.66, 0.34], vertical_alignment="center")
            with sec_l:
                st.markdown('<div class="home-section-label">Connected glass workspace</div>', unsafe_allow_html=True)
            with sec_r:
                if st.button("Recruiter Tour & Live Demos →", key="home_open_showcase", width="stretch"):
                    st.session_state["pending_nav_page"] = "Project Guide"
                    st.rerun()
            feature_cards = [
                ("home_feat_studio", "#818CF8", "Learning Studio & Java", "Real Java sandbox runner, AI debugger, PDF RAG knowledge base, MCQ/viva quizzes, and study planner.", "Open Learning Studio →", "Learning Studio"),
                ("home_feat_tasks", "#38BDF8", "Kanban Task Manager", "Plan study sprints and coding projects across Kanban, List & Due views with atomic JSON persistence.", "Open Task Manager →", "Task Manager"),
                ("home_feat_summary", "#34D399", "Summarizer & Analytics", "Condense lectures into structured takeaways with Save-as-Task and real-data Plotly analytics charts.", "Open Text Summarizer →", "Text Summarizer"),
            ]
            f_cols = st.columns(3, gap="medium")
            for col, (card_key, dot_color, title, desc, cta, target_page) in zip(f_cols, feature_cards):
                with col:
                    with st.container(border=True, key=card_key):
                        st.markdown(
                            f'<div class="home-feat-inner">'
                            f'<div class="home-feat-dot" style="background:{dot_color}; box-shadow:0 0 12px {dot_color};"></div>'
                            f'<div class="home-feat-title">{escape_html(title)}</div>'
                            f'<div class="home-feat-desc">{escape_html(desc)}</div>'
                            f'</div>',
                            unsafe_allow_html=True,
                        )
                        if st.button(cta, key=f"{card_key}_btn", width="stretch"):
                            st.session_state["pending_nav_page"] = target_page
                            st.rerun()
        return

    # ── ACTIVE CONVERSATION THREAD ─────────────────────────────────────────
    _, thread_col, _ = st.columns([0.06, 0.88, 0.06])
    with thread_col:
        h_title, h_mode, h_agent, h_exp = st.columns([0.40, 0.26, 0.16, 0.18], vertical_alignment="center")
        with h_title:
            st.markdown(f'<div style="font-size:1rem; font-weight:600; color:#F1F5F9;">{escape_html(str(active_convo.get("title", "Conversation")))}</div>', unsafe_allow_html=True)
        with h_mode:
            new_mode = st.selectbox("Mode", options=ASSISTANT_MODES, index=ASSISTANT_MODES.index(selected_mode), label_visibility="collapsed")
            if new_mode != selected_mode:
                st.session_state["chat_selected_mode"] = new_mode
                selected_mode = new_mode
        with h_agent:
            use_tools = bool(st.toggle("Tools", value=use_tools, key="cognix_agent_tools_thread"))
        with h_exp:
            md_lines = [f"# {active_convo.get('title', 'Conversation')}\n"]
            for m in messages:
                if isinstance(m, dict):
                    hdr = "You" if m.get("role") == "user" else f"Cognix AI ({m.get('model', 'assistant')})"
                    md_lines.append(f"## {hdr}\n\n{m.get('content', '')}\n")
            st.download_button("Export .md", data="\n".join(md_lines), file_name="cognix_chat.md", mime="text/markdown", width="stretch")

        st.markdown("<hr style='margin:0.5rem 0 0.9rem 0;'/>", unsafe_allow_html=True)
        for msg in messages:
            if isinstance(msg, dict):
                _render_message(msg)

    follow_up = st.chat_input(placeholder=f"Ask Cognix ({selected_mode}) or type /command...")
    if follow_up:
        _submit_prompt(follow_up, memory, llm_service, selected_mode, response_pref, temperature, use_tools)
        st.rerun()
