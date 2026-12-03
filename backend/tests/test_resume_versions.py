from pathlib import Path
from unittest.mock import patch
import uuid

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pymupdf
import pytest
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app.api.v1.endpoints.resumes import get_upload_dir
from app.db.session import build_engine, get_db, get_optional_db
from app.main import create_application
from app.models.resume import ResumeDocument, ResumeVersion
from app.resume.registry import resume_registry


def _build_synthetic_pdf(text: str) -> bytes:
    """Create a synthetic PDF in memory from plain text."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    """Extract normalized text from generated PDF bytes via PyMuPDF."""
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        return " ".join(page.get_text("text") for page in doc)
    finally:
        doc.close()


def _run_alembic_upgrade(db_path: Path) -> str:
    """Run Alembic migrations against an isolated SQLite database file."""
    db_url = f"sqlite:///{db_path.as_posix()}"
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")
    return db_url


def _make_persistent_client(db_url: str, upload_dir: Path):
    """Build a fresh FastAPI application, engine, SessionLocal, and TestClient."""
    app_instance = create_application()
    eng = build_engine(db_url)
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app_instance.dependency_overrides[get_upload_dir] = lambda: upload_dir
    app_instance.dependency_overrides[get_db] = _override_db
    app_instance.dependency_overrides[get_optional_db] = _override_db
    return app_instance, eng, session_factory


def _sample_draft(
    *,
    summary: str,
    skills: list[str],
    bullet: str,
    project_title: str = "Gateway Service",
) -> dict:
    return {
        "summary": summary,
        "technical_skills": skills,
        "soft_skills": ["Communication"],
        "work_experience": [
            {
                "header": "Acme Corp — Backend Engineer (2022 - 2025)",
                "bullets": [bullet],
            }
        ],
        "internships": [],
        "projects": [
            {
                "title": project_title,
                "description": "Built FastAPI service endpoints.",
                "technologies": ["Python", "FastAPI"],
            }
        ],
        "education": "B.S. Computer Science (2021)",
        "certifications": "AWS Developer Associate",
    }


@pytest.fixture
def version_env(tmp_path: Path):
    """Provide an isolated Alembic-migrated DB, upload dir, and FastAPI TestClient."""
    resume_registry.clear()
    db_path = tmp_path / "test_versions.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    db_url = _run_alembic_upgrade(db_path)

    app_instance, eng, session_factory = _make_persistent_client(db_url, upload_dir)
    with TestClient(app_instance) as client:
        yield client, db_url, upload_dir, session_factory

    app_instance.dependency_overrides.clear()
    eng.dispose()
    resume_registry.clear()


def test_version_crud_sequential_numbers_no_renumbering_and_pdf_export(
    version_env,
) -> None:
    """Verify upload persistence, v1/v2/v3 sequential numbering, update, delete without renumbering, and PDF export."""
    client, _db_url, _upload_dir, _sf = version_env

    pdf_bytes = _build_synthetic_pdf(
        "Taylor Reed\ntaylor@example.com\n\n"
        "Professional Summary\nSoftware engineer.\n\n"
        "Technical Skills\nPython, FastAPI\n\n"
        "Education\nB.S. Computer Science"
    )
    up_res = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("taylor_resume.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_res.status_code == 201
    resume_id = up_res.json()["data"]["resume_id"]

    # Save v1 (pending review)
    v1_res = client.post(
        f"/api/v1/resumes/{resume_id}/versions",
        json={
            "draft": _sample_draft(
                summary="Version one tailored summary for Backend role.",
                skills=["Python", "FastAPI"],
                bullet="Built v1 Python REST services",
            ),
            "job_title": "Backend Engineer",
            "company_name": "Acme Corp",
            "job_description_snapshot": "Python FastAPI",
            "ats_score": 84.5,
            "review_status": "pending_user_review",
        },
    )
    assert v1_res.status_code == 201
    v1_data = v1_res.json()["data"]
    assert v1_data["version_number"] == 1
    assert v1_data["review_status"] == "pending_user_review"
    assert v1_data["ats_score"] == 84.5

    # Save v2 (approved by user) and v3
    v2_res = client.post(
        f"/api/v1/resumes/{resume_id}/versions",
        json={
            "draft": _sample_draft(
                summary="Version two tailored summary for Platform role.",
                skills=["Python", "FastAPI", "PostgreSQL"],
                bullet="Architected v2 distributed workers",
                project_title="Platform Mesh",
            ),
            "job_title": "Platform Engineer",
            "company_name": "Nimbus Labs",
            "ats_score": 91.25,
            "review_status": "approved_by_user",
        },
    )
    assert v2_res.status_code == 201
    v2_data = v2_res.json()["data"]
    assert v2_data["version_number"] == 2
    assert v2_data["review_status"] == "approved_by_user"

    v3_res = client.post(
        f"/api/v1/resumes/{resume_id}/versions",
        json={
            "draft": _sample_draft(
                summary="Version three summary.",
                skills=["Python", "Docker"],
                bullet="Automated v3 deployments",
            ),
            "job_title": "DevOps Engineer",
            "company_name": "CloudWorks",
            "review_status": "pending_user_review",
        },
    )
    assert v3_res.status_code == 201
    v3_data = v3_res.json()["data"]
    assert v3_data["version_number"] == 3

    # List versions: ordered descending, lightweight summaries without draft blob
    list_res = client.get(f"/api/v1/resumes/{resume_id}/versions")
    assert list_res.status_code == 200
    list_data = list_res.json()["data"]
    assert list_data["total_versions"] == 3
    assert list_data["source_file_available"] is True
    assert [v["version_number"] for v in list_data["versions"]] == [3, 2, 1]
    assert "draft" not in list_data["versions"][0]

    # Retrieve specific version v1
    get_v1 = client.get(f"/api/v1/resumes/{resume_id}/versions/{v1_data['id']}")
    assert get_v1.status_code == 200
    assert get_v1.json()["data"]["draft"]["summary"] == (
        "Version one tailored summary for Backend role."
    )

    # Update v1 in place: preserves id, version_number == 1, and created_at
    upd_res = client.put(
        f"/api/v1/resumes/{resume_id}/versions/{v1_data['id']}",
        json={
            "draft": _sample_draft(
                summary="Updated version one summary after user review.",
                skills=["Python", "FastAPI", "Redis"],
                bullet="Built updated v1 Python APIs",
            ),
            "job_title": "Senior Backend Engineer",
            "company_name": "Acme Corp",
            "ats_score": 88.0,
            "review_status": "approved_by_user",
        },
    )
    assert upd_res.status_code == 200
    upd_data = upd_res.json()["data"]
    assert upd_data["id"] == v1_data["id"]
    assert upd_data["version_number"] == 1
    assert upd_data["created_at"] == v1_data["created_at"]
    assert upd_data["review_status"] == "approved_by_user"
    assert upd_data["draft"]["technical_skills"] == ["Python", "FastAPI", "Redis"]

    # Delete v2 -> v1 and v3 keep historical numbers (no renumbering!)
    del_res = client.delete(f"/api/v1/resumes/{resume_id}/versions/{v2_data['id']}")
    assert del_res.status_code == 200
    assert del_res.json()["data"]["deleted_version_number"] == 2

    list_after_del = client.get(f"/api/v1/resumes/{resume_id}/versions").json()["data"]
    assert [v["version_number"] for v in list_after_del["versions"]] == [3, 1]

    # Creating a subsequent version assigns v4 (never reuses 2 or 3)
    v4_res = client.post(
        f"/api/v1/resumes/{resume_id}/versions",
        json={
            "draft": _sample_draft(
                summary="Version four after v2 deletion.",
                skills=["Python"],
                bullet="Delivered v4 service",
            ),
            "job_title": "API Engineer",
        },
    )
    assert v4_res.status_code == 201
    assert v4_res.json()["data"]["version_number"] == 4

    # Export PDF for stored v1 uses v1's stored content (and candidate header), not v4
    pdf_v1_res = client.get(
        f"/api/v1/resumes/{resume_id}/versions/{v1_data['id']}/export-pdf"
    )
    assert pdf_v1_res.status_code == 200
    assert pdf_v1_res.headers["content-type"].startswith("application/pdf")
    assert 'filename="tailored_resume_v1.pdf"' in pdf_v1_res.headers["content-disposition"]
    assert pdf_v1_res.content.startswith(b"%PDF-")

    extracted_v1 = _extract_pdf_text(pdf_v1_res.content)
    assert "Taylor Reed" in extracted_v1
    assert "Updated version one summary after user review." in extracted_v1
    assert "Python, FastAPI, Redis" in extracted_v1
    assert "Version four after v2 deletion." not in extracted_v1


def test_persistence_across_application_restart_and_missing_source_pdf(
    tmp_path: Path,
) -> None:
    """Verify saved resumes and versions survive backend restart & missing temporary source PDF."""
    resume_registry.clear()
    db_path = tmp_path / "restart_persist.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    db_url = _run_alembic_upgrade(db_path)

    # Boot #1: upload resume and save v1
    app1, eng1, _ = _make_persistent_client(db_url, upload_dir)
    with TestClient(app1) as client1:
        pdf_bytes = _build_synthetic_pdf("Morgan Lee\nmorgan@example.com\nTechnical Skills\nPython")
        up = client1.post(
            "/api/v1/resumes/upload",
            files={"file": ("morgan.pdf", pdf_bytes, "application/pdf")},
        )
        assert up.status_code == 201
        resume_id = up.json()["data"]["resume_id"]

        save_res = client1.post(
            f"/api/v1/resumes/{resume_id}/versions",
            json={
                "draft": _sample_draft(
                    summary="Persisted summary before restart.",
                    skills=["Python", "SQLAlchemy"],
                    bullet="Persisted bullet before restart",
                ),
                "job_title": "Staff Engineer",
                "company_name": "Durable Systems",
                "ats_score": 89.0,
                "review_status": "approved_by_user",
            },
        )
        assert save_res.status_code == 201
        version_id = save_res.json()["data"]["id"]

    app1.dependency_overrides.clear()
    eng1.dispose()
    resume_registry.clear()

    # Boot #2: brand new app/engine/session; verify extract still resolves from DB!
    app2, eng2, _ = _make_persistent_client(db_url, upload_dir)
    with TestClient(app2) as client2:
        extract_after_restart = client2.post(f"/api/v1/resumes/{resume_id}/extract")
        assert extract_after_restart.status_code == 200
        assert "Morgan Lee" in extract_after_restart.json()["data"]["extracted_text"]

        # Remove original uploaded temporary PDF file on disk and confirm:
        # 1. /extract cleanly reports unavailable source PDF
        # 2. Saved versions and saved version PDF export STILL work!
        (upload_dir / f"{resume_id}.pdf").unlink()

        missing_pdf_res = client2.post(f"/api/v1/resumes/{resume_id}/extract")
        assert missing_pdf_res.status_code == 404
        assert "unavailable on disk" in missing_pdf_res.json()["detail"].lower()

        list_res = client2.get(f"/api/v1/resumes/{resume_id}/versions")
        assert list_res.status_code == 200
        assert list_res.json()["data"]["source_file_available"] is False
        assert list_res.json()["data"]["total_versions"] == 1

        detail_res = client2.get(f"/api/v1/resumes/{resume_id}/versions/{version_id}")
        assert detail_res.status_code == 200
        assert detail_res.json()["data"]["draft"]["summary"] == (
            "Persisted summary before restart."
        )

        pdf_res = client2.get(
            f"/api/v1/resumes/{resume_id}/versions/{version_id}/export-pdf"
        )
        assert pdf_res.status_code == 200
        assert "Persisted summary before restart." in _extract_pdf_text(pdf_res.content)

    app2.dependency_overrides.clear()
    eng2.dispose()
    resume_registry.clear()


def test_version_validation_ownership_rollback_and_unconfigured_db(
    version_env,
) -> None:
    """Verify ownership rejection, strict validation, transaction rollback, and 503 when DB is absent."""
    client, _db_url, _upload_dir, session_factory = version_env

    pdf_bytes = _build_synthetic_pdf("Technical Skills\nPython")
    r1 = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("r1.pdf", pdf_bytes, "application/pdf")},
    ).json()["data"]["resume_id"]
    r2 = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("r2.pdf", pdf_bytes, "application/pdf")},
    ).json()["data"]["resume_id"]

    v_r1 = client.post(
        f"/api/v1/resumes/{r1}/versions",
        json={
            "draft": _sample_draft(
                summary="Resume 1 draft",
                skills=["Python"],
                bullet="Worked on backend",
            )
        },
    ).json()["data"]

    # Ownership check: r2 cannot access, update, delete, or export r1's version
    assert client.get(f"/api/v1/resumes/{r2}/versions/{v_r1['id']}").status_code == 404
    assert (
        client.put(
            f"/api/v1/resumes/{r2}/versions/{v_r1['id']}",
            json={
                "draft": _sample_draft(
                    summary="Hijack attempt",
                    skills=["Python"],
                    bullet="Test",
                )
            },
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/resumes/{r2}/versions/{v_r1['id']}").status_code == 404
    assert (
        client.get(f"/api/v1/resumes/{r2}/versions/{v_r1['id']}/export-pdf").status_code
        == 404
    )

    # Validation checks: bad UUIDs, out-of-range ATS score, boolean ATS score, bad review_status
    assert client.get("/api/v1/resumes/bad-uuid/versions").status_code == 422
    assert client.get(f"/api/v1/resumes/{r1}/versions/bad-uuid").status_code == 422
    assert (
        client.post(
            f"/api/v1/resumes/{r1}/versions",
            json={
                "draft": _sample_draft(summary="Ok", skills=["Python"], bullet="Ok"),
                "ats_score": 105.0,
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/resumes/{r1}/versions",
            json={
                "draft": _sample_draft(summary="Ok", skills=["Python"], bullet="Ok"),
                "ats_score": True,
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/resumes/{r1}/versions",
            json={
                "draft": _sample_draft(summary="Ok", skills=["Python"], bullet="Ok"),
                "review_status": "auto_approved",
            },
        ).status_code
        == 422
    )

    # Transaction rollback check when DB commit raises SQLAlchemyError
    with session_factory() as db_before:
        doc_before = db_before.get(ResumeDocument, uuid.UUID(r1))
        assert doc_before is not None
        expected_next_version = doc_before.next_version_number

    with patch(
        "sqlalchemy.orm.session.Session.commit",
        side_effect=SQLAlchemyError("Simulated commit failure"),
    ):
        fail_res = client.post(
            f"/api/v1/resumes/{r1}/versions",
            json={
                "draft": _sample_draft(
                    summary="Should roll back",
                    skills=["Python"],
                    bullet="Rollback test",
                )
            },
        )
    assert fail_res.status_code == 500
    assert "Simulated commit failure" not in fail_res.json()["detail"]

    with session_factory() as db_after:
        doc_after = db_after.get(ResumeDocument, uuid.UUID(r1))
        assert doc_after is not None
        assert doc_after.next_version_number == expected_next_version
        versions_count = (
            db_after.query(ResumeVersion)
            .filter(ResumeVersion.resume_document_id == uuid.UUID(r1))
            .count()
        )
        assert versions_count == 1

    # Unconfigured database returns HTTP 503 cleanly without claiming persistence
    unconfigured_app = create_application()
    with patch("app.db.session.SessionLocal", None):
        with TestClient(unconfigured_app) as unconfigured_client:
            res_503 = unconfigured_client.get(f"/api/v1/resumes/{r1}/versions")
            assert res_503.status_code == 503
            assert "DATABASE_URL" in res_503.json()["detail"]
