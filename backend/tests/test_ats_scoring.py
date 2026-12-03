import uuid
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.api.v1.endpoints.resumes import get_upload_dir
from app.ats.scorer import BASE_WEIGHTS, calculate_ats_score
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
def ats_client(tmp_path: Path):
    """Provide an isolated TestClient with temporary upload storage."""
    resume_registry.clear()
    app.dependency_overrides[get_upload_dir] = lambda: tmp_path
    with TestClient(app) as client:
        yield client, tmp_path
    app.dependency_overrides.clear()
    resume_registry.clear()


def test_high_matching_resume_all_categories() -> None:
    """Verify high-matching resume across all 7 categories earns Excellent score."""
    resume_text = (
        "Alex Morgan\n"
        "alex.morgan@example.com | +1 (555) 234-5678\n\n"
        "Professional Summary\n"
        "5+ years of Python backend engineering experience building scalable services.\n\n"
        "Technical Skills\n"
        "Python, FastAPI, PostgreSQL, Docker, AWS\n\n"
        "Soft Skills\n"
        "Communication, Teamwork, Leadership\n\n"
        "Work Experience\n"
        "Acme Systems — Senior Backend Engineer (2020 - 2025)\n"
        "• Designed REST APIs with Python, FastAPI, and PostgreSQL\n"
        "• Containerized deployments with Docker on AWS\n\n"
        "Education\n"
        "B.S. in Computer Science (2019)\n\n"
        "Certifications\n"
        "AWS Certified Developer - Associate"
    )
    jd_text = (
        "Required Qualifications\n"
        "• 3+ years of Python experience\n"
        "• Python, FastAPI, PostgreSQL\n"
        "• Strong Communication and Teamwork\n\n"
        "Preferred Qualifications\n"
        "• Docker and AWS preferred\n"
        "• Leadership experience is a plus\n\n"
        "Education\n"
        "Bachelor's degree in Computer Science\n\n"
        "Certifications\n"
        "AWS Certified Developer"
    )

    resume = analyze_resume("id-high", resume_text, "alex.pdf", page_count=1)
    jd = analyze_job_description(jd_text)
    match_res = match_resume_to_job(resume, jd)
    ats = calculate_ats_score(resume, jd, match_res, extracted_text=resume_text)

    assert ats.overall_score == 100.0
    assert ats.score_label == "Excellent"
    assert len(ats.components) == 7
    assert all(c.applicable for c in ats.components)
    assert round(sum(c.effective_weight for c in ats.components), 2) == 100.0
    assert round(sum(c.base_weight for c in ats.components), 2) == 100.0
    assert ats.missing_requirements == []
    assert ats.unverified_requirements == []
    assert "not replicate" in ats.disclaimer.lower()


def test_low_matching_resume_scores_needs_improvement() -> None:
    """Verify low-matching resume receives Needs Improvement and clear recommendations."""
    resume_text = "Summary\nEntry-level candidate exploring career options."
    jd_text = (
        "Required Qualifications\n"
        "• 5+ years of Python experience\n"
        "• Python, FastAPI, PostgreSQL, Docker\n"
        "• Strong Communication and Problem Solving\n\n"
        "Preferred Qualifications\n"
        "• AWS preferred\n"
        "• Leadership preferred\n\n"
        "Education\n"
        "Bachelor's degree in Computer Science"
    )

    resume = analyze_resume("id-low", resume_text, "low.pdf", page_count=1)
    jd = analyze_job_description(jd_text)
    match_res = match_resume_to_job(resume, jd)
    ats = calculate_ats_score(resume, jd, match_res, extracted_text=resume_text)

    assert 0.0 <= ats.overall_score < 50.0
    assert ats.score_label == "Needs Improvement"
    assert len(ats.missing_requirements) > 0
    assert len(ats.unverified_requirements) > 0
    assert len(ats.improvement_recommendations) > 0


