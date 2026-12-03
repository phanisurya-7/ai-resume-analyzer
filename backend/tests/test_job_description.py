import pytest
from fastapi.testclient import TestClient

from app.job_description.parser import (
    JobDescriptionValidationError,
    analyze_job_description,
)
from app.job_description.schemas import MAX_JOB_DESCRIPTION_LENGTH
from app.main import app


@pytest.fixture
def jd_client():
    """Provide a TestClient for job description endpoints."""
    with TestClient(app) as client:
        yield client


def test_typical_software_developer_jd() -> None:
    """Verify typical developer JD extracts sections, skills, responsibilities, and requirements."""
    jd_text = """
    Job Overview
    We are seeking a Backend Software Engineer to build reliable API services.

    Responsibilities
    • Design and maintain FastAPI microservices and PostgreSQL schemas
    • Write automated Pytest suites and collaborate via GitHub pull requests
    - Participate in code reviews and technical communication

    Required Qualifications
    • 3+ years of Python experience building REST APIs
    • Strong understanding of SQL and Docker

    Preferred Qualifications
    • Experience with AWS and Kubernetes is a plus
    • Leadership or mentoring experience preferred

    Education
    Bachelor's degree in Computer Science or related field

    Certifications
    AWS Certified Developer - Associate
    """

    result = analyze_job_description(jd_text)

    section_names = [s.section_name for s in result.detected_sections]
    assert section_names == [
        "job_overview",
        "responsibilities",
        "required_qualifications",
        "preferred_qualifications",
        "education",
        "certifications",
    ]

    req_tech = {s.name for s in result.required_technical_skills}
    pref_tech = {s.name for s in result.preferred_technical_skills}
    req_soft = {s.name for s in result.required_soft_skills}
    pref_soft = {s.name for s in result.preferred_soft_skills}

    assert {"Python", "FastAPI", "REST API", "SQL", "PostgreSQL", "Docker", "GitHub", "Pytest"} <= req_tech
    assert {"AWS", "Kubernetes"} <= pref_tech
    assert "Communication" in req_soft
    assert "Leadership" in pref_soft

    assert len(result.responsibilities) == 3
    assert "Design and maintain FastAPI microservices and PostgreSQL schemas" in result.responsibilities

    assert len(result.experience_requirements) == 1
    assert result.experience_requirements[0].minimum_years == 3
    assert result.experience_requirements[0].maximum_years is None
    assert result.experience_requirements[0].is_preferred is False

    assert result.education_requirements == [
        "Bachelor's degree in Computer Science or related field"
    ]
    assert result.certification_requirements == ["AWS Certified Developer - Associate"]


def test_required_versus_preferred_skills_classification() -> None:
    """Verify section-level and line-level preferred markers classify skills accurately."""
    jd_text = """
    Required Skills
    Python, TypeScript, React
    Nice to have: GraphQL and Redis experience

    Preferred Skills
    Docker, Kubernetes
    Python experience in distributed systems
    """

    result = analyze_job_description(jd_text)

    req_tech = {s.name: s for s in result.required_technical_skills}
    pref_tech = {s.name: s for s in result.preferred_technical_skills}

    # Python is required in Required Skills, so required takes precedence over Preferred Skills.
    assert set(req_tech.keys()) == {"Python", "TypeScript", "React"}
    assert set(pref_tech.keys()) == {"GraphQL", "Redis", "Docker", "Kubernetes"}
    assert req_tech["Python"].requirement_level == "required"
    assert pref_tech["GraphQL"].requirement_level == "preferred"


def test_responsibilities_extraction_supports_mixed_bullets_and_numbering() -> None:
    """Verify bulleted and numbered responsibility items are cleaned and deduplicated."""
    jd_text = """
    Key Responsibilities
    1. Architect scalable API endpoints
    2. Mentor junior engineers
    • Monitor database query performance
    • Monitor database query performance
    """

    result = analyze_job_description(jd_text)
    assert result.responsibilities == [
        "Architect scalable API endpoints",
        "Mentor junior engineers",
        "Monitor database query performance",
    ]


def test_explicit_experience_requirements_parsing() -> None:
    """Verify single minimums, ranges, and preferred experience flags are parsed."""
    jd_text = """
    Experience
    2-5 years of backend software development experience
    Minimum 4 years working with PostgreSQL
    Nice to have: 1+ years of Machine Learning exposure
    """

    result = analyze_job_description(jd_text)

    assert len(result.experience_requirements) == 3
    first, second, third = result.experience_requirements

    assert first.minimum_years == 2
    assert first.maximum_years == 5
    assert first.is_preferred is False

    assert second.minimum_years == 4
    assert second.maximum_years is None
    assert second.is_preferred is False

    assert third.minimum_years == 1
    assert third.maximum_years is None
    assert third.is_preferred is True


