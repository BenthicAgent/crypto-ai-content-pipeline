"""Topic deduplication and scoring for crypto + AI relevance."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
import re
from statistics import mean

from content_pipeline.models import SourceItem, normalize_text, parse_datetime, stable_hash


CRYPTO_TERMS = {
    "crypto",
    "ethereum",
    "bitcoin",
    "defi",
    "dao",
    "token",
    "stablecoin",
    "wallet",
    "onchain",
    "chain",
    "rollup",
    "zk",
    "airdrop",
    "staking",
    "smart contract",
    "solana",
    "base",
}

AI_TERMS = {
    "ai",
    "agent",
    "agents",
    "autonomous",
    "llm",
    "model",
    "models",
    "inference",
    "openai",
    "anthropic",
    "gpu",
    "dataset",
    "machine learning",
    "neural",
}

RISK_TERMS = {
    "rumor",
    "unconfirmed",
    "allegedly",
    "anonymous source",
    "leak",
    "leaked",
    "100x",
    "guaranteed",
    "pump",
    "private key",
    "seed phrase",
    "insider",
}

SOURCE_QUALITY = {
    "github_release": 0.92,
    "github_issue": 0.78,
    "leviathan": 0.86,
    "rss": 0.72,
    "twitter_export": 0.48,
    "telegram_export": 0.45,
    "sample": 0.70,
}


@dataclass(frozen=True)
class TopicCandidate:
    """A deduped, scored topic candidate ready for persistence."""

    fingerprint: str
    title: str
    summary: str
    urls: list[str]
    source_item_ids: list[int]
    relevance_score: float
    freshness_score: float
    source_quality_score: float
    novelty_score: float
    risk_score: float
    total_score: float
    confidence: str
    risk_level: str

    def to_record(self) -> dict:
        """Convert the candidate into a storage-friendly dictionary."""

        return {
            "fingerprint": self.fingerprint,
            "title": self.title,
            "summary": self.summary,
            "urls": self.urls,
            "source_item_ids": self.source_item_ids,
            "relevance_score": self.relevance_score,
            "freshness_score": self.freshness_score,
            "source_quality_score": self.source_quality_score,
            "novelty_score": self.novelty_score,
            "risk_score": self.risk_score,
            "total_score": self.total_score,
            "confidence": self.confidence,
            "risk_level": self.risk_level,
            "status": "discovered",
        }


def topic_fingerprint(item: SourceItem) -> str:
    """Compute the dedupe fingerprint for a source item."""

    canonical_url = item.canonical_url()
    if canonical_url:
        return stable_hash(canonical_url)
    normalized_title = normalize_text(item.title)
    if normalized_title:
        return stable_hash(normalized_title[:180])
    return stable_hash(normalize_text(item.content)[:220])


def dedupe_source_items(items: list[SourceItem]) -> dict[str, list[SourceItem]]:
    """Group items by canonical URL or normalized title to reduce repeats."""

    groups: dict[str, list[SourceItem]] = {}
    for item in items:
        groups.setdefault(topic_fingerprint(item), []).append(item)
    return groups


def score_items(
    items: list[SourceItem],
    source_item_ids: dict[str, int],
    existing_fingerprints: set[str] | None = None,
    now: datetime | None = None,
) -> list[TopicCandidate]:
    """Deduplicate items and assign relevance, freshness, quality, novelty, and risk scores."""

    now = now or datetime.now(UTC)
    existing_fingerprints = existing_fingerprints or set()
    candidates: list[TopicCandidate] = []
    for fingerprint, group in dedupe_source_items(items).items():
        representative = _pick_representative(group)
        combined_text = " ".join([item.title + " " + item.content for item in group])
        relevance = _relevance_score(combined_text)
        freshness = mean(_freshness_score(item.published_at, now) for item in group)
        quality = mean(SOURCE_QUALITY.get(item.source_type, 0.55) for item in group)
        novelty = 0.25 if fingerprint in existing_fingerprints else 1.0
        risk = _risk_score(combined_text)
        total = round(
            (0.36 * relevance)
            + (0.22 * freshness)
            + (0.20 * quality)
            + (0.14 * novelty)
            + (0.08 * (1.0 - risk)),
            4,
        )
        risk_level = "high" if risk >= 0.62 else "medium" if risk >= 0.32 else "low"
        confidence = _confidence(relevance, quality, risk, len(group))
        urls = sorted({item.canonical_url() for item in group if item.canonical_url()})
        ids = [source_item_ids[item.unique_key()] for item in group if item.unique_key() in source_item_ids]
        candidates.append(
            TopicCandidate(
                fingerprint=fingerprint,
                title=representative.title.strip() or "Untitled topic",
                summary=_summary_from_item(representative),
                urls=urls,
                source_item_ids=ids,
                relevance_score=round(relevance, 4),
                freshness_score=round(freshness, 4),
                source_quality_score=round(quality, 4),
                novelty_score=round(novelty, 4),
                risk_score=round(risk, 4),
                total_score=total,
                confidence=confidence,
                risk_level=risk_level,
            )
        )
    return sorted(candidates, key=lambda candidate: candidate.total_score, reverse=True)


def _pick_representative(items: list[SourceItem]) -> SourceItem:
    """Prefer the richest item as the visible title and summary source."""

    return max(items, key=lambda item: (bool(item.url), len(item.title), len(item.content)))


def _summary_from_item(item: SourceItem) -> str:
    text = normalize_whitespace(item.content or item.title)
    return text[:280]


def normalize_whitespace(value: str) -> str:
    """Normalize internal whitespace without lowercasing the visible summary."""

    return re.sub(r"\s+", " ", value).strip()


def _term_hits(text: str, terms: set[str]) -> int:
    normalized = normalize_text(text)
    return sum(1 for term in terms if term in normalized)


def _relevance_score(text: str) -> float:
    crypto_hits = _term_hits(text, CRYPTO_TERMS)
    ai_hits = _term_hits(text, AI_TERMS)
    if crypto_hits and ai_hits:
        return min(1.0, 0.55 + (0.05 * min(crypto_hits + ai_hits, 9)))
    if crypto_hits or ai_hits:
        return min(0.48, 0.20 + (0.04 * min(crypto_hits + ai_hits, 7)))
    return 0.05


def _freshness_score(value: str, now: datetime) -> float:
    published = parse_datetime(value)
    if not published:
        return 0.45
    age_days = max(0.0, (now - published).total_seconds() / 86400)
    if age_days <= 1:
        return 1.0
    if age_days <= 3:
        return 0.85
    if age_days <= 7:
        return 0.68
    if age_days <= 30:
        return 0.38
    return 0.12


def _risk_score(text: str) -> float:
    normalized = normalize_text(text)
    hits = sum(1 for term in RISK_TERMS if term in normalized)
    if hits == 0:
        return 0.08
    return min(1.0, 0.20 + (0.18 * hits))


def _confidence(relevance: float, quality: float, risk: float, source_count: int) -> str:
    if relevance >= 0.75 and quality >= 0.72 and risk < 0.32:
        return "high"
    if relevance >= 0.50 and quality >= 0.50 and risk < 0.62 and source_count >= 1:
        return "medium"
    return "low"
