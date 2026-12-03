from fastapi.testclient import TestClient

from app.main import app, create_application

client = TestClient(app)


def test_health_check() -> None:
    """Verify the /api/v1/health endpoint returns expected service status."""
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "application": "AI Resume Analyzer",
        "version": "1.0.0",
    }


def test_localhost_cors_preflight_and_non_credential_policy() -> None:
    """Verify localhost CORS preflight works with minimal methods/headers and no credentials."""
    preflight = client.options(
        "/api/v1/resumes/upload",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type, Accept",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert preflight.headers.get("access-control-allow-credentials") is None
    allowed_methods = preflight.headers.get("access-control-allow-methods", "")
    for method in ("GET", "POST", "PUT", "DELETE", "OPTIONS"):
        assert method in allowed_methods

    # Disallowed external origins must not be granted CORS access.
    disallowed = client.options(
        "/api/v1/health",
        headers={
            "Origin": "https://untrusted.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert disallowed.headers.get("access-control-allow-origin") is None


def test_unexpected_server_error_hides_internal_details() -> None:
    """Verify unhandled exceptions return a generic 500 JSON payload without tracebacks or paths."""
    test_app = create_application()

    @test_app.get("/api/v1/_test-unhandled-error")
    def _boom() -> None:
        raise RuntimeError(
            "Sensitive SQL detail /secret/path/storage/users.db password=secret"
        )

    safe_client = TestClient(test_app, raise_server_exceptions=False)
    response = safe_client.get("/api/v1/_test-unhandled-error")

    assert response.status_code == 500
    assert response.json() == {
        "detail": "An unexpected internal server error occurred."
    }
    body_text = response.text.lower()
    assert "traceback" not in body_text
    assert "sensitive sql detail" not in body_text
    assert "/secret/path" not in body_text
