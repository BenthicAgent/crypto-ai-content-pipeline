"""Configuration loading from JSON files, `.env`, and process environment."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
from typing import Any


def _parse_bool(value: str | bool | None, default: bool) -> bool:
    """Parse common boolean spellings used in env files and JSON configs."""

    if isinstance(value, bool):
        return value
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def _split_csv(value: str | None) -> list[str]:
    """Split comma-separated environment values while removing empty entries."""

    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def load_env_file(path: str | Path = ".env") -> dict[str, str]:
    """Load a minimal dotenv file without overriding existing environment keys."""

    env_path = Path(path)
    loaded: dict[str, str] = {}
    if not env_path.exists():
        return loaded
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
            loaded[key] = value
    return loaded


@dataclass(frozen=True)
class PipelineConfig:
    """Runtime configuration for discovery, scoring, storage, and publication."""

    database_path: str = "data/pipeline.sqlite3"
    output_dir: str = "artifacts"
    dry_run: bool = True
    allow_publish: bool = False
    score_threshold: float = 0.45
    max_topics: int = 3
    sources: list[dict[str, Any]] = field(default_factory=list)


def _read_json_config(config_path: str | Path | None) -> dict[str, Any]:
    """Read a JSON config file, returning an empty config when absent."""

    if not config_path:
        return {}
    path = Path(config_path)
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_config(config_path: str | Path | None = None, env_path: str | Path = ".env") -> PipelineConfig:
    """Merge safe defaults, optional JSON config, and environment overrides."""

    load_env_file(env_path)
    raw = _read_json_config(config_path or os.getenv("PIPELINE_CONFIG"))

    database_path = os.getenv("PIPELINE_DB", raw.get("database_path", "data/pipeline.sqlite3"))
    output_dir = os.getenv("PIPELINE_OUTPUT_DIR", raw.get("output_dir", "artifacts"))
    dry_run = _parse_bool(os.getenv("PIPELINE_DRY_RUN"), _parse_bool(raw.get("dry_run"), True))
    allow_publish = _parse_bool(
        os.getenv("PIPELINE_ALLOW_PUBLISH"),
        _parse_bool(raw.get("allow_publish"), False),
    )
    score_threshold = float(os.getenv("PIPELINE_SCORE_THRESHOLD", raw.get("score_threshold", 0.45)))
    max_topics = int(os.getenv("PIPELINE_MAX_TOPICS", raw.get("max_topics", 3)))

    sources = list(raw.get("sources", []))

    rss_urls = _split_csv(os.getenv("RSS_URLS"))
    if rss_urls:
        sources.append({"type": "rss", "name": "env-rss", "urls": rss_urls})

    github_repos = _split_csv(os.getenv("GITHUB_REPOS"))
    if github_repos:
        sources.append({"type": "github", "name": "env-github", "repos": github_repos})

    leviathan_feed_url = os.getenv("LEVIATHAN_FEED_URL")
    if leviathan_feed_url:
        sources.append({"type": "leviathan", "name": "env-leviathan", "url": leviathan_feed_url})

    twitter_export = os.getenv("TWITTER_EXPORT_PATH")
    if twitter_export:
        sources.append({"type": "twitter_export", "name": "env-twitter-export", "path": twitter_export})

    telegram_export = os.getenv("TELEGRAM_EXPORT_PATH")
    if telegram_export:
        sources.append({"type": "telegram_export", "name": "env-telegram-export", "path": telegram_export})

    if not sources:
        sources = [{"type": "sample", "name": "sample", "path": "samples/mock_sources.json"}]

    return PipelineConfig(
        database_path=database_path,
        output_dir=output_dir,
        dry_run=dry_run,
        allow_publish=allow_publish,
        score_threshold=score_threshold,
        max_topics=max_topics,
        sources=sources,
    )
