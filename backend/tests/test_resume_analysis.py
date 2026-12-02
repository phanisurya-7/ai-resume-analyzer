import uuid
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.api.v1.endpoints.resumes import get_upload_dir
from app.main import app
from app.resume.analyzer import analyze_resume
from app.resume.registry import resume_registry
from app.resume.section_detector import CANONICAL_SECTIONS


def _build_synthetic_pdf(pages: list[str]) -> bytes:
    """Create a synthetic PDF in memory from plain text pages."""
    doc = pymupdf.open()
    for page_text in pages:
        page = doc.new_page()
        if page_text:
            page.insert_text((72, 72), page_text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


@pytest.fixture
def analysis_client(tmp_path: Path):
    """Provide an isolated TestClient with temporary upload storage."""
    resume_registry.clear()
    app.dependency_overrides[get_upload_dir] = lambda: tmp_path
    with TestClient(app) as client:
        yield client, tmp_path
    app.dependency_overrides.clear()
    resume_registry.clear()


def test_complete_analysis_with_major_sections() -> None:
    """Verify unified analysis combines sections, skills, and accurate metrics."""
    resume_text = (
        "Personal Information\n"
        "Taylor Morgan | taylor@example.com | +1 555-321-7890\n\n"
        "Professional Summary\n"
        "Backend engineer experienced in Python API architecture.\n\n"
        "Technical Skills\n"
        "Python, FastAPI, PostgreSQL, Docker\n\n"
        "Soft Skills\n"
        "Communication, Problem Solving\n\n"
        "Work Experience\n"
        "Acme Systems — Software Engineer (2022 - Present)\n"
        "• Built REST APIs with FastAPI and Pytest\n\n"
        "Projects\n"
        "Document Parser\n"
        "• Implemented Linux deployment scripts\n\n"
        "Education\n"
        "B.S. Computer Science (2021)\n\n"
        "Certifications\n"
        "AWS Certified Developer"
    )

    result = analyze_resume(
        resume_id="11111111-1111-1111-1111-111111111111",
        extracted_text=resume_text,
        filename="taylor_resume.pdf",
        page_count=2,
    )

    assert result.resume_id == "11111111-1111-1111-1111-111111111111"
    assert result.filename == "taylor_resume.pdf"
    assert result.document_metrics.page_count == 2
    assert result.document_metrics.character_count == len(resume_text)
    assert result.document_metrics.total_detected_sections == 8
    assert result.document_metrics.total_technical_skills == len(result.technical_skills)
    assert result.document_metrics.total_soft_skills == len(result.soft_skills)
    assert result.total_skills == (
        result.document_metrics.total_technical_skills
        + result.document_metrics.total_soft_skills
    )
    assert [s.section_name for s in result.detected_sections] == [
        "personal_information",
        "professional_summary",
        "technical_skills",
        "soft_skills",
        "work_experience",
        "projects",
        "education",
        "certifications",
    ]
    assert set(s.name for s in result.technical_skills) == {
        "Python",
        "FastAPI",
        "REST API",
        "PostgreSQL",
        "Docker",
        "Linux",
        "Pytest",
    }
    assert set(s.name for s in result.soft_skills) == {
        "Communication",
        "Problem Solving",
    }


def test_analysis_missing_sections_and_no_fabrication() -> None:
    """Verify missing sections are reported accurately without fabricating skills."""
    resume_text = (
        "Summary\n"
        "Operations specialist focused on inventory workflows.\n\n"
        "Work Experience\n"
        "Retail Logistics — Coordinator\n"
        "• Managed warehouse schedules and vendor invoices"
    )

    result = analyze_resume(
        resume_id="22222222-2222-2222-2222-222222222222",
        extracted_text=resume_text,
        filename="ops_resume.pdf",
    )

    assert result.document_metrics.page_count == 1
    assert result.document_metrics.total_detected_sections == 2
    assert result.document_metrics.total_technical_skills == 0
    assert result.document_metrics.total_soft_skills == 0
    assert result.technical_skills == []
    assert result.soft_skills == []
    assert result.total_skills == 0
    assert "technical_skills" in result.missing_sections
    assert "education" in result.missing_sections


def test_analysis_empty_and_minimal_resume_content() -> None:
    """Verify empty and minimal text produce zero metrics without errors."""
    empty_result = analyze_resume(
        resume_id="33333333-3333-3333-3333-333333333333",
        extracted_text="",
        filename="empty.pdf",
    )
    assert empty_result.document_metrics.page_count == 0
    assert empty_result.document_metrics.character_count == 0
    assert empty_result.document_metrics.total_detected_sections == 0
    assert empty_result.document_metrics.total_technical_skills == 0
    assert empty_result.document_metrics.total_soft_skills == 0
    assert empty_result.detected_sections == []
    assert empty_result.missing_sections == list(CANONICAL_SECTIONS)
    assert empty_result.total_skills == 0

    minimal_result = analyze_resume(
        resume_id="44444444-4444-4444-4444-444444444444",
        extracted_text="Candidate Notes\nAvailable for interviews.",
        filename="minimal.pdf",
    )
    assert minimal_result.document_metrics.page_count == 1
    assert minimal_result.document_metrics.total_detected_sections == 0
    assert minimal_result.total_skills == 0


def test_analyze_endpoint_multipage_pdf_and_metrics(analysis_client) -> None:
    """Verify POST /api/v1/resumes/{id}/analyze returns full deterministic payload."""
    client, _ = analysis_client
    pdf_bytes = _build_synthetic_pdf(
        [
            "Sam Rivera\nsam.rivera@example.com\n\n"
            "Professional Summary\nFull-stack software engineer.\n\n"
            "Technical Skills\nPython, TypeScript, React, FastAPI",
            "Work Experience\n• Built PostgreSQL schemas and Docker pipelines\n\n"
            "Soft Skills\nLeadership, Teamwork\n\n"
            "Education\nB.S. Computer Science (2020)",
        ]
    )

    upload_resp = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("sam_full.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_resp.status_code == 201
    resume_id = upload_resp.json()["data"]["resume_id"]

    analyze_resp = client.post(f"/api/v1/resumes/{resume_id}/analyze")
    assert analyze_resp.status_code == 200

    payload = analyze_resp.json()
    assert payload["success"] is True
    assert payload["message"] == "Resume analyzed successfully"

    data = payload["data"]
    assert set(data.keys()) == {
        "resume_id",
        "filename",
        "document_metrics",
        "detected_sections",
        "missing_sections",
        "technical_skills",
        "soft_skills",
        "total_skills",
    }
    assert data["resume_id"] == resume_id
    assert data["filename"] == "sam_full.pdf"

    metrics = data["document_metrics"]
    assert metrics["page_count"] == 2
    assert metrics["character_count"] > 0
    assert metrics["total_detected_sections"] == len(data["detected_sections"])
    assert metrics["total_technical_skills"] == len(data["technical_skills"])
    assert metrics["total_soft_skills"] == len(data["soft_skills"])
    assert data["total_skills"] == (
        metrics["total_technical_skills"] + metrics["total_soft_skills"]
    )
    assert {s["name"] for s in data["technical_skills"]} == {
        "Python",
        "TypeScript",
        "FastAPI",
        "React",
        "PostgreSQL",
        "Docker",
    }
    assert {s["name"] for s in data["soft_skills"]} == {"Teamwork", "Leadership"}


def test_analyze_endpoint_error_cases(analysis_client) -> None:
    """Verify 404, 422 invalid ID, and 422 blank PDF handling on /analyze."""
    client, _ = analysis_client

    unknown_resp = client.post(f"/api/v1/resumes/{uuid.uuid4()}/analyze")
    assert unknown_resp.status_code == 404

    invalid_resp = client.post("/api/v1/resumes/not-a-uuid/analyze")
    assert invalid_resp.status_code == 422

    blank_pdf = _build_synthetic_pdf([""])
    up_blank = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("blank.pdf", blank_pdf, "application/pdf")},
    )
    assert up_blank.status_code == 201
    blank_id = up_blank.json()["data"]["resume_id"]

    blank_analyze = client.post(f"/api/v1/resumes/{blank_id}/analyze")
    assert blank_analyze.status_code == 422


