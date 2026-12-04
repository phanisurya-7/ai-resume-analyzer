"""Tests for Step 4: configuration, trusted-proxy IP resolution, and DB rate limiting."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
import pymupdf
import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker
from starlette.requests import Request

from app.api.v1.resume_helpers import get_upload_dir
from app.core.config import Settings, settings
import app.db.session as db_session
from app.main import app
from app.models.usage import ApiRateLimitCounter
from app.resume.registry import resume_registry
from app.usage.ip_resolver import (
    InvalidClientIPError,
    hash_client_ip,
    resolve_client_ip,
    resolve_client_ip_hash,
)
from app.usage.rate_limiter import RateLimitRule, enforce_rate_limit_rules


def _build_pdf_bytes(text: str = "Software Engineer\nTechnical Skills\nPython, FastAPI\n") -> bytes:
    """Create a valid synthetic single-page PDF in memory."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _make_asgi_request(
    *,
    client_host: str | None = "198.51.100.10",
    headers: list[tuple[str, str]] | None = None,
) -> Request:
    """Construct a Starlette Request with explicit peer IP and HTTP headers."""
    raw_headers = [
        (name.lower().encode("latin-1"), value.encode("latin-1"))
        for name, value in (headers or [])
    ]
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/resumes/upload",
        "headers": raw_headers,
        "client": (client_host, 50000) if client_host is not None else None,
        "scheme": "http",
        "server": ("testserver", 80),
    }
    return Request(scope)


def _make_migrated_sqlite_session_factory(tmp_path: Path, name: str = "rate_limit_test.db"):
    """Create an Alembic-migrated temporary file-backed SQLite database and session factory."""
    db_path = tmp_path / name
    db_url = f"sqlite:///{db_path.as_posix()}"
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    engine = db_session.build_engine(db_url)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return engine, factory


@pytest.fixture
def rate_limited_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Provide a TestClient backed by a temp migrated SQLite DB with rate limiting active."""
    engine, factory = _make_migrated_sqlite_session_factory(tmp_path)
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    resume_registry.clear()
    app.dependency_overrides[get_upload_dir] = lambda: upload_dir
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(settings, "RATE_LIMIT_HASH_SALT", SecretStr("test-secret-salt-value-1234"))

    with patch("app.db.session.SessionLocal", factory), TestClient(
        app, client=("198.51.100.42", 50000)
    ) as client:
        yield client, factory, upload_dir

    app.dependency_overrides.clear()
    resume_registry.clear()
    engine.dispose()


# ---------------------------------------------------------------------------
# 1. Configuration validation & secret handling tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "field_name",
    [
        "RATE_LIMIT_API_PER_IP_PER_MINUTE",
        "RATE_LIMIT_UPLOAD_PER_IP_PER_HOUR",
        "RATE_LIMIT_UPLOAD_PER_IP_PER_DAY",
        "RATE_LIMIT_AI_PER_IP_PER_HOUR",
        "RATE_LIMIT_AI_PER_IP_PER_DAY",
    ],
)
def test_rate_limit_settings_require_positive_integers(field_name: str) -> None:
    """Reject zero or negative rate-limit thresholds."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field_name: 0})
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field_name: -5})


def test_trusted_proxy_ips_validation_and_normalization() -> None:
    """Validate valid CIDRs/IPs and reject malformed proxy network entries."""
    cfg = Settings(
        _env_file=None,
        TRUSTED_PROXY_IPS="127.0.0.1, 10.0.0.0/8, 2001:db8::/32",
        TRUSTED_PROXY_HOPS=1,
    )
    assert cfg.TRUSTED_PROXY_IPS == ["127.0.0.1/32", "10.0.0.0/8", "2001:db8::/32"]

    with pytest.raises(ValidationError, match="Invalid trusted proxy IP or CIDR"):
        Settings(_env_file=None, TRUSTED_PROXY_IPS="127.0.0.1, not-an-ip")


def test_trusted_proxy_hops_requires_trusted_proxy_ips_and_non_negative() -> None:
    """Reject positive proxy hop count without trusted proxy CIDRs and negative hops."""
    with pytest.raises(ValidationError, match="TRUSTED_PROXY_HOPS"):
        Settings(_env_file=None, TRUSTED_PROXY_HOPS=-1)

    with pytest.raises(ValidationError, match="TRUSTED_PROXY_IPS must be configured"):
        Settings(_env_file=None, TRUSTED_PROXY_HOPS=1, TRUSTED_PROXY_IPS="")