def test_partial_matching_and_unverified_qualifications() -> None:
    """Verify partial matches and not_verified qualifications are disclosed clearly."""
    resume_text = (
        "Sam Rivera\n"
        "sam@example.com | +1 555-999-1111\n\n"
        "Professional Summary\n"
        "Software developer focused on web APIs.\n\n"
        "Technical Skills\n"
        "Python, FastAPI\n\n"
        "Work Experience\n"
        "Beta Inc — Developer (2024 - 2025)\n"
        "• Built FastAPI microservices\n\n"
        "Education\n"
        "B.S. in Computer Science (2023)"
    )
    jd_text = (
        "Required Qualifications\n"
        "• 3+ years of Python experience\n"
        "• Python, FastAPI, PostgreSQL, Docker\n"
        "• Communication skills\n\n"
        "Education\n"
        "Bachelor's degree in Computer Science\n\n"
        "Certifications\n"
        "AWS Certified Solutions Architect"
    )

    resume = analyze_resume("id-partial", resume_text, "sam.pdf", page_count=1)
    jd = analyze_job_description(jd_text)
    match_res = match_resume_to_job(resume, jd)
    ats = calculate_ats_score(resume, jd, match_res, extracted_text=resume_text)

    assert 50.0 <= ats.overall_score < 85.0
    assert ats.score_label in {"Fair", "Good"}
    assert ats.overall_score != match_res.overall_skill_match_percentage

    # 1 of 3 qualifications verified (education matched; experience & certification not_verified).
    quals_comp = next(
        c for c in ats.components if c.component == "education_and_qualifications"
    )
    assert quals_comp.raw_percentage == 33.33
    assert "not_verified" in quals_comp.explanation
    assert len(ats.unverified_requirements) == 2
    assert "not_verified" in ats.score_explanation


def test_missing_optional_sections_do_not_penalize_structure() -> None:
    """Verify absent optional sections (publications, interests, etc.) cause zero penalty."""
    resume_text = (
        "Taylor Lee\n"
        "taylor@example.com | +1 555-321-0000\n\n"
        "Professional Summary\n"
        "Backend engineer.\n\n"
        "Technical Skills\n"
        "Python\n\n"
        "Work Experience\n"
        "• Built Python APIs\n\n"
        "Education\n"
        "B.S. Computer Science"
    )
    jd_text = "Required Skills: Python"

    resume = analyze_resume("id-opt", resume_text, "taylor.pdf", page_count=1)
    jd = analyze_job_description(jd_text)
    match_res = match_resume_to_job(resume, jd)
    ats = calculate_ats_score(resume, jd, match_res, extracted_text=resume_text)

    structure_comp = next(
        c for c in ats.components if c.component == "resume_structure_and_completeness"
    )
    assert structure_comp.raw_percentage == 100.0


def test_missing_required_sections_and_missing_contact_signals() -> None:
    """Verify missing core sections and missing email/phone reduce structure and contact scores."""
    resume_text = (
        "Technical Skills\n"
        "Python, FastAPI\n\n"
        "Projects\n"
        "• Built a short demo script"
    )
    jd_text = "Required Skills: Python, FastAPI"

    resume = analyze_resume("id-nocontact", resume_text, "nocontact.pdf", page_count=1)
    jd = analyze_job_description(jd_text)
    match_res = match_resume_to_job(resume, jd)
    ats = calculate_ats_score(resume, jd, match_res, extracted_text=resume_text)

    structure_comp = next(
        c for c in ats.components if c.component == "resume_structure_and_completeness"
    )
    contact_comp = next(
        c for c in ats.components if c.component == "contact_information_and_readability"
    )

    # Missing Summary/Objective and Education -> 2/4 = 50%
    assert structure_comp.raw_percentage == 50.0
    # Missing email, phone, and < 200 chars -> only page_count check passes (1/4 = 25%)
    assert contact_comp.raw_percentage == 25.0
    assert any("email address" in rec.lower() for rec in ats.improvement_recommendations)


def test_zero_denominator_redistribution_never_grants_free_credit() -> None:
    """Verify JD categories with 0 requirements are excluded and weights redistributed."""
    resume_text = (
        "Jordan Case\n"
        "jordan@example.com | +1 555-777-8888\n\n"
        "Professional Summary\n"
        "Developer with strong fundamentals and clear project delivery experience.\n\n"
        "Technical Skills\n"
        "JavaScript\n\n"
        "Work Experience\n"
        "• Maintained legacy static frontend pages for internal reporting dashboards.\n\n"
        "Education\n"
        "B.S. Information Systems"
    )
    # JD states ONLY required technical skill (Python) -> 0% skill match, and 0 preferred/soft/qual items.
    jd_text = "Required Skills: Python"

    resume = analyze_resume("id-zero", resume_text, "jordan.pdf", page_count=1)
    jd = analyze_job_description(jd_text)
    match_res = match_resume_to_job(resume, jd)
    ats = calculate_ats_score(resume, jd, match_res, extracted_text=resume_text)

    by_comp = {c.component: c for c in ats.components}
    for skipped in (
        "preferred_technical_skills",
        "required_soft_skills",
        "preferred_soft_skills",
        "education_and_qualifications",
    ):
        assert by_comp[skipped].applicable is False
        assert by_comp[skipped].raw_percentage is None
        assert by_comp[skipped].effective_weight == 0.0
        assert by_comp[skipped].weighted_score == 0.0

    # Applicable base weights: 40 + 10 + 10 = 60 -> normalized weights 66.67, 16.67, 16.67.
    assert by_comp["required_technical_skills"].effective_weight == 66.67
    assert by_comp["resume_structure_and_completeness"].effective_weight == 16.67
    assert by_comp["contact_information_and_readability"].effective_weight == 16.67
    assert abs(sum(c.effective_weight for c in ats.components) - 100.0) <= 0.05

    # Required tech is 0%, structure is 100%, contact is 100% -> 20 / 60 * 100 = 33.33
    assert ats.overall_score == 33.33
    assert 0.0 <= ats.overall_score <= 100.0


