from fastapi import APIRouter, Depends

from app.api.v1.endpoints import (
    health,
    job_descriptions,
    resume_matching,
    resume_tailoring,
    resumes,
    versions,
)
from app.usage import enforce_general_api_rate_limit

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(
    resumes.router,
    prefix="/resumes",
    tags=["resumes"],
    dependencies=[Depends(enforce_general_api_rate_limit)],
)
api_router.include_router(
    resume_matching.router,
    prefix="/resumes",
    tags=["resumes"],
    dependencies=[Depends(enforce_general_api_rate_limit)],
)
api_router.include_router(
    resume_tailoring.router,
    prefix="/resumes",
    tags=["resumes"],
    dependencies=[Depends(enforce_general_api_rate_limit)],
)
api_router.include_router(
    versions.router,
    prefix="/resumes",
    tags=["resumes"],
    dependencies=[Depends(enforce_general_api_rate_limit)],
)
api_router.include_router(
    job_descriptions.router,
    prefix="/job-descriptions",
    tags=["job-descriptions"],
    dependencies=[Depends(enforce_general_api_rate_limit)],
)
