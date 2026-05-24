"""Shared data models and state-machine helpers for the pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from hashlib import sha256
import json
import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


PUBLICATION_STATUSES = (
    "discovered",
    "researched",
    "drafted",
    "reviewed",
    "scheduled",
    "published",
    "rejected",
)

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "discovered": {"researched", "rejected"},
    "researched": {"drafted", "rejected"},
    "drafted": {"reviewed", "rejected"},
    "reviewed": {"scheduled", "rejected"},
    "scheduled": {"published", "rejected"},
    "published": set(),
    "rejected": set(),
}


def utc_now_iso() -> str:
    """Return a UTC timestamp in an SQLite-friendly ISO-8601 format."""

    return datetime.now(UTC).replace(microsecond=0).isoformat()


def parse_datetime(value: str | None) -> datetime | None:
    """Parse common feed, API, and ISO timestamp formats into UTC datetimes."""

    if not value:
        return None
    text = value.strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed = parsedate_to_datetime(text)
        except (TypeError, ValueError, IndexError, OverflowError):
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def canonicalize_url(url: str | None) -> str:
    """Normalize URLs for deduplication while preserving the canonical target."""

    if not url:
        return ""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return ""
    if not parts.scheme or not parts.netloc:
        return url.strip()

    tracking_prefixes = ("utm_",)
    tracking_keys = {"fbclid", "gclid", "igshid", "mc_cid", "mc_eid", "ref"}
    filtered_query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if key not in tracking_keys and not key.startswith(tracking_prefixes)
    ]
    netloc = parts.netloc.lower()
    path = re.sub(r"/+$", "", parts.path or "/")
    query = urlencode(filtered_query, doseq=True)
    return urlunsplit((parts.scheme.lower(), netloc, path, query, ""))


def normalize_text(value: str | None) -> str:
    """Collapse text into a stable lowercase representation for matching."""

    if not value:
        return ""
    lowered = value.lower()
    lowered = re.sub(r"https?://\S+", " ", lowered)
    lowered = re.sub(r"[^a-z0-9$%]+", " ", lowered)
    return re.sub(r"\s+", " ", lowered).strip()


def stable_hash(value: str) -> str:
    """Create a short deterministic hash for database keys and filenames."""

    return sha256(value.encode("utf-8")).hexdigest()[:24]


def dumps_json(value: Any) -> str:
    """Serialize JSON consistently so artifacts are readable and deterministic."""

    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2)


def loads_json(value: str | None, default: Any) -> Any:
    """Load JSON from SQLite text columns while tolerating empty values."""

    if not value:
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default


def validate_transition(current_status: str, next_status: str) -> None:
    """Validate that a queue state transition follows the publication workflow."""

    if current_status not in ALLOWED_TRANSITIONS:
        raise ValueError(f"Unknown current status: {current_status}")
    if next_status not in PUBLICATION_STATUSES:
        raise ValueError(f"Unknown next status: {next_status}")
    if next_status == current_status:
        return
    if next_status not in ALLOWED_TRANSITIONS[current_status]:
        raise ValueError(f"Invalid transition from {current_status} to {next_status}")


@dataclass(frozen=True)
class SourceItem:
    """A single untrusted item fetched or imported from a configured source."""

    source_name: str
    source_type: str
    title: str
    url: str = ""
    author: str = ""
    content: str = ""
    published_at: str = ""
    external_id: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    def canonical_url(self) -> str:
        """Return the normalized URL used for dedupe and citations."""

        return canonicalize_url(self.url)

    def unique_key(self) -> str:
        """Build a stable key for source-item upserts."""

        external = normalize_text(self.external_id)
        if external:
            return f"{self.source_name}:{external}"
        canonical = self.canonical_url()
        if canonical:
            return f"{self.source_name}:{canonical}"
        title_key = normalize_text(self.title)[:160]
        body_key = normalize_text(self.content)[:160]
        return f"{self.source_name}:{stable_hash(title_key + '|' + body_key)}"
