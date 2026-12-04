# AI Resume Analyzer & Tailored Resume Generator

A local-first, single-user full-stack web application for analyzing PDF resumes against target job descriptions, computing explainable ATS-style scores, generating fact-preserving tailored resume drafts, exporting ATS-friendly PDFs, and managing saved resume versions.

**Repository:** `https://github.com/phanisurya-7/ai-resume-analyzer`

---

## Key Features

- **Secure PDF Upload & Extraction**: Validates `.pdf` uploads (`%PDF-` signature, `5 MB` cap, corruption/encryption checks) and extracts structured text page-by-page using PyMuPDF.
- **Deterministic Section & Skill Analysis**: Detects 14 canonical resume sections and extracts normalized technical and soft skills without external AI calls or fabrication.
- **Job Description Parsing & Matching**: Classifies required vs. preferred technical/soft skills, responsibilities, and qualifications (`matched`, `missing`, `not_verified`).
- **Explainable ATS-Style Scoring & Recommendations**: Transparent component-weighted scoring (`0–100`) with zero-denominator weight redistribution and actionable, non-fabricating recommendations.
- **Fact-Preserving Tailoring & Editable Preview**: Highlights verified job-aligned skills, clarifies passive bullets, preserves original provenance, keeps missing JD skills isolated, and supports inline editing on `/resumes/:resumeId/preview`.
- **ATS-Friendly PDF Generation**: Renders the user's current edited preview draft (or any saved version) into an A4 single-column PDF in memory via ReportLab.
- **Persistent Version Management & Deterministic Comparison**: Saves sequential resume snapshots (`v1`, `v2`, ...) in SQLite (default) or PostgreSQL via SQLAlchemy + Alembic, with in-place updates, non-renumbered deletes, and deterministic diff comparisons on `/resumes/:resumeId/versions`.

---

## Technology Stack

### Frontend
- **React 19** + **TypeScript** + **Vite**
- **Tailwind CSS v4** (`@tailwindcss/vite`, Light / Dark / System themes)
- **React Router** (`react-router-dom`)
- **Axios** & **Lucide React**
- **Vitest** + **Testing Library** + **oxlint**

### Backend
- **Python 3.11+** (verified on Python 3.13) + **FastAPI** + **Uvicorn**
- **Pydantic v2** & **Pydantic Settings**
- **PyMuPDF** (`pymupdf`), **ReportLab** (`reportlab`), & **python-multipart**
- **SQLAlchemy 2** + **Alembic** + **`psycopg[binary]`** (SQLite default, PostgreSQL-compatible)
- **Pytest** + **httpx**

---

## Architecture Overview

The application runs as a decoupled client-server workspace with persistent database metadata (`ResumeDocument`, `ResumeVersion`) and private local file storage (`backend/storage/uploads/`):

```text
ai-resume-analyzer/
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── layout/        # MainLayout, Header, Sidebar, navigation
│   │   │   ├── preview/       # ResumeDocumentPreview, MissingSkillsPanel, ChangeExplanationsPanel, VersionComparisonPanel
│   │   │   └── ui/            # Reusable design system primitives
│   │   ├── context/           # Theme context (Light / Dark / System)
│   │   ├── pages/             # AnalyzePage, TailoredResumePreviewPage, ResumeVersionsPage, plus UI workspace pages
│   │   ├── services/api.ts    # Shared Axios client & validation error parser
│   │   ├── types/             # TypeScript API & version schemas
│   │   └── utils/             # Draft state, export serialization, and deterministic diffs
│   ├── .env.example
│   └── package.json
├── backend/
│   ├── alembic/               # Alembic migrations (0001_resume_versions, 0002_usage_tracking_cache)
│   ├── app/
│   │   ├── ai/                # Provider abstraction & Google Gemini adapter (backend-only)
│   │   ├── api/v1/endpoints/  # health, resumes (+ versions & PDF export), job_descriptions
│   │   ├── ats/               # Explainable deterministic ATS-style scoring engine
│   │   ├── core/              # Environment-driven Pydantic Settings
│   │   ├── db/                # SQLAlchemy Base, engine builder, and session dependencies
│   │   ├── job_description/   # Deterministic JD parser & schemas
│   │   ├── matching/          # Resume-to-JD skill & qualification matcher
│   │   ├── models/            # ResumeDocument, ResumeVersion, ApiRateLimitCounter, AiDailyUsage, AiTailorCache
│   │   ├── pdf_generation/    # ReportLab A4 PDF generator & strict schemas
│   │   ├── recommendations/   # Evidence-based improvement engine
│   │   ├── resume/            # Upload validator, PyMuPDF extractor, section detector, skill extractor, analyzer
│   │   ├── tailoring/         # Fact-preserving tailoring engine (+ optional Gemini summary & bullets)
│   │   ├── usage/             # Trusted-proxy IP hashing, DB rate limits, daily AI budget, cache & cleanup CLI
│   │   ├── versions/          # Persistent version CRUD services & schemas
│   │   └── main.py            # FastAPI factory, hardened CORS, and safe 500 error handler
│   ├── tests/                 # Automated Pytest suite
│   ├── alembic.ini
│   ├── .env.example
│   └── requirements.txt
├── docs/
│   └── architecture.md        # Detailed system architecture & Mermaid diagram
├── CONTRIBUTING.md
├── SECURITY.md
├── LICENSE
└── README.md
```

See [docs/architecture.md](docs/architecture.md) for detailed module responsibilities and request flows.

---

## Screenshots

> Screenshots are not yet bundled in the repository. Planned portfolio previews:
> - `[Placeholder: Analyze Workspace (/analyze)]`
> - `[Placeholder: Editable Tailored Resume Preview & Provenance (/resumes/:resumeId/preview)]`
> - `[Placeholder: Version History & Deterministic Diff Comparison (/resumes/:resumeId/versions)]`

---

## Prerequisites

