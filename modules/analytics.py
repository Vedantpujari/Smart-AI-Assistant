"""Page 4: Real-data Analytics dashboard powered by Plotly."""

from __future__ import annotations

import json
from collections import Counter
from typing import Dict, List

import plotly.graph_objects as go
import streamlit as st

from config import PAGES, PRIORITY_COLORS, STATUS_COLORS, TASK_PRIORITIES, TASK_STATUSES
from modules.memory import ConversationMemory
from modules.task_manager import TaskRepository
from utils.helpers import escape_html, format_timestamp, load_activity


def compute_analytics(
    conversations: List[Dict[str, object]],
    tasks: List[Dict[str, object]],
    activity: List[Dict[str, str]],
) -> Dict[str, object]:
    """Compute real application metrics strictly from persisted records."""
    total_conversations = len(conversations)
    total_messages = 0
    date_counts: Counter[str] = Counter()

    for convo in conversations:
        msgs = convo.get("messages", [])
        if isinstance(msgs, list):
            total_messages += len(msgs)
            for msg in msgs:
                if isinstance(msg, dict) and msg.get("timestamp"):
                    day = str(msg["timestamp"])[:10]
                    if len(day) == 10:
                        date_counts[day] += 1

    total_tasks = len(tasks)
    status_counts = {s: 0 for s in TASK_STATUSES}
    priority_counts = {p: 0 for p in TASK_PRIORITIES}
    for task in tasks:
        st_name = str(task.get("status", "Pending"))
        pr_name = str(task.get("priority", "Medium"))
        if st_name in status_counts:
            status_counts[st_name] += 1
        if pr_name in priority_counts:
            priority_counts[pr_name] += 1
        created_day = str(task.get("created_at", ""))[:10]
        if len(created_day) == 10:
            date_counts[created_day] += 1

    tracked_activity_types = {
        "summary_generated",
        "java_run",
        "quiz_completed",
        "doc_indexed",
        "progress_saved",
        "study_plan_tasks",
    }
    for ev in activity:
        if ev.get("type") in tracked_activity_types:
            day = str(ev.get("timestamp", ""))[:10]
            if len(day) == 10:
                date_counts[day] += 1

    completed_tasks = status_counts.get("Completed", 0)
    completion_pct = round((completed_tasks / total_tasks) * 100, 1) if total_tasks else 0.0

    timeline = [{"date": d, "events": date_counts[d]} for d in sorted(date_counts.keys())]

    return {
        "total_conversations": total_conversations,
        "total_messages": total_messages,
        "total_tasks": total_tasks,
        "completed_tasks": completed_tasks,
        "completion_pct": completion_pct,
        "status_counts": status_counts,
        "priority_counts": priority_counts,
        "timeline": timeline,
        "recent_activity": activity[:12],
    }


def _apply_dark_layout(fig: go.Figure, height: int = 290) -> go.Figure:
    """Apply consistent Smart AI Assistant dark styling to Plotly figures."""
    fig.update_layout(
        height=height,
        margin=dict(l=18, r=18, t=28, b=24),
        paper_bgcolor="#121317",
        plot_bgcolor="#121317",
        font=dict(family="Inter, -apple-system, sans-serif", size=12, color="#8A8E9B"),
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=-0.22, xanchor="center", x=0.5, font=dict(color="#8A8E9B")),
    )
    fig.update_xaxes(gridcolor="#22242C", linecolor="#22242C", zerolinecolor="#22242C")
    fig.update_yaxes(gridcolor="#22242C", linecolor="#22242C", zerolinecolor="#22242C")
    return fig


