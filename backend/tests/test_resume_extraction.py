import uuid
from pathlib import Path
from unittest.mock import MagicMock

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.api.v1.endpoints.resumes import get_upload_dir
from app.main import app
from app.resume.pdf_extractor import (
    PDFExtractionError,
    extract_text_from_pdf,
    normalize_extracted_text,
)
from app.resume.registry import ResumeMetadataRecord, resume_registry


def _create_synthetic_pdf(pages: list[str], output_path: Path | None = None) -> bytes:
    """Generate a synthetic PDF with one page per string in ``pages``."""
    doc = pymupdf.open()
    for content in pages:
        page = doc.new_page()
        if content:
            page.insert_text((72, 72), content)
    pdf_bytes = doc.tobytes()
    doc.close()
    if output_path is not None:
        output_path.write_bytes(pdf_bytes)
    return pdf_bytes


def _create_image_only_pdf(output_path: Path | None = None) -> bytes:
    """Generate a synthetic PDF containing only a raster image and no text."""
    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 100, 100), False)
    pixmap.clear_with(240)

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(pymupdf.Rect(50, 50, 150, 150), pixmap=pixmap)
    pdf_bytes = doc.tobytes()
    doc.close()

    if output_path is not None:
        output_path.write_bytes(pdf_bytes)
    return pdf_bytes


@pytest.fixture
def extraction_client(tmp_path: Path):
    """Provide a TestClient with an isolated upload directory and clean registry."""
    resume_registry.clear()
    app.dependency_overrides[get_upload_dir] = lambda: tmp_path
    with TestClient(app) as client:
        yield client, tmp_path
    app.dependency_overrides.clear()
    resume_registry.clear()


def test_single_page_pdf_extraction(tmp_path: Path) -> None:
    """Verify single-page synthetic PDF extraction preserves contact and skill details."""
    pdf_path = tmp_path / "single.pdf"
    _create_synthetic_pdf(
        [
            "Alex Morgan\n"
            "alex.morgan@example.com | +1 (555) 234-5678\n\n"
            "EXPERIENCE\n"
            "Backend Engineer (Jan 2022 - Present)\n"
            "• Built FastAPI services with Python 3.13 & PostgreSQL\n"
            "• Improved CI/CD test reliability across C++ and TypeScript modules"
        ],
        output_path=pdf_path,
    )

    result = extract_text_from_pdf(pdf_path, filename="alex_resume.pdf")

    assert result.filename == "alex_resume.pdf"
    assert result.metadata.page_count == 1
    assert result.metadata.character_count == len(result.raw_text)
    assert "Alex Morgan" in result.raw_text
    assert "alex.morgan@example.com" in result.raw_text
    assert "+1 (555) 234-5678" in result.raw_text
    assert "Jan 2022 - Present" in result.raw_text
    assert "FastAPI" in result.raw_text
    assert "C++" in result.raw_text
    assert "• Built FastAPI services" in result.raw_text


def test_multi_page_pdf_extraction(tmp_path: Path) -> None:
    """Verify multi-page PDFs extract text from every page in order."""
    pdf_path = tmp_path / "multi.pdf"
    _create_synthetic_pdf(
        [
            "Page One Header\nSUMMARY\nExperienced systems developer.",
            "Page Two Header\nPROJECTS\nBuilt distributed task queue.",
            "Page Three Header\nEDUCATION\nB.S. in Computer Science (2019)",
        ],
        output_path=pdf_path,
    )

    result = extract_text_from_pdf(pdf_path)

    assert result.metadata.page_count == 3
    assert "Page One Header" in result.raw_text
    assert "Page Two Header" in result.raw_text
    assert "Page Three Header" in result.raw_text
    assert (
        result.raw_text.index("Page One Header")
        < result.raw_text.index("Page Two Header")
        < result.raw_text.index("Page Three Header")
    )


def test_text_normalization_preserves_meaningful_structure() -> None:
    """Verify whitespace normalization keeps headings, bullets, and contact data intact."""
    raw = (
        "\r\n   SUMMARY   \r\n\r\n\r\n"
        "Senior   Python   Developer   (2020\u00a0-\u00a02025)\r\n"
        "   •   Designed   REST   APIs   in   FastAPI\r\n"
        "   -   Maintained   Node.js   &   C#   services\r\n\r\n\r\n\r\n"
        "Contact:   dev@example.org   |   +44 20 7946 0958   \r\n\r\n"
    )

    normalized = normalize_extracted_text(raw)

    assert normalized == (
        "SUMMARY\n\n"
        "Senior Python Developer (2020 - 2025)\n"
        "• Designed REST APIs in FastAPI\n"
        "- Maintained Node.js & C# services\n\n"
        "Contact: dev@example.org | +44 20 7946 0958"
    )


def test_empty_pdf_raises_extraction_error(tmp_path: Path) -> None:
    """Verify a blank-page PDF with no extractable text raises 422."""
    pdf_path = tmp_path / "empty_page.pdf"
    _create_synthetic_pdf([""], output_path=pdf_path)

    with pytest.raises(PDFExtractionError) as exc_info:
        extract_text_from_pdf(pdf_path)

    assert exc_info.value.status_code == 422
    assert "no extractable text" in exc_info.value.detail.lower()


def test_image_only_pdf_raises_extraction_error(tmp_path: Path) -> None:
    """Verify an image-only PDF raises 422 without returning an empty string."""
    pdf_path = tmp_path / "scanned.pdf"
    _create_image_only_pdf(output_path=pdf_path)

    with pytest.raises(PDFExtractionError) as exc_info:
        extract_text_from_pdf(pdf_path)

    assert exc_info.value.status_code == 422
    assert "image-only" in exc_info.value.detail.lower()


