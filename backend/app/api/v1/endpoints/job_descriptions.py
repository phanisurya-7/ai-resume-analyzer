"""Job description analysis endpoints."""

import logging

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.job_description.parser import (
    JobDescriptionValidationError,
    analyze_job_description,
)
from app.job_description.schemas import (
    JobDescriptionAnalyzeRequest,
    JobDescriptionAnalysisResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter()


class ErrorDetailResponse(BaseModel):
    """Standard FastAPI error payload."""

    detail: str


@router.post(
    "/analyze",
    response_model=JobDescriptionAnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="Analyze a job description",
    description=(
        "Deterministically parses job description text into structured sections, "
        "required vs. preferred technical/soft skills, responsibilities, and explicit "
        "experience, education, and certification requirements without external AI APIs."
    ),
    responses={
        422: {
            "model": ErrorDetailResponse,
            "description": "Empty, whitespace-only, or excessively long job description.",
        },
        500: {
            "model": ErrorDetailResponse,
            "description": "Unexpected server error while analyzing job description.",
        },
    },
)
def analyze_jd_endpoint(
    payload: JobDescriptionAnalyzeRequest,
) -> JobDescriptionAnalysisResponse:
    """Parse and extract structured requirements from a job description."""
    try:
        analysis = analyze_job_description(payload.job_description_text)
        return JobDescriptionAnalysisResponse(
            success=True,
            message="Job description analyzed successfully",
            data=analysis,
        )
    except JobDescriptionValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        logger.exception("Unexpected error during job description analysis.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while analyzing the job description.",
        ) from exc
