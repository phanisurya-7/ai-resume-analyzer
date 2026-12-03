import re
import uuid
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.api.v1.endpoints.resumes import get_upload_dir
from app.job_description.parser import analyze_job_description
from app.job_description.schemas import MAX_JOB_DESCRIPTION_LENGTH
from app.main import app
from app.matching.matcher import match_resume_to_job
from app.resume.analyzer import analyze_resume
from app.resume.registry import resume_registry
from app.tailoring.engine import tailor_resume


def _build_synthetic_pdf(pages: list[str]) -> bytes:
    """Create a synthetic PDF in memory from plain text pages."""
    doc = pymupdf.open()
    for page_text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), page_text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _run_tailoring(resume_text: str, jd_text: str):
    resume = analyze_resume("tailor-id", resume_text, "candidate.pdf", page_count=1)
    jd = analyze_job_description(jd_text)
    match_res = match_resume_to_job(resume, jd)
    return tailor_resume(resume, jd, match_res, extracted_text=resume_text)


@pytest.fixture
def tailor_client(tmp_path: Path):
    """Provide an isolated TestClient with temporary upload storage."""
    resume_registry.clear()
    app.dependency_overrides[get_upload_dir] = lambda: tmp_path
    with TestClient(app) as client:
        yield client, tmp_path
    app.dependency_overrides.clear()
    resume_registry.clear()


def test_job_specific_summary_generation_and_no_invented_metrics() -> None:
    """Verify summary tailoring draws strictly from verified resume evidence."""
    # Case 1: Existing summary enriched with verified JD-aligned skills.
    resume_text = (
        "Professional Summary\n"
        "Software engineer building web applications.\n\n"
        "Technical Skills\n"
        "Python, FastAPI, PostgreSQL, HTML\n\n"
        "Soft Skills\n"
        "Communication"
    )
    jd_text = "Required Skills: Python, FastAPI, Docker, Communication"

    tailored = _run_tailoring(resume_text, jd_text)
    assert tailored.summary.status == "rewritten"
    assert tailored.summary.tailored_text is not None
    assert "Python" in tailored.summary.tailored_text
    assert "FastAPI" in tailored.summary.tailored_text
    # Missing JD skill (Docker) must never appear in tailored summary.
    assert "Docker" not in tailored.summary.tailored_text
    # No fabricated years or percentage metrics invented.
    assert not re.search(r"\d+%|\d+\+?\s*years?", tailored.summary.tailored_text, re.IGNORECASE)
    assert "professional_summary" in tailored.summary.source_sections
    assert tailored.summary.requires_user_review is True

    # Case 2: No summary section, but verified skills exist -> factual draft without years.
    no_summary_resume = "Technical Skills\nPython, React\n\nWork Experience\n• Built React dashboards"
    tailored_no_sum = _run_tailoring(no_summary_resume, "Required Skills: React, AWS")
    assert tailored_no_sum.summary.status == "rewritten"
    assert tailored_no_sum.summary.tailored_text is not None
    assert "React" in tailored_no_sum.summary.tailored_text
    assert "AWS" not in tailored_no_sum.summary.tailored_text
    assert not re.search(r"\d+", tailored_no_sum.summary.tailored_text)


def test_skill_prioritization_and_missing_skills_never_added() -> None:
    """Verify existing JD-matched skills move first and missing skills stay excluded."""
    resume_text = (
        "Technical Skills\n"
        "HTML, CSS, PostgreSQL, Python, FastAPI\n\n"
        "Soft Skills\n"
        "Time Management, Communication"
    )
    jd_text = (
        "Required Skills: Python, FastAPI, Docker, Communication\n"
        "Preferred Skills: PostgreSQL, Leadership"
    )

    tailored = _run_tailoring(resume_text, jd_text)

    tech_names = [s.name for s in tailored.skills.prioritized_technical_skills]
    soft_names = [s.name for s in tailored.skills.prioritized_soft_skills]

    # Required matches first (Python, FastAPI), then preferred (PostgreSQL), then non-matched (HTML, CSS).
    assert tech_names == ["Python", "FastAPI", "PostgreSQL", "HTML", "CSS"]
    assert soft_names == ["Communication", "Time Management"]

    # Missing JD skills must NEVER be added to candidate skills.
    assert "Docker" not in tech_names
    assert "Leadership" not in soft_names
    assert set(tailored.skills.excluded_missing_jd_skills) == {"Docker", "Leadership"}


