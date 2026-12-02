"""PDF resume text extraction placeholders.

Actual PDF parsing using PyMuPDF (``pymupdf``) will be implemented in a
subsequent Phase 3 task.
"""

from pathlib import Path

from app.resume.schemas import ResumeExtractionResult


def extract_text_from_pdf(file_path: Path) -> ResumeExtractionResult:
    """Extract plain text and basic document metadata from a PDF resume.

    Args:
        file_path: Path to the temporarily stored PDF resume outside public assets.

    Returns:
        Structured extraction payload containing raw text and page statistics.
    """
    raise NotImplementedError(
        "PDF text extraction with PyMuPDF will be implemented in Task 3.2."
    )
