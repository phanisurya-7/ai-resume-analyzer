"""Resume-JD matching, ATS-style scoring, and recommendation endpoints."""

from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, Path as ApiPath, status
from sqlalchemy.orm import Session

from app.api.v1.resume_helpers import _run_resume_jd_matching_pipeline, get_upload_dir
from app.api.v1.schemas import ErrorDetailResponse
from app.ats.schemas import ATSScoreRequest, ATSScoreResponse
from app.ats.scorer import calculate_ats_score
from app.db.session import get_optional_db
from app.matching.schemas import ResumeMatchRequest, ResumeMatchResponse
from app.recommendations.engine import generate_recommendations
from app.recommendations.schemas import RecommendationsRequest, RecommendationsResponse

router = APIRouter()


@router.post(
    "/{resume_id}/match",
    response_model=ResumeMatchResponse,
    status_code=status.HTTP_200_OK,
    summary="Match an uploaded PDF resume against a job description",
    description=(
        "Resolves and analyzes a stored PDF resume by UUID, parses the supplied "
        "job description text deterministically, and returns structured skill and "
        "qualification matching results without AI or database persistence."
    ),
    responses={
        400: {"model": ErrorDetailResponse, "description": "Invalid, encrypted, or corrupted PDF document."},
        404: {"model": ErrorDetailResponse, "description": "Resume ID or stored PDF file not found."},
        422: {"model": ErrorDetailResponse, "description": "Invalid resume ID format, invalid JD input, or unextractable PDF."},
        500: {"model": ErrorDetailResponse, "description": "Unexpected server error during matching."},
    },
)
def match_uploaded_resume_to_job(
    payload: ResumeMatchRequest,
    resume_id: UUID = ApiPath(..., description="UUID of the previously uploaded resume."),
    upload_dir: Path = Depends(get_upload_dir),
    db: Session | None = Depends(get_optional_db),
) -> ResumeMatchResponse:
    """Compare an analyzed stored resume against parsed job description requirements."""
    _, _, _, match_result = _run_resume_jd_matching_pipeline(
        resume_id=resume_id,
        upload_dir=upload_dir,
        job_description_text=payload.job_description_text,
        db=db,
    )

    return ResumeMatchResponse(
        success=True,
        message="Resume matched against job description successfully",
        data=match_result,
    )


@router.post(
    "/{resume_id}/ats-score",
    response_model=ATSScoreResponse,
    status_code=status.HTTP_200_OK,
    summary="Calculate explainable ATS-style score for an uploaded resume",
    description=(
        "Evaluates a stored PDF resume against a job description using deterministic "
        "weighted scoring across skill match, verified qualifications, resume structure, "
        "and contact/readability signals without external AI or persistence."
    ),
    responses={
        400: {"model": ErrorDetailResponse, "description": "Invalid, encrypted, or corrupted PDF document."},
        404: {"model": ErrorDetailResponse, "description": "Resume ID or stored PDF file not found."},
        422: {"model": ErrorDetailResponse, "description": "Invalid resume ID format, invalid JD input, or unextractable PDF."},
        500: {"model": ErrorDetailResponse, "description": "Unexpected server error during ATS-style scoring."},
    },
)
def score_uploaded_resume_ats(
    payload: ATSScoreRequest,
    resume_id: UUID = ApiPath(..., description="UUID of the previously uploaded resume."),
    upload_dir: Path = Depends(get_upload_dir),
    db: Session | None = Depends(get_optional_db),
) -> ATSScoreResponse:
    """Calculate a transparent ATS-style score for a stored PDF resume against a JD."""
    extraction, resume_analysis, jd_analysis, match_result = _run_resume_jd_matching_pipeline(
        resume_id=resume_id,
        upload_dir=upload_dir,
        job_description_text=payload.job_description_text,
        db=db,
    )

    ats_result = calculate_ats_score(
        resume_analysis=resume_analysis,
        job_description_analysis=jd_analysis,
        matching_result=match_result,
        extracted_text=extraction.raw_text,
    )

    return ATSScoreResponse(
        success=True,
        message="ATS-style score calculated successfully",
        data=ats_result,
    )


@router.post(
    "/{resume_id}/recommendations",
    response_model=RecommendationsResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate deterministic ATS recommendations for an uploaded resume",
    description=(
        "Runs PDF extraction, resume analysis, JD parsing, resume-JD matching, and "
        "ATS-style scoring, then generates actionable, non-fabricating recommendations "
        "with priority counts without external AI or persistence."
    ),
    responses={
        400: {"model": ErrorDetailResponse, "description": "Invalid, encrypted, or corrupted PDF document."},
        404: {"model": ErrorDetailResponse, "description": "Resume ID or stored PDF file not found."},
        422: {"model": ErrorDetailResponse, "description": "Invalid resume ID format, invalid JD input, or unextractable PDF."},
        500: {"model": ErrorDetailResponse, "description": "Unexpected server error during recommendation generation."},
    },
)
def generate_resume_recommendations(
    payload: RecommendationsRequest,
    resume_id: UUID = ApiPath(..., description="UUID of the previously uploaded resume."),
    upload_dir: Path = Depends(get_upload_dir),
    db: Session | None = Depends(get_optional_db),
) -> RecommendationsResponse:
    """Generate actionable, evidence-based recommendations for a stored PDF resume."""
    extraction, resume_analysis, jd_analysis, match_result = _run_resume_jd_matching_pipeline(
        resume_id=resume_id,
        upload_dir=upload_dir,
        job_description_text=payload.job_description_text,
        db=db,
    )

    ats_result = calculate_ats_score(
        resume_analysis=resume_analysis,
        job_description_analysis=jd_analysis,
        matching_result=match_result,
        extracted_text=extraction.raw_text,
    )

    recommendations_result = generate_recommendations(
        resume_analysis=resume_analysis,
        job_description_analysis=jd_analysis,
        matching_result=match_result,
        ats_score_result=ats_result,
        extracted_text=extraction.raw_text,
    )

    return RecommendationsResponse(
        success=True,
        message="Resume recommendations generated successfully",
        data=recommendations_result,
    )
