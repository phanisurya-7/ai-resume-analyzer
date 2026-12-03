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


def _build_synthetic_pdf(pages: list[str]) -> bytes:
    """Create a synthetic PDF in memory from plain text pages."""
    doc = pymupdf.open()
    for page_text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), page_text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


@pytest.fixture
def match_client(tmp_path: Path):
    """Provide an isolated TestClient with temporary upload storage."""
    resume_registry.clear()
    app.dependency_overrides[get_upload_dir] = lambda: tmp_path
    with TestClient(app) as client:
        yield client, tmp_path
    app.dependency_overrides.clear()
    resume_registry.clear()


def test_complete_match_with_qualifications_and_evidence() -> None:
    """Verify 100% skill match and explicit qualification verification."""
    resume = analyze_resume(
        resume_id="11111111-1111-1111-1111-111111111111",
        filename="complete.pdf",
        extracted_text=(
            "Professional Summary\n"
            "5+ years of Python backend engineering experience.\n\n"
            "Technical Skills\n"
            "Python, FastAPI, PostgreSQL, Docker\n\n"
            "Soft Skills\n"
            "Communication, Leadership\n\n"
            "Work Experience\n"
            "Acme Corp — Backend Engineer (2020 - 2025)\n"
            "• Built FastAPI services in Python with PostgreSQL\n\n"
            "Education\n"
            "B.S. in Computer Science (2019)\n\n"
            "Certifications\n"
            "AWS Certified Developer - Associate"
        ),
    )

    jd = analyze_job_description(
        """
        Required Qualifications
        • 3+ years of Python experience
        • Python, FastAPI, PostgreSQL
        • Strong Communication skills

        Preferred Qualifications
        • Docker preferred
        • Leadership experience is a plus

        Education
        Bachelor's degree in Computer Science

        Certifications
        AWS Certified Developer
        """
    )

    result = match_resume_to_job(resume, jd)

    assert result.missing_skills == []
    assert result.metrics.total_required_technical_skills == 3
    assert result.metrics.matched_required_technical_skills == 3
    assert result.metrics.total_preferred_technical_skills == 1
    assert result.metrics.matched_preferred_technical_skills == 1
    assert result.metrics.total_required_soft_skills == 1
    assert result.metrics.matched_required_soft_skills == 1
    assert result.metrics.total_preferred_soft_skills == 1
    assert result.metrics.matched_preferred_soft_skills == 1
    assert result.metrics.required_technical_match_percentage == 100.0
    assert result.metrics.preferred_technical_match_percentage == 100.0
    assert result.metrics.overall_skill_match_percentage == 100.0
    assert result.overall_skill_match_percentage == 100.0

    matched_by_name = {m.name: m for m in result.matched_skills}
    assert matched_by_name["Python"].resume_evidence_sections == [
        "technical_skills",
        "work_experience",
    ]
    assert matched_by_name["Docker"].requirement_level == "preferred"
    assert matched_by_name["Communication"].skill_type == "soft"

    assert all(q.status == "matched" for q in result.qualification_comparisons)


def test_partial_match_and_percentage_calculations() -> None:
    """Verify transparent partial percentage calculations and required vs preferred separation."""
    resume = analyze_resume(
        resume_id="22222222-2222-2222-2222-222222222222",
        filename="partial.pdf",
        extracted_text=(
            "Technical Skills\n"
            "Python, FastAPI\n\n"
            "Projects\n"
            "• Containerized demo app using Docker"
        ),
    )

    jd = analyze_job_description(
        """
        Required Skills
        Python, FastAPI, PostgreSQL

        Preferred Skills
        Docker, Kubernetes
        """
    )

    result = match_resume_to_job(resume, jd)

    assert result.metrics.total_required_technical_skills == 3
    assert result.metrics.matched_required_technical_skills == 2
    assert result.metrics.total_preferred_technical_skills == 2
    assert result.metrics.matched_preferred_technical_skills == 1
    assert result.metrics.required_technical_match_percentage == 66.67
    assert result.metrics.preferred_technical_match_percentage == 50.0
    assert result.metrics.overall_skill_match_percentage == 60.0

    assert {s.name for s in result.matched_skills} == {"Python", "FastAPI", "Docker"}
    assert {s.name for s in result.missing_skills} == {"PostgreSQL", "Kubernetes"}

    docker_match = next(s for s in result.matched_skills if s.name == "Docker")
    assert docker_match.requirement_level == "preferred"
    assert docker_match.resume_evidence_sections == ["projects"]


