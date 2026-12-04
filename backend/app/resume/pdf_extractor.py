"""PDF resume text extraction and normalization using PyMuPDF."""

import logging
import re
from pathlib import Path

import pymupdf
from fastapi import status

from app.core.config import settings
from app.resume.schemas import ExtractedResumeMetadata, ResumeExtractionResult

logger = logging.getLogger(__name__)

_HORIZONTAL_WHITESPACE = re.compile(r"[ \t\f\v]+")
_BULLET_PREFIX = re.compile(r"^[•●▪◦‣∙·]+\s*")
_DASH_BULLET_PREFIX = re.compile(r"^[-*]\s+")


class PDFExtractionError(Exception):
    """Domain error raised when PDF text extraction fails safely."""

    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


def normalize_extracted_text(raw_text: str) -> str:
    """Normalize PDF-extracted text while preserving readable structure.

    - Normalizes line endings and collapses excessive horizontal whitespace.
    - Removes redundant blank lines while keeping single-blank-line paragraph breaks.
    - Preserves bullet points, section headings, technical terms, emails, phones, and dates.
    """
    if not raw_text:
        return ""

    text = raw_text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")

    normalized_lines: list[str] = []
    previous_blank = False

    for raw_line in text.split("\n"):
        collapsed = _HORIZONTAL_WHITESPACE.sub(" ", raw_line).strip()

        if not collapsed:
            if normalized_lines and not previous_blank:
                normalized_lines.append("")
                previous_blank = True
            continue

        # Normalize leading bullet symbols to a consistent readable spacing.
        if _BULLET_PREFIX.match(collapsed):
            collapsed = _BULLET_PREFIX.sub("• ", collapsed, count=1)
        elif _DASH_BULLET_PREFIX.match(collapsed):
            collapsed = _DASH_BULLET_PREFIX.sub("- ", collapsed, count=1)

        normalized_lines.append(collapsed)
        previous_blank = False

    while normalized_lines and normalized_lines[-1] == "":
        normalized_lines.pop()

    return "\n".join(normalized_lines)


def extract_text_from_pdf(
    file_path: str | Path,
    filename: str | None = None,
    *,
    max_pages: int | None = None,
    max_extracted_chars: int | None = None,
) -> ResumeExtractionResult:
    """Extract normalized plain text and page metadata from a stored PDF resume.

    Args:
        file_path: Path to the stored PDF resume on disk.
        filename: Optional display filename to attach to the extraction result.
        max_pages: Optional override for ``MAX_PDF_PAGES``.
        max_extracted_chars: Optional override for ``MAX_EXTRACTED_TEXT_CHARS``.

    Returns:
        ``ResumeExtractionResult`` containing normalized text and page/character counts.
    """
    target_path = Path(file_path)
    display_name = filename or target_path.name
    page_limit = max_pages if max_pages is not None else settings.MAX_PDF_PAGES
    char_limit = (
        max_extracted_chars
        if max_extracted_chars is not None
        else settings.MAX_EXTRACTED_TEXT_CHARS
    )

    if not target_path.exists() or not target_path.is_file():
        raise PDFExtractionError(
            status.HTTP_404_NOT_FOUND,
            "Resume PDF file could not be found.",
        )

    document = None
    try:
        document = pymupdf.open(target_path)

        if not document.is_pdf:
            raise PDFExtractionError(
                status.HTTP_400_BAD_REQUEST,
                "Stored file is not a valid PDF document.",
            )

        if document.needs_pass:
            raise PDFExtractionError(
                status.HTTP_400_BAD_REQUEST,
                "Encrypted PDF documents cannot be extracted.",
            )

        page_count = document.page_count
        if page_count < 1:
            raise PDFExtractionError(
                status.HTTP_400_BAD_REQUEST,
                "PDF document contains no pages.",
            )
        if page_count > page_limit:
            raise PDFExtractionError(
                status.HTTP_413_CONTENT_TOO_LARGE,
                f"PDF exceeds the maximum allowed limit of {page_limit} pages.",
            )

        page_texts: list[str] = []
        has_images = False
        accumulated_chars = 0

        for page_index in range(page_count):
            page = document.load_page(page_index)
            if not has_images and page.get_images(full=False):
                has_images = True

            raw_page_text = page.get_text("text", sort=True)
            normalized_page = normalize_extracted_text(raw_page_text)
            if normalized_page:
                accumulated_chars += len(normalized_page) + (2 if page_texts else 0)
                if accumulated_chars > char_limit:
                    raise PDFExtractionError(
                        status.HTTP_422_UNPROCESSABLE_CONTENT,
                        f"Extracted resume text exceeds the maximum allowed limit of {char_limit} characters.",
                    )
                page_texts.append(normalized_page)

        combined_text = normalize_extracted_text("\n\n".join(page_texts))
        if not combined_text:
            if has_images:
                raise PDFExtractionError(
                    status.HTTP_422_UNPROCESSABLE_CONTENT,
                    "No extractable text found. The PDF appears to be image-only or scanned.",
                )
            raise PDFExtractionError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "PDF document contains no extractable text.",
            )
        if len(combined_text) > char_limit:
            raise PDFExtractionError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"Extracted resume text exceeds the maximum allowed limit of {char_limit} characters.",
            )

        return ResumeExtractionResult(
            filename=display_name,
            raw_text=combined_text,
            metadata=ExtractedResumeMetadata(
                page_count=page_count,
                character_count=len(combined_text),
            ),
        )
    except PDFExtractionError:
        raise
    except Exception as exc:
        logger.warning("PDF text extraction failed due to invalid or corrupted document.")
        raise PDFExtractionError(
            status.HTTP_400_BAD_REQUEST,
            "Unable to extract text from PDF: the document may be corrupted or unreadable.",
        ) from exc
    finally:
        if document is not None:
            document.close()
