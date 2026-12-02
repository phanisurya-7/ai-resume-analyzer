<<<<<<< HEAD
# AI Resume Analyzer & Tailored Resume Generator

A portfolio-quality, modular full-stack application for analyzing resumes against target job descriptions, identifying skill gaps, and generating tailored resumes.

> **Current Status:** Phase 1 — Project Initialization & Architecture Setup.

---

## Planned Features

- **Resume Upload & Structured Parsing**: Extract sections, skills, experience, and education from PDF/DOCX resumes.
- **Job Description Analysis**: Parse target role requirements, keywords, and seniority signals.
- **Resume-to-Job Matching**: Score resume compatibility and highlight missing or under-emphasized competencies.
- **Provider-Independent AI Tailoring**: Generate tailored bullet points and summaries through a clean AI abstraction layer (with Gemini API support planned for a later phase).
- **Tailored Resume Export**: Export clean, ATS-friendly tailored resumes to PDF.
- **Authentication & Persistence**: User accounts, saved resumes, and analysis history backed by PostgreSQL / Supabase.

---

## Technology Stack

### Frontend
- **React** + **TypeScript** + **Vite**
- **Tailwind CSS** (`@tailwindcss/vite`)
- **React Router** (`react-router-dom`)
- **Axios**
- **Lucide React**

### Backend
- **Python** + **FastAPI**
- **Pydantic** & **Pydantic Settings**
- **SQLAlchemy** (`psycopg` driver)
- **PostgreSQL** (Supabase-compatible architecture)

### AI Architecture
- Provider-independent abstraction layer under `backend/app/ai/` (Gemini API integration planned in a later phase).

---

## Architecture Overview

```text
ai-resume-analyzer/
├── frontend/                  # React + Vite + TypeScript SPA
│   └── src/
│       ├── pages/             # Route views (LandingPage placeholder)
│       ├── services/          # Axios API client and endpoint helpers
│       ├── App.tsx            # Application router configuration
│       └── main.tsx           # Application entry point
├── backend/                   # FastAPI application
│   ├── app/
│   │   ├── api/v1/endpoints/  # Versioned REST endpoints (/api/v1/health)
│   │   ├── core/              # Environment-based configuration
│   │   ├── db/                # SQLAlchemy Base & session management
│   │   ├── models/            # ORM models (planned)
│   │   ├── schemas/           # Pydantic schemas (planned)
│   │   ├── services/          # Business orchestration (planned)
│   │   ├── ai/                # Provider-independent AI interfaces (planned)
│   │   ├── resume/            # Resume parsing & PDF generation (planned)
│   │   ├── matching/          # Resume-to-JD scoring logic (planned)
│   │   └── utils/             # Shared utilities
│   └── tests/                 # Pytest test suite
└── docs/
    └── architecture.md        # Detailed system & module architecture
```

For a deeper architectural breakdown, see [docs/architecture.md](docs/architecture.md).

---

## Environment Setup

1. **Backend environment file**:
   ```bash
   cp backend/.env.example backend/.env
   ```
2. **Frontend environment file**:
   ```bash
   cp frontend/.env.example frontend/.env
   ```

Never commit `.env` files, API keys, or credentials to Git.

---

## Installation Instructions

### Prerequisites
- Node.js 20+ and npm
- Python 3.11+
- PostgreSQL (or a Supabase project, required in later database phases)

### Frontend Setup
```bash
cd frontend
npm install
```

### Backend Setup
```bash
cd backend
python -m venv .venv

# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.txt
```

---

## Development Commands

### Run Frontend
```bash
cd frontend
npm run dev
```
The frontend dev server runs at `http://localhost:5173`.

### Run Backend
```bash
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
- Health endpoint: `http://localhost:8000/api/v1/health`
- Interactive OpenAPI docs: `http://localhost:8000/api/v1/docs`

### Run Backend Tests
```bash
cd backend
pytest
```

### Build & Lint Frontend
```bash
cd frontend
npm run build
npm run lint
```

---

## Project Roadmap

- **Phase 1 (Complete)**: Project initialization, folder structure, FastAPI health service, Vite/React/Tailwind setup, environment templates, and architecture documentation.
- **Phase 2**: Database models, migrations, and Supabase/PostgreSQL integration.
- **Phase 3**: Resume upload, parsing pipeline, and job description extraction.
- **Phase 4**: Matching engine and provider-independent AI integration (including Gemini API).
- **Phase 5**: Full frontend dashboard, tailored resume editor, and PDF export.
- **Phase 6**: Authentication, polish, end-to-end testing, and deployment.

---

## License

This project is licensed under the MIT License — see [LICENSE](LICENSE) for details.
=======
# ai-resume-analyzer
>>>>>>> bbe5fa4212bc98386509cfc680b46b2d254ee9d4
