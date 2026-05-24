"""Leviathan News feed adapter for public JSON endpoints."""

from __future__ import annotations

import json
from typing import Iterable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from content_pipeline.models import SourceItem
from content_pipeline.sources.base import SourceAdapter


class LeviathanFeedAdapter(SourceAdapter):
    """Fetch a JSON article feed and normalize common article fields."""

    def __init__(self, name: str, url: str, timeout: float = 12.0) -> None:
        super().__init__(name=name, source_type="leviathan")
        self.url = url
        self.timeout = timeout

    def fetch(self) -> Iterable[SourceItem]:
        if not self.url.startswith(("http://", "https://")):
            raise ValueError(f"Leviathan feed URL must be http(s): {self.url}")
        request = Request(self.url, headers={"User-Agent": "benthic-content-pipeline/0.1"})
        try:
            with urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Failed to fetch Leviathan feed {self.url}: {exc}") from exc

        records = payload.get("articles") or payload.get("items") or payload if isinstance(payload, list) else []
        for index, article in enumerate(records):
            url = article.get("url") or article.get("link") or article.get("canonicalUrl") or ""
            yield SourceItem(
                source_name=self.name,
                source_type="leviathan",
                title=(article.get("title") or article.get("headline") or "").strip(),
                url=url.strip(),
                author=(article.get("author") or article.get("source") or "").strip(),
                content=(article.get("summary") or article.get("body") or article.get("description") or "").strip(),
                published_at=(article.get("published_at") or article.get("publishedAt") or article.get("date") or "").strip(),
                external_id=str(article.get("id") or url or index),
                raw=article,
            )
