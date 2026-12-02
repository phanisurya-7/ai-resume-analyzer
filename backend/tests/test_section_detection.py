import uuid
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.api.v1.endpoints.resumes import get_upload_dir
from app.main import app
from app.resume.registry import resume_registry
from app.resume.section_detector import CANONICAL_SECTIONS, detect_resume_sections


def _build_synthetic_pdf(pages: list[str]) -> bytes:
    """Create a synthetic multi-page PDF in memory for section detection tests."""
    doc = pymupdf.open()
    for page_text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), page_text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


@pytest.fixture
def sections_client(tmp_path: Path):
    """Provide a TestClient with isolated upload storage and clean registry."""
    resume_registry.clear()
    app.dependency_overrides[get_upload_dir] = lambda: tmp_path
    with TestClient(app) as client:
        yield client, tmp_path
    app.dependency_overrides.clear()
    resume_registry.clear()


def test_standard_resume_structure_and_all_sections() -> None:
    """Verify all 14 canonical resume sections can be detected cleanly."""
    resume_text = """
    Personal Information
    Alex Morgan | alex.morgan@example.com | +1 (555) 123-4567

    Professional Summary
    Backend engineer focused on scalable Python APIs.

    Career Objective
    Seeking a senior platform engineering role.

    Technical Skills
    Python, FastAPI, PostgreSQL, Docker

    Soft Skills
    Technical mentorship, cross-functional communication

    Work Experience
    Acme Systems — Software Engineer (2021 - Present)
    • Built REST endpoints serving internal tools

    Internships
    CloudLabs — Backend Intern (Summer 2020)
    • Automated integration tests

    Projects
    Resume Analyzer
    • Implemented deterministic PDF extraction

    Education
    B.S. Computer Science, State University (2020)

    Certifications
    AWS Certified Developer - Associate

    Achievements
    Dean's List (2018 - 2020)

    Publications
    "Efficient PDF Parsing Pipelines" (2023)

    Languages
    English (Native), Spanish (Conversational)

    Interests
    Open-source tooling, rock climbing
    """

    result = detect_resume_sections(resume_text)
    detected_names = [s.section_name for s in result.detected_sections]

    assert detected_names == list(CANONICAL_SECTIONS)
    assert result.missing_sections == []
    assert all(s.confidence >= 0.9 for s in result.detected_sections)


def test_uppercase_and_punctuation_heading_variations() -> None:
    """Verify uppercase, hyphenated, colon, and pipe-suffixed headings match."""
    resume_text = """
    TECHNICAL SKILLS:
    Python, Django, FastAPI, SQL

    WORK EXPERIENCE |
    Senior Developer (2022 - 2025)
    • Delivered distributed backend services

    EDUCATIONAL QUALIFICATIONS
    M.S. Software Engineering (2021)

    PROFESSIONAL-CERTIFICATIONS
    Certified Kubernetes Application Developer
    """

    result = detect_resume_sections(resume_text)
    by_name = {s.section_name: s for s in result.detected_sections}

    assert set(by_name.keys()) == {
        "technical_skills",
        "work_experience",
        "education",
        "certifications",
    }
    assert by_name["technical_skills"].heading == "TECHNICAL SKILLS"
    assert by_name["technical_skills"].content == "Python, Django, FastAPI, SQL"
    assert by_name["work_experience"].heading == "WORK EXPERIENCE"
    assert "• Delivered distributed backend services" in by_name["work_experience"].content


def test_mixed_case_and_alias_heading_variations() -> None:
    """Verify common heading aliases such as About Me, Core Competencies, and Certificates."""
    resume_text = """
    Jordan Taylor
    jordan.taylor@example.com | +1 555-987-6543

    About Me
    Detail-oriented full-stack engineer.

    Core Competencies
    TypeScript, React, FastAPI

    Employment History
    Beta Corp — Engineer (2020 - 2024)

    Academic Projects
    Distributed Cache Simulator

    Academic Background
    B.Tech Information Technology

    Certificates
    Azure Fundamentals

    Hobbies & Interests
    Photography, cycling
    """

    result = detect_resume_sections(resume_text)
    detected_names = [s.section_name for s in result.detected_sections]

    assert detected_names == [
        "personal_information",
        "professional_summary",
        "technical_skills",
        "work_experience",
        "projects",
        "education",
        "certifications",
        "interests",
    ]
    assert "career_objective" in result.missing_sections
    assert "publications" in result.missing_sections


