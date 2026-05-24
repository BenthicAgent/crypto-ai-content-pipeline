"""End-to-end orchestration for the content pipeline."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from content_pipeline.assets import generate_assets
from content_pipeline.config import PipelineConfig
from content_pipeline.drafting import generate_content_package
from content_pipeline.models import SourceItem, dumps_json, stable_hash
from content_pipeline.queue import QueueStore
from content_pipeline.research import research_topic
from content_pipeline.scoring import score_items
from content_pipeline.sources import build_source_adapters


class ContentPipeline:
    """Coordinate discovery, scoring, research, drafting, assets, and queue state."""

    def __init__(self, config: PipelineConfig, store: QueueStore | None = None) -> None:
        self.config = config
        self.store = store or QueueStore(config.database_path)

    def run(self, reset: bool = False) -> dict[str, Any]:
        """Run one dry-run pipeline cycle and leave drafts in the review queue."""

        if reset:
            self.store.reset()

        source_errors: list[str] = []
        discovered = self.discover(source_errors)
        persisted = self._persist_source_items(discovered, source_errors)

        existing_fingerprints = self.store.existing_topic_fingerprints()
        candidates = score_items(discovered, persisted, existing_fingerprints=existing_fingerprints)
        topic_ids = [self.store.upsert_topic(candidate.to_record()) for candidate in candidates]

        selected = [
            self.store.get_topic(topic_id)
            for topic_id in topic_ids
            if self.store.get_topic(topic_id)["total_score"] >= self.config.score_threshold
        ][: self.config.max_topics]

        drafted: list[dict[str, Any]] = []
        for topic in selected:
            if topic["status"] != "discovered":
                continue
            drafted.append(self.research_and_draft(topic["id"]))

        queue = self.store.list_topics(status="drafted", limit=100)
        return {
            "sources_configured": len(self.config.sources),
            "source_items_discovered": len(discovered),
            "source_items_persisted": len(persisted),
            "source_errors": source_errors,
            "topics_scored": len(candidates),
            "topics_selected": len(selected),
            "drafted_topics": drafted,
            "review_queue_count": len(queue),
            "dry_run": self.config.dry_run,
            "allow_publish": self.config.allow_publish,
        }

    def discover(self, source_errors: list[str] | None = None) -> list[SourceItem]:
        """Fetch all configured sources and report adapter errors explicitly."""

        errors = source_errors if source_errors is not None else []
        adapters = build_source_adapters(self.config.sources)
        items: list[SourceItem] = []
        for adapter in adapters:
            try:
                items.extend(adapter.fetch())
            except Exception as exc:
                errors.append(f"{adapter.name} ({adapter.source_type}): {exc}")
        if not items and errors:
            raise RuntimeError("All configured sources failed: " + "; ".join(errors))
        return items

    def research_and_draft(self, topic_id: int) -> dict[str, Any]:
        """Create research notes, content package artifacts, and asset specs."""

        topic = self.store.get_topic(topic_id)
        items = self.store.get_source_items_for_topic(topic_id)
        if not items:
            raise RuntimeError(f"Topic {topic_id} has no linked source items.")

        research = research_topic(topic, items)
        research_path = self._write_topic_file(topic, "research-note.json", dumps_json(research))
        self.store.add_artifact(
            topic_id=topic_id,
            kind="research_note",
            content=dumps_json(research),
            metadata={"confidence": research["confidence"], "risk": research["risk"]},
            path=research_path,
        )
        self.store.update_topic_status(topic_id, "researched")
        researched_topic = self.store.get_topic(topic_id)

        package = generate_content_package(researched_topic, research)
        package_path = self._write_topic_file(researched_topic, "content-package.json", dumps_json(package))
        self.store.add_artifact(
            topic_id=topic_id,
            kind="content_package",
            content=dumps_json(package),
            metadata={"confidence": package["confidence"], "risk": package["risk"]},
            path=package_path,
        )
        self.store.add_artifact(topic_id, "brief", package["brief"], {"format": "markdown"})
        self.store.add_artifact(
            topic_id,
            "short_video_script_outline",
            dumps_json(package["short_video_script_outline"]),
            {"format": "json"},
        )
        self.store.add_artifact(
            topic_id,
            "tweet_thread_draft",
            dumps_json(package["tweet_thread_draft"]),
            {"format": "json"},
        )
        self.store.add_artifact(
            topic_id,
            "ln_style_post_draft",
            package["ln_style_post_draft"],
            {"format": "text"},
        )

        for artifact in generate_assets(researched_topic, research, self.config.output_dir):
            self.store.add_artifact(
                topic_id=topic_id,
                kind=artifact["kind"],
                content=artifact["content"],
                metadata=artifact["metadata"],
                path=artifact["path"],
            )

        drafted_topic = self.store.update_topic_status(topic_id, "drafted")
        return {
            "topic_id": drafted_topic["id"],
            "title": drafted_topic["title"],
            "status": drafted_topic["status"],
            "total_score": drafted_topic["total_score"],
            "confidence": package["confidence"],
            "risk": package["risk"],
            "content_package_path": package_path,
        }

    def _persist_source_items(self, items: list[SourceItem], source_errors: list[str]) -> dict[str, int]:
        """Validate and store source items, returning unique keys to row ids."""

        persisted: dict[str, int] = {}
        for item in items:
            if not (item.title.strip() or item.content.strip()):
                source_errors.append(f"{item.source_name}: skipped empty source item {item.external_id}")
                continue
            persisted[item.unique_key()] = self.store.upsert_source_item(item)
        return persisted

    def _write_topic_file(self, topic: dict[str, Any], filename: str, content: str) -> str:
        """Write human-inspectable artifacts under the configured output directory."""

        safe_title = stable_hash(topic.get("title", "topic"))[:8]
        topic_dir = Path(self.config.output_dir) / f"topic-{topic['id']}-{safe_title}"
        topic_dir.mkdir(parents=True, exist_ok=True)
        path = topic_dir / filename
        path.write_text(content, encoding="utf-8")
        return str(path)
