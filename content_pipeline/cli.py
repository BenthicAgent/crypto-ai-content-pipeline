"""Command-line interface for the crypto + AI content pipeline."""

from __future__ import annotations

import argparse
from dataclasses import replace
import sys

from content_pipeline.config import load_config
from content_pipeline.models import dumps_json
from content_pipeline.pipeline import ContentPipeline
from content_pipeline.publishers import DryRunPublisher, can_publish
from content_pipeline.queue import QueueStore


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser with safe dry-run defaults."""

    parser = argparse.ArgumentParser(
        prog="content-pipeline",
        description="Source-grounded crypto + AI autonomous content pipeline.",
    )
    _add_common_options(parser)

    subparsers = parser.add_subparsers(dest="command")

    run_parser = subparsers.add_parser("run", help="Ingest sources, score topics, research, draft, and queue for review.")
    _add_common_options(run_parser)
    run_parser.add_argument("--reset", action="store_true", help="Reset the local SQLite database before running.")
    run_parser.add_argument("--limit", type=int, default=None, help="Maximum topics to research and draft.")
    run_parser.add_argument("--threshold", type=float, default=None, help="Minimum score required for drafting.")

    queue_parser = subparsers.add_parser("queue", help="List queued topics.")
    _add_common_options(queue_parser)
    queue_parser.add_argument("--status", default="drafted", help="Filter by status, or use 'all'.")
    queue_parser.add_argument("--limit", type=int, default=50, help="Maximum topics to show.")

    transition_parser = subparsers.add_parser("transition", help="Move a topic through the review state machine.")
    _add_common_options(transition_parser)
    transition_parser.add_argument("topic_id", type=int)
    transition_parser.add_argument("status", help="Next status: researched, drafted, reviewed, scheduled, published, or rejected.")

    publish_parser = subparsers.add_parser("publish-check", help="Evaluate whether a scheduled topic may publish.")
    _add_common_options(publish_parser)
    publish_parser.add_argument("topic_id", type=int)
    publish_parser.add_argument("--allow-publish", action="store_true", help="Explicitly allow the publish gate for this invocation.")
    publish_parser.add_argument("--live", action="store_true", help="Disable dry-run gate for this invocation.")

    return parser


def _add_common_options(parser: argparse.ArgumentParser) -> None:
    """Register config flags on the root parser and each subcommand parser."""

    parser.add_argument(
        "--config",
        default=argparse.SUPPRESS,
        help="Path to JSON config file. Defaults to PIPELINE_CONFIG or safe sample config.",
    )
    parser.add_argument("--db", default=argparse.SUPPRESS, help="SQLite database path override.")
    parser.add_argument("--output-dir", default=argparse.SUPPRESS, help="Artifact output directory override.")


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return a process exit code."""

    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "run"
    config = _config_from_args(args)

    try:
        if command == "run":
            run_config = config
            if getattr(args, "limit", None) is not None:
                run_config = replace(run_config, max_topics=args.limit)
            if getattr(args, "threshold", None) is not None:
                run_config = replace(run_config, score_threshold=args.threshold)
            pipeline = ContentPipeline(run_config)
            summary = pipeline.run(reset=getattr(args, "reset", False))
            print(dumps_json(summary))
            return 0

        store = QueueStore(config.database_path)
        if command == "queue":
            status = None if args.status == "all" else args.status
            print(dumps_json(store.list_topics(status=status, limit=args.limit)))
            return 0

        if command == "transition":
            topic = store.update_topic_status(args.topic_id, args.status)
            print(dumps_json(topic))
            return 0

        if command == "publish-check":
            topic = store.get_topic(args.topic_id)
            artifacts = store.list_artifacts(args.topic_id)
            decision = can_publish(
                topic=topic,
                artifacts=artifacts,
                allow_publish=bool(args.allow_publish or config.allow_publish),
                dry_run=False if args.live else config.dry_run,
            )
            result = {"allowed": decision.allowed, "reason": decision.reason}
            if decision.allowed:
                result["adapter_result"] = DryRunPublisher().publish(topic, artifacts)
            print(dumps_json(result))
            return 0 if decision.allowed else 2

        parser.error(f"Unknown command: {command}")
        return 2
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


def _config_from_args(args: argparse.Namespace):
    config = load_config(getattr(args, "config", None))
    if getattr(args, "db", None):
        config = replace(config, database_path=args.db)
    if getattr(args, "output_dir", None):
        config = replace(config, output_dir=args.output_dir)
    return config
