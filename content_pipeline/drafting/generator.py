"""Deterministic content-package generation from research notes."""

from __future__ import annotations

from typing import Any


def generate_content_package(topic: dict[str, Any], research: dict[str, Any]) -> dict[str, Any]:
    """Generate a cited brief, script outline, thread draft, LN-style post, and asset plan."""

    citations = research.get("primary_links", [])
    supported_claims = [claim for claim in research.get("claims", []) if claim.get("supported")]
    unsupported_claims = research.get("unsupported_or_rumor_claims", [])
    confidence = research.get("confidence", topic.get("confidence", "low"))
    risk = research.get("risk", topic.get("risk_level", "medium"))

    brief = _brief(topic, supported_claims, unsupported_claims, citations, confidence, risk)
    script = _script_outline(topic, supported_claims, unsupported_claims, citations)
    thread = _thread_draft(topic, supported_claims, unsupported_claims, citations, confidence, risk)
    ln_post = _ln_style_post(topic, supported_claims, unsupported_claims, citations, confidence, risk)
    asset_plan = _asset_plan(topic, supported_claims, citations)

    return {
        "topic_id": topic.get("id"),
        "topic_title": topic.get("title"),
        "confidence": confidence,
        "risk": risk,
        "citations": citations,
        "brief": brief,
        "short_video_script_outline": script,
        "tweet_thread_draft": thread,
        "ln_style_post_draft": ln_post,
        "asset_plan": asset_plan,
        "drafting_policy": (
            "Drafts only use extracted source claims and preserve citations. Unsupported claims are "
            "flagged instead of being rewritten as facts."
        ),
    }


def _brief(
    topic: dict[str, Any],
    claims: list[dict[str, Any]],
    unsupported: list[dict[str, Any]],
    citations: list[str],
    confidence: str,
    risk: str,
) -> str:
    claim_lines = "\n".join(f"- {claim['text']} [{claim['source_url']}]" for claim in claims[:4]) or "- No supported claims extracted yet."
    unsupported_lines = "\n".join(f"- {claim['text']} [{claim.get('source_url', 'no URL')}]" for claim in unsupported[:3]) or "- None flagged."
    citation_lines = "\n".join(f"- {url}" for url in citations) or "- No citations available."
    return (
        f"Title: {topic.get('title')}\n"
        f"Confidence: {confidence}\n"
        f"Risk: {risk}\n\n"
        f"Concise brief:\n{topic.get('summary') or topic.get('title')}\n\n"
        f"Supported claims:\n{claim_lines}\n\n"
        f"Unsupported or rumor claims:\n{unsupported_lines}\n\n"
        f"Citations:\n{citation_lines}\n"
    )


def _script_outline(
    topic: dict[str, Any],
    claims: list[dict[str, Any]],
    unsupported: list[dict[str, Any]],
    citations: list[str],
) -> list[dict[str, str]]:
    first_claim = claims[0]["text"] if claims else "source material is not strong enough for a hard factual hook yet"
    second_claim = claims[1]["text"] if len(claims) > 1 else "the angle needs human review before publication"
    caution = unsupported[0]["text"] if unsupported else "no rumor-language claims were extracted"
    return [
        {"time": "0-5s", "beat": "Hook", "line": f"{topic.get('title')} is worth watching because {first_claim}"},
        {"time": "5-20s", "beat": "Context", "line": second_claim},
        {"time": "20-35s", "beat": "Source check", "line": f"Citation count: {len(citations)}. Risk note: {caution}"},
        {"time": "35-45s", "beat": "Close", "line": "Frame this as a sourced watch item, not a trade recommendation."},
    ]


def _thread_draft(
    topic: dict[str, Any],
    claims: list[dict[str, Any]],
    unsupported: list[dict[str, Any]],
    citations: list[str],
    confidence: str,
    risk: str,
) -> list[str]:
    tweets = [
        f"{topic.get('title')}\n\nConfidence: {confidence}. Risk: {risk}.",
    ]
    for claim in claims[:3]:
        tweets.append(f"Claim: {claim['text']}\nSource: {claim['source_url']}")
    if unsupported:
        tweets.append(f"Do not treat this as confirmed: {unsupported[0]['text']}")
    if citations:
        tweets.append("Primary links:\n" + "\n".join(citations[:4]))
    return tweets


def _ln_style_post(
    topic: dict[str, Any],
    claims: list[dict[str, Any]],
    unsupported: list[dict[str, Any]],
    citations: list[str],
    confidence: str,
    risk: str,
) -> str:
    headline = _ln_headline(topic.get("title", "Crypto AI topic"))
    source_url = citations[0] if citations else "NO_SOURCE_URL"
    strongest_claim = claims[0]["text"] if claims else "Supported claim extraction needs manual review before posting."
    caution = (
        f"Manual check: {unsupported[0]['text']}"
        if unsupported
        else "Manual check: verify source freshness and context before scheduling."
    )
    return (
        f"HEADLINE: {headline}\n"
        f"CHARS: {len(headline)}\n"
        f"SOURCE: {source_url}\n"
        f"CONFIDENCE: {confidence}\n"
        f"RISK: {risk}\n"
        f"POST DRAFT:\n{strongest_claim}\n\n{caution}"
    )


def _asset_plan(topic: dict[str, Any], claims: list[dict[str, Any]], citations: list[str]) -> dict[str, Any]:
    return {
        "chart_or_table": "Generate a table from extracted numeric claims when present.",
        "image_prompt_spec": (
            "Editorial image prompt: abstract but literal crypto and AI infrastructure scene, no logos, "
            "no fake charts, no implied token price claims, cite source URLs in caption metadata."
        ),
        "caption_sources": citations,
        "claim_count": len(claims),
        "topic": topic.get("title"),
    }


def _ln_headline(title: str) -> str:
    cleaned = " ".join(title.replace("@", "").replace("\n", " ").split()).rstrip(".")
    if not cleaned:
        cleaned = "Crypto AI pipeline draws source-first review"
    headline = f"{cleaned} puts crypto AI narrative under source-first review"
    if len(headline) < 75:
        headline = f"{headline}, separating signal from CT bait"
    if len(headline) > 150:
        headline = headline[:147].rsplit(" ", 1)[0] + "..."
    return headline[:1].upper() + headline[1:]
