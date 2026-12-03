from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from app.api.v1.router import api_router
from app.core.config import settings


def create_application() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    application = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        debug=settings.DEBUG,
        openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition"],
    )

    @application.get(f"{settings.API_V1_PREFIX}/docs", include_in_schema=False)
    def redirect_v1_docs() -> RedirectResponse:
        """Preserve /api/v1/docs access by redirecting to /docs."""
        return RedirectResponse(url="/docs")

    application.include_router(api_router, prefix=settings.API_V1_PREFIX)

    return application


app = create_application()