def test_deterministic_repeated_scoring_identical() -> None:
    """Verify repeated scoring runs on identical input produce identical outputs."""
    resume_text = (
        "Pat Quinn\npat@example.com | +1 555-444-3333\n\n"
        "Professional Summary\nEngineer.\n\n"
        "Technical Skills\nPython, FastAPI\n\n"
        "Work Experience\n• Built Python APIs\n\n"
        "Education\nB.S. Computer Science"
    )
    jd_text = "Required Skills: Python, FastAPI, Docker\nPreferred Skills: AWS"

    resume = analyze_resume("id-det", resume_text, "pat.pdf", page_count=1)
    jd = analyze_job_description(jd_text)
    match_res = match_resume_to_job(resume, jd)

    first = calculate_ats_score(resume, jd, match_res, extracted_text=resume_text)
    second = calculate_ats_score(resume, jd, match_res, extracted_text=resume_text)

    assert first.model_dump() == second.model_dump()
    assert sum(BASE_WEIGHTS.values()) == 100.0


def test_full_upload_to_ats_score_api_pipeline(ats_client) -> None:
    """Verify upload -> POST /api/v1/resumes/{id}/ats-score end-to-end."""
    client, _ = ats_client
    pdf_bytes = _build_synthetic_pdf(
        [
            "Morgan Blake\nmorgan.blake@example.com | +1 555-222-3333\n\n"
            "Professional Summary\n"
            "4+ years of Python backend development experience.\n\n"
            "Technical Skills\n"
            "Python, FastAPI, PostgreSQL, Docker\n\n"
            "Soft Skills\n"
            "Communication",
            "Work Experience\n"
            "DataFlow — Software Engineer (2021 - 2025)\n"
            "• Engineered FastAPI services with PostgreSQL\n\n"
            "Education\n"
            "B.S. in Computer Science (2020)",
        ]
    )

    up_resp = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("morgan_ats.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_resp.status_code == 201
    resume_id = up_resp.json()["data"]["resume_id"]

    ats_resp = client.post(
        f"/api/v1/resumes/{resume_id}/ats-score",
        json={
            "job_description_text": (
                "Required Qualifications\n"
                "• 3+ years of Python experience\n"
                "• Python, FastAPI, PostgreSQL\n"
                "• Strong Communication\n\n"
                "Preferred Qualifications\n"
                "• Docker and Kubernetes preferred\n\n"
                "Education\n"
                "Bachelor's degree in Computer Science"
            )
        },
    )

    assert ats_resp.status_code == 200
    payload = ats_resp.json()
    assert payload["success"] is True
    assert payload["message"] == "ATS-style score calculated successfully"

    data = payload["data"]
    assert data["resume_id"] == resume_id
    assert data["filename"] == "morgan_ats.pdf"
    assert 85.0 <= data["overall_score"] <= 100.0
    assert data["score_label"] == "Excellent"
    assert "Kubernetes (preferred technical skill)" in data["missing_requirements"]
    assert len(data["components"]) == 7


def test_ats_score_endpoint_invalid_inputs(ats_client) -> None:
    """Verify 404 for unknown resume ID and 422 for malformed UUID or invalid JD."""
    client, _ = ats_client

    assert (
        client.post(
            f"/api/v1/resumes/{uuid.uuid4()}/ats-score",
            json={"job_description_text": "Required Skills: Python"},
        ).status_code
        == 404
    )

    assert (
        client.post(
            "/api/v1/resumes/not-a-uuid/ats-score",
            json={"job_description_text": "Required Skills: Python"},
        ).status_code
        == 422
    )

    pdf_bytes = _build_synthetic_pdf(["Technical Skills\nPython"])
    up_resp = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("ats_valid.pdf", pdf_bytes, "application/pdf")},
    )
    resume_id = up_resp.json()["data"]["resume_id"]

    assert (
        client.post(
            f"/api/v1/resumes/{resume_id}/ats-score",
            json={"job_description_text": "   "},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/resumes/{resume_id}/ats-score",
            json={"job_description_text": "x" * (MAX_JOB_DESCRIPTION_LENGTH + 1)},
        ).status_code
        == 422
    )
    assert (
        client.post(f"/api/v1/resumes/{resume_id}/ats-score", json={}).status_code
        == 422
    )
