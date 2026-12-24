"""Unit tests for Cognix AI tools: RAG engine, learning memory, Java sandbox, and security."""

from __future__ import annotations

from pathlib import Path

from modules.chat import _resolve_slash_command
from services.agent_tools import (
    LearningMemoryStore,
    analyze_code_static,
    list_safe_project_files,
    run_java_code,
)
from utils.rag_engine import KnowledgeBase
from utils.storage import JSONStorage


def test_learning_memory_tracks_weak_and_completed(tmp_path: Path) -> None:
    store = LearningMemoryStore(storage=JSONStorage(tmp_path / "learning.json"))
    store.record_progress("Recursion", 45)
    store.record_progress("Arrays", 90, completed=True)
    data = store.load()
    assert "Recursion" in data["weak_topics"]  # type: ignore[operator]
    assert "Arrays" in data["completed_lessons"]  # type: ignore[operator]
    ctx = store.build_context_summary()
    assert "Recursion" in ctx and "Arrays" in ctx


def test_rag_knowledge_base_ingest_and_search(tmp_path: Path) -> None:
    kb = KnowledgeBase(storage=JSONStorage(tmp_path / "knowledge.json"))
    kb.ingest_file(
        "java_oop.txt",
        b"Polymorphism allows objects of different classes to be treated as instances of a common superclass. Encapsulation hides internal state.",
    )
    hits = kb.search("polymorphism superclass", top_k=2)
    assert len(hits) >= 1
    assert hits[0]["source"] == "java_oop.txt"
    assert hits[0]["page"] == 1


def test_java_sandbox_executes_and_blocks_unsafe_apis() -> None:
    blocked = run_java_code('public class Main { public static void main(String[] a){ Runtime.getRuntime().exec("calc"); } }')
    assert blocked["ok"] is False
    assert blocked["stage"] == "security"

    safe = run_java_code('public class Main { public static void main(String[] a){ System.out.println(21 * 2); } }')
    assert safe["ok"] is True, safe
    assert "42" in str(safe["stdout"])


def test_static_code_analyzer_and_safe_file_list() -> None:
    report = analyze_code_static("for(int i=0;i<n;i++){ for(int j=0;j<n;j++){} }", "java")
    assert report["loops"] == 2
    assert any("nested loops" in h for h in report["hints"])  # type: ignore[union-attr]
    files = list_safe_project_files()
    assert "app.py" in files
    assert not any(f.endswith(".env") for f in files)


def test_java_sandbox_blocks_evasions_and_reports_compile_timeout(monkeypatch) -> None:
    import subprocess
    from services.agent_tools import _sanitized_java_env

    evasions = [
        'public class Main { public static void main(String[] a){ Runtime . getRuntime().exec("x"); } }',
        'import java.io.*; public class Main { public static void main(String[] a){ new File(".env"); } }',
        r'public class Main { public static void main(String[] a){ \u0052untime.getRuntime(); } }',
        'public class Main { public static void main(String[] a){ System.getenv(); } }',
        'public class Main { public static void main(String[] a){ System.getProperty("user.home"); } }',
    ]
    for snippet in evasions:
        res = run_java_code(snippet)
        assert res["ok"] is False and res["stage"] == "security", (snippet, res)

    # Ensure API keys are stripped from the Java subprocess environment
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaFakeSecretKeyForTestingOnly123456")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-FakeSecretKeyForTestingOnly123456")
    sanitized = _sanitized_java_env()
    assert "GEMINI_API_KEY" not in sanitized
    assert "OPENAI_API_KEY" not in sanitized

    # Ensure compile timeout reports compile_timeout_sec accurately
    def fake_compile_timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd=args[0], timeout=kwargs["timeout"])

    monkeypatch.setattr(subprocess, "run", fake_compile_timeout)
    res_to = run_java_code(
        "public class Main { public static void main(String[] a){ System.out.println(1); } }",
        timeout_sec=5,
        compile_timeout_sec=12,
    )
    assert res_to["ok"] is False and res_to["stage"] == "timeout"
    assert "Compilation exceeded the 12-second" in str(res_to["stderr"])


def test_extract_json_object_and_no_duplicate_base_tool_method() -> None:
    from services.llm_service import BaseLLMProvider, _extract_json_object

    assert not hasattr(BaseLLMProvider, "generate_with_tools")
    parsed = _extract_json_object('Sure! Here is the result: {"topic": "OOP", "count": 2} Enjoy.')
    assert parsed == {"topic": "OOP", "count": 2}


def test_cognix_slash_commands_map_to_modes() -> None:
    exp, mode = _resolve_slash_command("/java binary search", "Tutor Mode")
    assert mode == "Developer Mode" and "binary search" in exp
    exp2, mode2 = _resolve_slash_command("/exam ACID properties", "Developer Mode")
    assert mode2 == "Exam Mode" and "ACID properties" in exp2
    exp3, mode3 = _resolve_slash_command("/interview SQL joins", "Tutor Mode")
    assert mode3 == "Interview Mode" and "SQL joins" in exp3
