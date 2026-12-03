"""Shared deterministic text, regex, and bullet normalization utilities."""

import re

CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d)")

# Bullet markers shared across section detection, JD parsing, tailoring, recommendations, and PDF export.
BULLET_PREFIX_RE = re.compile(r"^(?:[•●▪◦‣∙·\-*]|\d+[.)])\s+")
BULLET_BODY_RE = re.compile(r"^(?:[•●▪◦‣∙·\-*]|\d+[.)])\s+(.+)$")


def clean_single_line(value: str) -> str:
    """Strip unsafe control characters and normalize single-line whitespace."""
    cleaned = CONTROL_CHARS_RE.sub("", value)
    return " ".join(cleaned.split()).strip()


def clean_multiline(value: str) -> str:
    """Strip unsafe control characters while preserving meaningful line breaks."""
    cleaned = CONTROL_CHARS_RE.sub("", value)
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    lines = [" ".join(line.split()) for line in cleaned.split("\n")]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines).strip()


def clean_optional_single_line(value: str | None) -> str | None:
    """Clean optional single-line text, returning None when blank."""
    if value is None:
        return None
    normalized = clean_single_line(value)
    return normalized or None


def clean_optional_multiline(value: str | None) -> str | None:
    """Clean optional multiline text, returning None when blank."""
    if value is None:
        return None
    normalized = clean_multiline(value)
    return normalized or None


def is_bullet_line(line: str) -> bool:
    """Return True if a stripped line starts with a recognized bullet or list prefix."""
    return bool(BULLET_PREFIX_RE.match(line.strip()))


def extract_bullet_body(line: str) -> str | None:
    """Return stripped bullet body text if ``line`` begins with a bullet marker, else None."""
    match = BULLET_BODY_RE.match(line.strip())
    if not match:
        return None
    body = match.group(1).strip()
    return body or None


def deduplicate_pipe_segments(value: str) -> str:
    """Deduplicate ``|``-delimited header segments case-insensitively preserving order."""
    cleaned = clean_single_line(value)
    if "|" not in cleaned:
        return cleaned
    parts: list[str] = []
    seen: set[str] = set()
    for raw_part in cleaned.split("|"):
        part = raw_part.strip()
        if not part:
            continue
        key = part.lower()
        if key not in seen:
            seen.add(key)
            parts.append(part)
    return " | ".join(parts)


def merge_pipe_segment(existing: str | None, segment: str) -> str:
    """Append a segment to a ``|``-delimited header only when not already present."""
    if not existing:
        return segment
    parts = [part.strip() for part in existing.split("|") if part.strip()]
    if any(part.lower() == segment.lower() for part in parts):
        return existing
    return f"{existing} | {segment}"
