"""Page 3: Side-by-side AI Text Summarizer studio with teal accents and live length tracking."""

from __future__ import annotations

import json
from typing import Dict, List

import streamlit as st

from config import MAX_SUMMARIZER_CHARS, PAGES, PROVIDERS, SUMMARY_MODES
from modules.memory import PreferencesStore
from services.llm_service import LLMService, LLMServiceError
from utils.helpers import escape_html, log_activity
from utils.validators import validate_summary_text

SHORT_MODE_LABELS: Dict[str, str] = {
    "Short Summary": "Short",
    "Detailed Summary": "Detailed",
    "Bullet Point Summary": "Bullets",
    "Key Takeaways": "Takeaways",
}

SAMPLE_TEXT = (
    "Modern software teams rely on modular architectures to ship features quickly without "
    "accumulating unmaintainable complexity. By separating presentation logic, AI service "
    "adapters, input validation, and persistence layers, developers can swap databases or "
    "upgrade model providers with minimal friction. In local-first productivity tools, atomic "
    "JSON writes protect user history against unexpected crashes, while strict environment-based "
    "secret handling keeps API keys out of source control and browser UIs. Automated unit tests "
    "round out the workflow by catching validation bugs before changes reach users."
)


def _render_copy_button(text_to_copy: str) -> None:
    """Render a seamless dark-themed clipboard copy button inside a transparent iframe."""
    escaped_js = json.dumps(text_to_copy)
    st.iframe(
        f"""<!DOCTYPE html>
<html>
<head>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ background: #121317; overflow: hidden; font-family: Inter, -apple-system, sans-serif; }}
  .wrap {{ display: flex; align-items: center; gap: 10px; padding: 2px 0; }}
  button {{
    background: #17181E;
    color: #F4F4F5;
    border: 1px solid #2E313B;
    border-radius: 8px;
    padding: 7px 14px;
    font-size: 12px;
    font-weight: 500;
    cursor: pointer;
    transition: border-color 0.15s ease, color 0.15s ease, background 0.15s ease;
  }}
  button:hover {{
    border-color: #36BFA1;
    color: #36BFA1;
    background: rgba(54, 191, 161, 0.08);
  }}
  #status {{ font-size: 12px; color: #36BFA1; display: none; }}
</style>
</head>
<body>
  <div class="wrap">
    <button id="copy-btn">Copy summary</button>
    <span id="status">Copied to clipboard</span>
  </div>
  <script>
    const btn = document.getElementById('copy-btn');
    const status = document.getElementById('status');
    btn.addEventListener('click', async () => {{
      const text = {escaped_js};
      try {{
        await navigator.clipboard.writeText(text);
      }} catch (err) {{
        const ta = document.createElement('textarea');
        ta.value = text;
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        document.body.removeChild(ta);
      }}
      status.style.display = 'inline';
      btn.innerText = 'Copied';
      setTimeout(() => {{
        status.style.display = 'none';
        btn.innerText = 'Copy summary';
      }}, 2200);
    }});
  </script>
</body>
</html>""",
        height=38,
    )


def _format_plain_summary(result: Dict[str, object]) -> str:
    """Format the full summary bundle cleanly for clipboard copy."""
    lines: List[str] = [str(result.get("summary", "")).strip()]
    points = result.get("important_points", [])
    if isinstance(points, list) and points:
        lines.append("\nImportant Points:")
        lines.extend(f"- {p}" for p in points)
    topics = result.get("main_topics", [])
    if isinstance(topics, list) and topics:
        lines.append("\nMain Topics: " + ", ".join(str(t) for t in topics))
    return "\n".join(lines).strip()


