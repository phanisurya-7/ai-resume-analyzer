# AI Resume Analyzer & Tailored Resume Generator

A modular full-stack application for analyzing resumes against target job descriptions, identifying skill gaps, and generating tailored, ATS-ready resumes.

---

## Technology Stack

### Frontend
- **React 19** + **TypeScript** + **Vite**
- **Tailwind CSS v4** (`@tailwindcss/vite`, Light / Dark / System themes)
- **React Router** (`react-router-dom`)
- **Axios** & **Lucide React**

### Backend
- **Python** + **FastAPI**
- **Pydantic** & **Pydantic Settings**
- **PyMuPDF** (`pymupdf`) & **python-multipart**
- **SQLAlchemy** (`psycopg` driver, PostgreSQL / Supabase-compatible)

---

## Project Structure

```text
ai-resume-analyzer/
├── frontend/                  # React + Vite + TypeScript SPA
├── backend/
│   ├── app/
│   │   ├── api/v1/endpoints/  # Versioned REST endpoints (health, resumes)
│   │   ├── core/              # Environment-based configuration
│   │   ├── db/                # SQLAlchemy Base & session setup
│   │   ├── resume/            # PDF validation, storage, and extraction modules
│   │   └── main.py            # FastAPI application & CORS setup
│   ├── storage/uploads/       # Private local upload directory (gitignored)
│   ├── tests/                 # Pytest automated test suite
│   └── requirements.txt
└── docs/
    └── architecture.md        # System & module architecture
```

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

Never commit `.env` files, uploaded resumes, API keys, or credentials to Git.

---

## Installation & Development Commands

### Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
- Swagger UI: `http://localhost:8000/docs` (also redirected from `/api/v1/docs`)
- Health endpoint: `http://localhost:8000/api/v1/health`

Run backend tests:
```powershell
cd backend
pytest -v
```

### Frontend
```powershell
cd frontend
npm install
npm run dev
```
- Frontend dev server: `http://localhost:5173`
- Production build & lint: `npm run build` and `npm run lint`

---

## API Documentation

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
> **Development Notice:** Authentication is not implemented yet. This endpoint is currently intended for local development only and must be protected with authentication and rate limiting before any public deployment.

- **Endpoint**: `POST /api/v1/resumes/upload`
- **Request Format**: `multipart/form-data`
  - Field name: `file` (required)
- **Supported File Type**: PDF only (`.pdf` extension, `%PDF-` magic signature, and structural validation via PyMuPDF)
- **File Size Limit**: `5 MB` (`5242880` bytes by default via `MAX_UPLOAD_SIZE`)
- **Storage Behavior**: Stored privately in `backend/storage/uploads/` using a server-generated UUID filename (`<uuid>.pdf`). Original filenames are sanitized and returned as metadata only; filesystem paths are never exposed.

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
> **Temporary Registry Notice:** Uploaded resume metadata is currently held in a temporary in-memory registry (`backend/app/resume/registry.py`) to map `resume_id` to the stored UUID file. It will be replaced by PostgreSQL / Supabase persistence in a later phase.

- **Endpoint**: `POST /api/v1/resumes/{resume_id}/extract`
- **Path Parameters**:
  - `resume_id` (`UUID`, required) — identifier returned by `POST /api/v1/resumes/upload`
- **Behavior**: Locates the stored PDF via the server-side registry, extracts text page-by-page using PyMuPDF, and normalizes excessive whitespace while preserving headings, bullets, technical terms, emails, phone numbers, and dates.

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

---

## License

Licensed under the [MIT License](LICENSE).
