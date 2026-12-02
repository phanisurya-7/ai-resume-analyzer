import io
import uuid
from pathlib import Path

import pymupdf
import pytest
from fastapi import UploadFile
from fastapi.testclient import TestClient

from app.api.v1.endpoints.resumes import get_upload_dir
from app.core.config import settings
from app.main import app
from app.resume.registry import resume_registry
from app.resume.validators import ResumeUploadError, validate_and_store_resume


def _build_synthetic_pdf(text: str = "Synthetic Test Resume") -> bytes:
    """Create a valid single-page synthetic PDF in memory for testing."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _build_encrypted_pdf() -> bytes:
    """Create a password-protected synthetic PDF in memory for testing."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Protected Document")
    pdf_bytes = doc.tobytes(
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        user_pw="secret-user",
        owner_pw="secret-owner",
    )
    doc.close()
    return pdf_bytes


@pytest.fixture
def upload_client(tmp_path: Path):
    """Provide a TestClient configured with an isolated temporary upload directory."""
    resume_registry.clear()
    app.dependency_overrides[get_upload_dir] = lambda: tmp_path
    with TestClient(app) as client:
        yield client, tmp_path
    app.dependency_overrides.clear()
    resume_registry.clear()


def test_valid_pdf_upload_success(upload_client) -> None:
    """Verify valid PDF upload succeeds and returns expected response structure."""
    client, tmp_path = upload_client
    pdf_bytes = _build_synthetic_pdf()

    response = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("my_resume.pdf", pdf_bytes, "application/pdf")},
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["success"] is True
    assert payload["message"] == "Resume uploaded successfully"

    data = payload["data"]
    assert set(data.keys()) == {
        "resume_id",
        "filename",
        "file_size",
        "content_type",
        "status",
    }
    uuid.UUID(data["resume_id"])
    assert data["filename"] == "my_resume.pdf"
    assert data["file_size"] == len(pdf_bytes)
    assert data["content_type"] == "application/pdf"
    assert data["status"] == "uploaded"

    stored_files = list(tmp_path.iterdir())
    assert len(stored_files) == 1
    assert stored_files[0].name == f"{data['resume_id']}.pdf"
    assert stored_files[0].read_bytes() == pdf_bytes


def test_empty_file_rejection(upload_client) -> None:
    """Verify 0-byte PDF upload is rejected with 400 and leaves no file on disk."""
    client, tmp_path = upload_client

    response = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )

    assert response.status_code == 400
    assert "empty" in response.json()["detail"].lower()
    assert list(tmp_path.iterdir()) == []


def test_invalid_extension_rejection(upload_client) -> None:
    """Verify non-PDF extension is rejected with 415 even with PDF content/MIME."""
    client, tmp_path = upload_client
    pdf_bytes = _build_synthetic_pdf()

    response = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("resume.txt", pdf_bytes, "application/pdf")},
    )

    assert response.status_code == 415
    assert list(tmp_path.iterdir()) == []


def test_incorrect_pdf_signature_rejection(upload_client) -> None:
    """Verify a .pdf file lacking %PDF- magic bytes is rejected with 400."""
    client, tmp_path = upload_client

    response = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("fake.pdf", b"NOT_A_PDF_HEADER_DATA", "application/pdf")},
    )

    assert response.status_code == 400
    assert "signature" in response.json()["detail"].lower()
    assert list(tmp_path.iterdir()) == []


def test_oversized_file_rejection(upload_client, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify files larger than MAX_UPLOAD_SIZE are rejected with 413 and cleaned up."""
    client, tmp_path = upload_client
    pdf_bytes = _build_synthetic_pdf()
    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE", 128)

    assert len(pdf_bytes) > 128
    response = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("large.pdf", pdf_bytes, "application/pdf")},
    )

    assert response.status_code == 413
    assert list(tmp_path.iterdir()) == []


def test_corrupted_pdf_rejection(upload_client) -> None:
    """Verify a file with %PDF- header but corrupted body is rejected with 400."""
    client, tmp_path = upload_client
    corrupted_bytes = b"%PDF-1.4\n1 0 obj\n<< /Broken true >>\ngarbage_data"

    response = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("corrupted.pdf", corrupted_bytes, "application/pdf")},
    )

    assert response.status_code == 400
    assert list(tmp_path.iterdir()) == []


def test_encrypted_pdf_rejection(upload_client) -> None:
    """Verify password-protected PDF files are rejected with 400."""
    client, tmp_path = upload_client
    encrypted_bytes = _build_encrypted_pdf()

    response = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("locked.pdf", encrypted_bytes, "application/pdf")},
    )

    assert response.status_code == 400
    assert "encrypted" in response.json()["detail"].lower()
    assert list(tmp_path.iterdir()) == []


def test_unique_filenames_for_repeated_uploads(upload_client) -> None:
    """Verify repeated uploads with the same filename produce distinct UUID files."""
    client, tmp_path = upload_client
    pdf_bytes = _build_synthetic_pdf()

    first = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("candidate_resume.pdf", pdf_bytes, "application/pdf")},
    )
    second = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("candidate_resume.pdf", pdf_bytes, "application/pdf")},
    )

    assert first.status_code == 201
    assert second.status_code == 201

    first_id = first.json()["data"]["resume_id"]
    second_id = second.json()["data"]["resume_id"]
    assert first_id != second_id
    assert first.json()["data"]["filename"] == "candidate_resume.pdf"
    assert second.json()["data"]["filename"] == "candidate_resume.pdf"

    stored_names = {p.name for p in tmp_path.iterdir()}
    assert stored_names == {f"{first_id}.pdf", f"{second_id}.pdf"}


def test_path_traversal_filename_sanitized(upload_client) -> None:
    """Verify traversal segments are stripped and never used as storage paths."""
    client, tmp_path = upload_client
    pdf_bytes = _build_synthetic_pdf()

    response = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("../../etc/passwd_resume.pdf", pdf_bytes, "application/pdf")},
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["filename"] == "passwd_resume.pdf"
    stored_files = list(tmp_path.iterdir())
    assert len(stored_files) == 1
    assert stored_files[0].parent == tmp_path


def test_missing_file_returns_422(upload_client) -> None:
    """Verify missing multipart file field returns 422."""
    client, _ = upload_client
    response = client.post("/api/v1/resumes/upload")
    assert response.status_code == 422


@pytest.mark.anyio
async def test_cleanup_of_incomplete_upload(tmp_path: Path) -> None:
    """Verify partially written upload files are deleted if streaming fails mid-way."""

    class FailingUploadFile(UploadFile):
        def __init__(self) -> None:
            super().__init__(file=io.BytesIO(b""), filename="partial.pdf")
            self._calls = 0

        async def read(self, size: int = -1) -> bytes:
            self._calls += 1
            if self._calls == 1:
                return b"%PDF-1.4\npartial"
            raise OSError("Simulated stream interruption")

    failing_file = FailingUploadFile()
    with pytest.raises(ResumeUploadError) as exc_info:
        await validate_and_store_resume(file=failing_file, upload_dir=tmp_path)

    assert exc_info.value.status_code == 500
    assert list(tmp_path.iterdir()) == []
