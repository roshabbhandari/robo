from abc import ABC, abstractmethod
from typing import Any
from pydantic import BaseModel, Field


class TrackInfo(BaseModel):
    id: str
    title: str
    artist: str
    duration_ms: int = 0
    playback_url: str = ""
    artwork_url: str | None = None
    permalink_url: str | None = None
    provider: str
    playable: bool = True
    reason_unplayable: str | None = None
    attribution: str = ""


class MusicProvider(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        """Name of the music provider."""
        pass

    @abstractmethod
    async def search(self, query: str, limit: int = 10) -> list[TrackInfo]:
        """Search for tracks matching query."""
        pass

    @abstractmethod
    async def resolve_playback_url(self, track: TrackInfo) -> str:
        """Resolve the direct audio stream URL for playback."""
        pass

    @abstractmethod
    def is_configured(self) -> bool:
        """Check if provider has necessary client keys/tokens configured."""
        pass
