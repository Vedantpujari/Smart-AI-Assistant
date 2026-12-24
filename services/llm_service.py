"""Provider-agnostic LLM service supporting Google Gemini and OpenAI.

Features:
- Clean abstract base class for adding future providers cleanly.
- Never hardcodes or leaks API keys in errors, UI, or logs.
- Honest, clearly labeled Demo Mode fallback when no API key is configured.
- Structured summarization parser with safe fallback.
"""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Dict, List, Optional

from config import PROVIDERS, get_api_key
from services.ai_prompts import (
    build_quiz_prompt,
    build_study_plan_prompt,
    build_summarizer_prompt,
)
from utils.validators import mask_secrets


class LLMServiceError(RuntimeError):
    """Raised when an AI provider call fails safely without exposing secrets."""


@dataclass(frozen=True)
class LLMResponse:
    """Normalized response returned by every AI provider (and Demo Mode)."""

    content: str
    provider: str
    model: str
    is_demo: bool = False


class BaseLLMProvider(ABC):
    """Interface implemented by all LLM provider adapters."""

    name: str

    @abstractmethod
    def generate(
        self,
        messages: List[Dict[str, str]],
        system_prompt: str,
        model: str,
        temperature: float = 0.7,
    ) -> str:
        """Generate an assistant response for a list of role/content messages."""

    def generate_stream(
        self,
        messages: List[Dict[str, str]],
        system_prompt: str,
        model: str,
        temperature: float = 0.7,
    ):
        """Yield response text chunks as they arrive (falls back to single chunk)."""
        yield self.generate(messages, system_prompt, model, temperature)


# Reuse SDK client instances per API key to preserve HTTP keep-alive pools
# and cut per-request latency (keys are never logged or returned).
_CLIENT_CACHE: Dict[tuple[str, str], object] = {}


def _get_gemini_client(api_key: str) -> object:
    from google import genai
    cache_key = ("gemini", api_key)
    client = _CLIENT_CACHE.get(cache_key)
    if client is None:
        client = genai.Client(api_key=api_key)
        _CLIENT_CACHE[cache_key] = client
    return client


def _get_openai_client(api_key: str) -> object:
    from openai import OpenAI
    cache_key = ("openai", api_key)
    client = _CLIENT_CACHE.get(cache_key)
    if client is None:
        client = OpenAI(api_key=api_key, timeout=45.0)
        _CLIENT_CACHE[cache_key] = client
    return client


