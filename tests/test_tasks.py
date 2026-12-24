"""Tests for TaskRepository CRUD, filtering, sorting, and KPI summaries."""

from __future__ import annotations

from pathlib import Path

import pytest

from modules.task_manager import TaskRepository
from utils.storage import JSONStorage


def test_task_crud_and_persistence(tmp_path: Path) -> None:
    repo = TaskRepository(storage=JSONStorage(tmp_path / "tasks.json"))
    created = repo.add_task(
        title="Build README",
        description="Write installation and architecture docs",
        priority="High",
        status="Pending",
        due_date="2026-12-30",
    )
    tid = str(created["id"])

    tasks = repo.load_all()
    assert len(tasks) == 1
    assert tasks[0]["title"] == "Build README"

    updated = repo.update_task(
        task_id=tid,
        title="Build polished README",
        description="Include screenshots placeholder",
        priority="Medium",
        status="In Progress",
        due_date="2026-12-29",
    )
    assert updated is not None
    assert updated["status"] == "In Progress"
    assert updated["priority"] == "Medium"

    toggled = repo.toggle_complete(tid)
    assert toggled is not None
    assert toggled["status"] == "Completed"
    assert toggled["completed_at"] != ""

    reopened = repo.toggle_complete(tid)
    assert reopened is not None
    assert reopened["status"] == "Pending"
    assert reopened["completed_at"] == ""

    assert repo.delete_task(tid) is True
    assert repo.load_all() == []


def test_task_validation_rejects_empty_title(tmp_path: Path) -> None:
    repo = TaskRepository(storage=JSONStorage(tmp_path / "tasks.json"))
    with pytest.raises(ValueError, match="title"):
        repo.add_task(title="   ", priority="High", status="Pending")


def test_task_filtering_and_summary(tmp_path: Path) -> None:
    repo = TaskRepository(storage=JSONStorage(tmp_path / "tasks.json"))
    repo.add_task("API integration", "Connect Gemini", priority="High", status="Pending", due_date="2026-12-25")
    repo.add_task("Write tests", "Add pytest suite", priority="Low", status="Completed", due_date="2026-12-24")
    repo.add_task("Polish CSS", "Check dark contrast", priority="High", status="In Progress", due_date="2026-12-26")

    all_tasks = repo.load_all()
    summary = repo.summarize(all_tasks)
    assert summary == {"total": 3, "completed": 1, "pending": 2, "high_priority": 2}

    high_only = repo.filter_tasks(all_tasks, priority_filter="High")
    assert len(high_only) == 2

    search_hit = repo.filter_tasks(all_tasks, search_query="gemini")
    assert len(search_hit) == 1
    assert search_hit[0]["title"] == "API integration"

    sorted_due = repo.filter_tasks(all_tasks, sort_by="Due Date")
    assert sorted_due[0]["title"] == "Write tests"
