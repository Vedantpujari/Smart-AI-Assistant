"""Cognix AI Learning Studio: Java Sandbox Runner, PDF RAG Engine, Quiz & Study Planner, AI Memory."""

from __future__ import annotations

import streamlit as st

from modules.memory import PreferencesStore
from modules.task_manager import TaskRepository
from services.agent_tools import (
    LearningMemoryStore,
    analyze_code_static,
    run_java_code,
)
from services.llm_service import LLMService, LLMServiceError
from utils.helpers import escape_html, format_timestamp, log_activity
from utils.rag_engine import KnowledgeBase

DEFAULT_JAVA = """public class Main {
    public static int factorial(int n) {
        if (n <= 1) return 1;
        return n * factorial(n - 1);
    }

    public static void main(String[] args) {
        for (int i = 1; i <= 5; i++) {
            System.out.println(i + "! = " + factorial(i));
        }
    }
}
"""


def _render_java_tab(llm: LLMService) -> None:
    """Secure Java compilation, execution, static analysis, and AI step-by-step explainer."""
    st.markdown(
        '<div class="sai-card-subtitle" style="margin-bottom:0.75rem;">Compiles and runs Java inside an isolated temporary directory with a <strong>5s timeout</strong> and blocked file/network/process APIs.</div>',
        unsafe_allow_html=True,
    )
    left, right = st.columns([0.58, 0.42], gap="medium")
    with left:
        code = st.text_area("Java Source", value=DEFAULT_JAVA, height=290, key="java_runner_code")
        stdin_data = st.text_input("Standard input (optional)", key="java_runner_stdin", placeholder="e.g. 5")
        b1, b2, b3 = st.columns([0.34, 0.33, 0.33])
        with b1:
            run_clicked = st.button("▶ Run Java", type="primary", width="stretch", key="btn_run_java")
        with b2:
            debug_clicked = st.button("AI Debug / Explain", width="stretch", key="btn_ai_explain_java")
        with b3:
            analyze_clicked = st.button("Static Check", width="stretch", key="btn_static_java")

    with right:
        with st.container(border=True):
            st.markdown('<div class="sai-card-title" style="margin-bottom:0.5rem;">Execution Console</div>', unsafe_allow_html=True)
            if run_clicked:
                with st.spinner("Compiling & executing Java..."):
                    res = run_java_code(code, stdin_data)
                st.session_state["java_last_result"] = res
                log_activity("java_run", f"Java run ({'OK' if res.get('ok') else res.get('stage')})", "Learning Studio")
            if analyze_clicked:
                st.session_state["java_static"] = analyze_code_static(code, "java")

            last_res = st.session_state.get("java_last_result")
            if isinstance(last_res, dict):
                ok = bool(last_res.get("ok"))
                badge_col = "#34D399" if ok else "#FB7185"
                stage = str(last_res.get("stage", "run")).upper()
                st.markdown(
                    f'<span class="sai-badge" style="color:{badge_col}; background:{badge_col}1A; border-color:{badge_col}55;">{escape_html("PASSED" if ok else stage)}</span>',
                    unsafe_allow_html=True,
                )
                if last_res.get("stdout"):
                    st.markdown("<div style='font-size:0.74rem; color:#8B95A8; margin-top:0.55rem;'>STDOUT</div>", unsafe_allow_html=True)
                    st.code(str(last_res["stdout"]), language=None)
                if last_res.get("stderr"):
                    st.markdown("<div style='font-size:0.74rem; color:#FB7185; margin-top:0.55rem;'>STDERR</div>", unsafe_allow_html=True)
                    st.code(str(last_res["stderr"]), language=None)
                if ok and not last_res.get("stdout"):
                    st.caption("Program finished with exit code 0 and no output.")
            else:
                st.caption("Click **▶ Run Java** to compile and execute with real JDK.")

            static_res = st.session_state.get("java_static")
            if isinstance(static_res, dict):
                st.markdown("<hr style='margin:0.7rem 0;'/>", unsafe_allow_html=True)
                st.markdown(
                    f"<div style='font-size:0.78rem; color:#8B95A8;'>Lines: <strong style='color:#F1F5F9;'>{static_res['code_lines']}</strong> · Loops: <strong style='color:#F1F5F9;'>{static_res['loops']}</strong> · Branches: <strong style='color:#F1F5F9;'>{static_res['conditionals']}</strong></div>",
                    unsafe_allow_html=True,
                )
                for h in static_res.get("hints", []):
                    st.caption(f"• {h}")

    if debug_clicked:
        last_err = ""
        last_res = st.session_state.get("java_last_result")
        if isinstance(last_res, dict) and last_res.get("stderr"):
            last_err = f"\n\nObserved error:\n```\n{last_res['stderr']}\n```"
        prompt = (
            "Explain this Java code step by step (variables, loops, recursion/stack frames, output). "
            "If there is a bug or error, identify the root cause, give a hint, and show the corrected code.\n\n"
            f"```java\n{code}\n```{last_err}"
        )
        try:
            with st.spinner("Cognix AI is analyzing your Java code..."):
                reply = llm.chat(
                    [{"role": "user", "content": prompt}],
                    "You are Cognix AI's Visual Code Explainer & Debugger. Trace execution clearly step by step.",
                    "Developer Mode",
                    temperature=0.3,
                )
            st.session_state["java_ai_explanation"] = reply.content
        except LLMServiceError as exc:
            st.error(str(exc))

    if st.session_state.get("java_ai_explanation"):
        with st.container(border=True):
            st.markdown('<div class="sai-card-title" style="margin-bottom:0.4rem;">AI Step-by-Step Trace & Debugger</div>', unsafe_allow_html=True)
            st.markdown(str(st.session_state["java_ai_explanation"]))


