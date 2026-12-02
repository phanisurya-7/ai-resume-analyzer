"""Unified deterministic resume analysis service."""

from app.resume.schemas import DocumentMetrics, ResumeAnalysisData
from app.resume.section_detector import detect_resume_sections
from app.resume.skill_extractor import extract_skills_from_sections


def analyze_resume(
    resume_id: str,
    extracted_text: str,
    filename: str,
    page_count: int | None = None,
) -> ResumeAnalysisData:
    """Run deterministic section detection, skill extraction, and document metrics.

    Args:
        resume_id: Server-generated UUID identifying the resume.
        extracted_text: Normalized text extracted from the PDF resume.
        filename: Sanitized original filename.
        page_count: Optional page count from PDF extraction metadata; defaults to
            ``1`` for non-empty text or ``0`` for empty text when called directly.

    Returns:
        ``ResumeAnalysisData`` combining metrics, sections, and skills.
    """
    sections = detect_resume_sections(extracted_text)
    skills = extract_skills_from_sections(sections)

    resolved_page_count = (
        page_count
        if page_count is not None
        else (1 if extracted_text.strip() else 0)
    )
    total_technical = len(skills.technical_skills)
    total_soft = len(skills.soft_skills)

    metrics = DocumentMetrics(
        page_count=resolved_page_count,
        character_count=len(extracted_text),
        total_detected_sections=len(sections.detected_sections),
        total_technical_skills=total_technical,
        total_soft_skills=total_soft,
    )

    return ResumeAnalysisData(
        resume_id=resume_id,
        filename=filename,
        document_metrics=metrics,
        detected_sections=sections.detected_sections,
        missing_sections=sections.missing_sections,
        technical_skills=skills.technical_skills,
        soft_skills=skills.soft_skills,
        total_skills=total_technical + total_soft,
    )