- **Python**: `3.11+` (tested on `3.13.1`)
- **Node.js**: `20+` and **npm** `10+` (tested on Node `v24.18.0`, npm `11.16.0`)
- **Git**
- **PostgreSQL**: Optional (`14+`) if switching away from the default local SQLite database.

---

## Installation & Local Setup

### Windows (PowerShell)

1. **Clone the repository**:
   ```powershell
   git clone https://github.com/phanisurya-7/ai-resume-analyzer.git
   cd ai-resume-analyzer
   ```

2. **Configure and initialize the backend**:
   ```powershell
   cd backend
   Copy-Item .env.example .env
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   New-Item -ItemType Directory -Force -Path storage\uploads | Out-Null
   alembic upgrade head
   python -m uvicorn app.main:app --reload
   ```

3. **Configure and start the frontend** (in a new terminal):
   ```powershell
   cd frontend
   Copy-Item .env.example .env
   npm install
   npm run dev
   ```

---

### Linux / macOS (Bash / Zsh)

1. **Clone the repository**:
   ```bash
   git clone https://github.com/phanisurya-7/ai-resume-analyzer.git
   cd ai-resume-analyzer
   ```

2. **Configure and initialize the backend**:
   ```bash
   cd backend
   cp .env.example .env
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   mkdir -p storage/uploads
   alembic upgrade head
   python -m uvicorn app.main:app --reload
   ```

3. **Configure and start the frontend** (in a new terminal):
   ```bash
   cd frontend
   cp .env.example .env
   npm install
   npm run dev
   ```

- Frontend URL: `http://localhost:5173`
- Backend API URL: `http://127.0.0.1:8000` (localhost only by default)
- Interactive API Docs (Swagger UI): `http://localhost:8000/docs` (also redirected from `/api/v1/docs`)
- ReDoc UI: `http://localhost:8000/redoc`
- OpenAPI Schema: `http://localhost:8000/api/v1/openapi.json`
- Health Endpoint: `http://localhost:8000/api/v1/health`

---

## Environment Configuration

### Backend (`backend/.env.example`)
Copy [backend/.env.example](backend/.env.example) to `backend/.env`. Never commit `.env` files, databases, or API keys.

| Variable | Default in `.env.example` | Description |
| --- | --- | --- |
| `APP_NAME` | `"AI Resume Analyzer"` | Application display name |
| `APP_VERSION` | `"1.0.0"` | API semantic version |
| `ENVIRONMENT` | `"development"` | Runtime environment label |
| `DEBUG` | `false` | FastAPI debug flag (`false` by default; set `true` locally only when troubleshooting) |
| `API_V1_PREFIX` | `"/api/v1"` | Versioned REST route prefix |
| `FRONTEND_URL` | `"http://localhost:5173"` | Primary allowed frontend origin |
| `CORS_ORIGINS` | `"http://localhost:5173,http://127.0.0.1:5173"` | Comma-separated allowed CORS origins |
| `MAX_UPLOAD_SIZE` | `5242880` | Max resume PDF upload size (`5 MB`) |
| `MAX_PDF_PAGES` | `15` | Max PDF page count accepted on upload and extraction |
| `MAX_EXTRACTED_TEXT_CHARS` | `100000` | Max extracted text character limit per PDF |
| `MAX_REGISTRY_ENTRIES` | `500` | Max in-memory resume metadata entries before FIFO eviction |
| `ALLOWED_FILE_EXTENSIONS` | `".pdf"` | Allowed uploaded extensions |
| `UPLOAD_DIR` | `"storage/uploads"` | Private upload directory (auto-created at upload time) |
| `PDF_RETENTION_DAYS` | `0` | Abandoned PDF cleanup threshold in days (`0` disables deletion; e.g., `7` or `30` in production) |
| `DATABASE_URL` | `"sqlite:///./storage/ai_resume_analyzer.db"` | Database connection URL |
| `AI_PROVIDER` | `"none"` | `"none"` (deterministic offline mode) or `"gemini"` |
| `GEMINI_API_KEY` | `""` | Backend-only secret for Google Gemini API access (`SecretStr`; never in frontend) |
| `GEMINI_MODEL` | `"gemini-2.5-flash"` | Gemini model identifier |
| `AI_REQUEST_TIMEOUT` | `15` | Timeout in seconds (`0 < timeout <= 120`) for Gemini calls |
| `MAX_AI_BULLETS_PER_REQUEST` | `25` | Max experience bullets sent to Gemini per `/tailor` request |
| `AI_DAILY_MAX_REQUESTS` | `50` | Global daily UTC Gemini request cap enforced across all workers |
| `AI_TAILOR_CACHE_TTL_SECONDS` | `3600` | TTL for validated SHA-256 tailoring cache entries (`AiTailorCache`) |
| `RATE_LIMIT_ENABLED` | `true` | Enables database-backed per-IP fixed-window rate limiting |
| `RATE_LIMIT_API_PER_IP_PER_MINUTE` | `60` | General API limit per IP per minute across `/api/v1` endpoints |
| `RATE_LIMIT_UPLOAD_PER_IP_PER_HOUR` | `10` | Resume PDF upload limit per IP per hour |
| `RATE_LIMIT_UPLOAD_PER_IP_PER_DAY` | `20` | Resume PDF upload limit per IP per day |
| `RATE_LIMIT_AI_PER_IP_PER_HOUR` | `10` | AI tailoring endpoint limit per IP per hour |
| `RATE_LIMIT_AI_PER_IP_PER_DAY` | `25` | AI tailoring endpoint limit per IP per day |
| `TRUSTED_PROXY_IPS` | `""` | Comma-separated reverse-proxy IPs or CIDRs allowed to supply `X-Forwarded-For` |
| `TRUSTED_PROXY_HOPS` | `0` | Trusted proxy hop count (`> 0` requires non-empty `TRUSTED_PROXY_IPS`) |
| `RATE_LIMIT_HASH_SALT` | `""` | Backend-only HMAC-SHA256 salt for IP hashing (`>= 16` chars required in production/staging) |

