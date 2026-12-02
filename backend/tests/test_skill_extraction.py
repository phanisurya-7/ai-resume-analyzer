import uuid
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.api.v1.endpoints.resumes import get_upload_dir
from app.main import app
from app.resume.registry import resume_registry
from app.resume.schemas import DetectedSection, SectionDetectionResult
from app.resume.section_detector import detect_resume_sections
from app.resume.skill_extractor import extract_skills_from_sections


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
def skills_client(tmp_path: Path):
    """Provide an isolated TestClient with temporary upload storage."""
    resume_registry.clear()
    app.dependency_overrides[get_upload_dir] = lambda: tmp_path
    with TestClient(app) as client:
        yield client, tmp_path
    app.dependency_overrides.clear()
    resume_registry.clear()


def test_extracts_from_technical_and_soft_skills_sections() -> None:
    """Verify dedicated technical_skills and soft_skills sections populate both categories."""
    sections = detect_resume_sections(
        """
        Technical Skills
        Python, FastAPI, React, PostgreSQL, Docker, Pandas, Machine Learning

        Soft Skills
        Communication, Leadership, Problem Solving
        """
    )

    result = extract_skills_from_sections(sections)

    tech_names = [s.name for s in result.technical_skills]
    soft_names = [s.name for s in result.soft_skills]

    assert tech_names == [
        "Python",
        "FastAPI",
        "React",
        "PostgreSQL",
        "Pandas",
        "Machine Learning",
        "Docker",
    ]
    assert soft_names == ["Communication", "Problem Solving", "Leadership"]
    assert all(s.confidence == 1.0 for s in result.technical_skills)
    assert all(s.confidence == 1.0 for s in result.soft_skills)


def test_extracts_skills_from_work_experience_internships_and_projects() -> None:
    """Verify explicit skills in experience, internships, and projects are extracted."""
    sections = detect_resume_sections(
        """
        Work Experience
        Acme Corp — Backend Engineer
        • Built REST APIs with Django and MySQL on Linux
        • Coordinated team collaboration across engineering squads

        Internships
        DataWorks — Intern
        • Processed datasets with NumPy and Scikit-learn

        Projects
        Search Assistant
        • Implemented RAG pipeline using PyTorch and MongoDB
        """
    )

    result = extract_skills_from_sections(sections)
    tech_by_name = {s.name: s for s in result.technical_skills}
    soft_by_name = {s.name: s for s in result.soft_skills}

    assert set(tech_by_name.keys()) == {
        "Django",
        "REST API",
        "MySQL",
        "NumPy",
        "Scikit-learn",
        "PyTorch",
        "MongoDB",
        "RAG",
        "Linux",
    }
    assert tech_by_name["Django"].source_sections == ["work_experience"]
    assert tech_by_name["Django"].confidence == 0.9
    assert tech_by_name["NumPy"].source_sections == ["internships"]
    assert tech_by_name["PyTorch"].source_sections == ["projects"]
    assert "Teamwork" in soft_by_name


def test_case_insensitive_and_alias_normalization() -> None:
    """Verify case-insensitive matching and canonical alias normalization."""
    sections = detect_resume_sections(
        """
        Technical Skills
        python3, cpp, nodejs, postgres, sklearn, genai, k8s, tailwind, amazon web services

        Soft Skills
        written communication, cross-functional collaboration, mentoring, flexibility, prioritization
        """
    )

    result = extract_skills_from_sections(sections)
    tech_names = [s.name for s in result.technical_skills]
    soft_names = [s.name for s in result.soft_skills]

    assert tech_names == [
        "Python",
        "C++",
        "Node.js",
        "Tailwind CSS",
        "PostgreSQL",
        "Scikit-learn",
        "Generative AI",
        "Kubernetes",
        "AWS",
    ]
    assert soft_names == [
        "Communication",
        "Teamwork",
        "Leadership",
        "Adaptability",
        "Time Management",
    ]


def test_word_boundary_prevents_partial_false_matches() -> None:
    """Verify partial substring tokens like Java inside JavaScript do not false-match."""
    sections = detect_resume_sections(
        """
        Technical Skills
        JavaScript, TypeScript, Node.js, Vue.js, MySQL, PostgreSQL, SQLite, GitHub

        Work Experience
        Supported the rest of the platform engineering team on GitHub workflows.
        """
    )

    result = extract_skills_from_sections(sections)
    tech_names = {s.name for s in result.technical_skills}

    assert "JavaScript" in tech_names
    assert "TypeScript" in tech_names
    assert "Node.js" in tech_names
    assert "Vue.js" in tech_names
    assert "MySQL" in tech_names
    assert "PostgreSQL" in tech_names
    assert "SQLite" in tech_names
    assert "GitHub" in tech_names

    # Must NOT produce false substring matches.
    assert "Java" not in tech_names
    assert "SQL" not in tech_names
    assert "Git" not in tech_names
    assert "REST API" not in tech_names


def test_deduplication_across_multiple_sections() -> None:
    """Verify repeated skills appear once with aggregated source_sections."""
    sections = detect_resume_sections(
        """
        Technical Skills
        Python, FastAPI, Docker

        Work Experience
        • Developed FastAPI services in Python with Docker

        Projects
        • Containerized Python microservice with Docker
        """
    )

    result = extract_skills_from_sections(sections)
    tech_by_name = {s.name: s for s in result.technical_skills}

    assert len(result.technical_skills) == 3
    assert tech_by_name["Python"].source_sections == [
        "technical_skills",
        "work_experience",
        "projects",
    ]
    assert tech_by_name["Python"].confidence == 1.0
    assert tech_by_name["FastAPI"].source_sections == [
        "technical_skills",
        "work_experience",
    ]
    assert tech_by_name["Docker"].source_sections == [
        "technical_skills",
        "work_experience",
        "projects",
    ]


