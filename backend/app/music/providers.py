import httpx
from typing import Any
from .base import MusicProvider, TrackInfo


class SoundCloudProvider(MusicProvider):
    """
    Official SoundCloud API Provider.
    Uses official client_id authentication to query api-v2.soundcloud.com/search/tracks
    and resolves progressive/HLS stream URLs without scraping.
    """

    def __init__(self, client_id: str = "") -> None:
        self.client_id = client_id
        self.base_url = "https://api-v2.soundcloud.com"

    @property
    def name(self) -> str:
        return "SoundCloud"

    def is_configured(self) -> bool:
        return bool(self.client_id.strip())

    async def search(self, query: str, limit: int = 10) -> list[TrackInfo]:
        if not self.is_configured():
            return []

        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/search/tracks",
                params={"q": query, "client_id": self.client_id, "limit": limit},
            )
            if resp.status_code != 200:
                return []

            data = resp.json()
            results: list[TrackInfo] = []
            for item in data.get("collection", []):
                # Filter out unavailable or non-streamable tracks
                playable = bool(item.get("streamable", True))
                reason = None if playable else "Track not allowed for external streaming by artist/rights holder"

                media = item.get("media", {})
                transcodings = media.get("transcodings", [])
                stream_url = ""
                # Prefer progressive http mp3
                for t in transcodings:
                    if t.get("format", {}).get("protocol") == "progressive":
                        stream_url = t.get("url", "")
                        break
                if not stream_url and transcodings:
                    stream_url = transcodings[0].get("url", "")

                if not stream_url:
                    playable = False
                    reason = "No authorized audio stream format found"

                results.append(
                    TrackInfo(
                        id=str(item.get("id")),
                        title=item.get("title", "Unknown Title"),
                        artist=item.get("user", {}).get("username", "Unknown Artist"),
                        duration_ms=item.get("duration", 0),
                        playback_url=stream_url,
                        artwork_url=item.get("artwork_url"),
                        permalink_url=item.get("permalink_url"),
                        provider=self.name,
                        playable=playable,
                        reason_unplayable=reason,
                        attribution="Powered by SoundCloud API",
                    )
                )
            return results

    async def resolve_playback_url(self, track: TrackInfo) -> str:
        if not track.playback_url:
            return ""
        if not self.is_configured():
            return ""

        # Query transcoding URL to get final progressive audio location
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                track.playback_url,
                params={"client_id": self.client_id},
            )
            if resp.status_code == 200:
                data = resp.json()
                return data.get("url", "")
        return ""


class JamendoProvider(MusicProvider):
    """
    Official Jamendo API Provider.
    Queries official Jamendo API for Creative Commons / free licensed tracks.
    """

    def __init__(self, client_id: str = "") -> None:
        self.client_id = client_id
        self.base_url = "https://api.jamendo.com/v3.0"

    @property
    def name(self) -> str:
        return "Jamendo"

    def is_configured(self) -> bool:
        return bool(self.client_id.strip())

    async def search(self, query: str, limit: int = 10) -> list[TrackInfo]:
        if not self.is_configured():
            return []

        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/tracks",
                params={
                    "client_id": self.client_id,
                    "format": "json",
                    "limit": limit,
                    "namesearch": query,
                    "audioformat": "mp32",
                },
            )
            if resp.status_code != 200:
                return []

            data = resp.json()
            results: list[TrackInfo] = []
            for item in data.get("results", []):
                audio_url = item.get("audio", "")
                playable = bool(audio_url)
                results.append(
                    TrackInfo(
                        id=str(item.get("id")),
                        title=item.get("name", "Unknown Title"),
                        artist=item.get("artist_name", "Unknown Artist"),
                        duration_ms=int(item.get("duration", 0)) * 1000,
                        playback_url=audio_url,
                        artwork_url=item.get("image"),
                        permalink_url=item.get("shareurl"),
                        provider=self.name,
                        playable=playable,
                        reason_unplayable=None if playable else "No stream available",
                        attribution="Powered by Jamendo API",
                    )
                )
            return results

    async def resolve_playback_url(self, track: TrackInfo) -> str:
        return track.playback_url