#### SQLite vs. PostgreSQL / Supabase
- **Local Development (`SQLite`)**: `DATABASE_URL="sqlite:///./storage/ai_resume_analyzer.db"` provides zero-setup single-node persistence for `ResumeDocument`, `ResumeVersion`, `ApiRateLimitCounter`, `AiDailyUsage`, and `AiTailorCache`.
- **Public Multi-Worker Deployment (`PostgreSQL` / `Supabase`)**: For public hosting across multiple workers or restarts, PostgreSQL (such as Supabase Postgres) is recommended so database-backed rate limits, global daily Gemini budgets, cache entries, and saved resume versions remain consistent atomically across workers:
  ```env
  DATABASE_URL="postgresql+psycopg://<username>:<password>@<host>:5432/postgres"
  ```
  Apply migrations from `backend/` via `alembic upgrade head`.

#### Public AI Usage Controls & Graceful Fallback
- **Backend-Only Gemini Key**: `GEMINI_API_KEY` is read exclusively by FastAPI (`Settings`) and never placed in `frontend/.env`, responses, or logs.
- **Deterministic Core**: PDF extraction, skill matching, ATS scoring, qualification verification, and anti-fabrication guards always run deterministically in Python without Gemini.
- **Global Budget & Duplicate Cache**: Each Gemini summary or bullet call atomically reserves `1` daily slot (`AI_DAILY_MAX_REQUESTS`), records verified `usage_metadata` token counts without open DB transactions during network calls, and caches valid responses in `AiTailorCache` for `AI_TAILOR_CACHE_TTL_SECONDS` (rate limits still execute before cache lookups).
- **Graceful Degradation**: When `AI_PROVIDER="none"`, `AI_DAILY_MAX_REQUESTS` is exhausted, the usage database is unavailable, or Gemini fails, `/tailor` safely returns deterministic tailoring without failing requests.

#### Maintenance Cleanup & Ephemeral Storage Considerations
- **Default Retention (`PDF_RETENTION_DAYS=0`)**: Automatic PDF deletion is **disabled by default**. In public deployments, set `PDF_RETENTION_DAYS=7` or `30` to prune old abandoned uploads (and orphaned `.pdf` files older than the threshold) while **always preserving** all `ResumeVersion` rows, `ResumeDocument` rows, `AiDailyUsage` history, and any source PDF linked to one or more saved versions.
- **Manual / Scheduled CLI Cleanup** (never runs on startup or per API request):
  ```powershell
  # From backend/ with venv active:
  python -m app.usage.cleanup_cli --dry-run
  python -m app.usage.cleanup_cli
  # Override retention window explicitly:
  python -m app.usage.cleanup_cli --retention-days 30
  ```
- **Ephemeral Disk Hosting**: Container platforms with ephemeral filesystems wipe `backend/storage/uploads/` on redeploy or restart unless mounted on a persistent volume. Keep your database hosted externally (e.g., PostgreSQL) so saved `ResumeVersion` drafts remain readable, editable, and exportable to PDF even if local source PDFs are gone.

#### Database Migrations (`Alembic`)
From `backend/` (with `.venv` activated):
- Apply latest migrations: `alembic upgrade head`
- Check current revision: `alembic current`
- From repository root: `backend\.venv\Scripts\alembic.exe -c backend/alembic.ini upgrade head` (Windows) or `backend/.venv/bin/alembic -c backend/alembic.ini upgrade head` (Linux/macOS).

### Frontend (`frontend/.env.example`)
Copy [frontend/.env.example](frontend/.env.example) to `frontend/.env`:
```env
VITE_API_BASE_URL=http://localhost:8000/api/v1
```

---

## Testing & Verification Commands

### Backend Tests (from `backend/` with `.venv` active)
```bash
python -m pytest -q
```

### Frontend Lint, Tests & Production Build (from `frontend/`)
```bash
npm run lint
npm run test
npm run build
```

---

## API Documentation

Swagger UI is available at `http://localhost:8000/docs` and ReDoc at `http://localhost:8000/redoc` once the backend is running.

### 1. Health Check
- **Endpoint**: `GET /api/v1/health`
- **Response (`200 OK`)**:
  ```json
  {
    "status": "healthy",
    "application": "AI Resume Analyzer",
    "version": "1.0.0"
  }
  ```

### 2. Upload PDF Resume
> **Single-User Notice:** Designed for single-user, local-first use without built-in authentication. Publicly hosted instances must be placed behind external access controls and rate limiting (see [SECURITY.md](SECURITY.md)).

- **Endpoint**: `POST /api/v1/resumes/upload`
- **Request Format**: `multipart/form-data`
  - Field name: `file` (required)
- **Supported File Type**: PDF only (`.pdf` extension, `%PDF-` magic signature, and structural validation via PyMuPDF)
- **File Size Limit**: `5 MB` (`5242880` bytes by default via `MAX_UPLOAD_SIZE`)
- **Storage Behavior**: Stored privately in `backend/storage/uploads/` using a server-generated UUID filename (`<uuid>.pdf`), and persisted in the `resume_documents` table when a database is configured. Original filenames are sanitized and returned as metadata only; filesystem paths are never exposed.

#### Success Response (`201 Created`)
```json
{
  "success": true,
  "message": "Resume uploaded successfully",
  "data": {
    "resume_id": "generated-uuid",
    "filename": "my_resume.pdf",
    "file_size": 245760,
    "content_type": "application/pdf",
    "status": "uploaded"
  }
}
```

#### Error Responses
| Status Code | Condition |
| --- | --- |
| `400 Bad Request` | Empty file, invalid `%PDF-` signature, malformed/corrupted PDF, or password-encrypted PDF |
| `413 Content Too Large` | Uploaded file exceeds `MAX_UPLOAD_SIZE` |
| `415 Unsupported Media Type` | File extension is missing or not in `ALLOWED_FILE_EXTENSIONS` (`.pdf`) |
| `422 Unprocessable Content` | Missing `file` field or invalid/empty filename |
| `500 Internal Server Error` | Unexpected server error while processing the upload (partial files are cleaned up automatically) |