def test_no_match_returns_zero_percentages() -> None:
    """Verify zero matched skills returns 0.0% rather than null when JD has skills."""
    resume = analyze_resume(
        resume_id="33333333-3333-3333-3333-333333333333",
        filename="unrelated.pdf",
        extracted_text="Technical Skills\nHTML, CSS",
    )

    jd = analyze_job_description(
        """
        Required Skills
        Python, Django

        Preferred Skills
        Kubernetes
        """
    )

    result = match_resume_to_job(resume, jd)

    assert result.matched_skills == []
    assert {s.name for s in result.missing_skills} == {"Python", "Django", "Kubernetes"}
    assert result.metrics.required_technical_match_percentage == 0.0
    assert result.metrics.preferred_technical_match_percentage == 0.0
    assert result.metrics.overall_skill_match_percentage == 0.0


def test_empty_resume_skills_and_zero_denominator_percentages() -> None:
    """Verify empty resume produces 0% against JD skills, and zero-denominator returns None."""
    empty_resume = analyze_resume(
        resume_id="44444444-4444-4444-4444-444444444444",
        filename="empty_skills.pdf",
        extracted_text="Summary\nSeeking new opportunities.",
    )

    jd_with_required_only = analyze_job_description("Required Skills: Python, SQL")
    res_required = match_resume_to_job(empty_resume, jd_with_required_only)
    assert res_required.metrics.required_technical_match_percentage == 0.0
    assert res_required.metrics.preferred_technical_match_percentage is None
    assert res_required.metrics.overall_skill_match_percentage == 0.0

    jd_without_skills = analyze_job_description(
        "Job Overview\nCoordinate schedules and prepare stakeholder memos."
    )
    res_empty_jd = match_resume_to_job(empty_resume, jd_without_skills)
    assert res_empty_jd.metrics.required_technical_match_percentage is None
    assert res_empty_jd.metrics.preferred_technical_match_percentage is None
    assert res_empty_jd.metrics.overall_skill_match_percentage is None
    assert res_empty_jd.overall_skill_match_percentage is None


def test_qualification_verification_and_not_verified_behavior() -> None:
    """Verify ambiguous or unsubstantiated qualifications are marked not_verified."""
    resume = analyze_resume(
        resume_id="55555555-5555-5555-5555-555555555555",
        filename="partial_quals.pdf",
        extracted_text=(
            "Work Experience\n"
            "Retail Store — Associate (2018 - 2022)\n"
            "• Managed inventory\n"
            "Tech Corp — Junior Developer (2024 - 2025)\n"
            "• Wrote Python scripts\n\n"
            "Education\n"
            "B.A. in Economics (2017)"
        ),
    )

    jd = analyze_job_description(
        """
        Required Qualifications
        • 3+ years of Python experience
        • Bachelor's degree in Computer Science

        Certifications
        PMP Certification
        """
    )

    result = match_resume_to_job(resume, jd)
    by_type = {q.qualification_type: q for q in result.qualification_comparisons}

    assert by_type["experience"].status == "not_verified"
    assert by_type["education"].status == "not_verified"
    assert by_type["certification"].status == "not_verified"


