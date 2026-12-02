# System Architecture

This document outlines the architecture and planned modular boundaries for the **AI Resume Analyzer & Tailored Resume Generator**.

---

## 1. High-Level Architecture

The application follows a decoupled client-server architecture:

```text
+---------------------------+          HTTP / JSON           +-------------------------------+
|   React + Vite Frontend   | <----------------------------> |       FastAPI Backend         |
|  (TypeScript, Tailwind)   |     /api/v1/* + CORS           |   (Pydantic, SQLAlchemy)      |
+---------------------------+                                +---------------+---------------+
                                                                             |
                                                     +-----------------------+-----------------------+
                                                     |                                               |
                                                     v                                               v
                                     +-------------------------------+               +-------------------------------+
                                     |  PostgreSQL / Supabase DB     |               | Provider-Independent AI Layer |
                                     |  (SQLAlchemy 2.0 Session)     |               | (Gemini API in later phases)  |
                                     +-------------------------------+               +-------------------------------+
```

---

## 2. Frontend Architecture (`frontend/`)

- **`src/main.tsx`**: Application bootstrap wrapping `<App />` in `React.StrictMode` and `BrowserRouter`.
- **`src/App.tsx`**: Central route table using `react-router-dom`. Currently routes `/` to the placeholder `LandingPage` with fallback redirection.
- **`src/pages/`**: Route-level page components. Phase 1 includes `LandingPage.tsx`, which demonstrates Tailwind CSS v4 styling, Lucide icons, and live API connectivity checks.
- **`src/services/api.ts`**: Shared Axios instance configured from `VITE_API_BASE_URL` (defaulting to `http://localhost:8000/api/v1`), providing a single place for future request/response interceptors and typed API methods.
- **`vite.config.ts` & `src/index.css`**: Uses `@tailwindcss/vite` for zero-config Tailwind CSS v4 integration via `@import "tailwindcss";`.

---

## 3. Backend Architecture (`backend/`)

The backend uses a layered, domain-oriented layout under `backend/app/` to keep HTTP routing, domain logic, data persistence, and external AI providers cleanly separated.

### Active Modules (Phase 1)
- **`app/main.py`**: Application factory (`create_application()`) configuring FastAPI metadata, CORS middleware from `settings.CORS_ORIGINS`, and mounting the versioned API router at `/api/v1`.
- **`app/core/config.py`**: `pydantic-settings` configuration class (`Settings`) reading environment variables and `.env` files safely.
- **`app/api/v1/router.py`**: Aggregates all v1 endpoint routers.
- **`app/api/v1/endpoints/health.py`**: Exposes `GET /api/v1/health` returning service status, application name, and version.
- **`app/db/base.py`**: Defines the SQLAlchemy 2.0 `DeclarativeBase` (`Base`) for future ORM models.
- **`app/db/session.py`**: Configures the PostgreSQL/Supabase-compatible SQLAlchemy `engine`, `SessionLocal`, and `get_db()` dependency generator.

### Planned Domain Modules (Later Phases)
- **`app/models/`**: SQLAlchemy ORM entities (users, resumes, job descriptions, analysis reports, tailored versions).
- **`app/schemas/`**: Pydantic request and response validation schemas decoupled from ORM internals.
- **`app/services/`**: Application service layer orchestrating workflows across parsing, matching, AI generation, and persistence.
- **`app/resume/`**: Document ingestion, text extraction, structured resume parsing, and ATS-friendly PDF generation.
- **`app/matching/`**: Deterministic and semantic matching logic to compute skill overlap, keyword coverage, and gap analysis.
- **`app/ai/`**: Provider-independent AI abstraction (protocol/base client + prompt templates) so LLM backends such as the Gemini API can be plugged in or swapped without changing business logic.
- **`app/utils/`**: Cross-cutting helpers (file validation, sanitization, formatting).

---

## 4. Database & Supabase Compatibility

- Database connectivity is configured via `DATABASE_URL` using SQLAlchemy 2.0 and `psycopg` (`postgresql+psycopg://...`).
- `pool_pre_ping=True` is enabled on the SQLAlchemy engine to handle managed/pooled database connections reliably (compatible with local PostgreSQL as well as Supabase Postgres connection pools).
- No database tables or migrations are created in Phase 1.

---

## 5. Security & Configuration Principles

- All secrets, database credentials, and future AI API keys are supplied exclusively through environment variables (`.env`), excluded from version control via `.gitignore`.
- `.env.example` files document required configuration keys without exposing real values.
- CORS origins are explicitly configured rather than hardcoding production domains.