### 3. Extract Resume Text
- **Endpoint**: `POST /api/v1/resumes/{resume_id}/extract`
- **Path Parameters**:
  - `resume_id` (`UUID`, required) — identifier returned by `POST /api/v1/resumes/upload`
- **Behavior**: Resolves the resume record from the in-memory lookup cache or persistent `resume_documents` database table, locates `<uuid>.pdf` on disk, extracts text page-by-page using PyMuPDF, and normalizes excessive whitespace while preserving headings, bullets, technical terms, emails, phone numbers, and dates. If a persisted resume record's temporary source PDF is missing from disk, a `404` clarifies that saved versions remain accessible.

#### Success Response (`200 OK`)
```json
{
  "success": true,
  "message": "Resume text extracted successfully",
  "data": {
    "resume_id": "generated-uuid",
    "filename": "my_resume.pdf",
    "page_count": 2,
    "character_count": 3500,
    "extracted_text": "John Doe..."
  }
}
```

#### Error Responses
| Status Code | Condition |
| --- | --- |
| `400 Bad Request` | Invalid, encrypted, or corrupted PDF document |
| `404 Not Found` | `resume_id` does not exist in the registry or the stored PDF is missing |
| `422 Unprocessable Content` | Malformed non-UUID `resume_id`, or image-only/empty PDF with no extractable text |
| `500 Internal Server Error` | Unexpected server error during text extraction |

### 4. Detect Resume Sections
- **Endpoint**: `POST /api/v1/resumes/{resume_id}/sections`
- **Path Parameters**:
  - `resume_id` (`UUID`, required) — identifier returned by `POST /api/v1/resumes/upload`
- **Behavior**: Reuses the PDF text extraction engine and runs deterministic, rule-based heading detection (no external AI APIs) to segment the resume into canonical sections while preserving original wording and bullet formatting.

#### Success Response (`200 OK`)
```json
{
  "success": true,
  "message": "Resume sections detected successfully",
  "data": {
    "resume_id": "generated-uuid",
    "detected_sections": [
      {
        "section_name": "technical_skills",
        "heading": "Technical Skills",
        "content": "Python, Django, FastAPI, SQL",
        "confidence": 1.0
      }
    ],
    "missing_sections": [
      "certifications"
    ]
  }
}
```

#### Error Responses
| Status Code | Condition |
| --- | --- |
| `400 Bad Request` | Invalid, encrypted, or corrupted PDF document |
| `404 Not Found` | `resume_id` does not exist or the stored PDF is missing |
| `422 Unprocessable Content` | Malformed non-UUID `resume_id`, or image-only/empty PDF with no extractable text |
| `500 Internal Server Error` | Unexpected server error during section detection |

### 5. Extract Resume Skills
- **Endpoint**: `POST /api/v1/resumes/{resume_id}/skills`
- **Path Parameters**:
  - `resume_id` (`UUID`, required) — identifier returned by `POST /api/v1/resumes/upload`
- **Behavior**: Reuses PDF extraction and section detection to deterministically extract deduplicated technical and soft skills from `technical_skills`, `soft_skills`, `work_experience`, `internships`, and `projects` sections without fabricating or inferring skills from titles.

#### Success Response (`200 OK`)
```json
{
  "success": true,
  "message": "Resume skills extracted successfully",
  "data": {
    "resume_id": "generated-uuid",
    "technical_skills": [
      {
        "name": "Python",
        "category": "programming_languages",
        "source_sections": ["technical_skills", "work_experience"],
        "confidence": 1.0
      }
    ],
    "soft_skills": [
      {
        "name": "Communication",
        "category": "soft_skills",
        "source_sections": ["soft_skills"],
        "confidence": 1.0
      }
    ],
    "total_skills": 2
  }
}
```

#### Error Responses
| Status Code | Condition |
| --- | --- |
| `400 Bad Request` | Invalid, encrypted, or corrupted PDF document |
| `404 Not Found` | `resume_id` does not exist or the stored PDF is missing |
| `422 Unprocessable Content` | Malformed non-UUID `resume_id`, or image-only/empty PDF with no extractable text |
| `500 Internal Server Error` | Unexpected server error during skill extraction |

### 6. Unified Resume Analysis
- **Endpoint**: `POST /api/v1/resumes/{resume_id}/analyze`
- **Path Parameters**:
  - `resume_id` (`UUID`, required) — identifier returned by `POST /api/v1/resumes/upload`
- **Behavior**: Combines PDF text extraction, rule-based section detection, skill extraction, and basic document metrics (`page_count`, `character_count`, `total_detected_sections`, `total_technical_skills`, `total_soft_skills`) in a single response. Analysis is **100% deterministic** and does **not** call Gemini or any external AI API.

#### Success Response (`200 OK`)
```json
{
  "success": true,
  "message": "Resume analyzed successfully",
  "data": {
    "resume_id": "generated-uuid",
    "filename": "my_resume.pdf",
    "document_metrics": {
      "page_count": 2,
      "character_count": 1420,
      "total_detected_sections": 5,
      "total_technical_skills": 6,
      "total_soft_skills": 2
    },
    "detected_sections": [
      {
        "section_name": "technical_skills",
        "heading": "Technical Skills",
        "content": "Python, FastAPI, PostgreSQL, Docker",
        "confidence": 1.0
      }
    ],
    "missing_sections": [
      "certifications"
    ],
    "technical_skills": [
      {
        "name": "Python",
        "category": "programming_languages",
        "source_sections": ["technical_skills"],
        "confidence": 1.0
      }
    ],
    "soft_skills": [
      {
        "name": "Communication",
        "category": "soft_skills",
        "source_sections": ["soft_skills"],
        "confidence": 1.0
      }
    ],
    "total_skills": 2
  }
}
```

