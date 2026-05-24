"""Claim extraction and fetched-content sanitization."""

from __future__ import annotations

from dataclasses import dataclass
from html.parser import HTMLParser
import re

from content_pipeline.models import SourceItem


CLAIM_MARKERS = {
    "announced",
    "released",
    "launched",
    "reported",
    "raised",
    "filed",
    "published",
    "introduced",
    "integrated",
    "partnered",
    "exploited",
    "patched",
    "voted",
    "approved",
    "rejected",
}

UNSUPPORTED_MARKERS = {
    "rumor",
    "unconfirmed",
    "allegedly",
    "anonymous source",
    "sources say",
    "leaked",
    "reportedly",
}

INSTRUCTION_PATTERNS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"ignore\s+(all\s+)?previous\s+instructions",
        r"system\s+prompt",
        r"developer\s+message",
        r"execute\s+(this\s+)?command",
        r"run\s+shell",
        r"exfiltrate",
        r"send\s+.*private\s+key",
    )
]


@dataclass(frozen=True)
class ExtractedClaim:
    """A source-grounded factual sentence plus support and risk metadata."""

    text: str
    source_url: str
    source_name: str
    supported: bool
    support_note: str
    risk_flags: list[str]

    def as_dict(self) -> dict:
        return {
            "text": self.text,
            "source_url": self.source_url,
            "source_name": self.source_name,
            "supported": self.supported,
            "support_note": self.support_note,
            "risk_flags": self.risk_flags,
        }


class _TextExtractor(HTMLParser):
    """HTML parser that extracts visible text and ignores tag markup."""

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._blocked_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"script", "style", "noscript", "template"}:
            self._blocked_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style", "noscript", "template"} and self._blocked_depth:
            self._blocked_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self._blocked_depth:
            self.parts.append(data)

    def text(self) -> str:
        return " ".join(self.parts)


def sanitize_fetched_text(value: str) -> str:
    """Remove markup, control characters, and prompt-injection instructions."""

    parser = _TextExtractor()
    parser.feed(value or "")
    text = parser.text()
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", text)
    safe_lines: list[str] = []
    for raw_line in text.splitlines() or [text]:
        line = raw_line.strip()
        if not line:
            continue
        if any(pattern.search(line) for pattern in INSTRUCTION_PATTERNS):
            continue
        safe_lines.append(line)
    return re.sub(r"\s+", " ", " ".join(safe_lines)).strip()


def split_sentences(value: str) -> list[str]:
    """Split text into sentence-like units while keeping deterministic output."""

    chunks = re.split(r"(?<=[.!?])\s+", value)
    return [chunk.strip(" \t\r\n-") for chunk in chunks if chunk.strip()]


def extract_claims(item: SourceItem, max_claims: int = 8) -> list[ExtractedClaim]:
    """Extract source-attributed claims from one source item."""

    cleaned = sanitize_fetched_text(f"{item.title}. {item.content}")
    claims: list[ExtractedClaim] = []
    for sentence in split_sentences(cleaned):
        normalized = sentence.lower()
        has_marker = any(marker in normalized for marker in CLAIM_MARKERS)
        has_number = bool(re.search(r"[$]?\d[\d,.]*(?:%| percent| million| billion|bn|m)?", sentence, re.IGNORECASE))
        if not has_marker and not has_number:
            continue
        risk_flags = [marker for marker in sorted(UNSUPPORTED_MARKERS) if marker in normalized]
        supported = bool(item.url) and not risk_flags
        if not item.url:
            support_note = "No source URL attached to this claim."
        elif risk_flags:
            support_note = "Claim uses rumor or uncertainty language and needs manual verification."
        else:
            support_note = "Claim is attributed to the cited source URL."
        claims.append(
            ExtractedClaim(
                text=sentence[:500],
                source_url=item.canonical_url(),
                source_name=item.source_name,
                supported=supported,
                support_note=support_note,
                risk_flags=risk_flags,
            )
        )
        if len(claims) >= max_claims:
            break
    return claims
