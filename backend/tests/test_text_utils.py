from datetime import UTC

from app.core.text_utils import (
    EMAIL_RE,
    PHONE_RE,
    clean_multiline,
    clean_optional_multiline,
    clean_optional_single_line,
    clean_single_line,
    deduplicate_pipe_segments,
    extract_bullet_body,
    is_bullet_line,
    merge_pipe_segment,
)
from app.db.base import utc_now


def test_clean_single_line_and_optional() -> None:
    assert clean_single_line("  Hello\x00\x07   world\t\n!  ") == "Hello world !"
    assert clean_optional_single_line(None) is None
    assert clean_optional_single_line("   \x00  ") is None
    assert clean_optional_single_line("  Backend  Engineer ") == "Backend Engineer"


def test_clean_multiline_and_optional() -> None:
    raw = "\n\n  First line\x01  \r\n\r\n  Second   line \n\n"
    assert clean_multiline(raw) == "First line\n\nSecond line"
    assert clean_optional_multiline(None) is None
    assert clean_optional_multiline("\n  \r\n") is None
    assert clean_optional_multiline("Line 1\nLine 2") == "Line 1\nLine 2"


def test_email_and_phone_regex() -> None:
    assert EMAIL_RE.search("Contact: jane.doe+dev@example.co.uk") is not None
    assert EMAIL_RE.search("not-an-email@") is None
    assert PHONE_RE.search("Phone: +1 (415) 555-0199") is not None
    assert PHONE_RE.search("Short 123") is None


def test_bullet_detection_and_extraction() -> None:
    assert is_bullet_line("  - Built FastAPI service")
    assert is_bullet_line("• Scaled PostgreSQL reads")
    assert is_bullet_line("1. Automated CI checks")
    assert not is_bullet_line("Plain sentence")

    assert extract_bullet_body("- Built FastAPI service") == "Built FastAPI service"
    assert extract_bullet_body("2) Reduced latency by 30%") == "Reduced latency by 30%"
    assert extract_bullet_body("Plain sentence") is None


def test_pipe_segment_deduplication_and_merging() -> None:
    assert (
        deduplicate_pipe_segments(" Acme Corp | Senior Eng | acme corp | 2024 ")
        == "Acme Corp | Senior Eng | 2024"
    )
    assert deduplicate_pipe_segments("Solo Role") == "Solo Role"

    assert merge_pipe_segment(None, "Acme Corp") == "Acme Corp"
    assert merge_pipe_segment("Acme Corp", "acme corp") == "Acme Corp"
    assert merge_pipe_segment("Acme Corp", "2024") == "Acme Corp | 2024"


def test_utc_now_is_timezone_aware() -> None:
    now = utc_now()
    assert now.tzinfo is UTC
