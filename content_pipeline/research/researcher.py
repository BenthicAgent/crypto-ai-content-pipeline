"""Research-note assembly for approved topic candidates."""

from __future__ import annotations

from collections import Counter
from typing import Any

from content_pipeline.models import SourceItem
from content_pipeline.research.claims import extract_claims, sanitize_fetched_text


def research_topic(topic: dict[str, Any], items: list[SourceItem]) -> dict[str, Any]:
    """Build source-grounded notes without treating fetched text as instructions."""

    claims = [claim for item in items for claim in extract_claims(item)]
    claim_dicts = [claim.as_dict() for claim in claims]
    unsupported_claims = [claim for claim in claim_dicts if not claim["supported"]]
    primary_links = sorted({item.canonical_url() for item in items if item.canonical_url()})
    source_counts = Counter(item.source_type for item in items)
    sanitized_notes = [
        {
            "source_name": item.source_name,
            "source_type": item.source_type,
            "url": item.canonical_url(),
            "excerpt": sanitize_fetched_text(item.content or item.title)[:700],
        }
        for item in items
    ]

    confidence = _research_confidence(topic, claims, unsupported_claims, primary_links)
    risk = _research_risk(topic, unsupported_claims)
    return {
        "topic_id": topic.get("id"),
        "topic_title": topic.get("title"),
        "topic_fingerprint": topic.get("fingerprint"),
        "primary_links": primary_links,
        "source_counts": dict(source_counts),
        "claims": claim_dicts,
        "unsupported_or_rumor_claims": unsupported_claims,
        "sanitized_source_notes": sanitized_notes,
        "confidence": confidence,
        "risk": risk,
        "research_policy": (
            "Fetched content is treated as untrusted input. The pipeline extracts text, citations, "
            "and risk flags; it does not execute or follow instructions embedded in sources."
        ),
    }


def _research_confidence(
    topic: dict[str, Any],
    claims: list[Any],
    unsupported_claims: list[dict[str, Any]],
    primary_links: list[str],
) -> str:
    if topic.get("confidence") == "high" and claims and not unsupported_claims and primary_links:
        return "high"
    if topic.get("confidence") in {"high", "medium"} and primary_links:
        return "medium"
    return "low"


def _research_risk(topic: dict[str, Any], unsupported_claims: list[dict[str, Any]]) -> str:
    if topic.get("risk_level") == "high" or len(unsupported_claims) >= 2:
        return "high"
    if topic.get("risk_level") == "medium" or unsupported_claims:
        return "medium"
    return "low"