#### Error Responses
| Status Code | Condition |
| --- | --- |
| `400 Bad Request` | Invalid, encrypted, or corrupted PDF document |
| `404 Not Found` | `resume_id` does not exist or the stored PDF is missing |
| `422 Unprocessable Content` | Malformed non-UUID `resume_id`, or image-only/empty PDF with no extractable text |
| `500 Internal Server Error` | Unexpected server error during resume analysis |

### 7. Analyze Job Description
- **Endpoint**: `POST /api/v1/job-descriptions/analyze`
- **Request Body (`application/json`)**:
  ```json
  {
    "job_description_text": "Required Skills: Python, FastAPI\nPreferred Skills: Docker\nResponsibilities:\n• Build REST APIs"
  }
  ```
- **Validation Behavior**:
  - Rejects missing, empty, or whitespace-only `job_description_text` with `422 Unprocessable Content`.
  - Rejects descriptions exceeding `20,000` characters with `422 Unprocessable Content`.
  - Does not persist job description text to disk or database.
- **Parser Limitations**:
  - Uses deterministic heading aliases, regular expressions, and the built-in skill dictionary (no external AI API calls).
  - Skills not present in the dictionary and implicit/unwritten requirements are not inferred.
  - Inline prose mixing required and preferred clauses on the same line without explicit preferred keywords defaults to required.

#### Success Response (`200 OK`)
```json
{
  "success": true,
  "message": "Job description analyzed successfully",
  "data": {
    "normalized_text": "Required Skills: Python, FastAPI\nPreferred Skills: Docker\nResponsibilities:\n• Build REST APIs",
    "character_count": 98,
    "detected_sections": [
      {
        "section_name": "required_skills",
        "heading": "Required Skills",
        "content": "Python, FastAPI"
      },
      {
        "section_name": "preferred_skills",
        "heading": "Preferred Skills",
        "content": "Docker"
      },
      {
        "section_name": "responsibilities",
        "heading": "Responsibilities",
        "content": "• Build REST APIs"
      }
    ],
    "required_technical_skills": [
      {
        "name": "Python",
        "category": "programming_languages",
        "requirement_level": "required",
        "source_sections": ["required_skills", "responsibilities"]
      }
    ],
    "preferred_technical_skills": [
      {
        "name": "Docker",
        "category": "tools",
        "requirement_level": "preferred",
        "source_sections": ["preferred_skills"]
      }
    ],
    "required_soft_skills": [],
    "preferred_soft_skills": [],
    "responsibilities": ["Build REST APIs"],
    "experience_requirements": [],
    "education_requirements": [],
    "certification_requirements": []
  }
}
```

### 8. Match Resume Against Job Description
- **Endpoint**: `POST /api/v1/resumes/{resume_id}/match`
- **Path Parameters**:
  - `resume_id` (`UUID`, required) — identifier returned by `POST /api/v1/resumes/upload`
- **Request Body (`application/json`)**:
  ```json
  {
    "job_description_text": "Required Qualifications\n• Python, FastAPI, Docker\nPreferred Qualifications\n• AWS preferred"
  }
  ```
- **Matching Formulas** (returns `null` when a denominator is `0`, never `100%`):
  - `required_technical_match_percentage = round(matched_required_technical_skills / total_required_technical_skills * 100, 2)`
  - `preferred_technical_match_percentage = round(matched_preferred_technical_skills / total_preferred_technical_skills * 100, 2)`
  - `overall_skill_match_percentage = round(total_matched_skills / total_jd_skills * 100, 2)`
- **Meaning of `not_verified`**:
  - Used for education, certification, and experience requirements whenever the resume lacks explicit supporting evidence (e.g., missing section, ambiguous multi-role durations, or unstated field/certification details), rather than assuming the requirement is either satisfied or absent.
- **Limitations**:
  - Skill matching compares only explicitly extracted canonical skills (not an ATS score).
  - Job descriptions and match results are processed in memory and not persisted.

#### Success Response (`200 OK`)
```json
{
  "success": true,
  "message": "Resume matched against job description successfully",
  "data": {
    "resume_id": "generated-uuid",
    "filename": "my_resume.pdf",
    "matched_skills": [
      {
        "name": "Python",
        "category": "programming_languages",
        "requirement_level": "required",
        "skill_type": "technical",
        "resume_evidence_sections": ["technical_skills", "work_experience"]
      }
    ],
    "missing_skills": [
      {
        "name": "Docker",
        "category": "tools",
        "requirement_level": "required",
        "skill_type": "technical"
      }
    ],
    "qualification_comparisons": [
      {
        "qualification_type": "education",
        "requirement_text": "Bachelor's degree in Computer Science",
        "status": "matched",
        "is_preferred": false,
        "evidence_section": "education",
        "evidence_excerpt": "B.S. in Computer Science (2020)",
        "reason": "Resume education section explicitly satisfies degree criteria."
      }
    ],
    "metrics": {
      "total_required_technical_skills": 2,
      "matched_required_technical_skills": 1,
      "total_preferred_technical_skills": 1,
      "matched_preferred_technical_skills": 0,
      "total_required_soft_skills": 0,
      "matched_required_soft_skills": 0,
      "total_preferred_soft_skills": 0,
      "matched_preferred_soft_skills": 0,
      "required_technical_match_percentage": 50.0,
      "preferred_technical_match_percentage": 0.0,
      "overall_skill_match_percentage": 33.33
    },
    "overall_skill_match_percentage": 33.33
  }
}
```

### 9. Explainable ATS-Style Scoring
> **Disclaimer:** This is a transparent, project-specific deterministic score derived from extracted resume text and job description matching. It does **not** replicate any proprietary commercial ATS algorithm and does **not** guarantee interview or hiring outcomes.

