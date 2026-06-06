from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import httpx

from ..models import UsageSnapshot


class ProviderError(RuntimeError):
    pass


class ProviderAdapter(ABC):
    """Abstract base for usage adapters.

    Subclasses implement `fetch` to return a normalized UsageSnapshot.
    """

    name: str = "base"
    units: str = "tokens"

    def __init__(self, *, api_key: str | None = None, options: dict[str, Any] | None = None):
        self.api_key = api_key
        self.options = options or {}

    @abstractmethod
    async def fetch(self, client: httpx.AsyncClient) -> UsageSnapshot: ...

    def __repr__(self) -> str:
        return f"<{type(self).__name__} name={self.name}>"
