from collections import Counter

from fastapi.routing import APIRoute

from app.api.v1.endpoints import resumes, versions
from app.api.v1.router import api_router
from app.main import create_application


def _route_method_pairs(routes) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for route in routes:
        if isinstance(route, APIRoute):
            for method in sorted(route.methods or ()):
                if method in {"HEAD", "OPTIONS"}:
                    continue
                pairs.append((route.path, method))
    return pairs


def test_versions_router_routes_and_no_duplicates() -> None:
    """Verify version endpoints are mounted cleanly without duplication or URL shifts."""
    version_pairs = sorted(_route_method_pairs(versions.router.routes))
    assert version_pairs == [
        ("/{resume_id}/versions", "GET"),
        ("/{resume_id}/versions", "POST"),
        ("/{resume_id}/versions/{version_id}", "DELETE"),
        ("/{resume_id}/versions/{version_id}", "GET"),
        ("/{resume_id}/versions/{version_id}", "PUT"),
        ("/{resume_id}/versions/{version_id}/export-pdf", "GET"),
    ]

    resume_pairs = _route_method_pairs(resumes.router.routes)
    assert all("/versions" not in path for path, _method in resume_pairs)

    api_pairs = _route_method_pairs(api_router.routes)
    counts = Counter(api_pairs)
    assert all(count == 1 for count in counts.values())

    app = create_application()
    openapi_paths = app.openapi()["paths"]
    assert set(openapi_paths["/api/v1/resumes/{resume_id}/versions"].keys()) == {"get", "post"}
    assert set(openapi_paths["/api/v1/resumes/{resume_id}/versions/{version_id}"].keys()) == {
        "delete",
        "get",
        "put",
    }
    assert set(
        openapi_paths["/api/v1/resumes/{resume_id}/versions/{version_id}/export-pdf"].keys()
    ) == {"get"}
