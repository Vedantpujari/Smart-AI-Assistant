"""Page 2: Taskk-inspired Kanban Board, List, and Due Tasks manager with JSON persistence."""

from __future__ import annotations

import json
from datetime import date
from typing import Dict, List, Optional

import streamlit as st

from config import (
    PRIORITY_COLORS,
    STATUS_COLORS,
    TASK_PRIORITIES,
    TASK_STATUSES,
    TASKS_FILE,
)
from utils.helpers import (
    escape_html,
    format_short_date,
    generate_id,
    log_activity,
    utc_now_iso,
)
from utils.storage import JSONStorage, StorageBackend
from utils.validators import validate_task_input

PRIORITY_RANK: Dict[str, int] = {"High": 0, "Medium": 1, "Low": 2}

# Taskk Kanban lane visual mapping
LANE_META: Dict[str, Dict[str, object]] = {
    "Pending": {"label": "To Do", "bar": "#3B82F6", "pct": "0%", "next": "In Progress", "next_label": "Start →"},
    "In Progress": {"label": "In Progress", "bar": "#F59E0B", "pct": "50%", "next": "Completed", "next_label": "Done ✓"},
    "Completed": {"label": "Completed", "bar": "#36BFA1", "pct": "100%", "next": "Pending", "next_label": "Reopen"},
}


class TaskRepository:
    """Business logic and persistence layer for productivity tasks."""

    def __init__(self, storage: Optional[StorageBackend] = None) -> None:
        self.storage = storage or JSONStorage(TASKS_FILE)

    def load_all(self) -> List[Dict[str, object]]:
        """Load all persisted tasks."""
        raw = self.storage.load(default=[])
        if not isinstance(raw, list):
            return []
        return [t for t in raw if isinstance(t, dict) and t.get("id")]

    def save_all(self, tasks: List[Dict[str, object]]) -> None:
        """Persist the full task list atomically."""
        self.storage.save(tasks)

    def add_task(
        self,
        title: str,
        description: str = "",
        priority: str = "Medium",
        status: str = "Pending",
        due_date: Optional[str] = None,
    ) -> Dict[str, object]:
        """Validate and append a new task."""
        ok, err = validate_task_input(title, priority, status, description, due_date)
        if not ok:
            raise ValueError(err)

        now = utc_now_iso()
        task: Dict[str, object] = {
            "id": generate_id("task"),
            "title": title.strip(),
            "description": (description or "").strip(),
            "priority": priority,
            "status": status,
            "due_date": due_date or "",
            "created_at": now,
            "updated_at": now,
            "completed_at": now if status == "Completed" else "",
        }
        tasks = self.load_all()
        tasks.insert(0, task)
        self.save_all(tasks)
        return task

    def update_task(
        self,
        task_id: str,
        title: str,
        description: str = "",
        priority: str = "Medium",
        status: str = "Pending",
        due_date: Optional[str] = None,
    ) -> Optional[Dict[str, object]]:
        """Validate and update an existing task by ID."""
        ok, err = validate_task_input(title, priority, status, description, due_date)
        if not ok:
            raise ValueError(err)

        tasks = self.load_all()
        now = utc_now_iso()
        for task in tasks:
            if task.get("id") == task_id:
                was_completed = task.get("status") == "Completed"
                task["title"] = title.strip()
                task["description"] = (description or "").strip()
                task["priority"] = priority
                task["status"] = status
                task["due_date"] = due_date or ""
                task["updated_at"] = now
                if status == "Completed" and not was_completed:
                    task["completed_at"] = now
                elif status != "Completed":
                    task["completed_at"] = ""
                self.save_all(tasks)
                return task
        return None

    def set_status(self, task_id: str, new_status: str) -> Optional[Dict[str, object]]:
        """Move a task directly to a target status lane."""
        if new_status not in TASK_STATUSES:
            raise ValueError(f"Invalid status: {new_status}")
        tasks = self.load_all()
        now = utc_now_iso()
        for task in tasks:
            if task.get("id") == task_id:
                task["status"] = new_status
                task["updated_at"] = now
                task["completed_at"] = now if new_status == "Completed" else ""
                self.save_all(tasks)
                return task
        return None

    def toggle_complete(self, task_id: str) -> Optional[Dict[str, object]]:
        """Toggle a task between Completed and Pending."""
        tasks = self.load_all()
        now = utc_now_iso()
        for task in tasks:
            if task.get("id") == task_id:
                if task.get("status") == "Completed":
                    task["status"] = "Pending"
                    task["completed_at"] = ""
                else:
                    task["status"] = "Completed"
                    task["completed_at"] = now
                task["updated_at"] = now
                self.save_all(tasks)
                return task
        return None

    def delete_task(self, task_id: str) -> bool:
        """Delete a task by ID. Returns True if removed."""
        tasks = self.load_all()
        remaining = [t for t in tasks if t.get("id") != task_id]
        if len(remaining) == len(tasks):
            return False
        self.save_all(remaining)
        return True

    def clear_all(self) -> None:
        """Delete all saved tasks."""
        self.storage.clear([])

    def filter_tasks(
        self,
        tasks: List[Dict[str, object]],
        search_query: str = "",
        status_filter: str = "All",
        priority_filter: str = "All",
        sort_by: str = "Newest",
    ) -> List[Dict[str, object]]:
        """Filter and sort tasks cleanly."""
        q = (search_query or "").strip().lower()
        filtered: List[Dict[str, object]] = []
        for task in tasks:
            if status_filter != "All" and task.get("status") != status_filter:
                continue
            if priority_filter != "All" and task.get("priority") != priority_filter:
                continue
            if q:
                haystack = f"{task.get('title', '')} {task.get('description', '')}".lower()
                if q not in haystack:
                    continue
            filtered.append(task)

        if sort_by == "Priority":
            filtered.sort(key=lambda t: (PRIORITY_RANK.get(str(t.get("priority")), 9), str(t.get("due_date") or "9999")))
        elif sort_by == "Due Date":
            filtered.sort(key=lambda t: str(t.get("due_date") or "9999-99-99"))
        else:
            filtered.sort(key=lambda t: str(t.get("updated_at", "")), reverse=True)
        return filtered

    @staticmethod
    def summarize(tasks: List[Dict[str, object]]) -> Dict[str, int]:
        """Compute summary counts for KPI cards."""
        total = len(tasks)
        completed = sum(1 for t in tasks if t.get("status") == "Completed")
        pending = sum(1 for t in tasks if t.get("status") != "Completed")
        high_priority = sum(
            1 for t in tasks if t.get("priority") == "High" and t.get("status") != "Completed"
        )
        return {
            "total": total,
            "completed": completed,
            "pending": pending,
            "high_priority": high_priority,
        }


