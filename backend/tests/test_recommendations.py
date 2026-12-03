import uuid
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.api.v1.endpoints.resumes import get_upload_dir
from app.ats.scorer import calculate_ats_score
from app.job_description.parser import analyze_job_description
from app.job_description.schemas import MAX_JOB_DESCRIPTION_LENGTH
from app.main import app
from app.matching.matcher import match_resume_to_job
from app.recommendations.engine import generate_recommendations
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


def _run_full_engine(resume_text: str, jd_text: str, page_count: int = 1):
    resume = analyze_resume("rec-test-id", resume_text, "test.pdf", page_count=page_count)
    jd = analyze_job_description(jd_text)
    match_res = match_resume_to_job(resume, jd)
    ats = calculate_ats_score(resume, jd, match_res, extracted_text=resume_text)
    return generate_recommendations(resume, jd, match_res, ats, extracted_text=resume_text)


@pytest.fixture
def rec_client(tmp_path: Path):
    """Provide an isolated TestClient with temporary upload storage."""
    resume_registry.clear()
    app.dependency_overrides[get_upload_dir] = lambda: tmp_path
    with TestClient(app) as client:
        yield client, tmp_path
    app.dependency_overrides.clear()
    resume_registry.clear()


def test_missing_required_and_preferred_skills_recommendations() -> None:
    """Verify missing required and preferred skills generate honest prioritized advice."""
    resume_text = (
        "Alex Morgan\n"
        "alex@example.com | +1 555-234-5678\n\n"
        "Professional Summary\n"
        "Backend engineer focused on web services and internal APIs.\n\n"
        "Technical Skills\n"
        "Python\n\n"
        "Work Experience\n"
        "Acme — Engineer (2020 - 2025)\n"
        "• Architected Python services reducing API latency by 25% across 50k requests\n\n"
        "Education\n"
        "B.S. in Computer Science (2019)"
    )
    jd_text = (
        "Required Qualifications\n"
        "• Python, Docker, Communication\n\n"
        "Preferred Qualifications\n"
        "• AWS preferred"
    )

    recs = _run_full_engine(resume_text, jd_text)

    by_category = {r.category: [] for r in recs.recommendations}
    for r in recs.recommendations:
        by_category[r.category].append(r)

    assert len(by_category["missing_required_skills"]) == 2
    docker_rec = next(
        r for r in by_category["missing_required_skills"] if "Docker" in r.title
    )
    comm_rec = next(
        r for r in by_category["missing_required_skills"] if "Communication" in r.title
    )
    assert docker_rec.priority == "high"
    assert comm_rec.priority == "medium"
    assert docker_rec.requires_user_confirmation is True
    assert "only if you genuinely" in docker_rec.suggested_action.lower()

    assert len(by_category["preferred_skills"]) == 1
    aws_rec = by_category["preferred_skills"][0]
    assert aws_rec.priority == "low"
    assert "not mandatory" in aws_rec.explanation.lower()
    assert aws_rec.requires_user_confirmation is True


def test_missing_core_sections_and_no_unnecessary_optional_recommendations() -> None:
    """Verify missing core sections trigger advice while absent optional sections do not."""
    # Core sections only, no optional sections (publications, interests, languages, etc.)
    core_only_resume = (
        "Jordan Lee\njordan@example.com | +1 555-111-2222\n\n"
        "Professional Summary\n"
        "Experienced Python engineer building scalable web services.\n\n"
        "Technical Skills\nPython\n\n"
        "Work Experience\n"
        "• Delivered Python microservices serving 10k users with 99.9% uptime\n\n"
        "Education\nB.S. Computer Science"
    )
    recs_core = _run_full_engine(core_only_resume, "Required Skills: Python")
    assert all(r.category != "resume_structure" for r in recs_core.recommendations)

    # Missing Summary/Objective and Education
    incomplete_resume = (
        "Jordan Lee\njordan@example.com | +1 555-111-2222\n\n"
        "Technical Skills\nPython\n\n"
        "Work Experience\n"
        "• Delivered Python microservices serving 10k users"
    )
    recs_incomplete = _run_full_engine(incomplete_resume, "Required Skills: Python")
    structure_recs = [
        r for r in recs_incomplete.recommendations if r.category == "resume_structure"
    ]
    assert len(structure_recs) == 2
    titles = {r.title for r in structure_recs}
    assert "Add core resume section: Summary or Career Objective" in titles
    assert "Add core resume section: Education" in titles