def test_empty_sections_return_empty_skill_lists() -> None:
    """Verify empty resume sections return empty technical and soft skill lists."""
    result = extract_skills_from_sections(SectionDetectionResult())
    assert result.technical_skills == []
    assert result.soft_skills == []

    whitespace_sections = [
        DetectedSection(
            section_name="technical_skills",
            heading="Technical Skills",
            content="   ",
            confidence=1.0,
        )
    ]
    result_ws = extract_skills_from_sections(whitespace_sections)
    assert result_ws.technical_skills == []
    assert result_ws.soft_skills == []


def test_no_fabricated_or_title_inferred_skills() -> None:
    """Verify arbitrary nouns and suggestive job/project titles do not fabricate skills."""
    sections = detect_resume_sections(
        """
        Work Experience
        Senior Data Scientist — AI Platform Division
        • Designed enterprise analytics dashboard and reporting pipeline for stakeholders

        Projects
        Full Stack E-Commerce Cloud Portal
        • Managed product catalog workflows and order tracking invoices
        """
    )

    result = extract_skills_from_sections(sections)
    assert result.technical_skills == []
    assert result.soft_skills == []


def test_skills_api_endpoint_success_and_empty_skills(skills_client) -> None:
    """Verify POST /api/v1/resumes/{id}/skills for populated and skill-free PDFs."""
    client, _ = skills_client

    populated_pdf = _build_synthetic_pdf(
        [
            "Technical Skills\nPython, FastAPI, React, PostgreSQL, Git, AWS\n\n"
            "Soft Skills\nCommunication, Teamwork\n\n"
            "Work Experience\n• Built REST APIs in Python and FastAPI with Pytest"
        ]
    )
    up_resp = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("skills_resume.pdf", populated_pdf, "application/pdf")},
    )
    assert up_resp.status_code == 201
    resume_id = up_resp.json()["data"]["resume_id"]

    skills_resp = client.post(f"/api/v1/resumes/{resume_id}/skills")
    assert skills_resp.status_code == 200

    payload = skills_resp.json()
    assert payload["success"] is True
    assert payload["message"] == "Resume skills extracted successfully"

    data = payload["data"]
    assert data["resume_id"] == resume_id
    tech_names = [item["name"] for item in data["technical_skills"]]
    soft_names = [item["name"] for item in data["soft_skills"]]
    assert "Python" in tech_names
    assert "FastAPI" in tech_names
    assert "REST API" in tech_names
    assert "Communication" in soft_names
    assert "Teamwork" in soft_names
    assert data["total_skills"] == len(data["technical_skills"]) + len(data["soft_skills"])

    # Now upload a valid PDF with no matching skills and verify empty lists are returned.
    no_skills_pdf = _build_synthetic_pdf(
        [
            "Professional Summary\nExperienced office coordinator.\n\n"
            "Work Experience\nManaged office schedules and vendor supplies."
        ]
    )
    up_empty = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("no_skills.pdf", no_skills_pdf, "application/pdf")},
    )
    assert up_empty.status_code == 201
    empty_id = up_empty.json()["data"]["resume_id"]

    empty_skills_resp = client.post(f"/api/v1/resumes/{empty_id}/skills")
    assert empty_skills_resp.status_code == 200
    empty_data = empty_skills_resp.json()["data"]
    assert empty_data["technical_skills"] == []
    assert empty_data["soft_skills"] == []
    assert empty_data["total_skills"] == 0


def test_skills_api_invalid_and_missing_resume_id(skills_client) -> None:
    """Verify 404 for unknown resume UUID and 422 for malformed resume_id."""
    client, _ = skills_client

    missing_resp = client.post(f"/api/v1/resumes/{uuid.uuid4()}/skills")
    assert missing_resp.status_code == 404

    invalid_resp = client.post("/api/v1/resumes/invalid-resume-id/skills")
    assert invalid_resp.status_code == 422


def test_regression_upload_extract_sections_and_skills_pipeline(skills_client) -> None:
    """Regression check verifying upload, extract, sections, and skills all work together."""
    client, _ = skills_client
    pdf_bytes = _build_synthetic_pdf(
        [
            "Professional Summary\nSoftware engineer focused on backend systems.\n\n"
            "Technical Skills\nPython, FastAPI, SQL, Docker",
            "Work Experience\n• Built REST APIs with FastAPI and PostgreSQL\n\n"
            "Soft Skills\nLeadership, Problem Solving",
        ]
    )

    upload_resp = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("regression.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_resp.status_code == 201
    resume_id = upload_resp.json()["data"]["resume_id"]

    extract_resp = client.post(f"/api/v1/resumes/{resume_id}/extract")
    assert extract_resp.status_code == 200
    assert extract_resp.json()["data"]["page_count"] == 2

    sections_resp = client.post(f"/api/v1/resumes/{resume_id}/sections")
    assert sections_resp.status_code == 200
    section_names = [s["section_name"] for s in sections_resp.json()["data"]["detected_sections"]]
    assert section_names == [
        "professional_summary",
        "technical_skills",
        "work_experience",
        "soft_skills",
    ]

    skills_resp = client.post(f"/api/v1/resumes/{resume_id}/skills")
    assert skills_resp.status_code == 200
    tech_names = [s["name"] for s in skills_resp.json()["data"]["technical_skills"]]
    soft_names = [s["name"] for s in skills_resp.json()["data"]["soft_skills"]]
    assert set(tech_names) == {"Python", "SQL", "FastAPI", "REST API", "PostgreSQL", "Docker"}
    assert set(soft_names) == {"Problem Solving", "Leadership"}
