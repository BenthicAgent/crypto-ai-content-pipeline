"""Publisher adapter interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class PublisherAdapter(ABC):
    """Publisher adapters are deliberately pluggable and disabled by default."""

    @abstractmethod
    def publish(self, topic: dict[str, Any], artifacts: list[dict[str, Any]]) -> dict[str, Any]:
        """Publish a scheduled topic and return adapter metadata."""