def test_production_requires_strong_rate_limit_hash_salt_and_masks_secret() -> None:
    """Enforce strong salt in production when enabled and keep SecretStr masked."""
    with pytest.raises(ValidationError, match="RATE_LIMIT_HASH_SALT"):
        Settings(_env_file=None, ENVIRONMENT="production", RATE_LIMIT_ENABLED=True)

    with pytest.raises(ValidationError, match="RATE_LIMIT_HASH_SALT"):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            RATE_LIMIT_ENABLED=True,
            RATE_LIMIT_HASH_SALT="short-salt",
        )

    with pytest.raises(ValidationError, match="RATE_LIMIT_HASH_SALT"):
        Settings(
            _env_file=None,
            ENVIRONMENT="staging",
            RATE_LIMIT_ENABLED=True,
            RATE_LIMIT_HASH_SALT="change-me",
        )

    # Disabled limiter does not block production startup without a salt.
    disabled_cfg = Settings(_env_file=None, ENVIRONMENT="production", RATE_LIMIT_ENABLED=False)
    assert disabled_cfg.RATE_LIMIT_HASH_SALT is None

    secret_val = "super-secret-salt-value-at-least-16-chars"
    prod_cfg = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        RATE_LIMIT_ENABLED=True,
        RATE_LIMIT_HASH_SALT=secret_val,
    )
    assert secret_val not in repr(prod_cfg)
    assert secret_val not in str(prod_cfg)
    dumped = prod_cfg.model_dump()
    assert dumped["RATE_LIMIT_HASH_SALT"] != secret_val


# ---------------------------------------------------------------------------
# 2. Client IP resolution & HMAC hashing tests
# ---------------------------------------------------------------------------


def test_direct_client_ipv4_and_ipv6_resolution() -> None:
    """Resolve direct IPv4 and canonical compressed IPv6 peer addresses."""
    cfg = Settings(_env_file=None, TRUSTED_PROXY_IPS="", TRUSTED_PROXY_HOPS=0)

    ipv4_req = _make_asgi_request(client_host="198.51.100.10")
    assert resolve_client_ip(ipv4_req, app_settings=cfg) == "198.51.100.10"

    ipv6_req = _make_asgi_request(client_host="2001:0db8:0000:0000:0000:0000:0000:0001")
    assert resolve_client_ip(ipv6_req, app_settings=cfg) == "2001:db8::1"


def test_untrusted_peer_ignores_spoofed_x_forwarded_for() -> None:
    """Ignore spoofed X-Forwarded-For when direct peer is not a configured trusted proxy."""
    cfg = Settings(_env_file=None, TRUSTED_PROXY_IPS="10.0.0.0/8", TRUSTED_PROXY_HOPS=1)
    req = _make_asgi_request(
        client_host="203.0.113.55",
        headers=[("X-Forwarded-For", "198.51.100.99")],
    )
    assert resolve_client_ip(req, app_settings=cfg) == "203.0.113.55"


def test_trusted_proxy_hops_and_right_to_left_chain_walking() -> None:
    """Extract real client IP from right-to-left across single and multi-hop trusted proxies."""
    single_hop_cfg = Settings(_env_file=None, TRUSTED_PROXY_IPS="10.0.0.0/8", TRUSTED_PROXY_HOPS=1)
    req_single = _make_asgi_request(
        client_host="10.1.2.3",
        headers=[("X-Forwarded-For", "99.99.99.99, 198.51.100.25")],
    )
    # Spoofed leftmost IP is ignored; rightmost client hop before trusted edge is selected.
    assert resolve_client_ip(req_single, app_settings=single_hop_cfg) == "198.51.100.25"

    two_hop_cfg = Settings(
        _env_file=None,
        TRUSTED_PROXY_IPS="10.0.0.0/8, 172.16.0.0/12",
        TRUSTED_PROXY_HOPS=2,
    )
    req_two = _make_asgi_request(
        client_host="10.1.2.3",
        headers=[("X-Forwarded-For", "88.88.88.88, 198.51.100.77, 172.16.5.4")],
    )
    assert resolve_client_ip(req_two, app_settings=two_hop_cfg) == "198.51.100.77"

    # Zero-hop mode with TRUSTED_PROXY_IPS peels all trusted proxies from the right.
    auto_peel_cfg = Settings(
        _env_file=None,
        TRUSTED_PROXY_IPS="10.0.0.0/8, 172.16.0.0/12",
        TRUSTED_PROXY_HOPS=0,
    )
    assert resolve_client_ip(req_two, app_settings=auto_peel_cfg) == "198.51.100.77"