def test_experience_bullet_rewriting_preserves_facts_and_no_metrics_invented() -> None:
    """Verify passive experience bullets improve cleanly without inventing metrics."""
    resume_text = (
        "Work Experience\n"
        "Acme Corp\n"
        "Backend Developer (2022 - 2025)\n"
        "• Responsible for developing Python APIs for internal reporting\n"
        "• Helped with maintaining PostgreSQL backups\n"
        "• Implemented automated Pytest integration suites"
    )
    jd_text = "Required Skills: Python, PostgreSQL, Pytest"

    tailored = _run_tailoring(resume_text, jd_text)

    assert tailored.experience_status == "rewritten"
    assert len(tailored.experience_entries) == 1
    entry = tailored.experience_entries[0]
    assert entry.header == "Acme Corp | Backend Developer (2022 - 2025)"

    by_orig = {b.original_text: b for b in entry.bullets}
    rewritten_dev = by_orig["Responsible for developing Python APIs for internal reporting"]
    assert rewritten_dev.status == "rewritten"
    assert rewritten_dev.tailored_text == "Developed Python APIs for internal reporting"
    assert not re.search(r"\d+%", rewritten_dev.tailored_text)

    rewritten_help = by_orig["Helped with maintaining PostgreSQL backups"]
    assert rewritten_help.status == "rewritten"
    assert rewritten_help.tailored_text == "Contributed to maintaining PostgreSQL backups"

    retained_pytest = by_orig["Implemented automated Pytest integration suites"]
    assert retained_pytest.status == "retained"
    assert retained_pytest.tailored_text == "Implemented automated Pytest integration suites"


def test_project_prioritization_and_technology_preservation() -> None:
    """Verify JD-relevant projects sort ahead while preserving titles and technologies."""
    resume_text = (
        "Projects\n"
        "Static Portfolio Site\n"
        "• Worked on responsive HTML and CSS pages\n\n"
        "API Gateway Service\n"
        "• Responsible for building FastAPI endpoints with Python and PostgreSQL"
    )
    jd_text = "Required Skills: Python, FastAPI, PostgreSQL"

    tailored = _run_tailoring(resume_text, jd_text)

    assert tailored.projects_status == "rewritten"
    assert len(tailored.projects) == 2
    assert tailored.projects[0].project_title == "API Gateway Service"
    assert set(tailored.projects[0].technologies_mentioned) == {
        "Python",
        "FastAPI",
        "PostgreSQL",
    }
    assert "Built FastAPI endpoints with Python and PostgreSQL" in tailored.projects[0].tailored_text
    assert tailored.projects[1].project_title == "Static Portfolio Site"
    assert "Contributed to responsive HTML and CSS pages" in tailored.projects[1].tailored_text


def test_education_and_certifications_preserved_verbatim() -> None:
    """Verify education and certifications remain unaltered and never inferred."""
    resume_text = (
        "Education\n"
        "B.S. in Computer Science, State University (2020)\n\n"
        "Certifications\n"
        "AWS Certified Developer - Associate"
    )
    jd_text = "Required Skills: Python\nEducation: Master's degree\nCertifications: PMP"

    tailored = _run_tailoring(resume_text, jd_text)

    assert tailored.education.status == "retained"
    assert tailored.education.tailored_content == tailored.education.original_content
    assert "State University" in (tailored.education.tailored_content or "")
    assert "Master" not in (tailored.education.tailored_content or "")

    assert tailored.certifications.status == "retained"
    assert tailored.certifications.tailored_content == "AWS Certified Developer - Associate"
    assert "PMP" not in (tailored.certifications.tailored_content or "")