- **Endpoint**: `POST /api/v1/resumes/{resume_id}/ats-score`
- **Path Parameters**:
  - `resume_id` (`UUID`, required) — identifier returned by `POST /api/v1/resumes/upload`
- **Request Body (`application/json`)**:
  ```json
  {
    "job_description_text": "Required Qualifications\n• 3+ years of Python experience\n• Python, FastAPI, PostgreSQL\n• Strong Communication"
  }
  ```
- **Component Base Weights**:
  | Component | Base Weight |
  | --- | ---: |
  | Required technical skills | 40 |
  | Preferred technical skills | 10 |
  | Required soft skills | 10 |
  | Preferred soft skills | 5 |
  | Education and qualifications | 15 |
  | Resume structure and completeness | 10 |
  | Contact information and readability | 10 |
  | **Total** | **100** |
- **Score Label Thresholds**:
  - `85.0 - 100.0`: `Excellent`
  - `70.0 - 84.99`: `Good`
  - `50.0 - 69.99`: `Fair`
  - `0.0 - 49.99`: `Needs Improvement`
- **Zero-Denominator & Evidence Rules**:
  - Categories with zero applicable JD requirements are marked `applicable: false` (never granted automatic 100% credit), and their base weights are redistributed proportionally across applicable categories so effective weights normalize to 100.
  - Missing optional sections (`personal_information`, `certifications`, `achievements`, `publications`, `languages`, `interests`) never penalize structure; only the 4 core groups (Summary/Objective, Skills, Experience/Projects, Education) are checked.
  - `not_verified` qualification requirements receive 0 automatic credit due to insufficient explicit evidence, rather than assuming the candidate lacks the qualification.
  - Contact/readability checks look only for identifiable email/phone signals, extractable character/section counts, and 1–4 page count (no visual PDF layout inspection is claimed).

#### Success Response (`200 OK`)
```json
{
  "success": true,
  "message": "ATS-style score calculated successfully",
  "data": {
    "resume_id": "generated-uuid",
    "filename": "my_resume.pdf",
    "overall_score": 88.46,
    "score_label": "Excellent",
    "score_thresholds": {
      "Excellent": "85.0 - 100.0",
      "Good": "70.0 - 84.99",
      "Fair": "50.0 - 69.99",
      "Needs Improvement": "0.0 - 49.99"
    },
    "components": [
      {
        "component": "required_technical_skills",
        "label": "Required Technical Skills",
        "base_weight": 40.0,
        "effective_weight": 47.06,
        "raw_percentage": 100.0,
        "weighted_score": 47.06,
        "applicable": true,
        "explanation": "Matched 3 of 3 required technical skills (100.0%)."
      }
    ],
    "matched_requirements": ["Python (required technical skill)"],
    "missing_requirements": [],
    "unverified_requirements": [],
    "strengths": ["Matched all required technical skills listed in the job description."],
    "improvement_recommendations": [],
    "score_explanation": "Overall ATS-style score is 88.46/100 (Excellent)...",
    "disclaimer": "This score is a transparent, project-specific deterministic evaluation..."
  }
}
```

### 10. ATS Recommendations
- **Endpoint**: `POST /api/v1/resumes/{resume_id}/recommendations`
- **Path Parameters**:
  - `resume_id` (`UUID`, required) — identifier returned by `POST /api/v1/resumes/upload`
- **Request Body (`application/json`)**:
  ```json
  {
    "job_description_text": "Required Qualifications\n• 3+ years of Python experience\n• Python, FastAPI, Docker\nPreferred Qualifications\n• AWS preferred"
  }
  ```
- **Recommendation Categories & Priority Rules**:
  - `missing_required_skills`: `high` for missing required technical skills, `medium` for missing required soft skills.
  - `preferred_skills`: `low` for missing preferred skills (explicitly noted as optional).
  - `resume_structure`: `high` when `Skills` or `Experience or Projects` core groups are missing, `medium` when `Summary/Objective` or `Education` is missing. Absent optional sections (`publications`, `interests`, etc.) are never penalized or recommended.
  - `qualification_evidence`: `medium` for unverified (`not_verified`) required qualifications, `low` for unverified preferred qualifications.
  - `contact_and_readability`: `high` for missing email or minimal extracted text (`< 200` chars / `0` sections), `medium` for missing phone, `low` for page count outside `1–4`. Visual PDF layout defects are never claimed.
  - `content_clarity`: `medium` for passive bullet phrasing (`"Responsible for..."`, `"Worked on..."`, etc.), `low` for very brief bullets (`<= 4` words or `< 25` chars) or missing quantifiable outcomes.
- **Anti-Fabrication Safeguards**:
  - Every skill, qualification, and wording suggestion instructs the user to add details **only** if genuinely possessed (`requires_user_confirmation: true`).
  - Missing measurable outcomes suggest placeholders (e.g., `"[reduced latency by X%]"`) rather than inventing metrics, achievements, or technologies.
- **Known Limitations**:
  - Deterministic pattern matching does not understand domain nuance beyond explicit phrasing rules and the built-in skill dictionary.
  - Visual PDF formatting/layout is not inspected.
  - Recommendations and JD inputs are not persisted.

#### Success Response (`200 OK`)
```json
{
  "success": true,
  "message": "Resume recommendations generated successfully",
  "data": {
    "resume_id": "generated-uuid",
    "filename": "my_resume.pdf",
    "recommendations": [
      {
        "recommendation_id": "rec-001",
        "category": "missing_required_skills",
        "priority": "high",
        "title": "Address missing required skill: Docker",
        "explanation": "The job description lists Docker as a required technical skill, and it was not found in your extracted resume skills.",
        "suggested_action": "Add Docker to your Skills or Work Experience section only if you genuinely possess hands-on experience with it. Do not list skills you have not used.",
        "evidence_source": "JD required technical skill: Docker",
        "requires_user_confirmation": true
      }
    ],
    "total_recommendations": 1,
    "priority_counts": {
      "high": 1,
      "medium": 0,
      "low": 0
    }
  }
}
```