def render_analytics_page() -> None:
    """Render the orange-accented Analytics dashboard from real stored data."""
    accent = PAGES["Analytics"]["accent"]
    conversations = ConversationMemory().load_all()
    tasks = TaskRepository().load_all()
    activity = load_activity()
    data = compute_analytics(conversations, tasks, activity)

    # Top KPI row
    k1, k2, k3, k4, k5 = st.columns(5)
    kpis = [
        ("Conversations", data["total_conversations"], "Saved threads"),
        ("Total Messages", data["total_messages"], "User + assistant"),
        ("Total Tasks", data["total_tasks"], "All statuses"),
        ("Completed Tasks", data["completed_tasks"], "Finished items"),
        ("Completion Rate", f"{data['completion_pct']}%", "Actual ratio"),
    ]
    for col, (label, value, foot) in zip((k1, k2, k3, k4, k5), kpis):
        with col:
            st.markdown(
                f"""
                <div class="sai-metric-card">
                    <div class="sai-metric-label">{escape_html(label)}</div>
                    <div class="sai-metric-value">{escape_html(str(value))}</div>
                    <div class="sai-metric-foot">{escape_html(foot)}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown("<div style='height:1.1rem;'></div>", unsafe_allow_html=True)

    # Global empty state if literally zero stored data exists
    if data["total_conversations"] == 0 and data["total_tasks"] == 0 and not data["recent_activity"]:
        st.markdown(
            """
            <div class="sai-empty">
                <div class="sai-empty-title">No workspace data yet</div>
                <div class="sai-empty-desc">
                    Analytics never uses fake or placeholder statistics. Start a conversation in <strong>Chat Home</strong>, create a task in <strong>Task Manager</strong>, or run the <strong>Text Summarizer</strong> to populate live charts here.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    # Real-data Quick Insights strip + JSON snapshot export
    exp_l, exp_r = st.columns([0.78, 0.22], vertical_alignment="center")
    with exp_l:
        st.caption("Computed live from local JSON records — zero simulated statistics.")
    with exp_r:
        st.download_button(
            "Export snapshot",
            data=json.dumps(data, indent=2),
            file_name="analytics_snapshot.json",
            mime="application/json",
            width="stretch",
        )

    avg_msgs = round(int(data["total_messages"]) / int(data["total_conversations"]), 1) if int(data["total_conversations"]) else 0.0
    open_high = sum(1 for t in tasks if t.get("priority") == "High" and t.get("status") != "Completed")
    timeline_list: List[Dict[str, object]] = data["timeline"]  # type: ignore[assignment]
    peak_day = max(timeline_list, key=lambda d: int(d["events"]))["date"] if timeline_list else "—"
    st.markdown(
        f"""
        <div class="sai-insight-strip">
            <div class="sai-insight-item">
                <span class="sai-insight-k">Avg messages / chat</span>
                <span class="sai-insight-v">{avg_msgs}</span>
            </div>
            <div class="sai-insight-item">
                <span class="sai-insight-k">Open high-priority tasks</span>
                <span class="sai-insight-v">{open_high}</span>
            </div>
            <div class="sai-insight-item">
                <span class="sai-insight-k">Most active day</span>
                <span class="sai-insight-v">{escape_html(str(peak_day))}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Charts Row 1: Task Completion Overview + Task Priority Distribution
    ch1, ch2 = st.columns(2)
    with ch1:
        with st.container(border=True):
            st.markdown('<div class="sai-card-title">Task Completion Overview</div>', unsafe_allow_html=True)
            if data["total_tasks"] == 0:
                st.markdown(
                    '<div style="padding:3rem 1rem; text-align:center; color:#8A8E9B; font-size:0.83rem;">Create tasks in Task Manager to view status distribution.</div>',
                    unsafe_allow_html=True,
                )
            else:
                sc: Dict[str, int] = data["status_counts"]  # type: ignore[assignment]
                labels = list(sc.keys())
                values = [sc[k] for k in labels]
                colors = [STATUS_COLORS.get(k, accent) for k in labels]
                fig = go.Figure(
                    data=[
                        go.Pie(
                            labels=labels,
                            values=values,
                            hole=0.64,
                            marker=dict(colors=colors, line=dict(color="#121317", width=2)),
                            textinfo="value",
                            textfont=dict(color="#F4F4F5", size=12),
                            hovertemplate="<b>%{label}</b><br>%{value} task(s) (%{percent})<extra></extra>",
                        )
                    ]
                )
                fig.add_annotation(
                    text=f"<b>{data['completion_pct']}%</b><br>Done",
                    x=0.5,
                    y=0.5,
                    showarrow=False,
                    font=dict(size=14, color="#F4F4F5"),
                )
                _apply_dark_layout(fig, height=280)
                st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

    with ch2:
        with st.container(border=True):
            st.markdown('<div class="sai-card-title">Task Priority Distribution</div>', unsafe_allow_html=True)
            if data["total_tasks"] == 0:
                st.markdown(
                    '<div style="padding:3rem 1rem; text-align:center; color:#8A8E9B; font-size:0.83rem;">Add tasks with priorities to inspect workload balance.</div>',
                    unsafe_allow_html=True,
                )
            else:
                pc: Dict[str, int] = data["priority_counts"]  # type: ignore[assignment]
                p_labels = list(pc.keys())
                p_values = [pc[k] for k in p_labels]
                p_colors = [PRIORITY_COLORS.get(k, accent) for k in p_labels]
                fig2 = go.Figure(
                    data=[
                        go.Bar(
                            x=p_labels,
                            y=p_values,
                            marker=dict(color=p_colors, cornerradius=6),
                            text=p_values,
                            textposition="outside",
                            textfont=dict(color="#F4F4F5"),
                            hovertemplate="<b>%{x} Priority</b><br>%{y} task(s)<extra></extra>",
                        )
                    ]
                )
                fig2.update_layout(showlegend=False)
                fig2.update_yaxes(dtick=1, title=None)
                _apply_dark_layout(fig2, height=280)
                st.plotly_chart(fig2, width="stretch", config={"displayModeBar": False})

    # Row 2: Activity Over Time + Recent Activity Feed
    st.markdown("<div style='height:0.5rem;'></div>", unsafe_allow_html=True)
    bottom1, bottom2 = st.columns([0.58, 0.42])
    with bottom1:
        with st.container(border=True):
            st.markdown('<div class="sai-card-title">Activity Over Time</div>', unsafe_allow_html=True)
            timeline: List[Dict[str, object]] = data["timeline"]  # type: ignore[assignment]
            if len(timeline) < 1:
                st.markdown(
                    '<div style="padding:2.5rem 1rem; text-align:center; color:#8A8E9B; font-size:0.83rem;">Not enough timestamped activity yet.</div>',
                    unsafe_allow_html=True,
                )
            else:
                dates = [str(pt["date"]) for pt in timeline]
                counts = [int(pt["events"]) for pt in timeline]
                fig3 = go.Figure()
                if len(timeline) >= 2:
                    fig3.add_trace(
                        go.Scatter(
                            x=dates,
                            y=counts,
                            mode="lines+markers",
                            line=dict(color=accent, width=2.5),
                            marker=dict(color=accent, size=7),
                            fill="tozeroy",
                            fillcolor="rgba(229, 138, 85, 0.14)",
                            name="Events",
                            hovertemplate="<b>%{x}</b><br>%{y} event(s)<extra></extra>",
                        )
                    )
                else:
                    fig3.add_trace(
                        go.Bar(
                            x=dates,
                            y=counts,
                            marker=dict(color=accent, cornerradius=6),
                            name="Events",
                            hovertemplate="<b>%{x}</b><br>%{y} event(s)<extra></extra>",
                        )
                    )
                fig3.update_layout(showlegend=False)
                fig3.update_yaxes(dtick=1, rangemode="tozero")
                _apply_dark_layout(fig3, height=260)
                st.plotly_chart(fig3, width="stretch", config={"displayModeBar": False})

    with bottom2:
        with st.container(border=True):
            st.markdown('<div class="sai-card-title" style="margin-bottom:0.55rem;">Recent Activity</div>', unsafe_allow_html=True)
            recent: List[Dict[str, str]] = data["recent_activity"]  # type: ignore[assignment]
            if not recent:
                st.markdown(
                    '<div style="padding:2rem 0.5rem; text-align:center; color:#8A8E9B; font-size:0.82rem;">No activity log entries recorded yet.</div>',
                    unsafe_allow_html=True,
                )
            else:
                rows_html = []
                for ev in recent[:8]:
                    rows_html.append(
                        f"""
                        <div class="sai-activity-row">
                            <div style="min-width:0;">
                                <div class="sai-activity-label">{escape_html(ev.get("label", ""))}</div>
                                <div style="font-size:0.71rem; color:#8A8E9B;">{escape_html(ev.get("module", ""))}</div>
                            </div>
                            <div class="sai-activity-meta">{escape_html(format_timestamp(ev.get("timestamp", "")))}</div>
                        </div>
                        """
                    )
                st.markdown("".join(rows_html), unsafe_allow_html=True)
