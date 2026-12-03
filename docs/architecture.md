# System Architecture

This document describes the implemented architecture of the **AI Resume Analyzer & Tailored Resume Generator** — a single-user, local-first full-stack web application.

---

## 1. High-Level Architecture

The application uses a decoupled React SPA frontend and a deterministic FastAPI backend backed by SQLAlchemy + Alembic persistence (SQLite by default, PostgreSQL-compatible).

```mermaid
flowchart LR
    UI["React + Vite Frontend (TS, Tailwind)"] -->|"HTTP JSON & Binary Blob (/api/v1/*)"| API["FastAPI Backend"]
    API --> RES["Resume Engine (Upload, PyMuPDF, Sections, Skills, Analyzer)"]
    API --> JD["JD & Matching Engine (Parser, Matcher, ATS Scorer, Recommendations)"]
    API --> TAILOR["Tailoring Engine (Fact-Preserving Rewrites)"]
    API --> PDF["ReportLab PDF Generator (In-Memory BytesIO)"]
    API --> VER["Version Service (CRUD & Sequential Snapshots)"]
    RES -->|"UUID PDF files"| DISK["Private Upload Storage (backend/storage/uploads)"]
    RES --> DB["SQLAlchemy + Alembic DB (SQLite default / PostgreSQL)"]
    VER --> DB
```

---

## 2. Frontend Architecture (`frontend/src/`)

- **`main.tsx` & `App.tsx`**: React 19 SPA with `BrowserRouter` and `ThemeProvider` (`Light` / `Dark` / `System`).
- **Active End-to-End Routes**:
  - `/analyze` ([`AnalyzePage.tsx`](../frontend/src/pages/AnalyzePage.tsx)): PDF drag-and-drop upload (`POST /resumes/upload`) paired with target role, company, and job description input.
  - `/resumes/:resumeId/preview` ([`TailoredResumePreviewPage.tsx`](../frontend/src/pages/TailoredResumePreviewPage.tsx)): Editable tailored resume preview supporting inline section/bullet/project/skill edits, change provenance inspection ([`ChangeExplanationsPanel.tsx`](../frontend/src/components/preview/ChangeExplanationsPanel.tsx)), isolated missing JD skills ([`MissingSkillsPanel.tsx`](../frontend/src/components/preview/MissingSkillsPanel.tsx)), explicit user review confirmation, on-demand PDF download, and version saving/updating (`?versionId=...`).
  - `/resumes/:resumeId/versions` ([`ResumeVersionsPage.tsx`](../frontend/src/pages/ResumeVersionsPage.tsx)): Persistent version history listing, inspection modal, edit navigation, delete confirmation, saved-version PDF export, and deterministic side-by-side comparison ([`VersionComparisonPanel.tsx`](../frontend/src/components/preview/VersionComparisonPanel.tsx)).
- **Static / UI Shell Pages**: `/`, `/dashboard`, `/resumes`, `/history`, and `/settings` provide the SaaS layout and theme controls; `DashboardPage`, `ResumesPage`, `HistoryPage`, and `SettingsPage` currently display client-side empty/session shells rather than backed workspace lists.
- **State & API Layer**:
  - [`services/api.ts`](../frontend/src/services/api.ts): Typed Axios client (`VITE_API_BASE_URL`), `responseType: 'blob'` downloads, and Pydantic validation `loc` error formatting (`extractBlobApiErrorMessage` / `extractApiErrorMessage`).
  - [`utils/tailoringPreviewState.ts`](../frontend/src/utils/tailoringPreviewState.ts): Immutable original vs. controlled editable `draft` state, `buildPdfExportPayload`, `createDraftFromSavedVersion`, `hasDraftEdits`, `hasSavedDraftEdits`, and deterministic `buildSavedVersionComparison`.

---

## 3. Backend Architecture (`backend/app/`)

- **`main.py` & `core/config.py`**:
  - `Settings` (`pydantic-settings`) defaults `DEBUG=False`, `DATABASE_URL="sqlite:///./storage/ai_resume_analyzer.db"`, `MAX_UPLOAD_SIZE=5MB`, and explicit localhost CORS origins (`http://localhost:5173`, `http://127.0.0.1:5173`).
  - `CORSMiddleware` disables credentials (`allow_credentials=False`), restricts methods to `GET, POST, PUT, DELETE, OPTIONS`, restricts headers to `Content-Type, Accept`, and exposes `Content-Disposition` for PDF downloads.
  - A global unhandled exception handler returns a generic `500` JSON response without exposing stack traces, SQL, or disk paths.
