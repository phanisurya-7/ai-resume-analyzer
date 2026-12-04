from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
import app.db.session as db_session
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


def test_cors_exposes_content_disposition_and_retry_after_for_approved_origins() -> None:
    """Verify CORS exposes Content-Disposition and Retry-After without wildcards."""
    allowed_resp = client.get(
        "/api/v1/health",
        headers={"Origin": "http://localhost:5173"},
    )
    assert allowed_resp.status_code == 200
    assert allowed_resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert allowed_resp.headers.get("access-control-allow-origin") != "*"
    assert allowed_resp.headers.get("access-control-allow-credentials") is None

    exposed = [
        h.strip().lower()
        for h in allowed_resp.headers.get("access-control-expose-headers", "").split(",")
        if h.strip()
    ]
    assert "content-disposition" in exposed
    assert "retry-after" in exposed

    disallowed_resp = client.get(
        "/api/v1/health",
        headers={"Origin": "https://untrusted.example.com"},
    )
    assert disallowed_resp.headers.get("access-control-allow-origin") is None
    assert disallowed_resp.headers.get("access-control-allow-credentials") is None

    disallowed_preflight = client.options(
        "/api/v1/resumes/upload",
        headers={
            "Origin": "https://untrusted.example.com",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert disallowed_preflight.headers.get("access-control-allow-origin") is None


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


def test_liveness_succeeds_even_when_database_is_unavailable_or_misconfigured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Liveness /api/v1/health stays 200 regardless of DB config or connectivity."""
    monkeypatch.setattr(db_session, "database_config_error", True)
    monkeypatch.setattr(settings, "DATABASE_URL", None)

    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "application": "AI Resume Analyzer",
        "version": "1.0.0",
    }


def test_readiness_succeeds_on_reachable_database_and_closes_session(tmp_path: Path) -> None:
    """Readiness /api/v1/health/ready executes SELECT 1, returns 200, and closes connection."""
    db_path = tmp_path / "ready_check.db"
    engine = db_session.build_engine(f"sqlite:///{db_path.as_posix()}")
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    closed = {"count": 0}

    def _tracked_factory():
        session = factory()
        orig_close = session.close

        def _close() -> None:
            closed["count"] += 1
            orig_close()

        session.close = _close  # type: ignore[method-assign]
        return session

    try:
        with patch("app.db.session.SessionLocal", _tracked_factory):
            response = client.get("/api/v1/health/ready")

        assert response.status_code == 200
        assert response.json() == {
            "status": "ready",
            "application": "AI Resume Analyzer",
            "version": "1.0.0",
            "database": "ready",
            "detail": None,
        }
        assert closed["count"] == 1
    finally:
        engine.dispose()


def test_readiness_returns_503_when_database_not_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Report not_configured safely when DATABASE_URL or SessionLocal is unset."""
    monkeypatch.setattr(settings, "DATABASE_URL", None)
    resp_none = client.get("/api/v1/health/ready")
    assert resp_none.status_code == 503
    assert resp_none.json()["status"] == "not_ready"
    assert resp_none.json()["database"] == "not_configured"

    monkeypatch.setattr(settings, "DATABASE_URL", "   ")
    resp_blank = client.get("/api/v1/health/ready")
    assert resp_blank.status_code == 503
    assert resp_blank.json()["database"] == "not_configured"


def test_readiness_returns_503_on_invalid_database_config_without_leaking_secrets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Report invalid_configuration safely when DATABASE_URL is malformed."""
    secret_pw = "TopSecretPassword123!"
    monkeypatch.setattr(settings, "DATABASE_URL", f"bad-scheme-without-colon-{secret_pw}")
    resp = client.get("/api/v1/health/ready")
    assert resp.status_code == 503
    assert resp.json()["status"] == "not_ready"
    assert resp.json()["database"] == "invalid_configuration"
    assert secret_pw not in resp.text

    monkeypatch.setattr(db_session, "database_config_error", True)
    resp_startup_err = client.get("/api/v1/health/ready")
    assert resp_startup_err.status_code == 503
    assert resp_startup_err.json()["database"] == "invalid_configuration"


def test_readiness_returns_503_when_database_unreachable_hides_secrets_and_closes_session() -> None:
    """Handle DB execution failures safely, close session, and avoid credential leaks."""
    secret_url = "postgresql+psycopg://admin:SuperSecret99@internal-db.local:5432/prod"
    mock_session = MagicMock()
    mock_session.execute.side_effect = OperationalError(
        "SELECT 1",
        {},
        Exception(f"could not connect to {secret_url}"),
    )
    mock_factory = MagicMock(return_value=mock_session)

    with patch("app.db.session.SessionLocal", mock_factory):
        response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    data = response.json()
    assert data == {
        "status": "not_ready",
        "application": "AI Resume Analyzer",
        "version": "1.0.0",
        "database": "unavailable",
        "detail": "Database is temporarily unavailable.",
    }
    assert "SuperSecret99" not in response.text
    assert "internal-db.local" not in response.text
    mock_session.close.assert_called_once()