def _render_rag_tab(llm: LLMService) -> None:
    """Upload PDFs/notes into local RAG store and ask grounded Q&A with page citations."""
    kb = KnowledgeBase()
    left, right = st.columns([0.44, 0.56], gap="medium")

    with left:
        with st.container(border=True):
            st.markdown('<div class="sai-card-title" style="margin-bottom:0.4rem;">Upload Notes & PDFs</div>', unsafe_allow_html=True)
            uploaded = st.file_uploader(
                "PDF, TXT, MD, Java, or Python (max 5 MB)",
                type=["pdf", "txt", "md", "java", "py"],
                key="rag_uploader",
            )
            if uploaded is not None:
                if st.button("Index into Knowledge Base", type="primary", width="stretch", key="btn_ingest_doc"):
                    try:
                        with st.spinner(f"Indexing {uploaded.name}..."):
                            doc = kb.ingest_file(uploaded.name, uploaded.getvalue())
                        log_activity("doc_indexed", f"Indexed {doc['name']} ({doc['pages']}p)", "Learning Studio")
                        st.success(f"Indexed **{doc['name']}** ({len(doc['chunks'])} chunks).")
                        st.rerun()
                    except (ValueError, RuntimeError) as exc:
                        st.error(str(exc))

            docs = kb.load_all()
            st.markdown(f"<div style='font-size:0.75rem; color:#8B95A8; margin-top:0.8rem;'>Indexed documents ({len(docs)})</div>", unsafe_allow_html=True)
            if not docs:
                st.caption("No documents indexed yet. Upload notes, a syllabus, or a PDF textbook.")
            else:
                for doc in docs:
                    did = str(doc["id"])
                    c1, c2 = st.columns([0.82, 0.18], vertical_alignment="center")
                    with c1:
                        st.markdown(
                            f"<div style='font-size:0.82rem; color:#F1F5F9;'>{escape_html(str(doc['name']))} <span style='color:#8B95A8;'>· {doc.get('pages', 1)}p · {len(doc.get('chunks', []))} chunks</span></div>",
                            unsafe_allow_html=True,
                        )
                    with c2:
                        if st.button("×", key=f"del_doc_{did}", width="stretch"):
                            kb.delete_document(did)
                            st.rerun()

    with right:
        with st.container(border=True):
            st.markdown('<div class="sai-card-title" style="margin-bottom:0.4rem;">Ask Your Documents (Grounded RAG)</div>', unsafe_allow_html=True)
            q = st.text_input("Question", placeholder="e.g., What are the main OOP principles listed in my notes?", key="rag_query")
            if st.button("Search & Answer", type="primary", key="btn_rag_ask", width="stretch"):
                if not q.strip():
                    st.warning("Enter a question first.")
                else:
                    hits = kb.search(q, top_k=4)
                    if not hits:
                        st.info("No matching passages found. Upload a document or try different keywords.")
                    else:
                        context_block = "\n\n".join(
                            f"[{h['source']} · p.{h['page']} · chunk {h['chunk']}]\n{h['text']}"
                            for h in hits
                        )
                        try:
                            with st.spinner("Generating grounded answer..."):
                                reply = llm.chat(
                                    [{"role": "user", "content": f"Question: {q}\n\nRetrieved sources:\n{context_block}"}],
                                    "Answer ONLY using the retrieved sources. Cite [filename · p.X] after claims.",
                                    "Research Mode",
                                    temperature=0.2,
                                )
                            st.session_state["rag_answer"] = {"text": reply.content, "hits": hits}
                        except LLMServiceError as exc:
                            st.error(str(exc))

            ans = st.session_state.get("rag_answer")
            if isinstance(ans, dict):
                st.markdown("<hr style='margin:0.75rem 0;'/>", unsafe_allow_html=True)
                st.markdown(str(ans["text"]))
                with st.expander("View retrieved source passages"):
                    for h in ans["hits"]:
                        st.markdown(f"**{h['source']} · p.{h['page']}** (score {h['score']})")
                        st.caption(str(h["text"])[:450])


