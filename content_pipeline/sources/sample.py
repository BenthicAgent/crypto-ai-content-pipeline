"""Sample-data adapter used by the default dry-run pipeline."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from content_pipeline.models import SourceItem
from content_pipeline.sources.base import SourceAdapter


class SampleSourceAdapter(SourceAdapter):
    """Load deterministic mock data that exercises all core pipeline stages."""

    def __init__(self, name: str, path: str) -> None:
        super().__init__(name=name, source_type="sample")
        self.path = Path(path)

    def fetch(self) -> Iterable[SourceItem]:
        if not self.path.exists():
            raise FileNotFoundError(f"Sample source file not found: {self.path}")
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        for index, record in enumerate(payload.get("items", [])):
            yield SourceItem(
                source_name=record.get("source_name", self.name),
                source_type=record.get("source_type", "sample"),
                title=record.get("title", "").strip(),
                url=record.get("url", "").strip(),
                author=record.get("author", "").strip(),
                content=record.get("content", "").strip(),
                published_at=record.get("published_at", "").strip(),
                external_id=record.get("external_id", f"sample-{index}"),
                raw=record,
            )
