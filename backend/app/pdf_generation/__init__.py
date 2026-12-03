"""ATS-friendly tailored resume PDF generation package."""

from app.pdf_generation.generator import PDFGenerationError, generate_tailored_resume_pdf
from app.pdf_generation.schemas import (
    PdfAdditionalSectionInput,
    PdfExperienceEntryInput,
    PdfProjectInput,
    TailoredResumePdfExportRequest,
)

__all__ = [
    "PDFGenerationError",
    "PdfAdditionalSectionInput",
    "PdfExperienceEntryInput",
    "PdfProjectInput",
    "TailoredResumePdfExportRequest",
    "generate_tailored_resume_pdf",
]
