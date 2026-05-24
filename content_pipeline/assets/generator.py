"""Simple asset generation from extracted research data."""

from __future__ import annotations

from pathlib import Path
import csv
import io
import json
import re
from typing import Any

from content_pipeline.models import stable_hash


NUMBER_PATTERN = re.compile(r"(?P<number>\$?\d[\d,.]*(?:%| percent| million| billion|bn|m)?)", re.IGNORECASE)


def generate_assets(topic: dict[str, Any], research: dict[str, Any], output_dir: str) -> list[dict[str, Any]]:
    """Create lightweight table/chart source files and prompt specs."""

    topic_dir = Path(output_dir) / f"topic-{topic['id']}-{stable_hash(topic['title'])[:8]}"
    topic_dir.mkdir(parents=True, exist_ok=True)
    artifacts: list[dict[str, Any]] = []

    rows = _numeric_rows(research.get("claims", []))
    if rows:
        csv_content = _rows_to_csv(rows)
        csv_path = topic_dir / "numeric-claims.csv"
        csv_path.write_text(csv_content, encoding="utf-8")
        artifacts.append(
            {
                "kind": "asset_table_csv",
                "content": csv_content,
                "path": str(csv_path),
                "metadata": {"rows": len(rows), "format": "csv"},
            }
        )

    prompt_spec = {
        "topic": topic["title"],
        "risk": research.get("risk", topic.get("risk_level")),
        "confidence": research.get("confidence", topic.get("confidence")),
        "prompt": (
            "Create an editorial image for a crypto and AI news brief. Show verifiable infrastructure "
            "motifs such as server racks, model nodes, and blockchain transaction paths. Do not include "
            "token logos, fake metrics, trading signals, price candles, or claims not present in citations."
        ),
        "negative_prompt": "no fake charts, no private keys, no wallet seed phrases, no investment advice",
        "caption_sources": research.get("primary_links", []),
    }
    prompt_path = topic_dir / "image-prompt-spec.json"
    prompt_content = json.dumps(prompt_spec, ensure_ascii=False, indent=2, sort_keys=True)
    prompt_path.write_text(prompt_content, encoding="utf-8")
    artifacts.append(
        {
            "kind": "asset_image_prompt_spec",
            "content": prompt_content,
            "path": str(prompt_path),
            "metadata": {"format": "json"},
        }
    )
    return artifacts


def _numeric_rows(claims: list[dict[str, Any]]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for claim in claims:
        for match in NUMBER_PATTERN.finditer(claim.get("text", "")):
            rows.append(
                {
                    "number": match.group("number"),
                    "claim": claim.get("text", ""),
                    "source_url": claim.get("source_url", ""),
                    "supported": str(bool(claim.get("supported"))).lower(),
                }
            )
    return rows


def _rows_to_csv(rows: list[dict[str, str]]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=["number", "claim", "source_url", "supported"])
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()