def test_corrupted_pdf_raises_extraction_error(tmp_path: Path) -> None:
    """Verify corrupted PDF bytes raise 400 without exposing internal paths."""
    corrupted_path = tmp_path / "corrupted.pdf"
    corrupted_path.write_bytes(b"%PDF-1.4\n1 0 obj\n<< /Invalid >>\ncorrupted")

    with pytest.raises(PDFExtractionError) as exc_info:
        extract_text_from_pdf(corrupted_path)

    assert exc_info.value.status_code == 400
    assert str(tmp_path) not in exc_info.value.detail


def test_pdf_document_resource_cleanup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify pymupdf document.close() is always called on success and on failure."""
    pdf_path = tmp_path / "cleanup.pdf"
    _create_synthetic_pdf(["Cleanup Verification"], output_path=pdf_path)

    real_open = pymupdf.open
    closed_flags: list[bool] = []

    class TrackedDocument:
        def __init__(self, inner: pymupdf.Document) -> None:
            self._inner = inner

        def __getattr__(self, item: str):
            return getattr(self._inner, item)

        def close(self) -> None:
            closed_flags.append(True)
            self._inner.close()

    def tracked_open(*args, **kwargs):
        return TrackedDocument(real_open(*args, **kwargs))

    monkeypatch.setattr(pymupdf, "open", tracked_open)
    result = extract_text_from_pdf(pdf_path)
    assert "Cleanup Verification" in result.raw_text
    assert closed_flags == [True]

    # Now simulate an error during load_page and ensure close() still runs.
    failing_doc = MagicMock()
    failing_doc.is_pdf = True
    failing_doc.needs_pass = False
    failing_doc.page_count = 1
    failing_doc.load_page.side_effect = RuntimeError("Simulated page read failure")

    monkeypatch.setattr(pymupdf, "open", lambda *args, **kwargs: failing_doc)
    with pytest.raises(PDFExtractionError):
        extract_text_from_pdf(pdf_path)
    failing_doc.close.assert_called_once()


def test_missing_resume_id_returns_404(extraction_client) -> None:
    """Verify extracting a non-existent resume UUID returns 404."""
    client, _ = extraction_client
    missing_id = str(uuid.uuid4())

    response = client.post(f"/api/v1/resumes/{missing_id}/extract")

    assert response.status_code == 404
    assert response.json()["detail"] == "Resume not found."


def test_invalid_extraction_request_returns_422(extraction_client) -> None:
    """Verify malformed non-UUID resume_id requests are rejected with 422."""
    client, _ = extraction_client

    response = client.post("/api/v1/resumes/not-a-valid-uuid/extract")

    assert response.status_code == 422


def test_successful_extraction_api_response(extraction_client) -> None:
    """Verify uploading a synthetic multi-page PDF and calling extract returns real text."""
    client, _ = extraction_client
    pdf_bytes = _create_synthetic_pdf(
        [
            "Jordan Lee\njordan@example.com\n\nSKILLS\nPython, FastAPI, React",
            "EXPERIENCE\n• Led backend API architecture (2021 - 2025)",
        ]
    )

    upload_response = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("jordan_resume.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_response.status_code == 201
    resume_id = upload_response.json()["data"]["resume_id"]

    extract_response = client.post(f"/api/v1/resumes/{resume_id}/extract")
    assert extract_response.status_code == 200

    payload = extract_response.json()
    assert payload["success"] is True
    assert payload["message"] == "Resume text extracted successfully"

    data = payload["data"]
    assert set(data.keys()) == {
        "resume_id",
        "filename",
        "page_count",
        "character_count",
        "extracted_text",
    }
    assert data["resume_id"] == resume_id
    assert data["filename"] == "jordan_resume.pdf"
    assert data["page_count"] == 2
    assert data["character_count"] == len(data["extracted_text"])
    assert "Jordan Lee" in data["extracted_text"]
    assert "Python, FastAPI, React" in data["extracted_text"]
    assert "• Led backend API architecture" in data["extracted_text"]


def test_image_only_upload_then_extract_returns_422(extraction_client) -> None:
    """Verify an uploaded image-only PDF returns 422 when extraction is requested."""
    client, tmp_path = extraction_client
    image_pdf_bytes = _create_image_only_pdf()

    upload_response = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("scanned_resume.pdf", image_pdf_bytes, "application/pdf")},
    )
    assert upload_response.status_code == 201
    resume_id = upload_response.json()["data"]["resume_id"]

    extract_response = client.post(f"/api/v1/resumes/{resume_id}/extract")
    assert extract_response.status_code == 422
    assert "image-only" in extract_response.json()["detail"].lower()
    assert str(tmp_path) not in extract_response.json()["detail"]


def test_extract_corrupted_stored_file_returns_400(extraction_client) -> None:
    """Verify extraction returns 400 cleanly if stored file becomes corrupted."""
    client, tmp_path = extraction_client
    resume_id = str(uuid.uuid4())
    stored_filename = f"{resume_id}.pdf"
    (tmp_path / stored_filename).write_bytes(b"%PDF-1.4\ncorrupted")

    resume_registry.register(
        ResumeMetadataRecord(
            resume_id=resume_id,
            filename="broken.pdf",
            stored_filename=stored_filename,
            file_size=18,
        )
    )

    response = client.post(f"/api/v1/resumes/{resume_id}/extract")
    assert response.status_code == 400
    assert str(tmp_path) not in response.json()["detail"]
