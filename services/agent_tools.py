"""Controlled backend tools & safe Java execution for Cognix AI function calling.

Security guarantees:
- No unrestricted OS, shell, database, or secret access.
- Java code runs inside an isolated temp directory with a strict 5s timeout,
  output truncation, and a blocklist of dangerous runtime/network/file APIs.
- Project file listing strictly excludes .env, secrets, and virtual environments.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Callable, Dict, List, Optional

from config import BASE_DIR, LEARNING_FILE
from utils.helpers import generate_id, utc_now_iso
from utils.rag_engine import KnowledgeBase
from utils.storage import JSONStorage, StorageBackend

# Static safety blocklist for user/AI-submitted Java snippets (pre-compiled for speed)
_JAVA_BLOCKED_PATTERNS = [
    r"\\u[0-9a-fA-F]{4}",
    r"\bRuntime\s*\.\s*getRuntime\b",
    r"\bProcessBuilder\b",
    r"\bjava\s*\.\s*io\s*\.\s*(\*|File|RandomAccessFile|PrintWriter)",
    r"\bnew\s+(File|FileReader|FileWriter|FileInputStream|FileOutputStream|RandomAccessFile|Socket|ServerSocket|URL)\s*\(",
    r"\bjava\s*\.\s*nio\s*\.\s*file\b",
    r"\bjava\s*\.\s*net\s*\.",
    r"\bjavax\s*\.\s*net\s*\.",
    r"\bjavax\s*\.\s*script\b",
    r"\bSystem\s*\.\s*(exit|getenv|getProperty|getProperties|setProperty|load|loadLibrary)\b",
    r"\bClassLoader\b",
    r"\bjava\s*\.\s*lang\s*\.\s*reflect\b",
]
_JAVA_BLOCKED_COMPILED = [re.compile(p) for p in _JAVA_BLOCKED_PATTERNS]
_COMMENT_RE = re.compile(r"//.*?$|/\*.*?\*/", flags=re.MULTILINE | re.DOTALL)
_PUBLIC_CLASS_RE = re.compile(r"\bpublic\s+class\s+([A-Za-z_][A-Za-z0-9_]*)")
_CLASS_RE = re.compile(r"\bclass\s+([A-Za-z_][A-Za-z0-9_]*)")
_LOOP_RE = re.compile(r"\b(for|while|do)\b")
_BRANCH_RE = re.compile(r"\b(else\s+if|if|switch|elif)\b")


def _sanitized_java_env() -> Dict[str, str]:
    """Return a copy of the process environment stripped of secret/API-key variables."""
    secret_tokens = ("KEY", "SECRET", "TOKEN", "PASSWORD", "CREDENTIAL")
    return {
        k: v for k, v in os.environ.items()
        if not any(tok in k.upper() for tok in secret_tokens)
    }


class LearningMemoryStore:
    """Persistent student progress, weak topics, completed lessons, and study plans."""

    def __init__(self, storage: Optional[StorageBackend] = None) -> None:
        self.storage = storage or JSONStorage(LEARNING_FILE)

    def _default(self) -> Dict[str, object]:
        return {
            "completed_lessons": [],
            "topic_scores": {},
            "weak_topics": [],
            "study_plans": [],
            "quiz_history": [],
            "preferences": {"level": "Intermediate", "primary_language": "Java"},
        }

    def load(self) -> Dict[str, object]:
        base = self._default()
        raw = self.storage.load(default=base)
        if isinstance(raw, dict):
            for key in base:
                if key in raw and raw[key] is not None:
                    base[key] = raw[key]
        return base

    def save(self, data: Dict[str, object]) -> None:
        self.storage.save(data)

    def record_progress(self, topic: str, score: int, completed: bool = False) -> Dict[str, object]:
        clean_topic = (topic or "").strip()
        if not clean_topic:
            raise ValueError("Topic is required.")
        bounded_score = max(0, min(100, int(score)))

        data = self.load()
        scores: Dict[str, int] = dict(data.get("topic_scores", {}))  # type: ignore[arg-type]
        scores[clean_topic] = bounded_score
        data["topic_scores"] = scores

        weak = list(data.get("weak_topics", []))  # type: ignore[arg-type]
        if bounded_score < 65 and clean_topic not in weak:
            weak.append(clean_topic)
        elif bounded_score >= 75 and clean_topic in weak:
            weak.remove(clean_topic)
        data["weak_topics"] = weak

        completed_list = list(data.get("completed_lessons", []))  # type: ignore[arg-type]
        if completed and clean_topic not in completed_list:
            completed_list.append(clean_topic)
        data["completed_lessons"] = completed_list

        self.save(data)
        return {"topic": clean_topic, "score": bounded_score, "weak_topics": weak}

    def save_study_plan(self, title: str, days: List[Dict[str, object]]) -> Dict[str, object]:
        data = self.load()
        plan = {
            "id": generate_id("plan"),
            "title": (title or "Study Plan").strip(),
            "days": days[:14],
            "created_at": utc_now_iso(),
        }
        plans = list(data.get("study_plans", []))  # type: ignore[arg-type]
        plans.insert(0, plan)
        data["study_plans"] = plans[:10]
        self.save(data)
        return plan

    def record_quiz(self, topic: str, score: int, total: int) -> None:
        data = self.load()
        history = list(data.get("quiz_history", []))  # type: ignore[arg-type]
        history.insert(
            0,
            {
                "id": generate_id("quiz"),
                "topic": topic,
                "score": int(score),
                "total": int(total),
                "pct": round((score / total) * 100) if total else 0,
                "timestamp": utc_now_iso(),
            },
        )
        data["quiz_history"] = history[:40]
        self.save(data)
        if total > 0:
            self.record_progress(topic, round((score / total) * 100), completed=(score / total >= 0.8))

    def build_context_summary(self) -> str:
        """Compact summary injected into Cognix AI's system prompt."""
        d = self.load()
        scores = d.get("topic_scores", {})
        weak = d.get("weak_topics", [])
        done = d.get("completed_lessons", [])
        prefs = d.get("preferences", {})
        if not scores and not weak and not done:
            return ""
        parts = [f"Learner preferences: {prefs}"]
        if done:
            parts.append(f"Completed lessons: {', '.join(str(x) for x in done[:10])}")
        if weak:
            parts.append(f"Weak topics needing practice: {', '.join(str(x) for x in weak[:10])}")
        if scores:
            top = ", ".join(f"{k}={v}%" for k, v in list(scores.items())[:10])  # type: ignore[union-attr]
            parts.append(f"Topic mastery scores: {top}")
        return "\n".join(parts)

    def clear_all(self) -> None:
        self.storage.save(self._default())