def _render_quiz_plan_tab(llm: LLMService, mem: LearningMemoryStore) -> None:
    """Interactive Quiz Engine & Personalized Multi-Day Study Planner."""
    q_col, p_col = st.columns(2, gap="medium")

    with q_col:
        with st.container(border=True):
            st.markdown('<div class="sai-card-title" style="margin-bottom:0.4rem;">AI Quiz Engine</div>', unsafe_allow_html=True)
            topic = st.text_input("Topic", value="Java OOP & Polymorphism", key="quiz_topic")
            c1, c2, c3 = st.columns(3)
            with c1:
                qtype = st.selectbox("Type", ["MCQ", "Output Prediction", "Viva"], key="quiz_type")
            with c2:
                diff = st.selectbox("Difficulty", ["Beginner", "Intermediate", "Advanced"], index=1, key="quiz_diff")
            with c3:
                cnt = st.number_input("Count", min_value=1, max_value=6, value=3, key="quiz_count")

            if st.button("Generate Quiz", type="primary", width="stretch", key="btn_gen_quiz"):
                try:
                    with st.spinner("Creating quiz..."):
                        st.session_state["active_quiz"] = llm.generate_quiz(topic, qtype, diff, int(cnt))
                        st.session_state.pop("quiz_feedback", None)
                except LLMServiceError as exc:
                    st.error(str(exc))

            quiz = st.session_state.get("active_quiz")
            if isinstance(quiz, dict) and quiz.get("questions"):
                questions = list(quiz["questions"])  # type: ignore[arg-type]
                if quiz.get("is_demo"):
                    st.info("Demo Mode preview — configure GEMINI_API_KEY for live quizzes.")
                answers = {}
                for i, qobj in enumerate(questions):
                    st.markdown(f"**Q{i+1}.** {qobj.get('question', '')}")
                    opts = qobj.get("options", ["A", "B", "C", "D"])
                    answers[i] = st.radio(f"ans_{i}", opts, key=f"quiz_ans_{i}", label_visibility="collapsed")
                if st.button("Submit & Save Score", width="stretch", key="btn_grade_quiz"):
                    correct = 0
                    notes = []
                    for i, qobj in enumerate(questions):
                        opts = qobj.get("options", [])
                        expected = int(qobj.get("answer_index", 0))
                        chosen = opts.index(answers[i]) if answers[i] in opts else -1
                        if chosen == expected:
                            correct += 1
                            notes.append(f"Q{i+1}: Correct — {qobj.get('explanation', '')}")
                        else:
                            notes.append(f"Q{i+1}: Incorrect (Answer: {opts[expected] if expected < len(opts) else '?'}) — {qobj.get('explanation', '')}")
                    mem.record_quiz(str(quiz.get("topic", topic)), correct, len(questions))
                    log_activity("quiz_completed", f"Scored {correct}/{len(questions)} on {quiz.get('topic', topic)}", "Learning Studio")
                    st.session_state["quiz_feedback"] = {"score": correct, "total": len(questions), "notes": notes}
                    st.rerun()

            fb = st.session_state.get("quiz_feedback")
            if isinstance(fb, dict):
                st.success(f"Score: {fb['score']} / {fb['total']} — saved to AI Memory!")
                for line in fb["notes"]:
                    st.caption(line)

    with p_col:
        with st.container(border=True):
            st.markdown('<div class="sai-card-title" style="margin-bottom:0.4rem;">Personalized Study Planner</div>', unsafe_allow_html=True)
            data = mem.load()
            weak = [str(w) for w in data.get("weak_topics", [])]  # type: ignore[union-attr]
            if weak:
                st.caption(f"Weak topics detected in AI Memory: **{', '.join(weak)}**")
            goal = st.text_input("Learning goal", value="Master Java Collections & Concurrency", key="plan_goal")
            d1, d2 = st.columns(2)
            with d1:
                days = st.number_input("Days", min_value=2, max_value=14, value=7, key="plan_days")
            with d2:
                hrs = st.number_input("Hours / day", min_value=0.5, max_value=8.0, value=2.0, step=0.5, key="plan_hrs")

            if st.button("Generate Study Plan", type="primary", width="stretch", key="btn_gen_plan"):
                try:
                    with st.spinner("Designing your plan..."):
                        plan = llm.generate_study_plan(goal, weak, int(days), float(hrs))
                        st.session_state["active_plan"] = plan
                except LLMServiceError as exc:
                    st.error(str(exc))

            plan = st.session_state.get("active_plan")
            if isinstance(plan, dict) and plan.get("days"):
                st.markdown(f"**{plan.get('title', goal)}**")
                for day in plan["days"]:  # type: ignore[union-attr]
                    with st.expander(f"Day {day.get('day')} — {day.get('focus')}"):
                        for t in day.get("tasks", []):
                            st.markdown(f"- {t}")
                        st.caption(f"Goal: {day.get('goal', '')}")
                b_save, b_tasks = st.columns(2)
                with b_save:
                    if st.button("Save to Memory", width="stretch", key="btn_save_plan_mem"):
                        mem.save_study_plan(str(plan.get("title", goal)), list(plan["days"]))  # type: ignore[arg-type]
                        st.success("Plan saved to AI Memory.")
                with b_tasks:
                    if st.button("Add to Task Board", width="stretch", key="btn_plan_to_tasks"):
                        repo = TaskRepository()
                        for day in plan["days"][:7]:  # type: ignore[union-attr]
                            repo.add_task(
                                title=f"Day {day.get('day')}: {day.get('focus')}",
                                description="\n".join(str(x) for x in day.get("tasks", [])),
                                priority="Medium",
                                status="Pending",
                            )
                        log_activity("study_plan_tasks", f"Added study plan tasks: {plan.get('title', goal)}", "Learning Studio")
                        st.success("Added days to Task Manager!")


