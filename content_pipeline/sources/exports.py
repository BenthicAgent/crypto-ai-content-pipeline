"""Adapters for local Twitter/X and Telegram JSON exports."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from content_pipeline.models import SourceItem
from content_pipeline.sources.base import SourceAdapter


class JsonExportAdapter(SourceAdapter):
    """Import local message exports without requiring live platform credentials."""

    def __init__(self, name: str, source_type: str, path: str) -> None:
        super().__init__(name=name, source_type=source_type)
        self.path = Path(path)

    def fetch(self) -> Iterable[SourceItem]:
        if not self.path.exists():
            raise FileNotFoundError(f"{self.source_type} export file not found: {self.path}")
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        records = payload.get("items", payload if isinstance(payload, list) else [])
        for index, record in enumerate(records):
            text = record.get("text") or record.get("content") or record.get("message") or ""
            title = record.get("title") or text[:120] or f"{self.source_type} item {index + 1}"
            yield SourceItem(
                source_name=self.name,
                source_type=self.source_type,
                title=title.strip(),
                url=(record.get("url") or record.get("link") or "").strip(),
                author=(record.get("author") or record.get("username") or record.get("channel") or "").strip(),
                content=text.strip(),
                published_at=(record.get("published_at") or record.get("date") or "").strip(),
                external_id=str(record.get("id") or record.get("external_id") or index),
                raw=record,
            )