class GeminiProvider(BaseLLMProvider):
    """Google Gemini adapter using the official ``google-genai`` SDK."""

    name = "gemini"

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    def generate(
        self,
        messages: List[Dict[str, str]],
        system_prompt: str,
        model: str,
        temperature: float = 0.7,
    ) -> str:
        try:
            from google.genai import types
        except ImportError as exc:
            raise LLMServiceError(
                "The 'google-genai' package is not installed. Run: pip install google-genai"
            ) from exc

        try:
            client = _get_gemini_client(self._api_key)  # type: ignore[assignment]
            contents = []
            for msg in messages:
                role = "model" if msg.get("role") == "assistant" else "user"
                text = (msg.get("content") or "").strip()
                if text:
                    contents.append(
                        types.Content(role=role, parts=[types.Part.from_text(text=text)])
                    )
            if not contents:
                raise LLMServiceError("Cannot send an empty conversation to Gemini.")

            config = types.GenerateContentConfig(
                system_instruction=system_prompt or None,
                temperature=float(temperature),
            )
            response = client.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
            text = getattr(response, "text", None) or ""
            if not text.strip():
                raise LLMServiceError("Gemini returned an empty response. Try rephrasing your prompt.")
            return text.strip()
        except LLMServiceError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise LLMServiceError(_friendly_provider_error("Gemini", exc)) from exc

    def generate_with_tools(
        self,
        messages: List[Dict[str, str]],
        system_prompt: str,
        model: str,
        temperature: float = 0.6,
        max_rounds: int = 4,
    ) -> tuple[str, List[Dict[str, str]]]:
        """Run a controlled Gemini function-calling agent loop returning (text, tool_trace)."""
        from services.agent_tools import AGENT_TOOLS

        try:
            from google.genai import types
        except ImportError as exc:
            raise LLMServiceError(
                "The 'google-genai' package is not installed. Run: pip install google-genai"
            ) from exc

        tool_map = {fn.__name__: fn for fn in AGENT_TOOLS}
        trace: List[Dict[str, str]] = []

        try:
            client = _get_gemini_client(self._api_key)  # type: ignore[assignment]
            contents = []
            for msg in messages:
                role = "model" if msg.get("role") == "assistant" else "user"
                text = (msg.get("content") or "").strip()
                if text:
                    contents.append(types.Content(role=role, parts=[types.Part.from_text(text=text)]))
            if not contents:
                raise LLMServiceError("Cannot send an empty conversation to Gemini.")

            config = types.GenerateContentConfig(
                system_instruction=system_prompt or None,
                temperature=float(temperature),
                tools=AGENT_TOOLS,
                automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            )

            for _ in range(max_rounds):
                response = client.models.generate_content(model=model, contents=contents, config=config)
                calls = getattr(response, "function_calls", None) or []
                if not calls:
                    final_text = (getattr(response, "text", None) or "").strip()
                    if not final_text:
                        raise LLMServiceError("Gemini returned an empty response after tool execution.")
                    return final_text, trace

                # Append model turn containing function calls
                if response.candidates and response.candidates[0].content:
                    contents.append(response.candidates[0].content)

                response_parts = []
                for call in calls:
                    fn_name = str(getattr(call, "name", ""))
                    fn_args = dict(getattr(call, "args", None) or {})
                    fn = tool_map.get(fn_name)
                    if fn is None:
                        result_str = json.dumps({"error": f"Tool '{fn_name}' is not allowed."})
                        status = "blocked"
                    else:
                        try:
                            result_str = str(fn(**fn_args))
                            status = "ok"
                        except Exception as tool_exc:  # noqa: BLE001
                            result_str = json.dumps({"error": mask_secrets(str(tool_exc))[:240]})
                            status = "error"
                    trace.append(
                        {
                            "tool": fn_name,
                            "args": json.dumps(fn_args)[:100],
                            "status": status,
                        }
                    )
                    response_parts.append(
                        types.Part.from_function_response(
                            name=fn_name,
                            response={"result": result_str},
                        )
                    )
                contents.append(types.Content(role="user", parts=response_parts))

            raise LLMServiceError("Agent reached maximum tool-calling steps without finishing.")
        except LLMServiceError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise LLMServiceError(_friendly_provider_error("Gemini", exc)) from exc

    def generate_stream(
        self,
        messages: List[Dict[str, str]],
        system_prompt: str,
        model: str,
        temperature: float = 0.7,
    ):
        try:
            from google.genai import types
        except ImportError as exc:
            raise LLMServiceError(
                "The 'google-genai' package is not installed. Run: pip install google-genai"
            ) from exc

        try:
            client = _get_gemini_client(self._api_key)  # type: ignore[assignment]
            contents = []
            for msg in messages:
                role = "model" if msg.get("role") == "assistant" else "user"
                text = (msg.get("content") or "").strip()
                if text:
                    contents.append(
                        types.Content(role=role, parts=[types.Part.from_text(text=text)])
                    )
            if not contents:
                raise LLMServiceError("Cannot send an empty conversation to Gemini.")

            config = types.GenerateContentConfig(
                system_instruction=system_prompt or None,
                temperature=float(temperature),
            )
            emitted = False
            for chunk in client.models.generate_content_stream(
                model=model,
                contents=contents,
                config=config,
            ):
                piece = getattr(chunk, "text", None) or ""
                if piece:
                    emitted = True
                    yield piece
            if not emitted:
                raise LLMServiceError("Gemini returned an empty response. Try rephrasing your prompt.")
        except LLMServiceError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise LLMServiceError(_friendly_provider_error("Gemini", exc)) from exc