def test_regression_full_phase_3_pipeline(analysis_client) -> None:
    """Verify upload -> extract -> sections -> skills -> analyze all succeed consistently."""
    client, _ = analysis_client
    pdf_bytes = _build_synthetic_pdf(
        [
            "Technical Skills\nPython, FastAPI, PostgreSQL\n\n"
            "Soft Skills\nCommunication\n\n"
            "Projects\n• Deployed containerized services with Docker"
        ]
    )

    up_resp = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("pipeline.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_resp.status_code == 201
    resume_id = up_resp.json()["data"]["resume_id"]

    extract_resp = client.post(f"/api/v1/resumes/{resume_id}/extract")
    sections_resp = client.post(f"/api/v1/resumes/{resume_id}/sections")
    skills_resp = client.post(f"/api/v1/resumes/{resume_id}/skills")
    analyze_resp = client.post(f"/api/v1/resumes/{resume_id}/analyze")

    assert extract_resp.status_code == 200
    assert sections_resp.status_code == 200
    assert skills_resp.status_code == 200
    assert analyze_resp.status_code == 200

    analyze_data = analyze_resp.json()["data"]
    assert analyze_data["detected_sections"] == sections_resp.json()["data"]["detected_sections"]
    assert analyze_data["technical_skills"] == skills_resp.json()["data"]["technical_skills"]
    assert analyze_data["soft_skills"] == skills_resp.json()["data"]["soft_skills"]
    assert analyze_data["total_skills"] == skills_resp.json()["data"]["total_skills"]
    assert (
        analyze_data["document_metrics"]["character_count"]
        == extract_resp.json()["data"]["character_count"]
    )
