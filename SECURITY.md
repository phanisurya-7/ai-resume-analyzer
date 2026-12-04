# Security Policy

## Architectural Scope & Access Model

**AI Resume Analyzer** intentionally operates **without built-in user authentication, accounts, session cookies, or multi-tenant authorization**:
- For local single-user development, SQLite persistence (`sqlite:///./storage/ai_resume_analyzer.db`) keeps all uploads, versions, and usage tables on your machine.
- For public portfolio deployment (no login), backend abuse/cost protections (upload/text caps, trusted-proxy IP rate limiting, global daily Gemini request quotas, SHA-256 tailoring cache, and manual/cron cleanup) protect shared backend resources.
- UUID identifiers (`resume_id`, `version_id`) address resources cleanly and **do not** serve as secret access controls across untrusted users.
- By default, backend settings bind locally, set `DEBUG=False`, disable CORS credentials (`allow_credentials=False`), and restrict origins to `FRONTEND_URL` / `CORS_ORIGINS`.

---

## Handling Sensitive Resume Data

Resumes, job descriptions, and saved versions often contain **Personally Identifiable Information (PII)** such as full names, email addresses, phone numbers, physical locations, and employment histories.

1. **Never commit sensitive files to Git**:
   - Do not commit `.env`, `backend/.env`, `frontend/.env`, SQLite database files (`*.db`, `*.sqlite*`), uploaded PDFs (`backend/storage/`), or real candidate resumes.
2. **Local Storage Security**:
   - Uploaded PDFs are validated (`.pdf` extension, `%PDF-` signature, `5 MB` limit, PyMuPDF parsing, password-encrypted PDF rejection) and stored under server-generated UUID filenames in `backend/storage/uploads/` outside static frontend assets.
   - Exported PDFs are rendered in memory using ReportLab (`xml.sax.saxutils.escape` applied to all user text) and streamed directly without persisting output PDFs to disk.
3. **Database & Backend Secret Hygiene**:
   - Store `DATABASE_URL`, `GEMINI_API_KEY`, and `RATE_LIMIT_HASH_SALT` exclusively in backend environment variables (never in `frontend/.env`, API responses, or logs).
   - `RATE_LIMIT_ENABLED=true` requires a non-placeholder `RATE_LIMIT_HASH_SALT` (`>= 16` chars) when `ENVIRONMENT` is `production`, `prod`, or `staging`; raw client IPs are hashed with HMAC-SHA256 before persistence.
   - Stale-upload cleanup (`PDF_RETENTION_DAYS=0` by default) rejects symlinks and path traversal, preserves all `ResumeVersion` records and any linked source PDFs, and runs only via manual/cron execution (`python -m app.usage.cleanup_cli [--dry-run]`).

---

## Public Deployment Requirements

If hosting ResumeAI publicly without login (e.g., as a portfolio demo) or privately self-hosting:
- **PostgreSQL / Multi-Worker Consistency**: Use PostgreSQL (such as Supabase Postgres) instead of local SQLite when running multiple workers or container instances so rate limits, global daily Gemini quotas, cache entries, and saved versions remain consistent.
- **Trusted Proxy Headers**: Set `TRUSTED_PROXY_IPS` (explicit reverse-proxy IPs/CIDRs) and `TRUSTED_PROXY_HOPS` so `X-Forwarded-For` cannot be spoofed directly by clients; malformed forwarded headers are rejected with HTTP `400`.
- **Rate Limits & AI Cost Guardrails**:
  - Defaults: `60/min` general `/api/v1` API, `10/hr` & `20/day` uploads (`5 MB`, `15` pages, `100,000` extracted chars), `10/hr` & `25/day` AI tailor, `MAX_AI_BULLETS_PER_REQUEST=25`, `AI_DAILY_MAX_REQUESTS=50`, `AI_TAILOR_CACHE_TTL_SECONDS=3600`.
  - Rate limit checks fail closed (`HTTP 503`) if the database is unavailable; daily Gemini budget exhaustion or DB usage unavailability safely skips Gemini and falls back deterministically without leaking secrets or crashing.
- **Infrastructure Controls**: Serve strictly over HTTPS/TLS with proxy upload-body limits (`>= 5 MB`) and restrict `CORS_ORIGINS` / `FRONTEND_URL` to your exact deployed frontend origin. If strict privacy/access control is required, place the deployment behind external authentication (reverse-proxy SSO/Basic auth or VPN).
- **Ephemeral Hosting Disks**: Ephemeral container filesystems discard `UPLOAD_DIR` on restarts unless a persistent volume is configured; store `ResumeDocument`/`ResumeVersion` rows in PostgreSQL so saved versions remain intact even when uploaded PDFs are removed.

---

## Reporting Security Vulnerabilities

If you discover a security vulnerability in this repository:
- **Do not** publish exploit details or sensitive test data in a public pull request.
- Report the issue privately via **GitHub Security Advisories** at:
  `https://github.com/phanisurya-7/ai-resume-analyzer/security/advisories/new`
- If GitHub Security Advisories are unavailable for your report, open a minimal issue at `https://github.com/phanisurya-7/ai-resume-analyzer/issues` requesting a private review channel without posting exploit payloads or personal data.
