# Smart AI Assistant

A personal AI workspace built with **Python**, **Streamlit**, **Plotly**, and a provider-agnostic **Google Gemini / OpenAI** service layer. Created for **Day 2 of the 10-Day Portfolio Development Challenge**.

---

## 1. Project Overview

**Smart AI Assistant** combines an AI chat assistant, productivity task manager, structured text summarizer, real-data analytics dashboard, and configuration workspace in one cohesive dark-mode SaaS web application.

## 2. Problem Statement

Personal productivity workflows are often scattered across disconnected chat tabs, to-do lists, and note summarizers—most without persistent local history or clean architecture. Smart AI Assistant unifies those workflows behind a modular Python codebase with swappable AI providers and local JSON persistence.

## 3. Features

- **AI Chat Home (`#D6AD55` Gold):** Persistent multi-turn conversations, 4 assistant modes (*General*, *Coding*, *Learning*, *Productivity*), 4 quick prompt cards, Markdown & code block rendering, timestamps, safe context-window trimming, and honest Demo Mode when no API key is configured.
- **Task Manager (`#4D91FF` Blue):** Full CRUD (add, inline edit, delete, completion toggle), priorities (*High*, *Medium*, *Low*), statuses (*Pending*, *In Progress*, *Completed*), due dates, search, filtering, sorting, KPI summary cards, and JSON persistence.
- **Text Summarizer (`#36BFA1` Teal):** 4 formats (*Short Summary*, *Detailed Summary*, *Bullet Point Summary*, *Key Takeaways*), character/word/reading-time indicator, extracted important points and topic chips, clipboard copy button, input validation, and Demo Mode extractive preview.
- **Analytics (`#E58A55` Orange):** Real metrics computed strictly from persisted JSON records (zero fake data), Plotly dark-mode charts for task completion, priority distribution, and activity over time, plus a live recent activity feed.
- **Settings (`#A78BFA` Violet):** Provider/model selector (Google Gemini or OpenAI), live connection test, `.env` setup instructions, default assistant preferences, temperature slider, confirmation-gated data clearing, and app details. API keys are never displayed, logged, or saved to JSON.

## 4. Technology Stack

| Layer | Technology |
| --- | --- |
| Frontend | Streamlit, Custom CSS Design System, Plotly |
| Backend | Python 3.11+ (modular service architecture) |
| AI Integration | Google Gemini (`google-genai`), OpenAI (`openai`) |
| Persistence | Atomic local JSON storage (swappable `StorageBackend` ABC) |
| Configuration & Testing | `python-dotenv`, `pytest` |

## 5. Architecture Overview

- **`app.py`**: Thin layout shell (sidebar navigation, dynamic per-module accent tokens, shared header, page dispatch).
- **`config.py`**: Design tokens, environment loading, provider definitions, and safe key lookups.
- **`modules/`**: Feature views paired with testable domain logic (`ConversationMemory`, `TaskRepository`, `compute_analytics`).
- **`services/`**: Provider-agnostic `LLMService` with `BaseLLMProvider` adapters for Gemini and OpenAI plus mode/summary prompt builders.
- **`utils/`**: Atomic `JSONStorage` backend, input validators, secret-masking helper, formatting utilities, and inline SVG icon library.

## 6. Folder Structure

```text
Smart-AI-Assistant/
├── app.py
├── config.py
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
├── .streamlit/
│   └── config.toml
├── modules/
│   ├── __init__.py
│   ├── chat.py
│   ├── memory.py
│   ├── task_manager.py
│   ├── summarizer.py
│   ├── analytics.py
│   └── settings.py
├── services/
│   ├── __init__.py
│   ├── llm_service.py
│   └── ai_prompts.py
├── utils/
│   ├── __init__.py
│   ├── storage.py
│   ├── helpers.py
│   └── validators.py
├── data/
│   ├── conversations.json
│   ├── tasks.json
│   └── activity.json
├── assets/
│   └── styles.css
└── tests/
    ├── __init__.py
    ├── test_storage.py
    ├── test_tasks.py
    └── test_validators.py
```

## 7. Installation

```bash
git clone https://github.com/your-username/Smart-AI-Assistant.git
cd Smart-AI-Assistant
python -m venv .venv
```

Activate the virtual environment:

- **Windows (PowerShell):** `.\.venv\Scripts\Activate.ps1`
- **macOS / Linux:** `source .venv/bin/activate`

Install dependencies:

```bash
pip install -r requirements.txt
```

## 8. Environment Configuration

Copy `.env.example` to `.env` and add your API key:

```env
AI_PROVIDER=gemini
GEMINI_API_KEY=your_gemini_api_key_here
# Optional alternative provider:
# OPENAI_API_KEY=your_openai_api_key_here
```

> Never commit `.env` to Git. If no API key is set, the app runs transparently in **Demo Mode** and labels every preview response clearly.

## 9. Running the Application & Tests

Launch the Streamlit app:

```bash
streamlit run app.py
```

Run the unit test suite:

```bash
pytest -v
```

## 10. Screenshots

Add screenshots of your running workspace here:

- `docs/screenshots/chat-home.png` — AI Chat Home (Gold accent)
- `docs/screenshots/task-manager.png` — Task Manager (Blue accent)
- `docs/screenshots/text-summarizer.png` — Text Summarizer (Teal accent)
- `docs/screenshots/analytics.png` — Analytics Dashboard (Orange accent)
- `docs/screenshots/settings.png` — Settings (Violet accent)

## 11. Future Improvements

- Swap `JSONStorage` for SQLite or PostgreSQL using the existing `StorageBackend` interface.
- Add streaming token responses for Gemini and OpenAI.
- Support file uploads (PDF/TXT/Markdown) in the Text Summarizer.
- Export conversations and tasks as CSV or Markdown.
- Add authentication for multi-user cloud deployments.
