"""Source adapter factory."""

from __future__ import annotations

from typing import Any

from content_pipeline.sources.base import SourceAdapter
from content_pipeline.sources.exports import JsonExportAdapter
from content_pipeline.sources.github import GitHubSourceAdapter
from content_pipeline.sources.leviathan import LeviathanFeedAdapter
from content_pipeline.sources.rss import RssSourceAdapter
from content_pipeline.sources.sample import SampleSourceAdapter


def build_source_adapters(source_configs: list[dict[str, Any]]) -> list[SourceAdapter]:
    """Instantiate adapters from config dictionaries with explicit type checks."""

    adapters: list[SourceAdapter] = []
    for config in source_configs:
        source_type = config.get("type", "")
        name = config.get("name", source_type or "source")
        if source_type == "sample":
            adapters.append(SampleSourceAdapter(name=name, path=config.get("path", "samples/mock_sources.json")))
        elif source_type == "rss":
            urls = [url for url in config.get("urls", []) if url]
            if urls:
                adapters.append(RssSourceAdapter(name=name, urls=urls))
        elif source_type == "github":
            repos = [repo for repo in config.get("repos", []) if repo]
            if repos:
                adapters.append(
                    GitHubSourceAdapter(
                        name=name,
                        repos=repos,
                        include_issues=bool(config.get("include_issues", False)),
                    )
                )
        elif source_type == "leviathan":
            url = config.get("url", "")
            if url:
                adapters.append(LeviathanFeedAdapter(name=name, url=url))
        elif source_type in {"twitter_export", "telegram_export"}:
            path = config.get("path", "")
            if path:
                adapters.append(JsonExportAdapter(name=name, source_type=source_type, path=path))
        else:
            raise ValueError(f"Unsupported source adapter type: {source_type}")
    return adapters
