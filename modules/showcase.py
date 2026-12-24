"""Recruiter-friendly Project Showcase: architecture overview, engineering decisions, and live interactive demos."""

from __future__ import annotations

import re

import streamlit as st

from config import APP_NAME, APP_TAGLINE, APP_VERSION, ASSISTANT_MODES
from services.agent_tools import (
    AGENT_TOOLS,
    _JAVA_BLOCKED_PATTERNS,
    analyze_code_static,
    list_safe_project_files,
)
from utils.helpers import escape_html
from utils.rag_engine import _chunk_text, _tokenize
from utils.validators import mask_secrets

SAMPLE_JAVA_SNIPPETS = {
    "Safe: Factorial Loop": (
        "public class Main {\n"
        "    public static int fact(int n) {\n"
        "        int res = 1;\n"
        "        for (int i = 2; i <= n; i++) res *= i;\n"
        "        return res;\n"
        "    }\n"
        "    public static void main(String[] args) {\n"
        "        System.out.println(fact(5));\n"
        "    }\n"
        "}"
    ),
    "Blocked: Whitespace Bypass": (
        "public class Main {\n"
        "    public static void main(String[] args) throws Exception {\n"
        '        Runtime . getRuntime().exec("whoami");\n'
        "    }\n"
        "}"
    ),
    "Blocked: Secret Env Read": (
        "public class Main {\n"
        "    public static void main(String[] args) {\n"
        '        System.out.println(System.getenv("GEMINI_API_KEY"));\n'
        "    }\n"
        "}"
    ),
    "Blocked: Unicode Escape": (
        "public class Main {\n"
        "    public static void main(String[] args) {\n"
        r"        \u0052untime.getRuntime();" + "\n"
        "    }\n"
        "}"
    ),
    "Blocked: Wildcard File Access": (
        "import java.io.*;\n"
        "public class Main {\n"
        "    public static void main(String[] args) {\n"
        '        File f = new File(".env");\n'
        "        System.out.println(f.exists());\n"
        "    }\n"
        "}"
    ),
}

SAMPLE_RAG_DOC = [
    (
        "architecture.md",
        1,
        "Cognix AI uses a layered architecture: a thin Streamlit presentation shell (app.py), "
        "feature modules (chat, learning_studio, task_manager, summarizer, analytics, settings), "
        "a provider-agnostic LLMService with BaseLLMProvider adapters for Google Gemini and OpenAI, "
        "and an atomic JSONStorage backend implementing a swappable StorageBackend abstract interface.",
    ),
    (
        "security.md",
        1,
        "API keys are loaded exclusively from environment variables or Streamlit Cloud secrets "
        "and are never written to JSON or rendered in the UI. Error messages pass through mask_secrets() "
        "to redact AIza, sk-, and Bearer tokens. The Java sandbox strips secret env vars, blocks Unicode "
        "escapes and unsafe runtime/file/network APIs, and enforces strict compile and run timeouts.",
    ),
    (
        "rag_engine.md",
        2,
        "The local RAG engine extracts page-numbered text from PDF, TXT, MD, Java, and Python files "
        "using pypdf, splits content into overlapping 900-character chunks, and ranks passages with "
        "TF-IDF cosine scoring so answers cite exact source filenames and page numbers without needing "
        "an external vector database.",
    ),
    (
        "testing.md",
        1,
        "Automated pytest suites cover atomic JSON round-trips, corruption recovery (.bak backups), "
        "context-window trimming, secret redaction, task CRUD/validation, analytics aggregation, "
        "slash-command routing, RAG ingestion, Java security evasion regressions, and JSON prose parsing.",
    ),
]


def _run_in_memory_rag(query: str) -> list[dict[str, object]]:
    """Run the same TF-IDF cosine ranking algorithm over in-memory showcase passages."""
    import math
    from collections import Counter

    q_tokens = _tokenize(query)
    if not q_tokens:
        return []
    q_counts = Counter(q_tokens)

    entries = []
    df: Counter[str] = Counter()
    for src, page, text in SAMPLE_RAG_DOC:
        for chunk in _chunk_text(text):
            toks = _tokenize(chunk)
            c_map = Counter(toks)
            for term in set(c_map.keys()):
                df[term] += 1
            entries.append(
                {
                    "source": src,
                    "page": page,
                    "text": chunk,
                    "counts": c_map,
                    "norm": math.sqrt(sum(v * v for v in c_map.values())) or 1.0,
                }
            )

    n_docs = len(entries)
    ranked = []
    for e in entries:
        score = 0.0
        for term, q_tf in q_counts.items():
            tf = e["counts"].get(term, 0)
            if tf:
                score += tf * q_tf * math.log(1 + n_docs / (1 + df[term]))
        if score > 0:
            score /= e["norm"]
            ranked.append((round(score, 3), e))
    ranked.sort(key=lambda pair: -pair[0])
    return [
        {"source": e["source"], "page": e["page"], "score": sc, "text": e["text"]}
        for sc, e in ranked[:3]
    ]


