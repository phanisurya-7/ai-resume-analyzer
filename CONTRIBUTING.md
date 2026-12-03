# Contributing to AI Resume Analyzer

Thank you for your interest in contributing to **AI Resume Analyzer** (`https://github.com/phanisurya-7/ai-resume-analyzer`)!

This project is designed as a **single-user, local-first** open-source tool with deterministic resume analysis and fact-preserving tailoring.

---

## 1. Fork & Clone

1. Fork the repository on GitHub: `https://github.com/phanisurya-7/ai-resume-analyzer`
2. Clone your fork locally:
   ```bash
   git clone https://github.com/<your-username>/ai-resume-analyzer.git
   cd ai-resume-analyzer
   ```
3. Add the upstream remote (optional):
   ```bash
   git remote add upstream https://github.com/phanisurya-7/ai-resume-analyzer.git
   ```

---

## 2. Local Development Setup

Follow the platform-specific installation steps in [README.md](README.md) to set up:
- `backend/.venv` with `pip install -r backend/requirements.txt`
- `backend/.env` copied from `backend/.env.example`
- Database tables via `alembic upgrade head` inside `backend/`
- `frontend/node_modules` with `npm install` and `frontend/.env` copied from `frontend/.env.example`

---

## 3. Running Verification Checks

Before opening a pull request, run all backend and frontend verification commands:

### Backend Tests
Run from `backend/` with the virtual environment active:
```bash
python -m pytest -q
```

### Frontend Lint, Tests, and Build
Run from `frontend/`:
```bash
npm run lint
npm run test
npm run build
```

---

## 4. Code Quality & Design Expectations

- **Deterministic & Non-Fabricating**: Analysis, ATS scoring, recommendations, and tailoring must rely strictly on verified resume evidence — never fabricate candidate skills, metrics, or employment history.
- **No Unsolicited Scope Expansion**: Keep changes focused. Do not introduce multi-user authentication systems, cloud telemetry, or hardcoded credentials.
- **Repository Hygiene**: Never commit `.env` files, `*.db` / `*.sqlite*` database files, uploaded PDFs (`backend/storage/`), or build artifacts (`frontend/dist/`).
- **Schema & Validation Discipline**: Validate all external inputs using strict Pydantic models and preserve database transaction rollback guarantees.
- **Documentation Integrity**: Update `README.md` or `docs/architecture.md` whenever changing API routes, environment variables, or workflows.

---

## 5. Pull Request Guidelines

1. Create a descriptive branch from `main` (e.g., `fix/pdf-header-wrapping` or `docs/improve-setup`).
2. Write focused commits with clear messages.
3. Add automated tests (`pytest` and/or `vitest`) covering bug fixes or new behavior using synthetic test data only.
4. Confirm `pytest -q`, `npm run lint`, `npm run test`, and `npm run build` all pass cleanly.
5. Open a Pull Request describing the problem, solution, and verification steps.

---

## 6. Reporting Bugs & Proposing Improvements

Please open an issue on GitHub (`https://github.com/phanisurya-7/ai-resume-analyzer/issues`):
- **Bug reports**: Include your OS, Python/Node versions, steps to reproduce, and sanitized sample text (never attach real personal resumes or `.env` files).
- **Feature proposals**: Explain the use case clearly and verify it aligns with the project's local-first, non-fabricating architecture.
