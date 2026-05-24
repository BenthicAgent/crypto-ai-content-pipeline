"""RSS and Atom source adapter using Python standard-library parsers."""

from __future__ import annotations

from typing import Iterable
from urllib.error import URLError
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

from content_pipeline.models import SourceItem
from content_pipeline.sources.base import SourceAdapter


class RssSourceAdapter(SourceAdapter):
    """Fetch configured RSS or Atom feeds and normalize entries."""

    def __init__(self, name: str, urls: list[str], timeout: float = 12.0) -> None:
        super().__init__(name=name, source_type="rss")
        self.urls = urls
        self.timeout = timeout

    def fetch(self) -> Iterable[SourceItem]:
        for feed_url in self.urls:
            if not feed_url.startswith(("http://", "https://")):
                raise ValueError(f"RSS URL must be http(s): {feed_url}")
            try:
                request = Request(feed_url, headers={"User-Agent": "benthic-content-pipeline/0.1"})
                with urlopen(request, timeout=self.timeout) as response:
                    xml_text = response.read().decode("utf-8", errors="replace")
            except URLError as exc:
                raise RuntimeError(f"Failed to fetch RSS feed {feed_url}: {exc}") from exc
            yield from self._parse_feed(feed_url, xml_text)

    def _parse_feed(self, feed_url: str, xml_text: str) -> Iterable[SourceItem]:
        root = ET.fromstring(xml_text)
        channel_items = root.findall(".//item")
        if channel_items:
            for index, item in enumerate(channel_items):
                title = _text(item, "title")
                link = _text(item, "link")
                description = _text(item, "description")
                published = _text(item, "pubDate") or _text(item, "date")
                yield SourceItem(
                    source_name=self.name,
                    source_type="rss",
                    title=title,
                    url=link,
                    content=description,
                    published_at=published,
                    external_id=link or f"{feed_url}#{index}",
                    raw={"feed_url": feed_url},
                )
            return

        namespaces = {"atom": "http://www.w3.org/2005/Atom"}
        for index, entry in enumerate(root.findall(".//atom:entry", namespaces)):
            title = _text(entry, "atom:title", namespaces)
            link_node = entry.find("atom:link", namespaces)
            link = link_node.attrib.get("href", "") if link_node is not None else ""
            summary = _text(entry, "atom:summary", namespaces) or _text(entry, "atom:content", namespaces)
            published = _text(entry, "atom:published", namespaces) or _text(entry, "atom:updated", namespaces)
            yield SourceItem(
                source_name=self.name,
                source_type="rss",
                title=title,
                url=link,
                content=summary,
                published_at=published,
                external_id=link or f"{feed_url}#{index}",
                raw={"feed_url": feed_url},
            )


def _text(node: ET.Element, selector: str, namespaces: dict[str, str] | None = None) -> str:
    child = node.find(selector, namespaces or {})
    if child is None or child.text is None:
        return ""
    return child.text.strip()