@pytest.mark.parametrize(
    "client_host,headers,hops",
    [
        (None, [], 0),
        ("", [], 0),
        ("not-a-valid-ip", [], 0),
        ("10.0.0.5", [], 1),  # missing XFF when hops > 0
        ("10.0.0.5", [("X-Forwarded-For", "   ")], 1),  # blank XFF
        ("10.0.0.5", [("X-Forwarded-For", "198.51.100.1, ")], 1),  # trailing empty segment
        ("10.0.0.5", [("X-Forwarded-For", "198.51.100.1, invalid-ip")], 1),  # invalid IP
        ("10.0.0.5", [("X-Forwarded-For", "198.51.100.1")], 2),  # chain shorter than hops
        ("10.0.0.5", [("X-Forwarded-For", "198.51.100.1, 203.0.113.8")], 2),  # untrusted inner hop
        ("10.0.0.5", [("X-Forwarded-For", "10.0.0.9, 10.0.0.10")], 0),  # all-trusted in peel mode
    ],
)
def test_malformed_or_ambiguous_proxy_headers_rejected(
    client_host: str | None,
    headers: list[tuple[str, str]],
    hops: int,
) -> None:
    """Reject malformed direct peer or ambiguous X-Forwarded-For chains safely."""
    cfg = Settings(_env_file=None, TRUSTED_PROXY_IPS="10.0.0.0/8", TRUSTED_PROXY_HOPS=hops)
    req = _make_asgi_request(client_host=client_host, headers=headers)
    with pytest.raises(InvalidClientIPError):
        resolve_client_ip(req, app_settings=cfg)


def test_ip_hmac_hashing_determinism_salt_sensitivity_and_no_raw_ip_stored(tmp_path: Path) -> None:
    """Verify HMAC-SHA256 digest properties and ensure raw IPs never enter database rows."""
    cfg_a = Settings(_env_file=None, RATE_LIMIT_HASH_SALT="salt-alpha-1234567890")
    cfg_b = Settings(_env_file=None, RATE_LIMIT_HASH_SALT="salt-beta-0987654321")

    raw_ip = "198.51.100.77"
    digest_1 = hash_client_ip(raw_ip, app_settings=cfg_a)
    digest_2 = hash_client_ip(raw_ip, app_settings=cfg_a)
    digest_other_salt = hash_client_ip(raw_ip, app_settings=cfg_b)

    assert len(digest_1) == 64
    assert digest_1 == digest_2
    assert digest_1 != digest_other_salt
    assert raw_ip not in digest_1

    engine, factory = _make_migrated_sqlite_session_factory(tmp_path, "hash_check.db")
    try:
        with factory() as session:
            req = _make_asgi_request(client_host=raw_ip)
            assert resolve_client_ip_hash(req, app_settings=cfg_a) == digest_1
            enforce_rate_limit_rules(
                req,
                session,
                (RateLimitRule(scope="api_general", window_unit="minute", limit=5),),
                app_settings=cfg_a,
            )
            rows = session.query(ApiRateLimitCounter).all()
            assert len(rows) == 1
            assert rows[0].subject_hash == digest_1
            assert raw_ip not in rows[0].subject_hash
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# 3. Database-backed HTTP rate limiting, scoping & fail-closed tests
# ---------------------------------------------------------------------------