def test_soft_skills_matching_separate_from_technical() -> None:
    """Verify required and preferred soft skills are tracked accurately."""
    resume = analyze_resume(
        resume_id="66666666-6666-6666-6666-666666666666",
        filename="soft.pdf",
        extracted_text=(
            "Soft Skills\n"
            "Communication\n\n"
            "Work Experience\n"
            "• Demonstrated cross-functional collaboration on API launches"
        ),
    )

    jd = analyze_job_description(
        """
        Required Qualifications
        • Strong Communication and Problem Solving skills

        Preferred Qualifications
        • Teamwork preferred
        """
    )

    result = match_resume_to_job(resume, jd)

    assert result.metrics.total_required_soft_skills == 2
    assert result.metrics.matched_required_soft_skills == 1
    assert result.metrics.total_preferred_soft_skills == 1
    assert result.metrics.matched_preferred_soft_skills == 1
    assert {s.name for s in result.matched_skills} == {"Communication", "Teamwork"}
    assert {s.name for s in result.missing_skills} == {"Problem Solving"}


def test_full_upload_analyze_match_api_pipeline(match_client) -> None:
    """Verify upload -> analyze -> match API workflow end-to-end."""
    client, _ = match_client
    pdf_bytes = _build_synthetic_pdf(
        [
            "Alex Morgan\nalex@example.com\n\n"
            "Technical Skills\nPython, FastAPI, PostgreSQL\n\n"
            "Soft Skills\nCommunication",
            "Work Experience\n"
            "CloudCorp — Engineer (2021 - 2025)\n"
            "• Built Python and FastAPI microservices\n\n"
            "Education\n"
            "B.S. in Computer Science (2020)",
        ]
    )

    up_resp = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("alex_match.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_resp.status_code == 201
    resume_id = up_resp.json()["data"]["resume_id"]

    analyze_resp = client.post(f"/api/v1/resumes/{resume_id}/analyze")
    assert analyze_resp.status_code == 200

    match_resp = client.post(
        f"/api/v1/resumes/{resume_id}/match",
        json={
            "job_description_text": (
                "Required Qualifications\n"
                "• 3+ years of Python experience\n"
                "• Python, FastAPI, PostgreSQL, Docker\n"
                "• Strong Communication\n\n"
                "Preferred Qualifications\n"
                "• AWS preferred\n\n"
                "Education\n"
                "Bachelor's degree in Computer Science"
            )
        },
    )
    assert match_resp.status_code == 200
    payload = match_resp.json()
    assert payload["success"] is True
    assert payload["message"] == "Resume matched against job description successfully"

    data = payload["data"]
    assert data["resume_id"] == resume_id
    assert data["filename"] == "alex_match.pdf"
    assert data["metrics"]["total_required_technical_skills"] == 4
    assert data["metrics"]["matched_required_technical_skills"] == 3
    assert data["metrics"]["required_technical_match_percentage"] == 75.0
    assert data["metrics"]["preferred_technical_match_percentage"] == 0.0
    assert {s["name"] for s in data["missing_skills"]} == {"Docker", "AWS"}


def test_match_endpoint_invalid_resume_id_and_invalid_jd(match_client) -> None:
    """Verify 404 for unknown resume ID and 422 for malformed UUID or invalid JD."""
    client, _ = match_client

    assert (
        client.post(
            f"/api/v1/resumes/{uuid.uuid4()}/match",
            json={"job_description_text": "Required Skills: Python"},
        ).status_code
        == 404
    )

    assert (
        client.post(
            "/api/v1/resumes/bad-uuid/match",
            json={"job_description_text": "Required Skills: Python"},
        ).status_code
        == 422
    )

    pdf_bytes = _build_synthetic_pdf(["Technical Skills\nPython"])
    up_resp = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("valid.pdf", pdf_bytes, "application/pdf")},
    )
    resume_id = up_resp.json()["data"]["resume_id"]

    assert (
        client.post(
            f"/api/v1/resumes/{resume_id}/match",
            json={"job_description_text": "   "},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/resumes/{resume_id}/match",
            json={"job_description_text": "x" * (MAX_JOB_DESCRIPTION_LENGTH + 1)},
        ).status_code
        == 422
    )
    assert (
        client.post(f"/api/v1/resumes/{resume_id}/match", json={}).status_code == 422
    )