class OpenAIProvider(BaseLLMProvider):
    """OpenAI adapter using the official ``openai`` SDK."""

    name = "openai"

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    def generate(
        self,
        messages: List[Dict[str, str]],
        system_prompt: str,
        model: str,
        temperature: float = 0.7,
    ) -> str:
        try:
            client = _get_openai_client(self._api_key)  # type: ignore[assignment]
            payload: List[Dict[str, str]] = []
            if system_prompt:
                payload.append({"role": "system", "content": system_prompt})
            for msg in messages:
                role = msg.get("role", "user")
                if role not in {"user", "assistant", "system"}:
                    role = "user"
                content = (msg.get("content") or "").strip()
                if content:
                    payload.append({"role": role, "content": content})

            response = client.chat.completions.create(
                model=model,
                messages=payload,
                temperature=float(temperature),
            )
            text = (response.choices[0].message.content or "").strip()
            if not text:
                raise LLMServiceError("OpenAI returned an empty response. Try rephrasing your prompt.")
            return text
        except LLMServiceError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise LLMServiceError(_friendly_provider_error("OpenAI", exc)) from exc


def _friendly_provider_error(provider_label: str, exc: Exception) -> str:
    """Translate raw SDK exceptions into safe, actionable user messages."""
    raw = mask_secrets(str(exc))
    lower = raw.lower()
    if any(tok in lower for tok in ["401", "unauthenticated", "api key not valid", "invalid_api_key"]):
        return f"{provider_label} rejected the configured API key. Verify the key in your .env file."
    if any(tok in lower for tok in ["429", "rate limit", "quota", "resource_exhausted"]):
        return f"{provider_label} rate limit or quota reached. Please wait briefly and try again."
    if any(tok in lower for tok in ["timeout", "timed out", "connection", "network"]):
        return f"Could not reach {provider_label}. Check your internet connection and try again."
    if "not found" in lower and "model" in lower:
        return f"The selected {provider_label} model is unavailable. Choose another model in Settings."
    return f"{provider_label} request failed: {raw[:240]}"


def _build_demo_chat_response(
    messages: List[Dict[str, str]],
    assistant_mode: str,
) -> str:
    """Return a clearly labeled local demo reply when no API key is configured."""
    last_prompt = ""
    for msg in reversed(messages):
        if msg.get("role") == "user":
            last_prompt = (msg.get("content") or "").strip()
            break
    short_prompt = (last_prompt[:120] + "…") if len(last_prompt) > 120 else last_prompt
    return (
        f"> **Demo Mode** — No API key is configured, so this is a local placeholder preview "
        f"(not generated by a live AI model).\n\n"
        f"**Active mode:** `{assistant_mode}`  \n"
        f"**Received prompt:** {short_prompt or '_(empty)_'}\n\n"
        f"To enable real AI responses:\n"
        f"1. Copy `.env.example` to `.env` in the project root.\n"
        f"2. Add `GEMINI_API_KEY` (or `OPENAI_API_KEY` and switch provider in **Settings**).\n"
        f"3. Restart the app and verify connectivity with **Test Connection**."
    )


def _split_sentences(text: str) -> List[str]:
    """Split text into sentences for honest extractive Demo Mode summarization."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return []
    parts = re.split(r"(?<=[.!?])\s+", cleaned)
    return [p.strip() for p in parts if len(p.strip()) > 10]


def _extract_topics(text: str, limit: int = 4) -> List[str]:
    """Extract top recurring content words as fallback topics in Demo Mode."""
    stopwords = {
        "the", "and", "for", "that", "this", "with", "from", "your", "have", "are",
        "was", "were", "will", "would", "could", "should", "about", "into", "their",
        "they", "them", "been", "being", "also", "more", "than", "when", "what",
        "which", "while", "where", "there", "here", "such", "only", "over", "after",
        "before", "between", "through", "during", "using", "used", "very", "just",
        "can", "not", "but", "all", "any", "each", "other", "some", "most", "make",
    }
    words = re.findall(r"[A-Za-z][A-Za-z\-]{3,}", text.lower())
    counts: Dict[str, int] = {}
    for word in words:
        if word in stopwords:
            continue
        counts[word] = counts.get(word, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [word.replace("-", " ").title() for word, _ in ranked[:limit]] or ["General Text"]


def _build_demo_summary(text: str, summary_mode: str) -> Dict[str, object]:
    """Generate a transparent extractive Demo Mode summary (no fake AI claims)."""
    sentences = _split_sentences(text)
    if not sentences:
        sentences = [text.strip()[:260]]

    if summary_mode == "Short Summary":
        summary = " ".join(sentences[:2])
    elif summary_mode == "Detailed Summary":
        summary = " ".join(sentences[:5])
    elif summary_mode == "Bullet Point Summary":
        summary = "\n".join(f"- {s}" for s in sentences[:5])
    else:  # Key Takeaways
        summary = "\n".join(f"{idx}. {s}" for idx, s in enumerate(sentences[:4], start=1))

    important_points = sentences[:4]
    main_topics = _extract_topics(text, limit=4)
    return {
        "summary": summary,
        "important_points": important_points,
        "main_topics": main_topics,
        "is_demo": True,
    }


def _extract_json_object(raw_text: str) -> Dict[str, object]:
    """Parse a JSON object cleanly, tolerating markdown fences or surrounding prose."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL | re.IGNORECASE)
    candidates = [fence_match.group(1)] if fence_match else []
    candidates.append(cleaned)
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start != -1 and end > start:
        candidates.append(cleaned[start : end + 1])

    for candidate in candidates:
        try:
            obj = json.loads(candidate)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            continue
    raise LLMServiceError("AI returned malformed structured output. Please try again.")


