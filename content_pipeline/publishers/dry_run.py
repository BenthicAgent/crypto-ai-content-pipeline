"""Dry-run publisher implementation used for verification."""

from __future__ import annotations

from typing import Any

from content_pipeline.publishers.base import PublisherAdapter


class DryRunPublisher(PublisherAdapter):
    """Return publish metadata without sending content to an external system."""

    def publish(self, topic: dict[str, Any], artifacts: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "published": False,
            "adapter": "dry_run",
            "topic_id": topic.get("id"),
            "artifact_count": len(artifacts),
            "message": "Dry-run publisher did not send external requests.",
        }