def _render_memory_tab(mem: LearningMemoryStore) -> None:
    """View and update learner memory (scores, weak topics, completed lessons, saved plans)."""
    data = mem.load()
    scores = dict(data.get("topic_scores", {}))  # type: ignore[arg-type]
    weak = list(data.get("weak_topics", []))  # type: ignore[arg-type]
    done = list(data.get("completed_lessons", []))  # type: ignore[arg-type]
    plans = list(data.get("study_plans", []))  # type: ignore[arg-type]

    m1, m2, m3 = st.columns(3)
    for col, (lbl, val) in zip((m1, m2, m3), [("Tracked Topics", len(scores)), ("Weak Topics", len(weak)), ("Completed Lessons", len(done))]):
        with col:
            st.markdown(
                f'<div class="sai-metric-card"><div class="sai-metric-label">{lbl}</div><div class="sai-metric-value">{val}</div></div>',
                unsafe_allow_html=True,
            )

    st.markdown("<div style='height:0.8rem;'></div>", unsafe_allow_html=True)
    with st.container(border=True):
        st.markdown('<div class="sai-card-title" style="margin-bottom:0.45rem;">Log Topic Progress (AI Memory)</div>', unsafe_allow_html=True)
        with st.form("mem_progress_form", clear_on_submit=True):
            c1, c2, c3 = st.columns([0.50, 0.25, 0.25], vertical_alignment="bottom")
            with c1:
                t_name = st.text_input("Topic", placeholder="e.g., Java Multithreading, Recursion, SQL Joins")
            with c2:
                t_score = st.slider("Mastery %", 0, 100, 60)
            with c3:
                t_done = st.checkbox("Completed")
            if st.form_submit_button("Save progress", type="primary"):
                if t_name.strip():
                    mem.record_progress(t_name, t_score, t_done)
                    log_activity("progress_saved", f"{t_name.strip()} ({t_score}%)", "Learning Studio")
                    st.rerun()

    if scores:
        with st.container(border=True):
            st.markdown('<div class="sai-card-title" style="margin-bottom:0.5rem;">Mastery Snapshot</div>', unsafe_allow_html=True)
            for topic, sc in scores.items():
                color = "#34D399" if int(sc) >= 75 else ("#FBBF24" if int(sc) >= 50 else "#FB7185")
                st.markdown(
                    f'<div style="display:flex; justify-content:space-between; font-size:0.84rem; margin:0.35rem 0;">'
                    f'<span style="color:#F1F5F9;">{escape_html(str(topic))}</span>'
                    f'<strong style="color:{color};">{sc}%</strong></div>',
                    unsafe_allow_html=True,
                )
                st.progress(max(0.0, min(1.0, int(sc) / 100)))

    if plans:
        with st.container(border=True):
            st.markdown('<div class="sai-card-title" style="margin-bottom:0.45rem;">Saved Study Plans</div>', unsafe_allow_html=True)
            for p in plans[:5]:
                st.markdown(f"**{p.get('title')}** · `{len(p.get('days', []))} days` · {format_timestamp(str(p.get('created_at', '')))}")


def render_learning_studio_page(prefs_store: PreferencesStore) -> None:
    """Render the Cognix AI Learning Studio workspace."""
    prefs = prefs_store.load()
    llm = LLMService(provider=str(prefs["provider"]), model=str(prefs["model"]))
    mem = LearningMemoryStore()

    tab_java, tab_rag, tab_quiz, tab_mem = st.tabs(
        ["Java Runner & Debugger", "PDF & Notes RAG", "Quiz & Study Planner", "AI Memory"]
    )
    with tab_java:
        _render_java_tab(llm)
    with tab_rag:
        _render_rag_tab(llm)
    with tab_quiz:
        _render_quiz_plan_tab(llm, mem)
    with tab_mem:
        _render_memory_tab(mem)