def test_general_api_limit_returns_429_with_retry_after_and_excludes_health_and_docs(
    rate_limited_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Enforce general per-minute IP limit across /api/v1 while leaving health and docs exempt."""
    client, factory, _ = rate_limited_client
    monkeypatch.setattr(settings, "RATE_LIMIT_API_PER_IP_PER_MINUTE", 2)

    jd_payload = {"job_description_text": "Seeking Python FastAPI backend developer."}
    r1 = client.post("/api/v1/job-descriptions/analyze", json=jd_payload)
    r2 = client.post("/api/v1/job-descriptions/analyze", json=jd_payload)
    assert r1.status_code == 200
    assert r2.status_code == 200

    # 3rd request hits 429 with numeric Retry-After and safe error detail.
    r3 = client.post("/api/v1/job-descriptions/analyze", json=jd_payload)
    assert r3.status_code == 429
    assert "Retry-After" in r3.headers
    assert int(r3.headers["Retry-After"]) >= 1
    detail = r3.json()["detail"]
    assert "198.51.100.42" not in detail
    assert "sqlite" not in detail.lower()

    # /api/v1/health and /docs stay accessible even after general API quota is exhausted.
    for _ in range(4):
        assert client.get("/api/v1/health").status_code == 200
        assert client.get("/docs").status_code == 200

    with factory() as session:
        scopes = {row.scope for row in session.query(ApiRateLimitCounter).all()}
        assert scopes == {"api_general"}


def test_upload_hourly_and_daily_limits_and_rollback_on_429(
    rate_limited_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Enforce upload hourly/daily caps and ensure rejected hourly calls do not burn daily quota."""
    client, factory, _ = rate_limited_client
    monkeypatch.setattr(settings, "RATE_LIMIT_API_PER_IP_PER_MINUTE", 50)
    monkeypatch.setattr(settings, "RATE_LIMIT_UPLOAD_PER_IP_PER_HOUR", 2)
    monkeypatch.setattr(settings, "RATE_LIMIT_UPLOAD_PER_IP_PER_DAY", 5)

    pdf_bytes = _build_pdf_bytes()

    for idx in range(2):
        resp = client.post(
            "/api/v1/resumes/upload",
            files={"file": (f"resume_{idx}.pdf", pdf_bytes, "application/pdf")},
        )
        assert resp.status_code == 201

    blocked = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("resume_3.pdf", pdf_bytes, "application/pdf")},
    )
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1

    # Verify upload_daily stayed at 2 (rolled back when upload_hourly blocked)
    with factory() as session:
        rows = {row.scope: row.request_count for row in session.query(ApiRateLimitCounter).all()}
        assert rows["upload_hourly"] == 2
        assert rows["upload_daily"] == 2

    # Now verify daily limit enforces independently when hourly cap is higher.
    monkeypatch.setattr(settings, "RATE_LIMIT_UPLOAD_PER_IP_PER_HOUR", 10)
    monkeypatch.setattr(settings, "RATE_LIMIT_UPLOAD_PER_IP_PER_DAY", 3)
    third_ok = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("resume_ok_daily.pdf", pdf_bytes, "application/pdf")},
    )
    assert third_ok.status_code == 201

    fourth_daily_blocked = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("resume_blocked_daily.pdf", pdf_bytes, "application/pdf")},
    )
    assert fourth_daily_blocked.status_code == 429