def test_bullet_dates_and_original_wording_preserved() -> None:
    """Verify bullets, dates, and technical terms are preserved without rewriting."""
    resume_text = """
    Work Experience
    Northwind Tech — Backend Engineer (Jan 2022 - Present)
    • Built C++ & Python 3.13 services with <15ms p95 latency
    - Integrated PostgreSQL 16 + SQLAlchemy 2.0 migrations

    Technical Skills
    C++, Python 3.13, FastAPI, PostgreSQL
    """

    result = detect_resume_sections(resume_text)
    by_name = {s.section_name: s for s in result.detected_sections}

    exp_content = by_name["work_experience"].content
    assert "Jan 2022 - Present" in exp_content
    assert "• Built C++ & Python 3.13 services with <15ms p95 latency" in exp_content
    assert "- Integrated PostgreSQL 16 + SQLAlchemy 2.0 migrations" in exp_content
    assert by_name["technical_skills"].content == "C++, Python 3.13, FastAPI, PostgreSQL"


def test_heading_like_text_inside_ordinary_paragraphs_not_split() -> None:
    """Verify ordinary sentences mentioning section keywords do not trigger false sections."""
    resume_text = """
    Professional Summary
    I bring strong technical skills and work experience across backend platforms.
    Projects that I led improved reliability and education programs for onboarding.
    • Experience with FastAPI, Pydantic, and SQLAlchemy in production.

    Technical Skills
    Python, FastAPI
    """

    result = detect_resume_sections(resume_text)
    detected_names = [s.section_name for s in result.detected_sections]

    assert detected_names == ["professional_summary", "technical_skills"]
    summary_content = result.detected_sections[0].content
    assert "strong technical skills and work experience" in summary_content
    assert "• Experience with FastAPI" in summary_content


def test_unknown_headings_are_not_misclassified() -> None:
    """Verify unrecognized headings do not create fabricated canonical sections."""
    resume_text = """
    PATENTS AND INVENTIONS
    US Patent 9999999 on stream compression

    Education
    B.S. Computer Engineering
    """

    result = detect_resume_sections(resume_text)
    assert [s.section_name for s in result.detected_sections] == ["education"]
    assert "publications" in result.missing_sections


def test_empty_extracted_content_returns_all_missing() -> None:
    """Verify empty or whitespace-only text returns zero detected sections."""
    for empty_input in ("", "   \n\n  \t "):
        result = detect_resume_sections(empty_input)
        assert result.detected_sections == []
        assert result.missing_sections == list(CANONICAL_SECTIONS)


def test_missing_and_multiple_sections() -> None:
    """Verify missing_sections excludes detected sections and preserves canonical list."""
    resume_text = """
    Summary
    Full-stack developer.

    Projects
    Portfolio Tracker
    """

    result = detect_resume_sections(resume_text)
    assert [s.section_name for s in result.detected_sections] == [
        "professional_summary",
        "projects",
    ]
    assert "professional_summary" not in result.missing_sections
    assert "projects" not in result.missing_sections
    assert "certifications" in result.missing_sections
    assert "education" in result.missing_sections


def test_multipage_pdf_upload_and_sections_endpoint(sections_client) -> None:
    """Verify end-to-end upload followed by POST /api/v1/resumes/{id}/sections."""
    client, _ = sections_client
    pdf_bytes = _build_synthetic_pdf(
        [
            "Sam Rivera\nsam.rivera@example.com | +1 555-010-2020\n\n"
            "Professional Summary\n"
            "Backend engineer specializing in API design.\n\n"
            "Technical Skills\n"
            "Python, FastAPI, PostgreSQL",
            "Work Experience\n"
            "CloudScale — Senior Engineer (2021 - 2025)\n"
            "• Architected async PDF processing services\n\n"
            "Education\n"
            "B.S. Computer Science (2020)",
        ]
    )

    upload_resp = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("sam_resume.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_resp.status_code == 201
    resume_id = upload_resp.json()["data"]["resume_id"]

    sections_resp = client.post(f"/api/v1/resumes/{resume_id}/sections")
    assert sections_resp.status_code == 200

    payload = sections_resp.json()
    assert payload["success"] is True
    assert payload["message"] == "Resume sections detected successfully"

    data = payload["data"]
    assert data["resume_id"] == resume_id
    detected_names = [s["section_name"] for s in data["detected_sections"]]
    assert detected_names == [
        "personal_information",
        "professional_summary",
        "technical_skills",
        "work_experience",
        "education",
    ]
    assert "certifications" in data["missing_sections"]
    assert "languages" in data["missing_sections"]


def test_sections_endpoint_missing_and_invalid_resume_id(sections_client) -> None:
    """Verify 404 for unknown UUID and 422 for invalid resume_id format."""
    client, _ = sections_client

    not_found_resp = client.post(f"/api/v1/resumes/{uuid.uuid4()}/sections")
    assert not_found_resp.status_code == 404

    invalid_resp = client.post("/api/v1/resumes/not-a-uuid/sections")
    assert invalid_resp.status_code == 422