def render_summarizer_page(prefs_store: PreferencesStore) -> None:
    """Render the teal-accented 2-column Text Summarizer studio."""
    prefs = prefs_store.load()
    provider = str(prefs["provider"])
    model = str(prefs["model"])
    llm_service = LLMService(provider=provider, model=model)
    accent = PAGES["Text Summarizer"]["accent"]

    if not llm_service.is_live_configured():
        env_var = str(PROVIDERS[provider]["env_var"])
        st.markdown(
            f"""
            <div class="sai-card-subtle" style="border-left:3px solid {accent}; margin-bottom:1rem;">
                <div style="font-size:0.83rem; font-weight:600; color:#F4F4F5;">Demo Mode Active — Extractive local preview</div>
                <div style="font-size:0.78rem; color:#8A8E9B; margin-top:0.12rem;">
                    Add <code>{escape_html(env_var)}</code> to <code>.env</code> for live AI summarization. Until then, summaries extract key sentences locally.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    if "summarizer_input" not in st.session_state:
        st.session_state["summarizer_input"] = ""

    # Clean 2-column SaaS studio: Source on left | Result on right
    col_in, col_out = st.columns([0.52, 0.48], gap="medium")

    with col_in:
        with st.container(border=True):
            hdr_l, hdr_r = st.columns([0.66, 0.34])
            with hdr_l:
                st.markdown('<div class="sai-card-title" style="padding-top:0.25rem;">Source Text</div>', unsafe_allow_html=True)
            with hdr_r:
                if st.button("Load sample", key="sum_load_sample", width="stretch"):
                    st.session_state["summarizer_input"] = SAMPLE_TEXT
                    st.session_state.pop("summary_error", None)
                    st.rerun()

            source_text = st.text_area(
                "Source text",
                key="summarizer_input",
                height=260,
                placeholder="Paste an article, meeting notes, documentation, or transcript (min. 40 characters)...",
                label_visibility="collapsed",
            )

            char_count = len(source_text)
            word_count = len(source_text.split()) if source_text.strip() else 0
            read_mins = max(1, round(word_count / 200)) if word_count else 0
            ratio = min(1.0, char_count / MAX_SUMMARIZER_CHARS) if MAX_SUMMARIZER_CHARS else 0.0

            st.progress(ratio)
            st.markdown(
                f"""
                <div style="display:flex; justify-content:space-between; font-size:0.75rem; color:#8A8E9B; margin:-0.35rem 0 0.75rem 0; font-variant-numeric:tabular-nums;">
                    <span><strong style="color:#F4F4F5;">{word_count:,}</strong> words · {f'~{read_mins} min read' if read_mins else '0 min'}</span>
                    <span>{char_count:,} / {MAX_SUMMARIZER_CHARS:,}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

            st.markdown('<div style="font-size:0.74rem; color:#8A8E9B; margin-bottom:0.2rem;">Summary format</div>', unsafe_allow_html=True)
            selected_short = st.pills(
                "Format",
                options=list(SHORT_MODE_LABELS.values()),
                default="Short",
                label_visibility="collapsed",
            )
            reverse_map = {v: k for k, v in SHORT_MODE_LABELS.items()}
            summary_mode = reverse_map.get(str(selected_short), SUMMARY_MODES[0])

            st.markdown("<div style='height:0.4rem;'></div>", unsafe_allow_html=True)
            b_gen, b_clr = st.columns([0.68, 0.32])
            with b_gen:
                generate_clicked = st.button(
                    "Generate summary",
                    key="sum_generate_btn",
                    type="primary",
                    width="stretch",
                )
            with b_clr:
                if st.button("Clear", key="sum_clear_btn", width="stretch"):
                    st.session_state["summarizer_input"] = ""
                    st.session_state.pop("summary_result", None)
                    st.session_state.pop("summary_error", None)
                    st.rerun()

    if generate_clicked:
        ok, payload = validate_summary_text(source_text, summary_mode)
        if not ok:
            st.session_state["summary_error"] = payload
            st.session_state.pop("summary_result", None)
        else:
            st.session_state.pop("summary_error", None)
            try:
                with st.spinner("Summarizing text..."):
                    result = llm_service.summarize(payload, summary_mode)
                result["mode"] = summary_mode
                result["source_words"] = word_count
                st.session_state["summary_result"] = result
                log_activity("summary_generated", f"Generated {summary_mode} ({word_count} words)", "Text Summarizer")
            except LLMServiceError as exc:
                st.session_state["summary_error"] = str(exc)

    with col_out:
        if st.session_state.get("summary_error"):
            st.error(str(st.session_state["summary_error"]))

        result = st.session_state.get("summary_result")
        if not isinstance(result, dict):
            with st.container(border=True):
                st.markdown(
                    """
                    <div style="padding:5.2rem 1.2rem; text-align:center;">
                        <div class="sai-empty-title">Output ready</div>
                        <div class="sai-empty-desc">Paste text on the left (or click <strong>Load sample</strong>), pick a format, and generate a structured summary with key points and topics.</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            return

        is_demo = bool(result.get("is_demo", False))
        badge_text = "Demo Mode" if is_demo else str(result.get("model", "Live AI"))
        mode_label = str(result.get("mode", "Summary"))
        summary_text = str(result.get("summary", ""))
        summary_words = len(summary_text.split()) if summary_text else 0
        src_words = int(result.get("source_words", 0))
        reduction = int(round((1 - summary_words / src_words) * 100)) if src_words and summary_words < src_words else 0

        with st.container(border=True):
            st.markdown(
                f"""
                <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:0.45rem; padding-bottom:0.6rem; margin-bottom:0.75rem; border-bottom:1px solid #22242C;">
                    <div style="display:flex; align-items:center; gap:0.5rem;">
                        <strong style="font-size:0.94rem; color:#F4F4F5;">{escape_html(mode_label)}</strong>
                        <span class="sai-badge" style="color:#36BFA1; background:rgba(54,191,161,0.12); border-color:rgba(54,191,161,0.35);">{escape_html(badge_text)}</span>
                    </div>
                    <span style="font-size:0.74rem; color:#8A8E9B; font-variant-numeric:tabular-nums;">{summary_words} words {f'· {reduction}% shorter' if reduction > 0 else ''}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

            st.markdown(summary_text)

            points = result.get("important_points", [])
            if isinstance(points, list) and points:
                st.markdown("<div style='margin-top:0.85rem; font-size:0.78rem; font-weight:600; text-transform:uppercase; letter-spacing:0.06em; color:#8A8E9B;'>Important Points</div>", unsafe_allow_html=True)
                for pt in points:
                    st.markdown(f"- {pt}")

            topics = result.get("main_topics", [])
            if isinstance(topics, list) and topics:
                chips = "".join(f'<span class="sai-topic-chip">{escape_html(str(t))}</span>' for t in topics)
                st.markdown(
                    f"<div style='margin-top:0.8rem; margin-bottom:0.35rem; font-size:0.78rem; font-weight:600; text-transform:uppercase; letter-spacing:0.06em; color:#8A8E9B;'>Main Topics</div><div>{chips}</div>",
                    unsafe_allow_html=True,
                )

            st.markdown("<div style='height:0.55rem;'></div>", unsafe_allow_html=True)
            plain_copy = _format_plain_summary(result)
            act1, act2, act3 = st.columns([0.40, 0.30, 0.30], vertical_alignment="center")
            with act1:
                _render_copy_button(plain_copy)
            with act2:
                st.download_button(
                    "Download .md",
                    data=f"# {mode_label}\n\n{plain_copy}\n",
                    file_name="summary.md",
                    mime="text/markdown",
                    width="stretch",
                )
            with act3:
                if st.button("Save as task", key="sum_save_task", width="stretch"):
                    from modules.task_manager import TaskRepository
                    first_line = (summary_text.splitlines()[0] if summary_text else "Review summary").lstrip("-# 0123456789.").strip()
                    short_title = first_line[:90] or "Review summary notes"
                    TaskRepository().add_task(
                        title=f"Review: {short_title}",
                        description=plain_copy[:1200],
                        priority="Medium",
                        status="Pending",
                    )
                    log_activity("task_created", f"Saved summary as task: {short_title[:45]}", "Text Summarizer")
                    st.success("Saved to Task Manager.")

            with st.expander("View plain text"):
                st.code(plain_copy, language=None)