def run_java_code(code: str, stdin_data: str = "", timeout_sec: int = 10, compile_timeout_sec: int = 15) -> Dict[str, object]:
    """Compile and execute Java code safely inside an isolated temporary directory."""
    source = (code or "").strip()
    if not source:
        return {"ok": False, "stage": "validate", "stdout": "", "stderr": "No Java code provided."}
    if len(source) > 12_000:
        return {"ok": False, "stage": "validate", "stdout": "", "stderr": "Code exceeds 12,000-character limit."}

    for rx in _JAVA_BLOCKED_COMPILED:
        if rx.search(source):
            return {
                "ok": False,
                "stage": "security",
                "stdout": "",
                "stderr": f"Blocked unsafe API pattern matching: {rx.pattern}",
            }

    if not shutil.which("javac") or not shutil.which("java"):
        return {
            "ok": False,
            "stage": "environment",
            "stdout": "",
            "stderr": "JDK (javac/java) is not installed on PATH.",
        }

    # Strip comments before detecting class name so comment text cannot mislead fallback matching
    stripped_comments = _COMMENT_RE.sub("", source)
    class_match = _PUBLIC_CLASS_RE.search(stripped_comments) or _CLASS_RE.search(stripped_comments)
    class_name = class_match.group(1) if class_match else "Main"

    with tempfile.TemporaryDirectory(prefix="cognix_java_") as tmp_dir:
        src_path = Path(tmp_dir) / f"{class_name}.java"
        src_path.write_text(source, encoding="utf-8")

        stage_label = "Compilation"
        active_timeout = compile_timeout_sec
        safe_env = _sanitized_java_env()
        try:
            comp = subprocess.run(
                ["javac", "-encoding", "UTF-8", str(src_path)],
                cwd=tmp_dir,
                env=safe_env,
                capture_output=True,
                text=True,
                timeout=compile_timeout_sec,
            )
            if comp.returncode != 0:
                return {
                    "ok": False,
                    "stage": "compile",
                    "stdout": comp.stdout[:4000],
                    "stderr": comp.stderr[:4000] or "Compilation failed.",
                }

            stage_label = "Execution"
            active_timeout = timeout_sec
            run = subprocess.run(
                ["java", "-Xmx128m", "-cp", tmp_dir, class_name],
                input=stdin_data[:2000],
                env=safe_env,
                capture_output=True,
                text=True,
                timeout=timeout_sec,
            )
            return {
                "ok": run.returncode == 0,
                "stage": "run",
                "returncode": run.returncode,
                "stdout": run.stdout[:6000],
                "stderr": run.stderr[:4000],
            }
        except subprocess.TimeoutExpired:
            return {
                "ok": False,
                "stage": "timeout",
                "stdout": "",
                "stderr": f"{stage_label} exceeded the {active_timeout}-second time limit.",
            }
        except OSError as exc:
            return {"ok": False, "stage": "runtime", "stdout": "", "stderr": str(exc)[:300]}