- **Domain Modules**:
  - **`resume/`**: Chunked upload validation (`validators.py`: filename sanitization, `.pdf` check, `%PDF-` signature, PyMuPDF corruption/encryption validation, server UUID naming), page-by-page text extraction (`pdf_extractor.py`), rule-based 14-section detection (`section_detector.py`), word-boundary skill matching (`skill_extractor.py`), unified analysis (`analyzer.py`), and fast-lookup memory cache (`registry.py`).
  - **`job_description/`**: Deterministic JD parser (`parser.py`) classifying required vs. preferred technical/soft skills, responsibilities, experience, education, and certifications.
  - **`matching/`**: Set-based skill comparison, percentage metrics (`null` on zero denominators), and qualification comparisons (`matched`, `missing`, `not_verified`).
  - **`ats/`**: Weighted explainable scoring (`scorer.py`) redistributing weights proportionally when JD categories have zero requirements.
  - **`recommendations/`**: Non-fabricating improvement guidance (`engine.py`) with placeholders and `requires_user_confirmation=True`.
  - **`tailoring/`**: Conservative summary highlighting, skill prioritization (never inserting missing JD skills), passive-verb bullet clarification, prose-vs-header separation, and verbatim education/certification preservation (`engine.py`).
  - **`pdf_generation/`**: ReportLab Platypus A4 renderer (`generator.py`) with XML escaping, `KeepTogether` page breaks, multi-page `"Page X of Y"` footers, and strict payload limits (`schemas.py`). Generated PDFs are streamed from `BytesIO` and never persisted.
  - **`versions/` & `models/`**: Persistent CRUD services (`versions/service.py`) and SQLAlchemy 2 ORM models (`models/resume.py`).

---

## 4. Database & Persistence Design

- **ORM Models (`backend/app/models/resume.py`)**:
  - `ResumeDocument` (`resume_documents`): Stores uploaded resume UUIDs, `original_filename`, `stored_filename`, `file_size`, `content_type`, `status`, atomic `next_version_number`, and timestamps.
  - `ResumeVersion` (`resume_versions`): Stores `resume_document_id` (FK with `ON DELETE CASCADE`), sequential unique `version_number`, `job_title`, `company_name`, `job_description_snapshot`, `ats_score`, structured edited `tailored_content` (`JSON().with_variant(JSONB, "postgresql")`), `review_status` (`pending_user_review` / `approved_by_user`), and timestamps.
- **Migrations (`backend/alembic/`)**:
  - Revision `0001_resume_versions` creates both tables, check constraints, unique `(resume_document_id, version_number)` index, and creation-time indexes.
  - Uses `render_as_batch=True` when targeting SQLite (`sqlite:///./storage/ai_resume_analyzer.db`) and native DDL + `JSONB` when targeting PostgreSQL (`postgresql+psycopg://...`).
- **Source File Resilience**:
  - Original uploaded PDF files in `backend/storage/uploads/` are never modified. If a temporary uploaded PDF is later removed from disk, saved `ResumeVersion` snapshots remain readable, editable, comparable, and exportable to PDF via ReportLab (`source_file_available: false`), while text-extraction routes clearly report the missing source file (`404`).

---

## 5. End-to-End Request Flow

1. **Upload**: Client `POST`s a PDF to `/api/v1/resumes/upload` -> validated and stored as `storage/uploads/<uuid>.pdf` -> persisted as `ResumeDocument` in the database -> `resume_id` returned.
2. **Analyze / Tailor**: Client `POST`s target JD text to `/tailor` (and optionally `/match`, `/ats-score`, `/recommendations`) -> PDF text is extracted via PyMuPDF -> deterministic tailored draft returned with `pending_user_review`.
3. **Edit & Export**: User edits the draft in React state on `/resumes/:resumeId/preview` -> **Download PDF** sends the live edited draft to `POST /resumes/{resume_id}/export-pdf` -> ReportLab renders an in-memory A4 PDF.
4. **Save, Restore, Compare & Re-Export**: **Save Version** persists the edited draft via `POST /resumes/{resume_id}/versions` (`v1`, `v2`, ...) -> **Version History** lists saved versions, opens `/preview?versionId=...` for in-place `PUT` updates, deletes without renumbering historical numbers, runs deterministic client-side diffs, and exports stored snapshots via `GET /versions/{version_id}/export-pdf`.