def test_unverified_qualifications_and_missing_contact_signals() -> None:
    """Verify not_verified qualifications and missing email/phone are flagged honestly."""
    resume_text = (
        "Technical Skills\nPython\n\n"
        "Work Experience\n"
        "• Developed Python modules serving 100 clients"
    )
    jd_text = (
        "Required Qualifications\n"
        "• 3+ years of Python experience\n"
        "• Python\n\n"
        "Education\n"
        "Bachelor's degree in Computer Science\n\n"
        "Certifications\n"
        "AWS Certified Developer preferred"
    )

    recs = _run_full_engine(resume_text, jd_text)

    qual_recs = [r for r in recs.recommendations if r.category == "qualification_evidence"]
    contact_recs = [
        r for r in recs.recommendations if r.category == "contact_and_readability"
    ]

    assert len(qual_recs) == 3
    assert any(r.priority == "medium" for r in qual_recs)
    assert any(r.priority == "low" for r in qual_recs)
    assert all("not_verified" in r.explanation for r in qual_recs)
    assert all(r.requires_user_confirmation is True for r in qual_recs)

    contact_titles = {r.title for r in contact_recs}
    assert "Add an identifiable email address" in contact_titles
    assert "Add a reachable phone number" in contact_titles
    assert "Improve extractable text and section headings" in contact_titles


def test_weak_bullet_patterns_and_no_fabricated_metrics() -> None:
    """Verify passive/brief bullets and missing metrics trigger placeholder suggestions."""
    resume_text = (
        "Taylor Smith\ntaylor@example.com | +1 555-333-4444\n\n"
        "Professional Summary\nSoftware engineer.\n\n"
        "Technical Skills\nPython\n\n"
        "Work Experience\n"
        "Acme Corp — Developer (2021 - 2025)\n"
        "• Responsible for backend tasks\n"
        "• Built APIs\n\n"
        "Education\nB.S. Computer Science"
    )

    recs = _run_full_engine(resume_text, "Required Skills: Python")
    clarity_recs = [r for r in recs.recommendations if r.category == "content_clarity"]

    titles = {r.title for r in clarity_recs}
    assert "Strengthen passive bullet phrasing" in titles
    assert "Add context to brief bullet point" in titles
    assert "Include measurable outcomes where available" in titles

    metric_rec = next(
        r for r in clarity_recs if r.title == "Include measurable outcomes where available"
    )
    assert "[reduced latency by X%]" in metric_rec.suggested_action
    assert "do not estimate or fabricate" in metric_rec.suggested_action.lower()


def test_empty_recommendations_for_well_aligned_resume() -> None:
    """Verify a complete, aligned resume with metrics and verified qualifications returns 0 recs."""
    resume_text = (
        "Morgan Blake\n"
        "morgan@example.com | +1 (555) 222-3333\n\n"
        "Professional Summary\n"
        "5+ years of Python backend engineering experience building scalable REST APIs.\n\n"
        "Technical Skills\n"
        "Python, FastAPI, PostgreSQL\n\n"
        "Soft Skills\n"
        "Communication\n\n"
        "Work Experience\n"
        "DataFlow — Senior Software Engineer (2020 - 2025)\n"
        "• Architected Python and FastAPI microservices handling 50k requests daily with 30% lower latency\n\n"
        "Education\n"
        "B.S. in Computer Science (2019)"
    )
    jd_text = (
        "Required Qualifications\n"
        "• 3+ years of Python experience\n"
        "• Python, FastAPI, PostgreSQL, Communication\n\n"
        "Education\n"
        "Bachelor's degree in Computer Science"
    )

    recs = _run_full_engine(resume_text, jd_text, page_count=1)

    assert recs.recommendations == []
    assert recs.total_recommendations == 0
    assert recs.priority_counts.high == 0
    assert recs.priority_counts.medium == 0
    assert recs.priority_counts.low == 0