def _render_overview_tab() -> None:
    st.markdown(
        f"""
        <div class="sai-card-subtle" style="border-left:3px solid #38BDF8; margin-bottom:1rem;">
            <div style="font-size:0.95rem; font-weight:700; color:#F1F5F9; margin-bottom:0.25rem;">
                Welcome, Reviewer / Recruiter — {escape_html(APP_NAME)} v{escape_html(APP_VERSION)}
            </div>
            <div style="font-size:0.83rem; color:#9BA0B4; line-height:1.55;">
                {escape_html(APP_TAGLINE)} This is a full-stack Python AI workspace demonstrating
                <strong>provider-agnostic LLM engineering</strong>, <strong>controlled function-calling agents</strong>,
                <strong>local PDF RAG with page citations</strong>, a <strong>hardened Java code sandbox</strong>,
                <strong>atomic JSON persistence</strong>, and <strong>honest zero-key Demo Mode</strong>.
                Every feature works live right now — no API key required to explore.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    k1, k2, k3, k4 = st.columns(4)
    metrics = [
        ("Workspace Modules", "6 + Guide", "Lazy-loaded views"),
        ("Adaptive AI Modes", str(len(ASSISTANT_MODES)), "Tailored system prompts"),
        ("Agent Tools", str(len(AGENT_TOOLS)), "Typed Gemini tool loop"),
        ("Automated Tests", "22 tests", "Security + CRUD + UI"),
    ]
    for col, (lbl, val, foot) in zip((k1, k2, k3, k4), metrics):
        with col:
            st.markdown(
                f"""
                <div class="sai-metric-card">
                    <div class="sai-metric-label">{escape_html(lbl)}</div>
                    <div class="sai-metric-value" style="font-size:1.45rem;">{escape_html(val)}</div>
                    <div class="sai-metric-foot">{escape_html(foot)}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown("<div style='height:0.9rem;'></div>", unsafe_allow_html=True)

    c1, c2, c3 = st.columns(3, gap="medium")
    quick_launches = [
        (
            "Launch AI Chat Demo",
            "Try slash commands like /java, /exam, or /interview across 7 adaptive modes.",
            "Open Chat with /java Prompt →",
            "Chat Home",
            "/java Implement binary search cleanly with edge-case handling and Big-O analysis",
        ),
        (
            "Try Learning Studio",
            "Explore the isolated Java Runner, PDF RAG Q&A, Quiz Engine, Study Planner & AI Memory.",
            "Open Learning Studio →",
            "Learning Studio",
            "",
        ),
        (
            "Inspect Real Analytics",
            "Zero fake charts — metrics and Plotly visuals are computed live from persisted records.",
            "Open Analytics Dashboard →",
            "Analytics",
            "",
        ),
    ]
    for col, (title, desc, cta, target, prefill) in zip((c1, c2, c3), quick_launches):
        with col:
            with st.container(border=True):
                st.markdown(
                    f'<div class="sai-card-title">{escape_html(title)}</div>'
                    f'<div class="sai-card-subtitle" style="min-height:46px; margin-bottom:0.65rem;">{escape_html(desc)}</div>',
                    unsafe_allow_html=True,
                )
                if st.button(cta, key=f"tour_launch_{target}", width="stretch"):
                    if prefill:
                        st.session_state["pending_composer_text"] = prefill
                        st.session_state["active_conversation_id"] = "__new__"
                    st.session_state["pending_nav_page"] = target
                    st.rerun()

    st.markdown("<div style='height:0.75rem;'></div>", unsafe_allow_html=True)
    with st.container(border=True):
        st.markdown('<div class="sai-card-title" style="margin-bottom:0.45rem;">What Each Module Demonstrates</div>', unsafe_allow_html=True)
        rows = [
            ("Chat Home", "Multi-turn streaming chat, 7 adaptive modes, 9 slash commands, file attachments (PDF/code), tool-call trace chips, safe context-window trimming, XSS escaping."),
            ("Learning Studio", "Real javac/java subprocess sandbox with security guard, pypdf RAG engine with citations, interactive MCQ/viva quiz grader, personalized study planner, persistent learner memory."),
            ("Task Manager", "Kanban Board / List / Due Tasks views, full CRUD validation, overdue tracking, priority sorting, JSON export, atomic writes."),
            ("Text Summarizer", "4 structured JSON output modes, honest extractive Demo Mode fallback, word/read-time meter, clipboard copy iframe, one-click Save-as-Task integration."),
            ("Analytics", "Real-data Plotly dark charts (donut status, priority bars, activity timeline including Learning Studio events), live KPI strip, JSON snapshot export."),
            ("Settings", "Provider/model switching (Gemini & OpenAI), live connectivity check, `.env` + `st.secrets` fallback, confirmation-gated destructive actions."),
        ]
        for mod, desc in rows:
            st.markdown(
                f'<div class="sai-activity-row">'
                f'<div style="min-width:130px; font-weight:600; color:#F1F5F9; font-size:0.83rem;">{escape_html(mod)}</div>'
                f'<div style="flex:1; color:#9BA0B4; font-size:0.8rem; line-height:1.45;">{escape_html(desc)}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )


@st.cache_data(ttl=60, show_spinner=False)
def _cached_project_files() -> list[str]:
    return list_safe_project_files()


def _render_architecture_tab() -> None:
    st.markdown(
        """
        <div class="sai-card-subtle" style="margin-bottom:0.9rem;">
            <div class="sai-card-title">Clean Layered Architecture</div>
            <div class="sai-card-subtitle">
                Every concern is isolated so AI providers, UI views, or storage backends can be swapped independently without rewriting business logic.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    layers = [
        ("1 · Presentation Shell", "#38BDF8", "app.py · assets/styles.css · .streamlit/config.toml", "Lazy page routing, dynamic CSS accent tokens, sidebar navigation, query-param deep links."),
        ("2 · Feature Modules", "#818CF8", "modules/{chat, learning_studio, task_manager, summarizer, analytics, settings, showcase}.py", "Independent views paired with testable domain logic (TaskRepository, ConversationMemory, compute_analytics)."),
        ("3 · AI Service Layer", "#34D399", "services/{llm_service, ai_prompts, agent_tools}.py", "Provider-agnostic BaseLLMProvider ABC, Gemini/OpenAI adapters, HTTP client pooling, streaming, 8 typed tool-calling functions."),
        ("4 · Data, RAG & Security Utils", "#FBBF24", "utils/{storage, rag_engine, validators, helpers}.py", "Atomic JSONStorage (temp file + os.replace + .bak recovery), mtime cache, TF-IDF PDF RAG, secret masking, strict validation."),
    ]
    for title, color, files, desc in layers:
        st.markdown(
            f"""
            <div style="border:1px solid #22242C; border-left:3px solid {color}; border-radius:12px; background:#121317; padding:0.85rem 1rem; margin-bottom:0.55rem;">
                <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:0.4rem;">
                    <strong style="color:#F1F5F9; font-size:0.88rem;">{escape_html(title)}</strong>
                    <code style="font-size:0.74rem; color:{color};">{escape_html(files)}</code>
                </div>
                <div style="color:#9BA0B4; font-size:0.8rem; margin-top:0.3rem; line-height:1.45;">{escape_html(desc)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)
    with st.container(border=True):
        st.markdown('<div class="sai-card-title" style="margin-bottom:0.5rem;">Key Engineering Decisions & Trade-offs</div>', unsafe_allow_html=True)
        decisions = [
            ("Why Atomic JSON + `StorageBackend` ABC?", "Zero database setup for local-first demos while keeping persistence swappable for SQLite/PostgreSQL. Writes use `tempfile.mkstemp` + `os.replace`, with automatic `.bak` recovery on corrupt JSON."),
            ("Why TF-IDF RAG instead of a Vector DB?", "Zero external service dependencies and fast cold-start on free cloud tiers. Produces deterministic, inspectable cosine scores with exact filename & page citations. Easy to swap for embeddings later."),
            ("Why Honest Demo Mode?", "Recruiters can immediately test UI flows, summarization, quizzes, and study planning without configuring API keys — while every preview is explicitly labeled Demo Mode (never pretending to be live AI)."),
            ("Production Scaling Next Steps", "Swap `JSONStorage` for Postgres, isolate Java execution in ephemeral Docker containers (seccomp/no-network) instead of static regex blocking, add semantic embeddings for RAG, and add user auth."),
        ]
        for q, a in decisions:
            with st.expander(q):
                st.write(a)

    with st.container(border=True):
        safe_files = _cached_project_files()
        st.markdown(f'<div class="sai-card-title">Safe Project File Inspector ({len(safe_files)} files)</div>', unsafe_allow_html=True)
        st.caption("Powered live by `services.agent_tools.list_safe_project_files()` — strictly excludes `.env`, secrets, and `.venv`.")
        with st.expander("View exposed project file list"):
            st.code("\n".join(safe_files), language=None)


def _render_live_demos_tab() -> None:
    st.caption("All interactive demos below execute the real backend modules directly — no API key required.")

    # Demo 1: Java Security Guard + Static Code Analyzer
    with st.container(border=True):
        st.markdown('<div class="sai-card-title">Demo 1 · Java Sandbox Security Guard & Static Analyzer</div>', unsafe_allow_html=True)
        st.caption("Pick an attack vector or safe program to run the real regex security blocklist and `analyze_code_static()` live.")
        choice = st.selectbox("Sample snippet", list(SAMPLE_JAVA_SNIPPETS.keys()), key="showcase_java_choice")
        snippet = st.text_area("Java code", value=SAMPLE_JAVA_SNIPPETS[choice], height=160, key=f"showcase_java_code_{choice}")
        matched = [p for p in _JAVA_BLOCKED_PATTERNS if re.search(p, snippet)]
        c_left, c_right = st.columns(2)
        with c_left:
            if matched:
                st.error(f"BLOCKED by security guard ({len(matched)} rule(s))")
                for p in matched:
                    st.code(p, language=None)
            else:
                st.success("PASSED static security checks (eligible for sandboxed compile/run)")
        with c_right:
            report = analyze_code_static(snippet, "java")
            st.markdown(
                f"**Static Metrics:** Lines `{report['code_lines']}` · Loops `{report['loops']}` · Conditionals `{report['conditionals']}`"
            )
            for h in report["hints"]:  # type: ignore[union-attr]
                st.caption(f"• {h}")

    # Demo 2: Local TF-IDF RAG Retrieval
    with st.container(border=True):
        st.markdown('<div class="sai-card-title">Demo 2 · Grounded TF-IDF RAG Retrieval (In-Memory Sample Docs)</div>', unsafe_allow_html=True)
        st.caption("Search 4 sample docs (`architecture.md`, `security.md`, `rag_engine.md`, `testing.md`) with exact cosine scoring & page citations.")
        q = st.text_input("Query", value="how does secret masking and java security work?", key="showcase_rag_query")
        hits = _run_in_memory_rag(q)
        if not hits:
            st.info("No matching passages — try keywords like `atomic json`, `pypdf`, `security`, or `pytest`.")
        else:
            for h in hits:
                st.markdown(f"**{h['source']} · p.{h['page']}** — score `{h['score']}`")
                st.caption(str(h["text"]))

    # Demo 3: Secret Redaction Guard
    with st.container(border=True):
        st.markdown('<div class="sai-card-title">Demo 3 · Live Secret Redaction (`mask_secrets`)</div>', unsafe_allow_html=True)
        st.caption("Edit the text below to see how error logs and UI banners strip Gemini (`AIza...`), OpenAI (`sk-...`), and `Bearer` tokens.")
        raw_err = st.text_input(
            "Simulated provider error message",
            value="401 Unauthorized for key AIzaSyFAKEdemoKEY1234567890abcdef and sk-FAKEopenaiKEY1234567890abcd",
            key="showcase_secret_in",
        )
        redacted = mask_secrets(raw_err)
        st.markdown("**Sanitized output shown to user/logs:**")
        st.code(redacted, language=None)


def render_showcase_page() -> None:
    """Render the Recruiter-focused Project Guide & Live Interactive Demos page."""
    tab_overview, tab_arch, tab_demos = st.tabs(
        ["Overview & Quick Tour", "Architecture & Decisions", "Live Interactive Demos"]
    )
    with tab_overview:
        _render_overview_tab()
    with tab_arch:
        _render_architecture_tab()
    with tab_demos:
        _render_live_demos_tab()
