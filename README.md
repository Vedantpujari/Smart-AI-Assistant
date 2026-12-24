# Cognix AI (Smart AI Assistant)

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Streamlit%20Cloud-FF4B4B?logo=streamlit&logoColor=white)](https://smart-ai-assistant-3kzszcemgpdudjmanumocn.streamlit.app/)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.40+-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![Google Gemini](https://img.shields.io/badge/Google%20Gemini-google--genai-4285F4?logo=google&logoColor=white)](https://ai.google.dev/)
[![OpenAI](https://img.shields.io/badge/OpenAI-Optional%20Adapter-412991?logo=openai&logoColor=white)](https://platform.openai.com/)
[![Tests](https://img.shields.io/badge/pytest-22%20tests-34D399?logo=pytest&logoColor=white)](tests/)

> **Think Smarter. Learn Deeper. Code Better.**  
> **Live App:** [smart-ai-assistant-3kzszcemgpdudjmanumocn.streamlit.app](https://smart-ai-assistant-3kzszcemgpdudjmanumocn.streamlit.app/)  
> A personal AI learning, coding, and productivity workspace built with **Python**, **Streamlit**, **Plotly**, **Google Gemini / OpenAI**, **PDF RAG (`pypdf`)**, and a **hardened Java sandbox**.

---

## Recruiter Quick-Start (60-Second Tour)

No API key is required to explore the live app — **Demo Mode** runs transparently out of the box and never pretends to be live AI.

1. Open **Project Guide** in the left sidebar for an executive summary, layered architecture breakdown, and **3 live interactive backend demos** (Java Security Guard, TF-IDF RAG Retrieval, Secret Masking).
2. Try **Chat Home** with slash commands (`/java`, `/tutor`, `/exam`, `/interview`, `/practice`, `/debug`, `/plan`).
3. Visit **Learning Studio** to run/analyze Java code, index PDFs/notes into RAG, generate quizzes, and inspect AI Memory.
4. Manage work on **Task Manager** (Kanban Board, List, and Due views) and inspect real-data charts in **Analytics**.
5. Run **Text Summarizer** (`Load sample` → `Generate summary` → `Save as task`) to see cross-module integration.

---

## Features

| Module | What It Does |
| --- | --- |
| **Chat Home** | Multi-turn streaming chat, **7 adaptive modes** (*Tutor, Developer, Exam, Interview, Practice, Research, Project*), **9 slash commands**, PDF/code attachments, controlled Gemini tool-calling loop with trace chips, safe context-window trimming, Markdown export. |
| **Learning Studio** | **Java Runner & Debugger** (`javac`/`java` subprocess sandbox with security guard & static analyzer), **PDF & Notes RAG** (`pypdf` chunking + TF-IDF cosine citations), **Quiz Engine** (MCQ / Output / Viva), **Study Planner** (syncs to Task Board), and **AI Memory** (weak topics & mastery tracking). |
| **Task Manager** | Kanban Board, List, and Due Tasks views; full CRUD with inline editing, priority/status filtering, overdue counts, sorting, JSON export, and atomic JSON persistence. |
| **Text Summarizer** | 4 structured output formats (*Short, Detailed, Bullets, Key Takeaways*), word/reading-time indicator, clipboard copy button, `.md` export, **Save as Task** action, and honest extractive Demo Mode. |
| **Analytics** | Real metrics computed strictly from persisted JSON records (**zero fake data**) — Plotly donut, priority bar, and activity timeline (including Learning Studio events), plus JSON snapshot export. |
| **Settings** | Switch between Google Gemini and OpenAI, live connectivity test, `.env` + Streamlit Cloud `st.secrets` support, default preferences, temperature control, and confirmation-gated data clearing. |
| **Project Guide** | Recruiter-facing showcase with architecture layers, engineering trade-offs, safe file list inspector, and 3 interactive offline backend demos. |

---

## Architecture Overview

```mermaid
flowchart TD
    UI["app.py (Lazy Router + Branded Shell + CSS Tokens)"]
    UI --> M1["modules/chat.py"]
    UI --> M2["modules/learning_studio.py"]
    UI --> M3["modules/task_manager.py"]
    UI --> M4["modules/summarizer.py"]
    UI --> M5["modules/analytics.py"]
    UI --> M6["modules/settings.py"]
    UI --> M7["modules/showcase.py (Recruiter Tour)"]

    M1 & M2 & M4 & M6 --> LLM["services/llm_service.py (BaseLLMProvider ABC)"]
    LLM --> GEM["GeminiProvider (Streaming + Function Calling)"]
    LLM --> OAI["OpenAIProvider"]
    LLM --> DEMO["Honest Demo Mode Fallback"]

    GEM --> TOOLS["services/agent_tools.py (8 Typed Tools + Java Sandbox)"]
    M2 & TOOLS --> RAG["utils/rag_engine.py (PDF/Code TF-IDF RAG)"]
    M1 & M2 & M3 & M5 & M6 --> STORE["utils/storage.py (Atomic JSONStorage / StorageBackend ABC)"]
```

---

## Engineering Highlights

- **Provider-Agnostic AI Layer:** `BaseLLMProvider` ABC cleanly separates Gemini and OpenAI adapters; HTTP clients are cached per key to preserve keep-alive connections and reduce latency.
- **Controlled Function Calling:** 8 strictly typed backend tools (`getStudentProgress`, `getWeakTopics`, `searchLearningMaterials`, `saveLearningProgress`, `createStudyPlan`, `runJavaCode`, `analyzeCode`, `getProjectFiles`) with a max-round guard and visible execution trace chips.
- **Defense-in-Depth Java Sandbox:** Runs in an isolated temp directory with separate compile/run timeouts, comment stripping before class detection, Unicode-escape blocking, whitespace-tolerant dangerous API blocking (`Runtime`, `ProcessBuilder`, `java.io.*`, `new File/Socket/URL`, `System.getenv/getProperty`, reflection), and a secret-stripped subprocess environment.
- **Atomic Persistence & Recovery:** `JSONStorage` implements `StorageBackend` using `tempfile.mkstemp` + `os.replace`, mtime-keyed in-memory caching, and automatic `.bak` backup recovery on corrupt JSON.
- **Secret Hygiene:** Keys are read strictly from environment variables or `st.secrets` (never rendered in UI or saved to JSON). Provider errors pass through `mask_secrets()` to redact `AIza...`, `sk-...`, and `Bearer` tokens.
- **Security & Limitations (Honest Scope):** Static blocklists harden the Java runner for learning demos, but production multi-tenant execution should use container isolation (e.g., Docker/Firecracker with seccomp and disabled networking). On Streamlit Community Cloud, local `data/*.json` storage is ephemeral across restarts — swap `StorageBackend` for PostgreSQL/Supabase for durable multi-user hosting.

---

## Tech Stack

| Layer | Technology |
| --- | --- |
| Frontend & Charts | Streamlit, Custom Obsidian CSS Design System, Plotly |
| Backend & AI | Python 3.11+, Google Gemini (`google-genai`), OpenAI (`openai`) |
| RAG & Sandbox | `pypdf`, TF-IDF Cosine Retrieval, OpenJDK (`javac`/`java`) |
| Persistence | Atomic JSON storage behind `StorageBackend` ABC |
| Config & Testing | `python-dotenv`, `st.secrets`, `pytest` |

---

## Project Structure

```text
Smart-AI-Assistant/
├── app.py                     # Thin layout shell, lazy router, branded sidebar
├── config.py                  # Design tokens, modes, .env + st.secrets loader
├── packages.txt               # System JDK package for Streamlit Community Cloud
├── requirements.txt
├── .env.example
├── .gitignore                 # Excludes .env, .venv, data/*.json, secrets.toml
├── .streamlit/config.toml     # Dark theme & server defaults
├── modules/
│   ├── chat.py                # 7-mode streaming chat, slash commands, attachments
│   ├── learning_studio.py     # Java runner, PDF RAG, Quiz, Study Planner, Memory
│   ├── task_manager.py        # Kanban / List / Due views & TaskRepository
│   ├── summarizer.py          # Structured summarizer & clipboard/task export
│   ├── analytics.py           # Real-data Plotly analytics
│   ├── settings.py            # Provider config, preferences, danger zone
│   ├── showcase.py            # Recruiter tour & live offline interactive demos
│   └── memory.py              # ConversationMemory & PreferencesStore
├── services/
│   ├── llm_service.py         # Provider-agnostic LLMService & Demo Mode
│   ├── agent_tools.py         # 8 agent tools, LearningMemoryStore, Java sandbox
│   └── ai_prompts.py          # Prompts for 7 modes, quizzes, plans, summaries
├── utils/
│   ├── storage.py             # StorageBackend ABC & atomic JSONStorage
│   ├── rag_engine.py          # PDF/code chunking & TF-IDF search
│   ├── validators.py          # Input validation & secret redaction
│   └── helpers.py             # Timestamps, escaping, activity log, icons
├── assets/                    # CSS design system & brand SVG/PNG assets
├── data/                      # Runtime JSON data (gitignored)
└── tests/                     # 22 pytest unit & security regression tests
```

---

## Local Setup & Testing

```bash
git clone https://github.com/Vedantpujari/Smart-AI-Assistant.git
cd Smart-AI-Assistant
python -m venv .venv
```

Activate the virtual environment:
- **Windows (PowerShell):** `.\.venv\Scripts\Activate.ps1`
- **macOS / Linux:** `source .venv/bin/activate`

Install dependencies and configure environment:

```bash
pip install -r requirements.txt
cp .env.example .env   # Add GEMINI_API_KEY (optional — works in Demo Mode without it)
```

Run the app and test suite:

```bash
streamlit run app.py
pytest -v
```

---

## Deploying to Streamlit Community Cloud

1. Push this repository to GitHub (`.env` and `data/*.json` are already ignored by `.gitignore`).
2. Go to [share.streamlit.io](https://share.streamlit.io) → **New app**.
3. Select your repository, branch `main`, and main file path `app.py`.
4. Under **Advanced settings → Secrets**, paste (optional — Demo Mode works without keys):
   ```toml
   AI_PROVIDER = "gemini"
   GEMINI_API_KEY = "your_gemini_api_key_here"
   GEMINI_MODEL = "gemini-3.5-flash-lite"
   APP_USER_NAME = "Workspace User"
   APP_USER_ROLE = "Learner & Developer"
   ```
5. Click **Deploy** — `packages.txt` automatically installs `default-jdk-headless` for the Java Runner.

---

## Interview Talking Points

- **Why Streamlit?** Rapid iteration for Python-heavy AI tooling (streaming, state, Plotly, file uploads) while keeping domain logic cleanly decoupled inside `services/` and `utils/`.
- **How do you handle LLM failures & secrets?** Normalized `LLMServiceError` with friendly error mapping, `mask_secrets()` redaction, strict key exclusion from JSON/UI, and resilient JSON parsing that handles fences and surrounding prose.
- **How would you evolve this for production?** Replace `JSONStorage` with Postgres, add user auth, move Java execution into isolated containers, and upgrade TF-IDF to hybrid dense+lexical embeddings.