def _parse_summary_json(raw_text: str) -> Dict[str, object]:
    """Parse structured JSON summary output, tolerating accidental code fences."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1)
    try:
        data = json.loads(cleaned)
        if isinstance(data, dict) and data.get("summary"):
            return {
                "summary": str(data.get("summary", "")).strip(),
                "important_points": [str(p).strip() for p in data.get("important_points", []) if str(p).strip()],
                "main_topics": [str(t).strip() for t in data.get("main_topics", []) if str(t).strip()],
                "is_demo": False,
            }
    except json.JSONDecodeError:
        pass
    # Safe fallback if model returned prose instead of strict JSON
    return {
        "summary": raw_text.strip(),
        "important_points": [],
        "main_topics": [],
        "is_demo": False,
    }


class LLMService:
    """High-level orchestration service for chat, summarization, and health checks."""

    def __init__(self, provider: str = "gemini", model: Optional[str] = None) -> None:
        self.provider = provider if provider in PROVIDERS else "gemini"
        default_model = str(PROVIDERS[self.provider]["default_model"])
        self.model = model or default_model

    def _get_adapter(self) -> Optional[BaseLLMProvider]:
        api_key = get_api_key(self.provider)
        if not api_key:
            return None
        if self.provider == "gemini":
            return GeminiProvider(api_key=api_key)
        if self.provider == "openai":
            return OpenAIProvider(api_key=api_key)
        return None

    def is_live_configured(self) -> bool:
        """Return True if an API key is configured for the active provider."""
        return bool(get_api_key(self.provider))

    def chat(
        self,
        messages: List[Dict[str, str]],
        system_prompt: str,
        assistant_mode: str = "General Assistant",
        temperature: float = 0.7,
    ) -> LLMResponse:
        """Generate a chat response using the live provider or honest Demo Mode."""
        adapter = self._get_adapter()
        if adapter is None:
            return LLMResponse(
                content=_build_demo_chat_response(messages, assistant_mode),
                provider="demo",
                model="local-demo",
                is_demo=True,
            )

        text = adapter.generate(
            messages=messages,
            system_prompt=system_prompt,
            model=self.model,
            temperature=temperature,
        )
        return LLMResponse(
            content=text,
            provider=self.provider,
            model=self.model,
            is_demo=False,
        )

    def chat_stream(
        self,
        messages: List[Dict[str, str]],
        system_prompt: str,
        assistant_mode: str = "General Assistant",
        temperature: float = 0.7,
    ):
        """Yield (chunk_text, is_demo) tuples so chat UI renders the first words immediately."""
        adapter = self._get_adapter()
        if adapter is None:
            yield _build_demo_chat_response(messages, assistant_mode), True
            return
        for chunk in adapter.generate_stream(
            messages=messages,
            system_prompt=system_prompt,
            model=self.model,
            temperature=temperature,
        ):
            yield chunk, False

    def run_agent(
        self,
        messages: List[Dict[str, str]],
        system_prompt: str,
        assistant_mode: str = "Developer Mode",
        temperature: float = 0.5,
    ) -> tuple[LLMResponse, List[Dict[str, str]]]:
        """Run Cognix AI with controlled Gemini function-calling tools."""
        adapter = self._get_adapter()
        if adapter is None:
            return (
                LLMResponse(
                    content=_build_demo_chat_response(messages, assistant_mode),
                    provider="demo",
                    model="local-demo",
                    is_demo=True,
                ),
                [],
            )
        if isinstance(adapter, GeminiProvider):
            text, trace = adapter.generate_with_tools(
                messages=messages,
                system_prompt=system_prompt,
                model=self.model,
                temperature=temperature,
            )
            return (
                LLMResponse(content=text, provider=self.provider, model=self.model, is_demo=False),
                trace,
            )
        # Fallback for OpenAI adapter (standard generation)
        text = adapter.generate(messages=messages, system_prompt=system_prompt, model=self.model, temperature=temperature)
        return LLMResponse(content=text, provider=self.provider, model=self.model, is_demo=False), []

    def generate_quiz(self, topic: str, question_type: str, difficulty: str, count: int) -> Dict[str, object]:
        """Generate structured interactive quiz questions using Gemini (or honest Demo notice)."""
        adapter = self._get_adapter()
        if adapter is None:
            return {
                "topic": topic,
                "is_demo": True,
                "questions": [
                    {
                        "question": f"[Demo Mode] Configure GEMINI_API_KEY in .env to generate live {difficulty} {question_type} questions on {topic}.",
                        "options": ["A) Add GEMINI_API_KEY", "B) Restart server", "C) Try again", "D) All of the above"],
                        "answer_index": 3,
                        "explanation": "Demo Mode never pretends to be a live AI-generated quiz.",
                    }
                ],
            }
        sys_p, usr_p = build_quiz_prompt(topic, question_type, difficulty, count)
        raw = adapter.generate([{"role": "user", "content": usr_p}], sys_p, self.model, temperature=0.4)
        parsed = _extract_json_object(raw)
        parsed["is_demo"] = False
        return parsed

    def generate_study_plan(
        self, goal: str, weak_topics: List[str], days: int, hours_per_day: float
    ) -> Dict[str, object]:
        """Generate a personalized structured multi-day study plan."""
        adapter = self._get_adapter()
        if adapter is None:
            return {
                "title": f"{goal} (Demo Plan)",
                "is_demo": True,
                "days": [
                    {"day": i + 1, "focus": weak_topics[i % len(weak_topics)] if weak_topics else goal, "tasks": [f"Review core concepts for day {i+1}", "Solve 2 practice problems"], "goal": "Build mastery"}
                    for i in range(max(1, min(7, days)))
                ],
            }
        sys_p, usr_p = build_study_plan_prompt(goal, weak_topics, days, hours_per_day)
        raw = adapter.generate([{"role": "user", "content": usr_p}], sys_p, self.model, temperature=0.4)
        parsed = _extract_json_object(raw)
        parsed["is_demo"] = False
        return parsed

    def summarize(self, text: str, summary_mode: str) -> Dict[str, object]:
        """Summarize text into summary, important_points, and main_topics."""
        adapter = self._get_adapter()
        if adapter is None:
            return _build_demo_summary(text, summary_mode)

        system_prompt, user_prompt = build_summarizer_prompt(text, summary_mode)
        raw = adapter.generate(
            messages=[{"role": "user", "content": user_prompt}],
            system_prompt=system_prompt,
            model=self.model,
            temperature=0.3,
        )
        result = _parse_summary_json(raw)
        result["provider"] = self.provider
        result["model"] = self.model
        return result

    def test_connection(self) -> tuple[bool, str]:
        """Verify live API credentials with a minimal ping request."""
        adapter = self._get_adapter()
        if adapter is None:
            env_var = str(PROVIDERS[self.provider]["env_var"])
            return False, f"{env_var} is not configured. Add it to your .env file to enable live AI."
        try:
            reply = adapter.generate(
                messages=[{"role": "user", "content": "Respond with exactly: OK"}],
                system_prompt="You are a connectivity check. Reply briefly.",
                model=self.model,
                temperature=0.0,
            )
            if reply:
                label = str(PROVIDERS[self.provider]["label"])
                return True, f"Connected to {label} ({self.model})."
            return False, "Received an empty response from the provider."
        except LLMServiceError as exc:
            return False, str(exc)
