"""Screen text sanitization and prompt-injection tagging for untrusted UI labels.

Web pages, emails and chat windows can place adversarial text inside control
labels or field values (newline spoofing, Unicode bidirectional overrides, or
imperative instructions telling the model to ignore the user's request). This
module strips spoofing characters and flags likely injection text so both Live
and planner prompts treat on-screen text strictly as data.
"""

from __future__ import annotations

import re

# ASCII control chars (except space), C1 controls, zero-width and Unicode bidi overrides.
_SPOOF = re.compile(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]")

# High-signal imperative override phrases that do not belong in normal UI labels.
_INJECTION = re.compile(
    r"\b(?:"
    r"(?:ignore|disregard|forget|override)\s+(?:all\s+|any\s+)?(?:previous|prior|earlier|above|system)\s+"
    r"(?:instructions?|prompts?|rules?|directions?)\b|"
    r"(?:new|updated|real)\s+(?:system\s+)?instructions?\s*:|"
    r"system\s+prompt\s*:|"
    r"you\s+are\s+now\s+(?:a|an|in)\b|"
    r"(?:bypass|disable|ignore)\s+(?:the\s+)?(?:safety|security|confirmation)\s+(?:gate|check|checks|rules?)\b"
    r")",
    re.I,
)


def sanitize_screen_text(text: str) -> str:
    """Collapse control chars, newlines and Unicode bidi overrides to plain single-line text."""
    if not text:
        return ""
    cleaned = _SPOOF.sub(" ", text)
    return " ".join(cleaned.split())


def looks_like_injection(text: str) -> bool:
    """True when untrusted UI text contains an explicit prompt-injection override phrase."""
    if not text or len(text) < 12:
        return False
    return bool(_INJECTION.search(sanitize_screen_text(text)))