def _pill(text: str, color: str) -> str:
    return (
        f'<span class="tk-tag" style="color:{color}; '
        f'background:{color}1F; border-color:{color}44;">{escape_html(text)}</span>'
    )


def _due_countdown(due_str: str) -> str:
    """Return compact Taskk-style relative due label like '4d' or 'Today'."""
    if not due_str:
        return "No date"
    try:
        delta = (date.fromisoformat(due_str) - date.today()).days
        if delta == 0:
            return "Today"
        if delta > 0:
            return f"{delta}d"
        return f"{abs(delta)}d ago"
    except ValueError:
        return due_str


def _render_edit_form(repo: TaskRepository, task: Dict[str, object], key_prefix: str) -> None:
    """Render an inline edit form inside a task card."""
    tid = str(task["id"])
    title_str = str(task.get("title", ""))
    desc_str = str(task.get("description", ""))
    prio_str = str(task.get("priority", "Medium"))
    stat_str = str(task.get("status", "Pending"))
    due_str = str(task.get("due_date", ""))

    st.markdown("<hr style='margin:0.55rem 0; border-color:#262930;'/>", unsafe_allow_html=True)
    with st.form(f"edit_form_{key_prefix}_{tid}"):
        new_title = st.text_input("Title", value=title_str)
        new_desc = st.text_area("Description", value=desc_str, height=68)
        new_prio = st.selectbox(
            "Priority",
            TASK_PRIORITIES,
            index=TASK_PRIORITIES.index(prio_str) if prio_str in TASK_PRIORITIES else 1,
        )
        new_stat = st.selectbox(
            "Status",
            TASK_STATUSES,
            index=TASK_STATUSES.index(stat_str) if stat_str in TASK_STATUSES else 0,
        )
        has_due = bool(due_str)
        new_use_due = st.checkbox("Keep due date", value=has_due, key=f"due_chk_{key_prefix}_{tid}")
        default_d = date.fromisoformat(due_str) if has_due else date.today()
        new_due = st.date_input("Due date", value=default_d, disabled=not new_use_due, key=f"due_in_{key_prefix}_{tid}")
        b1, b2 = st.columns(2)
        with b1:
            save_btn = st.form_submit_button("Save", type="primary", width="stretch")
        with b2:
            cancel_btn = st.form_submit_button("Cancel", width="stretch")
        if save_btn:
            try:
                repo.update_task(
                    task_id=tid,
                    title=new_title,
                    description=new_desc,
                    priority=new_prio,
                    status=new_stat,
                    due_date=new_due.isoformat() if new_use_due and new_due else None,
                )
                log_activity("task_updated", f"Updated task: {new_title.strip()}", "Task Manager")
                st.session_state["editing_task_id"] = None
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
        elif cancel_btn:
            st.session_state["editing_task_id"] = None
            st.rerun()


