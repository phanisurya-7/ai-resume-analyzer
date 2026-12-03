# Security Policy

## Architectural Scope & Intended Usage

**AI Resume Analyzer** is designed strictly as a **single-user, local-first** application:
- There is **no built-in user authentication, login, session system, JWT, or multi-user authorization**.
- UUID identifiers (`resume_id`, `version_id`) identify records within your local workspace and **do not** provide access control or tenant isolation.
- By default, backend development settings bind to localhost (`127.0.0.1`), default `DEBUG` to `False`, and restrict CORS origins to `http://localhost:5173` and `http://127.0.0.1:5173` with `allow_credentials=False`.

---

## Handling Sensitive Resume Data

Resumes, job descriptions, and saved versions often contain **Personally Identifiable Information (PII)** such as full names, email addresses, phone numbers, physical locations, and employment histories.

1. **Never commit sensitive files to Git**:
   - Do not commit `.env`, `backend/.env`, `frontend/.env`, SQLite database files (`*.db`, `*.sqlite*`), uploaded PDFs (`backend/storage/`), or real candidate resumes.
2. **Local Storage Security**:
   - Uploaded PDFs are validated (`.pdf` extension, `%PDF-` signature, `5 MB` limit, PyMuPDF parsing, password-encrypted PDF rejection) and stored under server-generated UUID filenames in `backend/storage/uploads/` outside static frontend assets.
   - Exported PDFs are rendered in memory using ReportLab (`xml.sax.saxutils.escape` applied to all user text) and streamed directly without persisting output PDFs to disk.
3. **Database Credentials**:
   - If switching from default SQLite to PostgreSQL, supply credentials exclusively via `DATABASE_URL` in your local `backend/.env` file.

---

## Self-Hosting / Public Deployment Warning

**Do NOT expose the FastAPI backend directly to the public internet or untrusted networks.**

Because there is no built-in authentication:
- Anyone who can reach the API can upload PDFs (consuming CPU/disk), read/modify/delete records if UUIDs are known, or trigger PDF parsing/export.
- If you choose to self-host remotely, place the backend and frontend behind:
  - External authentication (e.g., reverse-proxy Basic/SSO auth, VPN, or SSH tunnel),
  - HTTPS/TLS termination,
  - Network/firewall isolation, and
  - Request rate limiting and proxy body-size limits.

---

## Reporting Security Vulnerabilities

If you discover a security vulnerability in this repository:
- **Do not** publish exploit details or sensitive test data in a public pull request.
- Report the issue privately via **GitHub Security Advisories** at:
  `https://github.com/phanisurya-7/ai-resume-analyzer/security/advisories/new`
- If GitHub Security Advisories are unavailable for your report, open a minimal issue at `https://github.com/phanisurya-7/ai-resume-analyzer/issues` requesting a private review channel without posting exploit payloads or personal data.