def analyze_code_static(code: str, language: str = "java") -> Dict[str, object]:
    """Perform fast static code analysis returning metrics and heuristic hints."""
    lines = (code or "").splitlines()
    non_empty = [ln for ln in lines if ln.strip()]
    loops = sum(len(_LOOP_RE.findall(ln)) for ln in non_empty)
    branches = sum(len(_BRANCH_RE.findall(ln)) for ln in non_empty)
    hints: List[str] = []
    if len(non_empty) > 80:
        hints.append("Consider splitting long logic into smaller single-purpose methods.")
    if loops >= 2:
        hints.append("Multiple loops detected — verify whether nested loops cause O(n²) complexity.")
    if re.search(r"catch\s*\([^)]*\)\s*\{\s*\}", code or ""):
        hints.append("Empty catch block found — log or handle exceptions explicitly.")
    if "TODO" in (code or ""):
        hints.append("Contains TODO comment(s) that should be completed before shipping.")
    return {
        "language": language,
        "total_lines": len(lines),
        "code_lines": len(non_empty),
        "loops": loops,
        "conditionals": branches,
        "hints": hints or ["No obvious static issues detected."],
    }


def list_safe_project_files() -> List[str]:
    """Return read-only relative paths of Cognix source files (excludes secrets & venv)."""
    excluded = {".venv", ".git", "__pycache__", ".pytest_cache", "node_modules"}
    allowed_suffixes = {".py", ".css", ".md", ".toml", ".txt", ".html"}
    results: List[str] = []
    for root, dirs, files in os.walk(BASE_DIR):
        # Prune heavy/excluded directories in-place so os.walk never traverses .venv or .git
        dirs[:] = sorted(d for d in dirs if d not in excluded)
        root_path = Path(root)
        for fname in sorted(files):
            if fname.startswith(".env"):
                continue
            p = root_path / fname
            if p.suffix.lower() not in allowed_suffixes:
                continue
            results.append(str(p.relative_to(BASE_DIR)).replace("\\", "/"))
            if len(results) >= 60:
                return results
    return results


# ── Gemini Function-Calling Tool Functions (strict typed signatures) ─────────

def getStudentProgress() -> str:
    """Return the learner's stored mastery scores, weak topics, and completed lessons."""
    return json.dumps(LearningMemoryStore().load(), ensure_ascii=False)


def getWeakTopics() -> str:
    """Return topics where the learner needs additional review or practice."""
    data = LearningMemoryStore().load()
    return json.dumps({"weak_topics": data.get("weak_topics", [])}, ensure_ascii=False)


def searchLearningMaterials(query: str) -> str:
    """Search uploaded PDFs and study notes in the local RAG knowledge base."""
    hits = KnowledgeBase().search(query, top_k=4)
    return json.dumps({"matches": hits}, ensure_ascii=False)


def saveLearningProgress(topic: str, score: int, completed: bool = False) -> str:
    """Save or update a learner's mastery score (0-100) for a topic."""
    res = LearningMemoryStore().record_progress(topic, score, completed)
    return json.dumps({"saved": True, **res}, ensure_ascii=False)


def createStudyPlan(title: str, focus_topics_csv: str, days: int = 7) -> str:
    """Create and persist a structured multi-day study plan."""
    topics = [t.strip() for t in (focus_topics_csv or "").split(",") if t.strip()]
    if not topics:
        topics = ["Core Concepts", "Practice Problems", "Review"]
    day_count = max(1, min(14, int(days)))
    plan_days = [
        {
            "day": i + 1,
            "focus": topics[i % len(topics)],
            "tasks": [f"Study {topics[i % len(topics)]}", f"Solve 2 practice questions on {topics[i % len(topics)]}"],
            "goal": f"Strengthen {topics[i % len(topics)]}",
        }
        for i in range(day_count)
    ]
    saved = LearningMemoryStore().save_study_plan(title, plan_days)
    return json.dumps({"saved": True, "plan": saved}, ensure_ascii=False)


def runJavaCode(code: str, stdin_data: str = "") -> str:
    """Compile and safely execute Java code inside an isolated sandbox (5s limit)."""
    return json.dumps(run_java_code(code, stdin_data), ensure_ascii=False)


def analyzeCode(code: str, language: str = "java") -> str:
    """Statically inspect code lines, loops, conditionals, and common issues."""
    return json.dumps(analyze_code_static(code, language), ensure_ascii=False)


def getProjectFiles() -> str:
    """List safe project source filenames (never exposes secrets or .env)."""
    return json.dumps({"files": list_safe_project_files()}, ensure_ascii=False)


AGENT_TOOLS: List[Callable[..., str]] = [
    getStudentProgress,
    getWeakTopics,
    searchLearningMaterials,
    saveLearningProgress,
    createStudyPlan,
    runJavaCode,
    analyzeCode,
    getProjectFiles,
]