def test_education_and_certification_requirements_not_falsely_triggered() -> None:
    """Verify ordinary English words like 'be' or 'ms' do not trigger education matches."""
    jd_text = """
    Requirements
    • Candidates must be able to collaborate effectively across teams
    • Systems should respond within 15ms under load
    • BS in Computer Science required
    • PMP certification is preferred
    """

    result = analyze_job_description(jd_text)

    assert result.education_requirements == ["BS in Computer Science required"]
    assert result.certification_requirements == ["PMP certification is preferred"]


def test_mixed_case_and_alternate_heading_formats() -> None:
    """Verify alternate, uppercase, punctuation-wrapped, and inline JD headings."""
    jd_text = """
    ABOUT THE ROLE:
    Build internal developer tooling.

    What You'll Do |
    • Implement TypeScript frontend features

    MUST-HAVE SKILLS
    TypeScript, React, Tailwind CSS

    Nice-to-Have
    Docker

    Academic Requirements
    Master's degree in Software Engineering

    Licenses & Certifications
    Google Cloud Certified Professional Architect
    """

    result = analyze_job_description(jd_text)
    section_names = [s.section_name for s in result.detected_sections]

    assert section_names == [
        "job_overview",
        "responsibilities",
        "required_skills",
        "preferred_qualifications",
        "education",
        "certifications",
    ]
    assert {s.name for s in result.required_technical_skills} == {
        "TypeScript",
        "React",
        "Tailwind CSS",
        "CSS",
    }
    assert {s.name for s in result.preferred_technical_skills} == {"Docker"}


def test_empty_and_whitespace_only_input_rejected() -> None:
    """Verify empty or whitespace-only JD text raises validation errors."""
    for invalid in ("", "   \n\t  "):
        with pytest.raises(JobDescriptionValidationError):
            analyze_job_description(invalid)


def test_excessively_long_input_rejected() -> None:
    """Verify JD input exceeding MAX_JOB_DESCRIPTION_LENGTH is rejected."""
    oversized = "Python developer " * 2000
    assert len(oversized) > MAX_JOB_DESCRIPTION_LENGTH

    with pytest.raises(JobDescriptionValidationError):
        analyze_job_description(oversized)


def test_no_inferred_or_fabricated_requirements() -> None:
    """Verify suggestive titles without explicit requirements do not fabricate skills."""
    jd_text = """
    Job Overview
    Senior Full Stack AI Architect for Retail Operations.

    Responsibilities
    • Coordinate quarterly planning meetings with department leads
    • Review vendor invoices and operational schedules
    """

    result = analyze_job_description(jd_text)

    assert result.required_technical_skills == []
    assert result.preferred_technical_skills == []
    assert result.required_soft_skills == []
    assert result.preferred_soft_skills == []
    assert result.experience_requirements == []
    assert result.education_requirements == []
    assert result.certification_requirements == []


def test_jd_analyze_api_success_and_validation_errors(jd_client) -> None:
    """Verify POST /api/v1/job-descriptions/analyze response structure and 422 errors."""
    valid_response = jd_client.post(
        "/api/v1/job-descriptions/analyze",
        json={
            "job_description_text": (
                "Required Skills: Python, FastAPI\n"
                "Preferred Skills: Docker\n"
                "Responsibilities:\n• Build REST APIs"
            )
        },
    )

    assert valid_response.status_code == 200
    payload = valid_response.json()
    assert payload["success"] is True
    assert payload["message"] == "Job description analyzed successfully"

    data = payload["data"]
    expected_keys = {
        "normalized_text",
        "character_count",
        "detected_sections",
        "required_technical_skills",
        "preferred_technical_skills",
        "required_soft_skills",
        "preferred_soft_skills",
        "responsibilities",
        "experience_requirements",
        "education_requirements",
        "certification_requirements",
    }
    assert set(data.keys()) == expected_keys
    assert {s["name"] for s in data["required_technical_skills"]} == {"Python", "FastAPI", "REST API"}
    assert {s["name"] for s in data["preferred_technical_skills"]} == {"Docker"}
    assert data["responsibilities"] == ["Build REST APIs"]

    # Empty, whitespace, oversized, and missing field all return 422.
    assert (
        jd_client.post(
            "/api/v1/job-descriptions/analyze",
            json={"job_description_text": ""},
        ).status_code
        == 422
    )
    assert (
        jd_client.post(
            "/api/v1/job-descriptions/analyze",
            json={"job_description_text": "   \n  "},
        ).status_code
        == 422
    )
    assert (
        jd_client.post(
            "/api/v1/job-descriptions/analyze",
            json={"job_description_text": "x" * (MAX_JOB_DESCRIPTION_LENGTH + 1)},
        ).status_code
        == 422
    )
    assert (
        jd_client.post("/api/v1/job-descriptions/analyze", json={}).status_code == 422
    )
