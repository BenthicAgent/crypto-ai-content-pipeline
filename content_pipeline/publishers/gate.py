"""Publication gate that prevents blind autoposting."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class PublishDecision:
    """Decision result returned by the publish gate."""

    allowed: bool
    reason: str


def can_publish(topic: dict[str, Any], artifacts: list[dict[str, Any]], allow_publish: bool, dry_run: bool) -> PublishDecision:
    """Allow publication only after explicit scheduling and safe configuration."""

    if dry_run:
        return PublishDecision(False, "Dry-run mode is enabled.")
    if not allow_publish:
        return PublishDecision(False, "Publishing is disabled by configuration.")
    if topic.get("status") != "scheduled":
        return PublishDecision(False, f"Topic status must be scheduled, not {topic.get('status')}.")
    if topic.get("risk_level") == "high":
        return PublishDecision(False, "High-risk topics require manual handling outside the autopublish path.")
    if not any(artifact.get("kind") == "content_package" for artifact in artifacts):
        return PublishDecision(False, "No content package artifact exists.")
    if not topic.get("urls"):
        return PublishDecision(False, "Topic has no citations/source URLs.")
    return PublishDecision(True, "Publish adapter may run.")