def _render_kanban_card(repo: TaskRepository, task: Dict[str, object], editing_id: Optional[str]) -> None:
    """Render a single Taskk-styled card inside a Kanban status column."""
    tid = str(task["id"])
    title_str = str(task.get("title", ""))
    desc_str = str(task.get("description", ""))
    prio_str = str(task.get("priority", "Medium"))
    stat_str = str(task.get("status", "Pending"))
    due_str = str(task.get("due_date", ""))
    meta = LANE_META.get(stat_str, LANE_META["Pending"])
    bar_color = str(meta["bar"])
    pct_label = str(meta["pct"])
    next_status = str(meta["next"])
    next_label = str(meta["next_label"])
    prio_color = PRIORITY_COLORS.get(prio_str, "#9AA4B2")
    due_chip = _due_countdown(due_str)
    due_color = "#E8758C" if "ago" in due_chip else "#4D91FF"

    with st.container(border=True):
        desc_html = f'<div class="tk-card-desc">{escape_html(desc_str[:110] + ("…" if len(desc_str) > 110 else ""))}</div>' if desc_str else ""
        title_style = "text-decoration:line-through; color:#8B909A;" if stat_str == "Completed" else ""
        st.markdown(
            f"""
            <div class="tk-card-meta-top">
                <span>Priority: {escape_html(prio_str)}</span>
                <span>{escape_html(format_short_date(due_str) if due_str else "Unscheduled")}</span>
            </div>
            <div class="tk-card-title" style="{title_style}">{escape_html(title_str)}</div>
            {desc_html}
            <div class="tk-tags">
                {_pill(prio_str, prio_color)}
                {_pill(due_chip, due_color) if due_str else ""}
            </div>
            <div class="tk-card-foot">
                <span class="tk-progress-wrap">
                    <span class="tk-progress-dot" style="border-color:{bar_color}; background:{bar_color if stat_str == 'Completed' else 'transparent'};"></span>
                    {escape_html(pct_label)}
                </span>
                <span>◷ {escape_html(due_chip)}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
        c_move, c_edit, c_del = st.columns([0.46, 0.27, 0.27])
        with c_move:
            if st.button(next_label, key=f"kb_mv_{tid}", width="stretch"):
                repo.set_status(tid, next_status)
                log_activity("task_updated", f"Moved '{title_str}' to {next_status}", "Task Manager")
                st.rerun()
        with c_edit:
            if st.button("Edit", key=f"kb_ed_{tid}", width="stretch"):
                st.session_state["editing_task_id"] = None if editing_id == tid else tid
                st.rerun()
        with c_del:
            if st.button("×", key=f"kb_dl_{tid}", help="Delete task", width="stretch"):
                repo.delete_task(tid)
                log_activity("task_deleted", f"Deleted task: {title_str}", "Task Manager")
                if editing_id == tid:
                    st.session_state["editing_task_id"] = None
                st.rerun()

        if editing_id == tid:
            _render_edit_form(repo, task, key_prefix="kb")


def render_task_manager_page() -> None:
    """Render the Taskk-inspired Task Manager with Board, List, and Due Tasks views."""
    repo = TaskRepository()
    tasks = repo.load_all()
    stats = repo.summarize(tasks)

    # Top Taskk toolbar: segmented views | Clear done | Export JSON | + New Task (sky blue CTA)
    t_view, t_clear, t_export, t_new = st.columns([0.46, 0.16, 0.18, 0.20])
    with t_view:
        view_mode = st.segmented_control(
            "View",
            options=["Board", "List", "Due Tasks"],
            default="Board",
            label_visibility="collapsed",
        )
        if not view_mode:
            view_mode = "Board"
    with t_clear:
        if stats["completed"] > 0:
            if st.button("Clear done", key="tk_clear_done", width="stretch"):
                remaining = [t for t in tasks if t.get("status") != "Completed"]
                repo.save_all(remaining)
                log_activity("task_deleted", f"Cleared {stats['completed']} completed task(s)", "Task Manager")
                st.rerun()
    with t_export:
        st.download_button(
            "Export JSON",
            data=json.dumps(tasks, indent=2),
            file_name="tasks.json",
            mime="application/json",
            width="stretch",
        )
    with t_new:
        if st.button("+ New Task", type="primary", width="stretch", key="tk_toggle_new"):
            st.session_state["show_add_task_form"] = not st.session_state.get("show_add_task_form", False)
            st.session_state["add_task_default_status"] = "Pending"
            st.rerun()

    # Compact KPI Summary strip (with real overdue indicator)
    overdue_count = sum(
        1 for t in tasks
        if t.get("status") != "Completed" and t.get("due_date") and str(t.get("due_date")) < date.today().isoformat()
    )
    c1, c2, c3, c4 = st.columns(4)
    kpis = [
        ("Total Tasks", stats["total"], "Stored locally"),
        ("Completed", stats["completed"], f"{int(round((stats['completed']/stats['total'])*100))}%" if stats["total"] else "0%"),
        ("Active & Pending", stats["pending"], f"{overdue_count} overdue" if overdue_count else "On schedule"),
        ("High Priority", stats["high_priority"], "Open urgent"),
    ]
    for col, (label, val, foot) in zip((c1, c2, c3, c4), kpis):
        with col:
            st.markdown(
                f"""
                <div class="sai-metric-card" style="padding:0.85rem 1rem;">
                    <div class="sai-metric-label">{escape_html(label)}</div>
                    <div class="sai-metric-value" style="font-size:1.5rem;">{val}</div>
                    <div class="sai-metric-foot">{escape_html(foot)}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)

    # Expandable New Task Creator
    show_form = st.session_state.get("show_add_task_form", False) or len(tasks) == 0
    if show_form:
        default_status = str(st.session_state.get("add_task_default_status", "Pending"))
        with st.container(border=True):
            st.markdown('<div class="sai-card-title" style="margin-bottom:0.55rem;">Create task</div>', unsafe_allow_html=True)
            with st.form("add_task_form", clear_on_submit=True):
                title = st.text_input("Task title", placeholder="e.g., Redesign analytics dashboard cards")
                description = st.text_area(
                    "Description (optional)",
                    placeholder="Add context, links, or acceptance criteria...",
                    height=70,
                )
                f1, f2, f3 = st.columns(3)
                with f1:
                    priority = st.selectbox("Priority", TASK_PRIORITIES, index=1)
                with f2:
                    status = st.selectbox(
                        "Status",
                        TASK_STATUSES,
                        index=TASK_STATUSES.index(default_status) if default_status in TASK_STATUSES else 0,
                    )
                with f3:
                    use_due = st.checkbox("Set due date", value=True)
                    due_val = st.date_input("Due date", value=date.today(), disabled=not use_due)

                b_sub, b_cls = st.columns([0.24, 0.18])
                with b_sub:
                    submitted = st.form_submit_button("Create task", type="primary", width="stretch")
                with b_cls:
                    closed = st.form_submit_button("Close", width="stretch")
                if submitted:
                    due_iso = due_val.isoformat() if use_due and due_val else None
                    try:
                        created = repo.add_task(
                            title=title,
                            description=description,
                            priority=priority,
                            status=status,
                            due_date=due_iso,
                        )
                        log_activity("task_created", f"Created task: {created['title']}", "Task Manager")
                        st.session_state["show_add_task_form"] = False
                        st.success("Task added.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
                elif closed:
                    st.session_state["show_add_task_form"] = False
                    st.rerun()

    # Search & Filter bar
    s1, s2, s3 = st.columns([0.52, 0.24, 0.24])
    with s1:
        search_query = st.text_input("Search tasks", placeholder="Search tasks by title or description...", label_visibility="collapsed")
    with s2:
        priority_filter = st.selectbox("Priority filter", ["All"] + TASK_PRIORITIES, label_visibility="collapsed")
    with s3:
        sort_by = st.selectbox("Sort tasks", ["Newest", "Priority", "Due Date"], label_visibility="collapsed")

    visible_tasks = repo.filter_tasks(
        tasks,
        search_query=search_query,
        status_filter="All",
        priority_filter=priority_filter,
        sort_by=sort_by,
    )
    editing_id = st.session_state.get("editing_task_id")

    # ── BOARD VIEW (Taskk 3-column Kanban lanes) ────────────────────────────
    if view_mode == "Board":
        lane_cols = st.columns(3, gap="medium")
        for col, status_key in zip(lane_cols, TASK_STATUSES):
            meta = LANE_META[status_key]
            lane_tasks = [t for t in visible_tasks if str(t.get("status", "Pending")) == status_key]
            with col:
                st.markdown(
                    f"""
                    <div class="tk-lane-head">
                        <div class="tk-lane-title-wrap">
                            <span class="tk-lane-bar" style="background:{meta['bar']};"></span>
                            <span class="tk-lane-title">{escape_html(str(meta['label']))}</span>
                            <span class="tk-lane-count">{len(lane_tasks)}</span>
                        </div>
                        <span style="color:#6B7280; font-size:0.9rem;">⋮</span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                if not lane_tasks:
                    st.markdown(
                        f"""
                        <div style="border:1px dashed #262930; border-radius:10px; padding:1.4rem 0.9rem; text-align:center; color:#6B7280; font-size:0.78rem; margin-bottom:0.6rem;">
                            No tasks in {escape_html(str(meta['label']))}
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                else:
                    for task in lane_tasks:
                        _render_kanban_card(repo, task, editing_id)

                if st.button("+ Add new", key=f"lane_add_{status_key}", width="stretch"):
                    st.session_state["show_add_task_form"] = True
                    st.session_state["add_task_default_status"] = status_key
                    st.rerun()
        return

    # ── LIST VIEW & DUE TASKS VIEW ─────────────────────────────────────────
    if view_mode == "Due Tasks":
        visible_tasks = sorted(
            [t for t in visible_tasks if t.get("status") != "Completed" and t.get("due_date")],
            key=lambda t: str(t.get("due_date", "9999-99-99")),
        )

    if not visible_tasks:
        st.markdown(
            """
            <div class="sai-empty" style="margin-top:0.8rem;">
                <div class="sai-empty-title">No matching tasks</div>
                <div class="sai-empty-desc">Click <strong>+ New Task</strong> above to add one, or switch filters to see all stored tasks.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    st.caption(f"Showing {len(visible_tasks)} task(s)")
    for task in visible_tasks:
        tid = str(task["id"])
        title_str = str(task.get("title", ""))
        desc_str = str(task.get("description", ""))
        prio_str = str(task.get("priority", "Medium"))
        stat_str = str(task.get("status", "Pending"))
        due_str = str(task.get("due_date", ""))
        is_done = stat_str == "Completed"

        with st.container(border=True):
            col_chk, col_body, col_meta, col_actions = st.columns([0.05, 0.49, 0.28, 0.18])
            with col_chk:
                checked = st.checkbox("Done", value=is_done, key=f"chk_{tid}", label_visibility="collapsed")
                if checked != is_done:
                    updated = repo.toggle_complete(tid)
                    if updated:
                        verb = "Completed" if updated["status"] == "Completed" else "Reopened"
                        log_activity("task_updated", f"{verb} task: {title_str}", "Task Manager")
                    st.rerun()
            with col_body:
                title_style = "text-decoration:line-through; color:#8B909A;" if is_done else "color:#F3F4F6;"
                st.markdown(
                    f'<div style="font-size:0.92rem; font-weight:600; {title_style}">{escape_html(title_str)}</div>'
                    + (f'<div style="font-size:0.79rem; color:#8B909A; margin-top:0.18rem;">{escape_html(desc_str)}</div>' if desc_str else ""),
                    unsafe_allow_html=True,
                )
            with col_meta:
                st.markdown(
                    f'<div class="tk-tags" style="margin-bottom:0.2rem;">'
                    f'{_pill(prio_str, PRIORITY_COLORS.get(prio_str, "#9AA4B2"))}'
                    f'{_pill(stat_str, STATUS_COLORS.get(stat_str, "#9AA4B2"))}'
                    f'</div>'
                    f'<div style="font-size:0.73rem; color:#8B909A;">Due: {escape_html(format_short_date(due_str) if due_str else "No due date")}</div>',
                    unsafe_allow_html=True,
                )
            with col_actions:
                a1, a2 = st.columns(2)
                with a1:
                    if st.button("Edit", key=f"ls_edit_{tid}", width="stretch"):
                        st.session_state["editing_task_id"] = None if editing_id == tid else tid
                        st.rerun()
                with a2:
                    if st.button("Delete", key=f"ls_del_{tid}", width="stretch"):
                        repo.delete_task(tid)
                        log_activity("task_deleted", f"Deleted task: {title_str}", "Task Manager")
                        if editing_id == tid:
                            st.session_state["editing_task_id"] = None
                        st.rerun()

            if editing_id == tid:
                _render_edit_form(repo, task, key_prefix="ls")
