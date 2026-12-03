from fastapi import APIRouter

from app.api.v1.endpoints import (
    health,
    job_descriptions,
    resume_matching,
    resume_tailoring,
    resumes,
    versions,
)

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(resumes.router, prefix="/resumes", tags=["resumes"])
api_router.include_router(resume_matching.router, prefix="/resumes", tags=["resumes"])
api_router.include_router(resume_tailoring.router, prefix="/resumes", tags=["resumes"])
api_router.include_router(versions.router, prefix="/resumes", tags=["resumes"])
api_router.include_router(
    job_descriptions.router,
    prefix="/job-descriptions",
    tags=["job-descriptions"],
)