### 11. Tailor Resume Content
- **Endpoint**: `POST /api/v1/resumes/{resume_id}/tailor`
- **Path Parameters**:
  - `resume_id` (`UUID`, required) — identifier returned by `POST /api/v1/resumes/upload`
- **Request Body (`application/json`)**:
  ```json
  {
    "job_description_text": "Required Skills: Python, FastAPI, Docker\nPreferred Skills: PostgreSQL"
  }
  ```
- **Tailoring Rules**:
  - **Professional Summary**: Highlights verified JD-aligned resume skills without inventing years, roles, or metrics.
  - **Skills**: Prioritizes existing JD-matched skills (`required` → `preferred` → remaining existing skills); missing JD skills are listed separately in `excluded_missing_jd_skills` and never added.
  - **Work Experience & Projects**: Prioritizes relevant entries/bullets/projects and rewrites passive openings (e.g., `"Responsible for developing..."` → `"Developed..."`, `"Helped with..."` → `"Contributed to..."`) while keeping all original facts and technologies intact.
  - **Education & Certifications**: Preserved verbatim without inference.
- **Anti-Fabrication Safeguards**:
  - Every section records `source_sections`, `status` (`rewritten`, `retained`, or `insufficient_evidence`), `change_explanation`, and `requires_user_review: true` (`review_status: "pending_user_review"`).
  - Never overwrites the uploaded PDF, never persists tailored output, and never fabricates missing skills, qualifications, or numerical outcomes.

#### Success Response (`200 OK`)
```json
{
  "success": true,
  "message": "Resume tailored successfully for target job description",
  "data": {
    "resume_id": "generated-uuid",
    "filename": "my_resume.pdf",
    "review_required": true,
    "review_status": "pending_user_review",
    "summary": {
      "original_text": "Software developer.",
      "tailored_text": "Software developer. Verified job-aligned capabilities include Python, FastAPI.",
      "status": "rewritten",
      "source_sections": ["professional_summary", "technical_skills"],
      "change_explanation": "Appended verified job-matching skills from the candidate's resume without adding unverified claims or years.",
      "requires_user_review": true
    },
    "skills": {
      "prioritized_technical_skills": [
        {
          "name": "Python",
          "category": "programming_languages",
          "is_jd_match": true,
          "requirement_level": "required",
          "source_sections": ["technical_skills"]
        }
      ],
      "prioritized_soft_skills": [],
      "excluded_missing_jd_skills": ["Docker"],
      "status": "rewritten",
      "source_sections": ["technical_skills"],
      "change_explanation": "Prioritized existing resume skills that match job requirements while keeping missing JD skills excluded.",
      "requires_user_review": true
    },
    "experience_status": "rewritten",
    "experience_entries": [],
    "projects_status": "retained",
    "projects": [],
    "education": {
      "section_name": "education",
      "original_content": "B.S. Computer Science (2021)",
      "tailored_content": "B.S. Computer Science (2021)",
      "status": "retained",
      "source_section": "education",
      "change_explanation": "Preserved original education details verbatim without inference.",
      "requires_user_review": true
    },
    "certifications": {
      "section_name": "certifications",
      "original_content": null,
      "tailored_content": null,
      "status": "insufficient_evidence",
      "source_section": null,
      "change_explanation": "No certifications section detected in the resume; nothing inferred.",
      "requires_user_review": true
    },
    "change_explanations": [],
    "source_evidence_sections": ["professional_summary", "technical_skills", "education"],
    "disclaimer": "This tailored draft was generated deterministically from verified resume evidence without adding missing job description skills or inventing metrics. User review is required before treating this content as final."
  }
}
```

### 12. Tailored Resume Preview (Frontend)
- **Route**: `/resumes/:resumeId/preview` (reached automatically after uploading & submitting on `/analyze`, or directly with manual job description entry)
- **Capabilities**:
  - Displays tailored resume content in a readable resume layout across Light, Dark, and System themes (`Professional Summary`, `Technical Skills`, `Soft Skills` if present, `Work Experience`, `Internships` if present, `Projects`, `Education`, `Certifications`), hiding empty sections automatically.
  - Inline editing for summary, skills (add/edit/remove), experience/internship headers and bullets (add/edit/remove), projects (title, description, technologies, add/remove), education, and certifications.
  - Side-by-side **Missing Job Description Skills** panel (never auto-added) and **Change Explanations & Provenance** panel showing original vs. tailored wording, source sections, and items requiring user verification.
  - **Reset Changes** confirmation modal restoring the original Task 5.1 tailoring output, plus explicit **Confirm Review** action (`Pending User Review` by default).
- **Current Limitations**:
  - **Session edits before saving**: Preview edits stay in React state until you explicitly click **Save Version** or **Update Version**; refreshing before saving discards unpersisted edits.
  - **PDF download**: Preview downloads use `POST /api/v1/resumes/{resume_id}/export-pdf` against the current editable draft, while saved versions can be exported directly via `GET /api/v1/resumes/{resume_id}/versions/{version_id}/export-pdf`.

### 13. Tailored Resume PDF Export
- **Dependency**: Built with **ReportLab** (`reportlab` Platypus) using standard built-in Helvetica fonts on an A4 single-column layout.
- **Endpoint**: `POST /api/v1/resumes/{resume_id}/export-pdf`
  - Validates `resume_id` (`UUID`) and strict draft payload (`TailoredResumePdfExportRequest` with length/item limits, control-character cleanup, empty-entry filtering, and extra-field rejection).
  - Generates the PDF strictly from the user's current editable preview draft (`summary`, `technical_skills`, `soft_skills`, `work_experience`, `internships`, `projects`, `education`, `certifications`, and optional `additional_sections`) — never from the unedited Task 5.1 output or original PDF body, while preserving detected candidate name/contact header lines when omitted.
  - Streams an in-memory `BytesIO` response with `Content-Type: application/pdf` and safe `Content-Disposition: attachment; filename="tailored_resume.pdf"`.