def test_priority_ordering_and_counts_match() -> None:
    """Verify recommendations are sorted high -> medium -> low and counts are exact."""
    resume_text = (
        "Technical Skills\nPython\n\n"
        "Projects\n"
        "• Worked on scripts"
    )
    jd_text = (
        "Required Skills: Python, Docker, Communication\n"
        "Preferred Skills: AWS"
    )

    recs = _run_full_engine(resume_text, jd_text)

    priority_ranks = {"high": 0, "medium": 1, "low": 2}
    observed_ranks = [priority_ranks[r.priority] for r in recs.recommendations]
    assert observed_ranks == sorted(observed_ranks)

    assert recs.total_recommendations == len(recs.recommendations)
    assert (
        recs.priority_counts.high
        + recs.priority_counts.medium
        + recs.priority_counts.low
        == recs.total_recommendations
    )
    assert len({r.recommendation_id for r in recs.recommendations}) == recs.total_recommendations


def test_full_upload_to_recommendations_api_pipeline(rec_client) -> None:
    """Verify upload -> POST /api/v1/resumes/{id}/recommendations end-to-end."""
    client, _ = rec_client
    pdf_bytes = _build_synthetic_pdf(
        [
            "Sam Rivera\nsam@example.com\n\n"
            "Professional Summary\nBackend developer.\n\n"
            "Technical Skills\nPython, FastAPI\n\n"
            "Work Experience\n"
            "CloudCorp — Developer (2024 - 2025)\n"
            "• Responsible for maintaining internal tools\n\n"
            "Education\nB.S. Computer Science"
        ]
    )

    up_resp = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("sam_recs.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_resp.status_code == 201
    resume_id = up_resp.json()["data"]["resume_id"]

    rec_resp = client.post(
        f"/api/v1/resumes/{resume_id}/recommendations",
        json={
            "job_description_text": (
                "Required Qualifications\n"
                "• 3+ years of Python experience\n"
                "• Python, FastAPI, Docker\n"
                "Preferred Qualifications\n"
                "• AWS preferred"
            )
        },
    )

    assert rec_resp.status_code == 200
    payload = rec_resp.json()
    assert payload["success"] is True
    assert payload["message"] == "Resume recommendations generated successfully"

    data = payload["data"]
    assert data["resume_id"] == resume_id
    assert data["filename"] == "sam_recs.pdf"
    assert data["total_recommendations"] == len(data["recommendations"])
    assert data["total_recommendations"] > 0
    assert (
        data["priority_counts"]["high"]
        + data["priority_counts"]["medium"]
        + data["priority_counts"]["low"]
        == data["total_recommendations"]
    )


def test_recommendations_endpoint_invalid_inputs(rec_client) -> None:
    """Verify 404 for unknown resume ID and 422 for malformed UUID or invalid JD."""
    client, _ = rec_client

    assert (
        client.post(
            f"/api/v1/resumes/{uuid.uuid4()}/recommendations",
            json={"job_description_text": "Required Skills: Python"},
        ).status_code
        == 404
    )

    assert (
        client.post(
            "/api/v1/resumes/bad-uuid/recommendations",
            json={"job_description_text": "Required Skills: Python"},
        ).status_code
        == 422
    )

    pdf_bytes = _build_synthetic_pdf(["Technical Skills\nPython"])
    up_resp = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("rec_valid.pdf", pdf_bytes, "application/pdf")},
    )
    resume_id = up_resp.json()["data"]["resume_id"]

    assert (
        client.post(
            f"/api/v1/resumes/{resume_id}/recommendations",
            json={"job_description_text": "   "},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/resumes/{resume_id}/recommendations",
            json={"job_description_text": "x" * (MAX_JOB_DESCRIPTION_LENGTH + 1)},
        ).status_code
        == 422
    )
    assert (
        client.post(f"/api/v1/resumes/{resume_id}/recommendations", json={}).status_code
        == 422
    )
