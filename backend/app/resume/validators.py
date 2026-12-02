"""Secure validation and chunked storage helpers for PDF resume uploads."""

import logging
import re
import uuid
from pathlib import Path, PurePosixPath

import pymupdf
from fastapi import UploadFile, status

from app.core.config import settings
from app.resume.schemas import ResumeValidationResult, UploadedResumeData

logger = logging.getLogger(__name__)

PDF_MAGIC_SIGNATURE = b"%PDF-"
UPLOAD_CHUNK_SIZE = 64 * 1024  # 64 KB chunks
_UNSAFE_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class ResumeUploadError(Exception):
    """Domain error carrying a safe HTTP status code and client-facing message."""

    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


def sanitize_filename(raw_filename: str | None) -> tuple[str, str]:
    """Validate and sanitize a client-supplied filename without trusting path segments.

    Returns:
        Tuple of ``(sanitized_filename, normalized_lowercase_extension)``.
    """
    if not raw_filename or not raw_filename.strip():
        raise ResumeUploadError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Filename is required.",
        )

    # Strip any Windows or POSIX directory components to prevent path traversal.
    leaf_name = PurePosixPath(raw_filename.replace("\\", "/")).name.strip()
    if not leaf_name or leaf_name in {".", ".."} or "\x00" in leaf_name:
        raise ResumeUploadError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Invalid filename.",
        )

    cleaned_name = _UNSAFE_FILENAME_CHARS.sub("_", leaf_name).lstrip(". ")
    if not cleaned_name:
        raise ResumeUploadError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Invalid filename.",
        )

    extension = Path(cleaned_name).suffix.lower()
    stem = Path(cleaned_name).stem.strip()
    if not stem or not extension:
        raise ResumeUploadError(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            "Unsupported file type. Only PDF files (.pdf) are allowed.",
        )

    return cleaned_name, extension


def validate_file_extension(
    extension: str,
    allowed_extensions: list[str] | None = None,
) -> None:
    """Ensure the file extension is explicitly permitted."""
    allowed = allowed_extensions or settings.ALLOWED_FILE_EXTENSIONS
    if extension.lower() not in allowed:
        raise ResumeUploadError(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            "Unsupported file type. Only PDF files (.pdf) are allowed.",
        )


def validate_pdf_magic_signature(header: bytes) -> None:
    """Verify the payload begins with the standard ``%PDF-`` magic signature."""
    if not header.startswith(PDF_MAGIC_SIGNATURE):
        raise ResumeUploadError(
            status.HTTP_400_BAD_REQUEST,
            "Invalid PDF file signature.",
        )


def validate_pdf_document(file_path: Path) -> None:
    """Verify with PyMuPDF that the file is a readable, non-password-locked PDF."""
    try:
        with pymupdf.open(file_path) as document:
            if not document.is_pdf:
                raise ResumeUploadError(
                    status.HTTP_400_BAD_REQUEST,
                    "Uploaded file is not a valid PDF document.",
                )

            if document.needs_pass:
                raise ResumeUploadError(
                    status.HTTP_400_BAD_REQUEST,
                    "Encrypted or password-protected PDF files cannot be processed.",
                )

            if document.page_count < 1:
                raise ResumeUploadError(
                    status.HTTP_400_BAD_REQUEST,
                    "PDF document contains no readable pages.",
                )

            # Force PyMuPDF to resolve the first page tree to catch corrupted payloads.
            document.load_page(0)
    except ResumeUploadError:
        raise
    except Exception as exc:
        logger.warning("Rejected invalid PDF upload during PyMuPDF inspection.")
        raise ResumeUploadError(
            status.HTTP_400_BAD_REQUEST,
            "Malformed or corrupted PDF document.",
        ) from exc


async def validate_and_store_resume(
    file: UploadFile,
    upload_dir: Path | None = None,
    max_upload_size: int | None = None,
    allowed_extensions: list[str] | None = None,
) -> UploadedResumeData:
    """Validate an uploaded PDF resume and write it safely in chunks using a UUID name.

    Removes any partially written file if validation or writing fails.
    """
    sanitized_name, extension = sanitize_filename(file.filename)
    validate_file_extension(extension, allowed_extensions=allowed_extensions)

    size_limit = (
        max_upload_size if max_upload_size is not None else settings.MAX_UPLOAD_SIZE
    )
    target_dir = (upload_dir or settings.upload_path).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)

    resume_id = str(uuid.uuid4())
    target_path = (target_dir / f"{resume_id}{extension}").resolve()
    if target_path.parent != target_dir:
        raise ResumeUploadError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Invalid upload destination.",
        )

    total_bytes = 0
    header_buffer = bytearray()
    header_checked = False

    try:
        with target_path.open("wb") as out_file:
            while True:
                chunk = await file.read(UPLOAD_CHUNK_SIZE)
                if not chunk:
                    break

                total_bytes += len(chunk)
                if total_bytes > size_limit:
                    raise ResumeUploadError(
                        status.HTTP_413_CONTENT_TOO_LARGE,
                        f"File exceeds the maximum allowed size of {size_limit} bytes.",
                    )

                if not header_checked:
                    header_buffer.extend(chunk[: len(PDF_MAGIC_SIGNATURE)])
                    if len(header_buffer) >= len(PDF_MAGIC_SIGNATURE):
                        validate_pdf_magic_signature(bytes(header_buffer))
                        header_checked = True

                out_file.write(chunk)

        if total_bytes == 0:
            raise ResumeUploadError(
                status.HTTP_400_BAD_REQUEST,
                "Uploaded file is empty.",
            )

        if not header_checked:
            validate_pdf_magic_signature(bytes(header_buffer))

        validate_pdf_document(target_path)

        return UploadedResumeData(
            resume_id=resume_id,
            filename=sanitized_name,
            file_size=total_bytes,
            content_type="application/pdf",
            status="uploaded",
        )
    except ResumeUploadError:
        target_path.unlink(missing_ok=True)
        raise
    except Exception as exc:
        target_path.unlink(missing_ok=True)
        logger.exception("Unexpected error while storing uploaded resume.")
        raise ResumeUploadError(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "An unexpected error occurred while processing the uploaded resume.",
        ) from exc


async def validate_resume_upload(file: UploadFile) -> ResumeValidationResult:
    """Validate basic upload metadata without persisting the file."""
    sanitized_name, extension = sanitize_filename(file.filename)
    validate_file_extension(extension)
    return ResumeValidationResult(
        is_valid=True,
        filename=sanitized_name,
        file_extension=extension,
        file_size_bytes=file.size or 0,
        message="Metadata validation passed.",
    )