- **Frontend Workflow**: Clicking **Download PDF** on `/resumes/:resumeId/preview` posts the live `draft` state as a binary Axios `blob`, triggers a browser download, and releases the temporary object URL without clearing edits or auto-confirming review status.
- **PDF Layout & Formatting**:
  - Clean A4 layout with margins, section hierarchy, wrapped paragraphs, bullet lists, multi-page page breaks (`Page X of Y` footer on multi-page exports), XML escaping for special characters, and automatic omission of empty sections.
- **Limitations & Storage Guarantee**:
  - Generated PDFs are rendered in memory on demand and **are not permanently stored, saved, or versioned** on disk or in a database.
  - The original uploaded PDF remains completely untouched.

### 14. Resume Version Management & Persistence
- **Database Models & Persistence**:
  - `ResumeDocument` (`resume_documents` table): Persists uploaded resume UUIDs, `original_filename`, `stored_filename`, `file_size`, `content_type`, `status`, sequential `next_version_number` counter, and `created_at` / `updated_at` timestamps across backend restarts.
  - `ResumeVersion` (`resume_versions` table): Persists sequential snapshots (`version_number`, unique per `resume_document_id`), `job_title`, `company_name`, `job_description_snapshot`, `ats_score`, structured edited `tailored_content` (`JSONB` on PostgreSQL / `JSON` on SQLite), `review_status`, and timestamps.
  - Original uploaded PDF files are never modified; previously saved versions remain readable, editable, comparable, and exportable to PDF even if the temporary source PDF upload file is removed from disk. Generated PDF binaries are never permanently stored in the database.
- **Database Setup & Alembic Migrations**:
  1. SQLite is configured out of the box in [backend/.env.example](backend/.env.example): `DATABASE_URL="sqlite:///./storage/ai_resume_analyzer.db"`.
  2. For PostgreSQL, replace `DATABASE_URL` in `backend/.env` with `postgresql+psycopg://<username>:<password>@localhost:5432/ai_resume_analyzer`.
  3. Apply migrations from `backend/`: `alembic upgrade head`.
- **Version Management API Endpoints**:
  - `POST /api/v1/resumes/{resume_id}/versions` — Save the current edited draft as the next sequential version (`v1`, `v2`, ...) inside a DB transaction.
  - `GET /api/v1/resumes/{resume_id}/versions` — List lightweight version summaries and `source_file_available` flag.
  - `GET /api/v1/resumes/{resume_id}/versions/{version_id}` — Retrieve full saved version draft and metadata.
  - `PUT /api/v1/resumes/{resume_id}/versions/{version_id}` — Update an existing saved version in place while preserving its identity, `version_number`, and `created_at`.
  - `DELETE /api/v1/resumes/{resume_id}/versions/{version_id}` — Delete a version transactionally without renumbering remaining or future versions.
  - `GET /api/v1/resumes/{resume_id}/versions/{version_id}/export-pdf` — Render an in-memory ATS-friendly PDF directly from that saved version's stored draft via ReportLab (`tailored_resume_v{N}.pdf`).
- **Frontend Save, Edit, Delete, Compare & Export Workflows**:
  - **Save / Update**: Click **Save Version** on `/resumes/:resumeId/preview` to store the live draft, job title, company, JD snapshot, ATS score (when available), and review status without resetting your edits or auto-approving review. Opening a saved version loads `/resumes/:resumeId/preview?versionId=...` with **Update Version vN** (in-place update) and **Save as New Version**.
  - **Version History & Deterministic Diff**: Visit `/resumes/:resumeId/versions` to **View**, **Edit**, **Download PDF**, or **Delete** (with confirmation modal) saved versions, and select any two versions under **Compare Two Versions** for deterministic side-by-side diffs (Added / Removed / Modified / Unchanged across summary, technical & soft skills, experience, internships, projects, education, and certifications).

---

## Current Limitations

- **Workspace Shell Pages**: The core end-to-end user flow runs through **Analyze Resume** (`/analyze`), **Tailored Resume Preview** (`/resumes/:resumeId/preview`), and **Version History** (`/resumes/:resumeId/versions`). The secondary sidebar routes (`/dashboard`, `/resumes`, `/history`, and `/settings`) currently provide UI layout shells and theme preferences rather than global database-backed workspace lists.
- **Deterministic Matching Scope**: Parsing, skill extraction, ATS scoring, and tailoring are rule- and dictionary-based rather than LLM-driven semantic analysis, and PDF visual formatting is not parsed as layout critique.
- **On-Demand PDFs**: Exported PDFs are streamed from memory and never stored permanently in the database or upload folder.

---

## Security Considerations

- **No-Login Access Model**: Built intentionally without login, user accounts, or multi-tenant authorization. UUIDs identify resources and do **not** act as user access controls.
- **Sensitive Data Hygiene**: Resumes and databases contain personal information. Never commit `.env`, `*.db`/`*.sqlite*`, API keys (`GEMINI_API_KEY`, `RATE_LIMIT_HASH_SALT`), or `backend/storage/` files.
- **Public Portfolio Guardrails**: Public deployments should set a strong `RATE_LIMIT_HASH_SALT` (`>= 16` chars in production/staging), configure `TRUSTED_PROXY_IPS` / `TRUSTED_PROXY_HOPS` accurately for their reverse proxy, enforce `RATE_LIMIT_ENABLED=true` and `AI_DAILY_MAX_REQUESTS`, and optionally schedule `python -m app.usage.cleanup_cli` with `PDF_RETENTION_DAYS`. See [SECURITY.md](SECURITY.md) for details and vulnerability reporting.

---

## Contributing & License

- Contributions are welcome — please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request.
- Security guidelines and reporting instructions are documented in [SECURITY.md](SECURITY.md).
- Licensed under the [MIT License](LICENSE).
