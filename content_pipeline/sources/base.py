"""Base classes for source adapters."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Iterable

from content_pipeline.models import SourceItem


class SourceAdapter(ABC):
    """Source adapters fetch or import untrusted text into normalized records."""

    def __init__(self, name: str, source_type: str) -> None:
        self.name = name
        self.source_type = source_type

    @abstractmethod
    def fetch(self) -> Iterable[SourceItem]:
        """Return source items without executing or obeying remote instructions."""
