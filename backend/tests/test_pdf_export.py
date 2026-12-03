import hashlib
import uuid
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.api.v1.endpoints.resumes import get_upload_dir
from app.main import app
from app.pdf_generation.generator import generate_tailored_resume_pdf
from app.pdf_generation.schemas import (
    PdfAdditionalSectionInput,
    PdfExperienceEntryInput,
    PdfProjectInput,
    TailoredResumePdfExportRequest,
)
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


def _extract_text_from_pdf_bytes(pdf_bytes: bytes) -> tuple[int, str]:
    """Read generated PDF bytes using PyMuPDF and return (page_count, combined_text)."""
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        text = "\n".join(page.get_text("text") for page in doc)
        return len(doc), text
    finally:
        doc.close()


@pytest.fixture
def pdf_export_client(tmp_path: Path):
    """Provide an isolated TestClient with temporary upload storage."""
    resume_registry.clear()
    app.dependency_overrides[get_upload_dir] = lambda: tmp_path
    with TestClient(app) as client:
        yield client, tmp_path
    app.dependency_overrides.clear()
    resume_registry.clear()


def _upload_sample_resume(client: TestClient, resume_text: str) -> str:
    pdf_bytes = _build_synthetic_pdf([resume_text])
    upload_res = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("synthetic_resume.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_res.status_code == 201
    return upload_res.json()["data"]["resume_id"]


def test_pdf_generator_renders_edited_sections_and_omits_empty_optional_sections() -> None:
    """Verify valid PDF bytes, signature, edited content presence, and omission of empty sections."""
    draft = TailoredResumePdfExportRequest(
        candidate_name="Alex Mercer",
        contact_info=["alex@example.com", "+1-555-0101"],
        summary="Edited backend engineer summary aligned with distributed APIs.",
        technical_skills=["Python", "FastAPI", "PostgreSQL"],
        soft_skills=[],  # empty optional section must be omitted
        work_experience=[
            PdfExperienceEntryInput(
                header="Acme Corp — Backend Engineer (2022 - 2025)",
                bullets=["Architected idempotent REST endpoints serving internal tools"],
            )
        ],
        internships=[],  # empty optional section must be omitted
        projects=[
            PdfProjectInput(
                title="Telemetry Gateway",
                description="Built asynchronous ingestion pipeline.",
                technologies=["Python", "FastAPI"],
            )
        ],
        education="B.S. in Computer Science (2021)",
        certifications=None,  # empty optional section must be omitted
        additional_sections=[],
    )

    pdf_bytes = generate_tailored_resume_pdf(draft)
    assert isinstance(pdf_bytes, bytes)
    assert len(pdf_bytes) > 500
    assert pdf_bytes.startswith(b"%PDF-")

    page_count, extracted = _extract_text_from_pdf_bytes(pdf_bytes)
    assert page_count == 1
    assert "Alex Mercer" in extracted
    assert "alex@example.com" in extracted
    assert "Edited backend engineer summary aligned with distributed APIs." in extracted
    assert "Python, FastAPI, PostgreSQL" in extracted
    assert "Architected idempotent REST endpoints serving internal tools" in extracted
    assert "Telemetry Gateway" in extracted
    assert "Built asynchronous ingestion pipeline." in extracted
    assert "B.S. in Computer Science (2021)" in extracted

    # Empty optional sections must not render headings.
    assert "SOFT SKILLS" not in extracted
    assert "INTERNSHIPS" not in extracted
    assert "CERTIFICATIONS" not in extracted


def test_pdf_generator_handles_special_characters_safely() -> None:
    """Verify XML-sensitive and special punctuation characters render cleanly without errors."""
    draft = TailoredResumePdfExportRequest(
        summary="C++ & C# systems developer (< 10ms latency > 99.9% uptime) — <script>safe</script>.",
        technical_skills=["C++", "C#", "CI/CD & Docker"],
        work_experience=[
            PdfExperienceEntryInput(
                header="R&D Team @ Beta Labs",
                bullets=["Reduced p99 latency < 15ms & improved reliability by 2x"],
            )
        ],
        projects=[
            PdfProjectInput(
                title="Parser & Lexer <v2>",
                description="Handles JSON & XML edge cases safely.",
                technologies=["C++"],
            )
        ],
        education="M.S. Engineering & Applied Science",
        additional_sections=[
            PdfAdditionalSectionInput(
                heading="Achievements",
                content="• Top 5% finalist in Systems & Algorithms contest",
            )
        ],
    )

    pdf_bytes = generate_tailored_resume_pdf(draft)
    assert pdf_bytes.startswith(b"%PDF-")

    _, extracted = _extract_text_from_pdf_bytes(pdf_bytes)
    assert "C++ & C# systems developer" in extracted
    assert "<script>safe</script>" in extracted
    assert "CI/CD & Docker" in extracted
    assert "Parser & Lexer <v2>" in extracted
    assert "ACHIEVEMENTS" in extracted
    assert "Top 5% finalist in Systems & Algorithms contest" in extracted


def test_pdf_generator_supports_multipage_resumes_cleanly() -> None:
    """Verify multi-page content spans multiple pages cleanly with page numbers."""
    long_experience = [
        PdfExperienceEntryInput(
            header=f"Company {idx} — Senior Engineer (202{idx % 5} - Present)",
            bullets=[
                f"Delivered scalable backend service module {idx}.{b} with comprehensive automated test coverage and observability."
                for b in range(1, 6)
            ],
        )
        for idx in range(1, 10)
    ]
    draft = TailoredResumePdfExportRequest(
        candidate_name="Jordan Taylor",
        contact_info=["jordan@example.com"],
        summary="Experienced systems engineer focused on reliability and maintainability.",
        technical_skills=["Python", "FastAPI", "PostgreSQL", "Docker", "Kubernetes"],
        work_experience=long_experience,
        education="B.S. Computer Science",
    )

    pdf_bytes = generate_tailored_resume_pdf(draft)
    page_count, extracted = _extract_text_from_pdf_bytes(pdf_bytes)

    assert page_count >= 2
    assert "Page 1 of" in extracted
    assert f"Page {page_count} of {page_count}" in extracted
    assert "Company 1" in extracted
    assert "Company 9" in extracted


def test_export_pdf_endpoint_uses_edited_draft_and_leaves_original_pdf_untouched(
    pdf_export_client: tuple[TestClient, Path],
) -> None:
    """Verify API uses current edited draft, returns valid PDF headers, and never mutates stored PDF."""
    client, tmp_path = pdf_export_client

    original_text = (
        "Pat Lee\n"
        "pat.lee@example.com | +1-555-0199\n\n"
        "Professional Summary\n"
        "Original summary from uploaded file.\n\n"
        "Technical Skills\n"
        "Java, Spring\n\n"
        "Work Experience\n"
        "Legacy Corp — Developer (2019 - 2022)\n"
        "• Original unedited bullet\n\n"
        "Education\n"
        "B.S. Mathematics\n"
    )
    resume_id = _upload_sample_resume(client, original_text)

    stored_path = tmp_path / f"{resume_id}.pdf"
    assert stored_path.is_file()
    before_bytes = stored_path.read_bytes()
    before_hash = hashlib.sha256(before_bytes).hexdigest()

    edited_payload = {
        "summary": "User-edited summary focused on FastAPI microservices.",
        "technical_skills": ["Python", "FastAPI", "PostgreSQL"],
        "soft_skills": ["Collaboration"],
        "work_experience": [
            {
                "header": "Modern Corp — Lead API Engineer (2023 - Present)",
                "bullets": ["Edited production bullet describing API refactoring"],
            }
        ],
        "internships": [],
        "projects": [
            {
                "title": "Edited Project Alpha",
                "description": "Implemented zero-downtime schema migrations.",
                "technologies": ["PostgreSQL"],
            }
        ],
        "education": "B.S. Mathematics (Honors)",
        "certifications": None,
    }

    response = client.post(
        f"/api/v1/resumes/{resume_id}/export-pdf",
        json=edited_payload,
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/pdf")
    assert response.headers["content-disposition"] == 'attachment; filename="tailored_resume.pdf"'
    assert response.content.startswith(b"%PDF-")

    _, extracted = _extract_text_from_pdf_bytes(response.content)
    # Candidate header from uploaded resume is preserved when not overridden.
    assert "Pat Lee" in extracted
    assert "pat.lee@example.com" in extracted
    # Current edited sections appear.
    assert "User-edited summary focused on FastAPI microservices." in extracted
    assert "Python, FastAPI, PostgreSQL" in extracted
    assert "Collaboration" in extracted
    assert "Edited production bullet describing API refactoring" in extracted
    assert "Edited Project Alpha" in extracted
    assert "B.S. Mathematics (Honors)" in extracted

    # Original unedited body content that user replaced/removed must NOT overwrite edited draft.
    assert "Original summary from uploaded file." not in extracted
    assert "Original unedited bullet" not in extracted
    assert "Java, Spring" not in extracted
    assert "CERTIFICATIONS" not in extracted

    # Original uploaded PDF on disk must remain byte-for-byte identical.
    after_bytes = stored_path.read_bytes()
    assert hashlib.sha256(after_bytes).hexdigest() == before_hash
    assert after_bytes == before_bytes


def test_export_pdf_endpoint_rejects_malformed_empty_and_invalid_ids(
    pdf_export_client: tuple[TestClient, Path],
) -> None:
    """Verify strict payload validation, empty draft rejection, and 404/422 resume ID checks."""
    client, _ = pdf_export_client

    # Invalid UUID
    invalid_id_res = client.post(
        "/api/v1/resumes/not-a-valid-uuid/export-pdf",
        json={"summary": "Valid summary"},
    )
    assert invalid_id_res.status_code == 422

    # Missing resume UUID
    missing_id_res = client.post(
        f"/api/v1/resumes/{uuid.uuid4()}/export-pdf",
        json={"summary": "Valid summary"},
    )
    assert missing_id_res.status_code == 404

    resume_id = _upload_sample_resume(client, "Technical Skills\nPython\nEducation\nB.S. CS")

    # Malformed payload: unexpected field + wrong type inside list
    malformed_res = client.post(
        f"/api/v1/resumes/{resume_id}/export-pdf",
        json={
            "summary": "Valid summary",
            "technical_skills": [12345],
            "file_path": "/etc/passwd",
        },
    )
    assert malformed_res.status_code == 422

    # Malformed nested experience object
    malformed_nested = client.post(
        f"/api/v1/resumes/{resume_id}/export-pdf",
        json={
            "work_experience": ["not-an-object"],
        },
    )
    assert malformed_nested.status_code == 422

    # Completely empty draft
    empty_res = client.post(
        f"/api/v1/resumes/{resume_id}/export-pdf",
        json={
            "summary": "   ",
            "technical_skills": ["   "],
            "soft_skills": [],
            "work_experience": [],
            "internships": [],
            "projects": [],
            "education": None,
            "certifications": "",
        },
    )
    assert empty_res.status_code == 422

    # Oversized summary (> MAX_SUMMARY_LENGTH)
    oversized_res = client.post(
        f"/api/v1/resumes/{resume_id}/export-pdf",
        json={
            "summary": "A" * 5001,
        },
    )
    assert oversized_res.status_code == 422


def test_regression_multiline_experience_prose_and_long_header_export_cleanly(
    pdf_export_client: tuple[TestClient, Path],
) -> None:
    """Regression test for 'String should have at most 300 characters' on experience headers."""
    client, _ = pdf_export_client

    resume_text = (
        "Alex Rivera\n"
        "alex.rivera@example.com\n\n"
        "Professional Summary\n"
        "Backend engineer focused on distributed APIs.\n\n"
        "Technical Skills\n"
        "Python, FastAPI, PostgreSQL\n\n"
        "Work Experience\n"
        "Senior Backend Engineer - CloudScale Inc.\n"
        "Senior Backend Engineer - CloudScale Inc.\n"
        "San Francisco, CA (2021 - 2025)\n"
        "Led the architecture and migration of core microservices from legacy monoliths.\n"
        "Designed asynchronous worker queues and caching across regional clusters.\n"
        "Collaborated closely with frontend and DevOps teams to improve CI/CD pipelines.\n"
        "• Built Python telemetry pipelines\n\n"
        "Education\n"
        "B.S. Computer Science (2020)\n"
    )
    resume_id = _upload_sample_resume(client, resume_text)

    tailor_res = client.post(
        f"/api/v1/resumes/{resume_id}/tailor",
        json={"job_description_text": "Required Skills: Python, FastAPI"},
    )
    assert tailor_res.status_code == 200
    tailored = tailor_res.json()["data"]

    work_entries = [
        {
            "header": entry["header"] or "",
            "bullets": [b["tailored_text"] for b in entry["bullets"]],
        }
        for entry in tailored["experience_entries"]
        if entry["source_section"] == "work_experience"
    ]
    assert len(work_entries) == 1
    # Duplicate header line must not repeat, and prose lines must be preserved as bullets.
    assert work_entries[0]["header"] == (
        "Senior Backend Engineer - CloudScale Inc. | San Francisco, CA (2021 - 2025)"
    )
    assert any(
        "Led the architecture and migration of core microservices" in bullet
        for bullet in work_entries[0]["bullets"]
    )
    assert any(
        "Built Python telemetry pipelines" in bullet
        for bullet in work_entries[0]["bullets"]
    )

    # Also test a legitimate > 300 char multi-part combined header (~420 chars) plus edited sections.
    long_valid_header = (
        "Senior Staff Backend Platform Engineer & Distributed Systems Architect | "
        "CloudScale Enterprise Infrastructure Group — Core Payments & Reliability Division | "
        "CloudScale Enterprise Infrastructure Group — Core Payments & Reliability Division | "
        "San Francisco, California & Remote (US-West Region) | January 2021 - Present | "
        "Leading API Gateway, Observability & Multi-Region Resilience Platform"
    )
    assert len(long_valid_header) > 300

    export_payload = {
        "summary": "Edited summary highlighting FastAPI and distributed reliability.",
        "technical_skills": ["Python", "FastAPI", "PostgreSQL", "Redis"],
        "soft_skills": [],
        "work_experience": [
            {
                "header": long_valid_header,
                "bullets": work_entries[0]["bullets"],
            }
        ],
        "internships": [],
        "projects": [
            {
                "title": "Edited Gateway Project",
                "description": "Implemented request hedging and graceful degradation.",
                "technologies": ["Python", "FastAPI"],
            }
        ],
        "education": tailored["education"]["tailored_content"],
        "certifications": None,
    }

    export_res = client.post(
        f"/api/v1/resumes/{resume_id}/export-pdf",
        json=export_payload,
    )
    assert export_res.status_code == 200
    assert export_res.content.startswith(b"%PDF-")

    _, extracted = _extract_text_from_pdf_bytes(export_res.content)
    normalized_extracted = " ".join(extracted.split())
    assert "Edited summary highlighting FastAPI and distributed reliability." in normalized_extracted
    assert "Python, FastAPI, PostgreSQL, Redis" in normalized_extracted
    assert "Senior Staff Backend Platform Engineer" in normalized_extracted
    assert "Leading API Gateway, Observability & Multi-Region Resilience Platform" in normalized_extracted
    # Deduplicated combined header appears once, not duplicated.
    assert normalized_extracted.count("Core Payments & Reliability Division") == 1
    assert "Led the architecture and migration of core microservices" in normalized_extracted
    assert "Edited Gateway Project" in normalized_extracted

    # Genuine oversized header (> 1000 chars) must still be rejected with exact field location.
    too_long_res = client.post(
        f"/api/v1/resumes/{resume_id}/export-pdf",
        json={
            "work_experience": [
                {
                    "header": "H" * 1001,
                    "bullets": ["Valid bullet"],
                }
            ]
        },
    )
    assert too_long_res.status_code == 422
    detail = too_long_res.json()["detail"]
    assert detail[0]["loc"] == ["body", "work_experience", 0, "header"]