def test_insufficient_evidence_handling_and_source_tracking() -> None:
    """Verify minimal resumes lacking evidence report insufficient_evidence safely."""
    minimal_resume = "Candidate Notes\nAvailable immediately."
    jd_text = "Required Skills: Python, Docker\nEducation: Bachelor's degree"

    tailored = _run_tailoring(minimal_resume, jd_text)

    assert tailored.review_required is True
    assert tailored.review_status == "pending_user_review"
    assert tailored.summary.status == "insufficient_evidence"
    assert tailored.summary.tailored_text is None
    assert tailored.skills.status == "insufficient_evidence"
    assert tailored.skills.prioritized_technical_skills == []
    assert set(tailored.skills.excluded_missing_jd_skills) == {"Python", "Docker"}
    assert tailored.experience_status == "insufficient_evidence"
    assert tailored.experience_entries == []
    assert tailored.projects_status == "insufficient_evidence"
    assert tailored.projects == []
    assert tailored.education.status == "insufficient_evidence"
    assert tailored.certifications.status == "insufficient_evidence"
    assert tailored.source_evidence_sections == []


def test_full_upload_to_tailor_api_pipeline_does_not_overwrite_pdf(tailor_client) -> None:
    """Verify upload -> POST /api/v1/resumes/{id}/tailor leaves original PDF untouched."""
    client, tmp_path = tailor_client
    pdf_bytes = _build_synthetic_pdf(
        [
            "Sam Rivera\nsam@example.com\n\n"
            "Professional Summary\nSoftware developer.\n\n"
            "Technical Skills\nHTML, Python, FastAPI\n\n"
            "Work Experience\n"
            "CloudCorp — Engineer (2022 - 2025)\n"
            "• Responsible for building Python REST APIs",
            "Projects\n"
            "Task Tracker\n"
            "• Built FastAPI backend\n\n"
            "Education\n"
            "B.S. Computer Science (2021)",
        ]
    )

    up_resp = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("sam_tailor.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_resp.status_code == 201
    resume_id = up_resp.json()["data"]["resume_id"]

    tailor_resp = client.post(
        f"/api/v1/resumes/{resume_id}/tailor",
        json={
            "job_description_text": (
                "Required Skills: Python, FastAPI, Docker\n"
                "Preferred Skills: PostgreSQL"
            )
        },
    )

    assert tailor_resp.status_code == 200
    payload = tailor_resp.json()
    assert payload["success"] is True
    assert payload["message"] == "Resume tailored successfully for target job description"

    data = payload["data"]
    assert data["resume_id"] == resume_id
    assert data["filename"] == "sam_tailor.pdf"
    assert data["review_required"] is True
    assert data["review_status"] == "pending_user_review"
    assert "Docker" in data["skills"]["excluded_missing_jd_skills"]
    assert [s["name"] for s in data["skills"]["prioritized_technical_skills"]] == [
        "Python",
        "FastAPI",
        "REST API",
        "HTML",
    ]
    assert (
        data["experience_entries"][0]["bullets"][0]["tailored_text"]
        == "Built Python REST APIs"
    )

    # Confirm the originally uploaded PDF was never overwritten or deleted.
    stored_pdf = tmp_path / f"{resume_id}.pdf"
    assert stored_pdf.exists()
    assert stored_pdf.read_bytes() == pdf_bytes


def test_tailor_endpoint_invalid_inputs(tailor_client) -> None:
    """Verify 404 for unknown resume ID and 422 for malformed UUID or invalid JD."""
    client, _ = tailor_client

    assert (
        client.post(
            f"/api/v1/resumes/{uuid.uuid4()}/tailor",
            json={"job_description_text": "Required Skills: Python"},
        ).status_code
        == 404
    )

    assert (
        client.post(
            "/api/v1/resumes/not-a-uuid/tailor",
            json={"job_description_text": "Required Skills: Python"},
        ).status_code
        == 422
    )

    pdf_bytes = _build_synthetic_pdf(["Technical Skills\nPython"])
    up_resp = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("tailor_valid.pdf", pdf_bytes, "application/pdf")},
    )
    resume_id = up_resp.json()["data"]["resume_id"]

    assert (
        client.post(
            f"/api/v1/resumes/{resume_id}/tailor",
            json={"job_description_text": "   "},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/resumes/{resume_id}/tailor",
            json={"job_description_text": "x" * (MAX_JOB_DESCRIPTION_LENGTH + 1)},
        ).status_code
        == 422
    )
    assert (
        client.post(f"/api/v1/resumes/{resume_id}/tailor", json={}).status_code == 422
    )
