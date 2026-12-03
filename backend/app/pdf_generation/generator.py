"""ReportLab PDF generation service for edited tailored resume drafts."""

from io import BytesIO
import re
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, StyleSheet1, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import Flowable, HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer

from app.pdf_generation.schemas import (
    PdfAdditionalSectionInput,
    PdfExperienceEntryInput,
    PdfProjectInput,
    TailoredResumePdfExportRequest,
)

_BULLET_PREFIX_RE = re.compile(r"^(?:[•●▪◦‣∙·\-*]|\d+[.)])\s+(.+)$")

_INK_DARK = colors.HexColor("#0F172A")
_INK_BODY = colors.HexColor("#1E293B")
_INK_MUTED = colors.HexColor("#475569")
_RULE_COLOR = colors.HexColor("#CBD5E1")
_HEADER_ACCENT = colors.HexColor("#1E3A8A")


class PDFGenerationError(Exception):
    """Raised when deterministic PDF rendering fails safely."""


class _NumberedCanvas(canvas.Canvas):
    """Canvas that adds subtle 'Page X of Y' footers only for multi-page resumes."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict] = []

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            if num_pages > 1:
                self._draw_page_number(num_pages)
            super().showPage()
        super().save()

    def _draw_page_number(self, page_count: int) -> None:
        page_width = A4[0]
        self.saveState()
        self.setFont("Helvetica", 8.5)
        self.setFillColor(_INK_MUTED)
        self.drawRightString(
            page_width - 16 * mm,
            10 * mm,
            f"Page {self._pageNumber} of {page_count}",
        )
        self.restoreState()


def _escape_paragraph_text(text: str) -> str:
    """Escape XML-sensitive characters so ReportLab Paragraph renders arbitrary text safely."""
    return escape(text).replace("\n", "<br/>")


def _build_styles() -> StyleSheet1:
    """Create deterministic ATS-friendly typography hierarchy using standard Helvetica fonts."""
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="CandidateName",
            fontName="Helvetica-Bold",
            fontSize=17,
            leading=21,
            textColor=_INK_DARK,
            spaceAfter=2,
        )
    )
    styles.add(
        ParagraphStyle(
            name="ContactLine",
            fontName="Helvetica",
            fontSize=9.5,
            leading=13,
            textColor=_INK_MUTED,
            spaceAfter=6,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SectionHeading",
            fontName="Helvetica-Bold",
            fontSize=10.5,
            leading=14,
            textColor=_HEADER_ACCENT,
            spaceBefore=8,
            spaceAfter=2,
            keepWithNext=True,
        )
    )
    styles.add(
        ParagraphStyle(
            name="EntryHeader",
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=13.5,
            textColor=_INK_DARK,
            spaceBefore=4,
            spaceAfter=2,
            keepWithNext=True,
        )
    )
    styles.add(
        ParagraphStyle(
            name="EntryMeta",
            fontName="Helvetica-Oblique",
            fontSize=9,
            leading=12.5,
            textColor=_INK_MUTED,
            spaceAfter=2,
            keepWithNext=True,
        )
    )
    styles.add(
        ParagraphStyle(
            name="BodyTextATS",
            fontName="Helvetica",
            fontSize=9.8,
            leading=13.8,
            textColor=_INK_BODY,
            spaceAfter=3,
        )
    )
    styles.add(
        ParagraphStyle(
            name="BulletItemATS",
            fontName="Helvetica",
            fontSize=9.8,
            leading=13.6,
            textColor=_INK_BODY,
            leftIndent=12,
            firstLineIndent=-8,
            spaceAfter=2.5,
        )
    )
    return styles


def _add_section_heading(
    story: list[Flowable],
    title: str,
    styles: StyleSheet1,
) -> list[Flowable]:
    """Return heading + hairline divider flowables kept with the first item."""
    heading_flowables: list[Flowable] = [
        Paragraph(_escape_paragraph_text(title.upper()), styles["SectionHeading"]),
        HRFlowable(
            width="100%",
            thickness=0.6,
            color=_RULE_COLOR,
            spaceBefore=0,
            spaceAfter=4,
        ),
    ]
    return heading_flowables


def _append_multiline_section(
    story: list[Flowable],
    title: str,
    content: str,
    styles: StyleSheet1,
) -> None:
    """Append a section whose content preserves user lines and bullet markers cleanly."""
    lines = [line.strip() for line in content.split("\n") if line.strip()]
    if not lines:
        return

    heading_block = _add_section_heading(story, title, styles)
    body_flowables: list[Flowable] = []

    for line in lines:
        bullet_match = _BULLET_PREFIX_RE.match(line)
        if bullet_match:
            bullet_text = bullet_match.group(1).strip()
            body_flowables.append(
                Paragraph(
                    f"&bull; {_escape_paragraph_text(bullet_text)}",
                    styles["BulletItemATS"],
                )
            )
        else:
            body_flowables.append(
                Paragraph(_escape_paragraph_text(line), styles["BodyTextATS"])
            )

    story.append(KeepTogether([*heading_block, body_flowables[0]]))
    story.extend(body_flowables[1:])


def _append_skills_section(
    story: list[Flowable],
    title: str,
    skills: list[str],
    styles: StyleSheet1,
) -> None:
    """Append a clean comma-separated skills section when non-empty."""
    if not skills:
        return
    heading_block = _add_section_heading(story, title, styles)
    skills_para = Paragraph(_escape_paragraph_text(", ".join(skills)), styles["BodyTextATS"])
    story.append(KeepTogether([*heading_block, skills_para]))


def _append_experience_section(
    story: list[Flowable],
    title: str,
    entries: list[PdfExperienceEntryInput],
    styles: StyleSheet1,
) -> None:
    """Append Work Experience or Internships entries cleanly."""
    populated = [entry for entry in entries if entry.header or entry.bullets]
    if not populated:
        return

    heading_block = _add_section_heading(story, title, styles)
    first_entry_built = False

    for idx, entry in enumerate(populated):
        entry_flowables: list[Flowable] = []
        if entry.header:
            entry_flowables.append(
                Paragraph(_escape_paragraph_text(entry.header), styles["EntryHeader"])
            )
        for bullet in entry.bullets:
            entry_flowables.append(
                Paragraph(
                    f"&bull; {_escape_paragraph_text(bullet)}",
                    styles["BulletItemATS"],
                )
            )
        if idx < len(populated) - 1:
            entry_flowables.append(Spacer(1, 3))

        if not first_entry_built and entry_flowables:
            lead = entry_flowables[:2]
            story.append(KeepTogether([*heading_block, *lead]))
            story.extend(entry_flowables[len(lead) :])
            first_entry_built = True
        elif entry_flowables:
            lead = entry_flowables[:2]
            story.append(KeepTogether(lead))
            story.extend(entry_flowables[len(lead) :])


def _append_projects_section(
    story: list[Flowable],
    projects: list[PdfProjectInput],
    styles: StyleSheet1,
) -> None:
    """Append Projects entries with optional technology lines and bullet/paragraph text."""
    populated = [
        proj for proj in projects if proj.title or proj.description or proj.technologies
    ]
    if not populated:
        return

    heading_block = _add_section_heading(story, "Projects", styles)
    first_project_built = False

    for idx, proj in enumerate(populated):
        proj_flowables: list[Flowable] = []
        if proj.title:
            proj_flowables.append(
                Paragraph(_escape_paragraph_text(proj.title), styles["EntryHeader"])
            )
        if proj.technologies:
            tech_line = f"Technologies: {', '.join(proj.technologies)}"
            proj_flowables.append(
                Paragraph(_escape_paragraph_text(tech_line), styles["EntryMeta"])
            )
        if proj.description:
            for line in proj.description.split("\n"):
                stripped = line.strip()
                if not stripped:
                    continue
                bullet_match = _BULLET_PREFIX_RE.match(stripped)
                if bullet_match:
                    proj_flowables.append(
                        Paragraph(
                            f"&bull; {_escape_paragraph_text(bullet_match.group(1).strip())}",
                            styles["BulletItemATS"],
                        )
                    )
                else:
                    proj_flowables.append(
                        Paragraph(_escape_paragraph_text(stripped), styles["BodyTextATS"])
                    )
        if idx < len(populated) - 1:
            proj_flowables.append(Spacer(1, 3))

        if not first_project_built and proj_flowables:
            lead = proj_flowables[:2]
            story.append(KeepTogether([*heading_block, *lead]))
            story.extend(proj_flowables[len(lead) :])
            first_project_built = True
        elif proj_flowables:
            lead = proj_flowables[:2]
            story.append(KeepTogether(lead))
            story.extend(proj_flowables[len(lead) :])


def _append_additional_sections(
    story: list[Flowable],
    sections: list[PdfAdditionalSectionInput],
    styles: StyleSheet1,
) -> None:
    """Append Achievements and other supported resume sections when populated."""
    for section in sections:
        _append_multiline_section(story, section.heading, section.content, styles)


def generate_tailored_resume_pdf(draft: TailoredResumePdfExportRequest) -> bytes:
    """Generate an ATS-friendly A4 PDF document from a validated edited resume draft."""
    buffer = BytesIO()
    styles = _build_styles()
    story: list[Flowable] = []

    # 1. Candidate Name and Contact Information (when available)
    if draft.candidate_name:
        story.append(
            Paragraph(_escape_paragraph_text(draft.candidate_name), styles["CandidateName"])
        )
    if draft.contact_info:
        contact_line = "  |  ".join(draft.contact_info)
        story.append(Paragraph(_escape_paragraph_text(contact_line), styles["ContactLine"]))
    if draft.candidate_name or draft.contact_info:
        story.append(
            HRFlowable(
                width="100%",
                thickness=1.0,
                color=_INK_DARK,
                spaceBefore=1,
                spaceAfter=6,
            )
        )

    # 2. Professional Summary
    if draft.summary:
        _append_multiline_section(story, "Professional Summary", draft.summary, styles)

    # 3. Technical Skills
    _append_skills_section(story, "Technical Skills", draft.technical_skills, styles)

    # 4. Soft Skills (when available)
    _append_skills_section(story, "Soft Skills", draft.soft_skills, styles)

    # 5. Work Experience
    _append_experience_section(story, "Work Experience", draft.work_experience, styles)

    # 6. Internships (when available)
    _append_experience_section(story, "Internships", draft.internships, styles)

    # 7. Projects
    _append_projects_section(story, draft.projects, styles)

    # 8. Education
    if draft.education:
        _append_multiline_section(story, "Education", draft.education, styles)

    # 9. Certifications
    if draft.certifications:
        _append_multiline_section(story, "Certifications", draft.certifications, styles)

    # 10. Achievements and other supported sections
    if draft.additional_sections:
        _append_additional_sections(story, draft.additional_sections, styles)

    if not story:
        raise PDFGenerationError("No renderable content was provided for PDF export.")

    try:
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=16 * mm,
            rightMargin=16 * mm,
            topMargin=15 * mm,
            bottomMargin=16 * mm,
            title=draft.candidate_name or "Tailored Resume",
            author=draft.candidate_name or "Candidate",
        )
        doc.build(story, canvasmaker=_NumberedCanvas)
    except Exception as exc:
        raise PDFGenerationError("Failed to generate PDF document.") from exc

    pdf_bytes = buffer.getvalue()
    buffer.close()
    if not pdf_bytes.startswith(b"%PDF-"):
        raise PDFGenerationError("Generated output did not contain a valid PDF header.")
    return pdf_bytes