def test_ai_tailor_hourly_and_daily_limits_without_live_gemini(
    rate_limited_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Enforce hourly and daily AI tailoring limits deterministically when AI_PROVIDER=none."""
    client, factory, _ = rate_limited_client
    monkeypatch.setattr(settings, "AI_PROVIDER", "none")
    monkeypatch.setattr(settings, "RATE_LIMIT_API_PER_IP_PER_MINUTE", 50)
    monkeypatch.setattr(settings, "RATE_LIMIT_AI_PER_IP_PER_HOUR", 1)
    monkeypatch.setattr(settings, "RATE_LIMIT_AI_PER_IP_PER_DAY", 2)

    upload_resp = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("tailor_candidate.pdf", _build_pdf_bytes(), "application/pdf")},
    )
    assert upload_resp.status_code == 201
    resume_id = upload_resp.json()["data"]["resume_id"]

    tailor_payload = {"job_description_text": "Looking for Python and FastAPI engineer."}
    first_tailor = client.post(f"/api/v1/resumes/{resume_id}/tailor", json=tailor_payload)
    assert first_tailor.status_code == 200

    blocked_hourly = client.post(f"/api/v1/resumes/{resume_id}/tailor", json=tailor_payload)
    assert blocked_hourly.status_code == 429
    assert int(blocked_hourly.headers["Retry-After"]) >= 1

    # Raise hourly limit and hit daily cap on request #2 allowed, #3 blocked.
    monkeypatch.setattr(settings, "RATE_LIMIT_AI_PER_IP_PER_HOUR", 10)
    second_tailor = client.post(f"/api/v1/resumes/{resume_id}/tailor", json=tailor_payload)
    assert second_tailor.status_code == 200

    blocked_daily = client.post(f"/api/v1/resumes/{resume_id}/tailor", json=tailor_payload)
    assert blocked_daily.status_code == 429

    with factory() as session:
        counts = {row.scope: row.request_count for row in session.query(ApiRateLimitCounter).all()}
        assert counts["ai_tailor_daily"] == 2


def test_concurrent_rate_limit_enforcement_never_exceeds_limit(tmp_path: Path) -> None:
    """Verify concurrent threads sharing one SQLite DB strictly respect configured quota."""
    engine, factory = _make_migrated_sqlite_session_factory(tmp_path, "concurrent_rl.db")
    cfg = Settings(
        _env_file=None,
        RATE_LIMIT_ENABLED=True,
        RATE_LIMIT_HASH_SALT="concurrency-test-salt-12345",
    )
    rule = RateLimitRule(scope="api_general", window_unit="minute", limit=5)

    def _attempt(_: int) -> int:
        req = _make_asgi_request(client_host="198.51.100.88")
        with factory() as session:
            try:
                enforce_rate_limit_rules(req, session, (rule,), app_settings=cfg)
                return 200
            except Exception as exc:
                return getattr(exc, "status_code", 500)

    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            statuses = list(pool.map(_attempt, range(12)))
        assert statuses.count(200) == 5
        assert statuses.count(429) == 7
        assert set(statuses) == {200, 429}
    finally:
        engine.dispose()


def test_fail_closed_503_when_database_unavailable_or_broken(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fail closed with HTTP 503 when DB is missing or raises SQLAlchemy errors."""
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)

    # Case 1: SessionLocal is None (inherited from conftest), rate limiting returns 503.
    with TestClient(app) as client:
        resp_no_db = client.post(
            "/api/v1/job-descriptions/analyze",
            json={"job_description_text": "Python FastAPI engineer"},
        )
        assert resp_no_db.status_code == 503

    # Case 2: Underlying SQLAlchemy OperationalError inside enforce_rate_limit_rules -> 503.
    engine, factory = _make_migrated_sqlite_session_factory(tmp_path, "broken_db.db")
    cfg = Settings(_env_file=None, RATE_LIMIT_ENABLED=True, RATE_LIMIT_HASH_SALT="salt-value-123456")
    req = _make_asgi_request(client_host="198.51.100.90")
    try:
        with factory() as session:
            with patch(
                "app.usage.rate_limiter.increment_rate_limit_counter",
                side_effect=OperationalError("stmt", {}, Exception("db down")),
            ):
                with pytest.raises(Exception) as exc_info:
                    enforce_rate_limit_rules(
                        req,
                        session,
                        (RateLimitRule(scope="api_general", window_unit="minute", limit=5),),
                        app_settings=cfg,
                    )
                assert exc_info.value.status_code == 503
    finally:
        engine.dispose()


def test_malformed_trusted_proxy_header_returns_400_over_http(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Return safe HTTP 400 when a trusted proxy sends malformed X-Forwarded-For headers."""
    engine, factory = _make_migrated_sqlite_session_factory(tmp_path, "bad_xff.db")
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(settings, "TRUSTED_PROXY_IPS", ["10.0.0.0/8"])
    monkeypatch.setattr(settings, "TRUSTED_PROXY_HOPS", 1)

    try:
        with patch("app.db.session.SessionLocal", factory), TestClient(
            app, client=("10.1.2.3", 50000)
        ) as client:
            resp = client.post(
                "/api/v1/job-descriptions/analyze",
                json={"job_description_text": "Python developer"},
                headers={"X-Forwarded-For": "not-an-ip"},
            )
            assert resp.status_code == 400
            assert resp.json()["detail"] == "Invalid client request headers."
    finally:
        engine.dispose()


def test_rate_limit_disabled_bypasses_limiter_even_without_db(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep non-DB routes functional when RATE_LIMIT_ENABLED is False."""
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", False)
    with TestClient(app) as client:
        for _ in range(5):
            resp = client.post(
                "/api/v1/job-descriptions/analyze",
                json={"job_description_text": "Python FastAPI engineer"},
            )
            assert resp.status_code == 200
