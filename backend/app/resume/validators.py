"""Resume file validation placeholders.

Actual file validation (extension, MIME/magic-byte inspection, and size limits
driven by ``app.core.config.settings``) will be implemented in a subsequent task.
"""

from fastapi import UploadFile

from app.resume.schemas import ResumeValidationResult


async def validate_resume_upload(file: UploadFile) -> ResumeValidationResult:
    """Validate an uploaded resume file against configured constraints.

    Planned checks:
    - Verify file extension is in ``settings.ALLOWED_FILE_EXTENSIONS``.
    - Verify uploaded payload size does not exceed ``settings.MAX_UPLOAD_SIZE``.
    - Verify PDF signature / content type before processing.
    """
    raise NotImplementedError(
        "Resume upload validation will be implemented in Task 3.2."
    )
