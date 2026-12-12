import asyncio
import io
import math
import subprocess
from typing import Any, AsyncGenerator

from pydantic import BaseModel, Field
from .base import MusicProvider, TrackInfo
from .providers import JamendoProvider, SoundCloudProvider


class MusicState(BaseModel):
    is_playing: bool = False
    is_paused: bool = False
    repeat: bool = False
    volume: int = 70  # 0 to 100
    current_track: TrackInfo | None = None
    playlist: list[TrackInfo] = Field(default_factory=list)
    playlist_index: int = -1
    queue: list[TrackInfo] = Field(default_factory=list)
    history: list[TrackInfo] = Field(default_factory=list)
    progress_seconds: float = 0.0
    shuffle: bool = False
    active_provider: str = "SoundCloud"
    last_error: str | None = None
    dropped_audio_chunks: int = 0


class MusicPlayerService:
    def __init__(self, soundcloud_client_id: str = "", jamendo_client_id: str = "") -> None:
        self.providers: dict[str, MusicProvider] = {
            "SoundCloud": SoundCloudProvider(soundcloud_client_id),
            "Jamendo": JamendoProvider(jamendo_client_id),
        }
        self.state = MusicState()
        self._playback_task: asyncio.Task | None = None
        self._audio_queue: asyncio.Queue[bytes | None] = asyncio.Queue(maxsize=50)

    def public_state(self) -> dict[str, Any]:
        data = self.state.model_dump()
        for field in ("current_track",):
            track = data.get(field)
            if isinstance(track, dict):
                track.pop("playback_url", None)
        for field in ("playlist", "queue", "history"):
            tracks = data.get(field, [])
            for track in tracks:
                if isinstance(track, dict):
                    track.pop("playback_url", None)
        return data

    def get_provider(self, name: str | None = None) -> MusicProvider:
        prov_name = name or self.state.active_provider
        if prov_name not in self.providers:
            prov_name = "SoundCloud"
        return self.providers[prov_name]

    def set_provider_credentials(self, provider_name: str, client_id: str) -> None:
        if provider_name == "SoundCloud":
            self.providers["SoundCloud"] = SoundCloudProvider(client_id)
        elif provider_name == "Jamendo":
            self.providers["Jamendo"] = JamendoProvider(client_id)

    async def search(
        self,
        query: str,
        provider_name: str | None = None,
        limit: int = 12,
    ) -> list[TrackInfo]:
        clean_query = query.strip() if isinstance(query, str) else ""
        if not clean_query or len(clean_query) > 160:
            raise ValueError("Music search must contain 1 to 160 characters.")
        limit = max(1, min(int(limit), 20))

        if provider_name in {None, "All"}:
            selected = [
                provider for provider in self.providers.values()
                if provider.is_configured()
            ]
            self.state.active_provider = "All"
            if not selected:
                self.state.last_error = "No music provider is configured. Add a SoundCloud or Jamendo client ID."
                self.state.playlist = []
                self.state.playlist_index = -1
                return []
            responses = await asyncio.gather(
                *(provider.search(clean_query, limit=limit) for provider in selected),
                return_exceptions=True,
            )
            results: list[TrackInfo] = []
            errors: list[str] = []
            for provider, response in zip(selected, responses):
                if isinstance(response, Exception):
                    errors.append(f"{provider.name}: {type(response).__name__}")
                else:
                    results.extend(response)
            self.state.playlist = results[:limit * len(selected)]
            self.state.playlist_index = next(
                (
                    index for index, item in enumerate(self.state.playlist)
                    if self.state.current_track
                    and item.id == self.state.current_track.id
                    and item.provider == self.state.current_track.provider
                ),
                -1,
            )
            self.state.last_error = "; ".join(errors) if errors else (
                None if results else "No playable or available results were returned by configured providers."
            )
            return self.state.playlist

        provider = self.get_provider(provider_name)
        self.state.active_provider = provider.name
        if not provider.is_configured():
            self.state.last_error = f"{provider.name} API credentials not configured."
            self.state.playlist = []
            self.state.playlist_index = -1
            return []
        try:
            results = await provider.search(clean_query, limit=limit)
            self.state.playlist = results[:limit]
            self.state.playlist_index = next(
                (
                    index for index, item in enumerate(self.state.playlist)
                    if self.state.current_track
                    and item.id == self.state.current_track.id
                    and item.provider == self.state.current_track.provider
                ),
                -1,
            )
            self.state.last_error = None if results else f"No results found for '{clean_query}' on {provider.name}."
            return self.state.playlist
        except Exception as exc:
            self.state.last_error = f"Search error on {provider.name}: {type(exc).__name__}: {exc}"
            self.state.playlist = []
            self.state.playlist_index = -1
            return []

    def _canonical_track(self, track: TrackInfo) -> TrackInfo | None:
        return next(
            (
                item for item in self.state.playlist
                if item.id == track.id and item.provider == track.provider
            ),
            None,
        )

    def enqueue_track(self, track: TrackInfo) -> bool:
        canonical = self._canonical_track(track)
        if canonical is None:
            self.state.last_error = "Track is not in the latest search results; search it again before queueing."
            return False
        if not canonical.playable:
            self.state.last_error = f"Track is unplayable: {canonical.reason_unplayable}"
            return False
        if len(self.state.queue) >= 50:
            self.state.last_error = "Playback queue is full (50 tracks maximum)."
            return False
        if any(item.id == canonical.id and item.provider == canonical.provider for item in self.state.queue):
            self.state.last_error = "That track is already in the queue."
            return False
        self.state.queue.append(canonical)
        self.state.last_error = None
        return True

    def remove_queued_track(self, index: int) -> bool:
        if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(self.state.queue):
            return False
        self.state.queue.pop(index)
        return True

    def clear_queue(self) -> int:
        count = len(self.state.queue)
        self.state.queue.clear()
        return count

    async def play_track(self, track: TrackInfo) -> bool:
        canonical = self._canonical_track(track)
        if canonical is None:
            self.state.last_error = "Track is not in the latest search results; arbitrary stream URLs are not accepted."
            return False
        return await self._start_track(canonical)

    async def _start_track(self, track: TrackInfo) -> bool:
        """Resolve and play a track already validated from a configured provider."""
        if not track.playable:
            self.state.last_error = f"Track is unplayable: {track.reason_unplayable}"
            return False

        provider = self.providers.get(track.provider)
        if provider is None or not provider.is_configured():
            self.state.last_error = f"{track.provider} is not configured."
            return False
        try:
            direct_url = await provider.resolve_playback_url(track)
            if not isinstance(direct_url, str) or not direct_url.startswith("https://"):
                self.state.last_error = f"No approved HTTPS stream is available for {track.title}."
                return False

            previous_track = self.state.current_track
            matching_index = next(
                (
                    index for index, item in enumerate(self.state.playlist)
                    if item.id == track.id and item.provider == track.provider
                ),
                -1,
            )
            self.stop()
            if previous_track and (
                previous_track.id != track.id or previous_track.provider != track.provider
            ):
                self.state.history.append(previous_track)
                self.state.history = self.state.history[-20:]
            self.state.playlist_index = matching_index
            self.state.current_track = track
            self.state.is_playing = True
            self.state.is_paused = False
            self.state.progress_seconds = 0.0
            self.state.last_error = None
            self._playback_task = asyncio.create_task(self._stream_audio(direct_url))
            return True
        except Exception as exc:
            self.state.last_error = f"Playback resolution failed: {type(exc).__name__}: {exc}"
            self.state.is_playing = False
            self.state.is_paused = False
            return False

    async def _stream_audio(self, stream_url: str) -> None:
        cmd = [
            "ffmpeg",
            "-loglevel", "quiet",
            "-i", stream_url,
            "-f", "s16le",
            "-acodec", "pcm_s16le",
            "-ac", "1",
            "-ar", "16000",
            "pipe:1"
        ]
        process: asyncio.subprocess.Process | None = None
        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL
            )
            chunk_size = 1024  # 512 samples per chunk @ 16kHz 16-bit
            decoded_seconds = 0.0
            while self.state.is_playing and process.returncode is None:
                if self.state.is_paused:
                    await asyncio.sleep(0.1)
                    continue
                data = await process.stdout.read(chunk_size)
                if not data:
                    break
                # Apply software volume scaling
                scaled_data = self._apply_volume(data, self.state.volume)
                self._enqueue_audio_chunk(scaled_data)
                decoded_seconds += len(data) / (16000 * 2)
                self.state.progress_seconds = round(decoded_seconds, 1)

            if process.returncode is None:
                process.terminate()
                await process.wait()

            self._enqueue_eof()

            if self.state.repeat and self.state.current_track:
                await self._start_track(self.state.current_track)
            elif self.state.queue or (
                self.state.playlist_index >= 0
                and self.state.playlist_index + 1 < len(self.state.playlist)
            ):
                await self.next_track()
            else:
                self.state.is_playing = False
                self.state.progress_seconds = 0.0

        except asyncio.CancelledError:
            if process and process.returncode is None:
                process.kill()
                await process.wait()
            self._enqueue_eof()
            raise
        except Exception as exc:
            self.state.last_error = f"Audio decoding/streaming error: {exc}"
            self.state.is_playing = False
            self._enqueue_eof()

    def _enqueue_eof(self) -> None:
        while self._audio_queue.full():
            try:
                dropped = self._audio_queue.get_nowait()
                if dropped is not None:
                    self.state.dropped_audio_chunks += 1
            except asyncio.QueueEmpty:
                break
        try:
            self._audio_queue.put_nowait(None)
        except asyncio.QueueFull:
            pass

    def _enqueue_audio_chunk(self, chunk: bytes) -> None:
        if self._audio_queue.full():
            try:
                dropped = self._audio_queue.get_nowait()
                if dropped is not None:
                    self.state.dropped_audio_chunks += 1
            except asyncio.QueueEmpty:
                pass
        try:
            self._audio_queue.put_nowait(chunk)
        except asyncio.QueueFull:
            self.state.dropped_audio_chunks += 1

    def _apply_volume(self, raw_pcm: bytes, volume: int) -> bytes:
        if volume >= 100:
            return raw_pcm
        factor = max(0.0, min(volume / 100.0, 1.0))
        # Convert 16-bit signed little-endian PCM
        out = bytearray(len(raw_pcm))
        for i in range(0, len(raw_pcm) - 1, 2):
            val = int.from_bytes(raw_pcm[i:i+2], byteorder="little", signed=True)
            val = int(val * factor)
            val = max(-32768, min(32767, val))
            out[i:i+2] = val.to_bytes(2, byteorder="little", signed=True)
        return bytes(out)

    async def get_pcm_chunk(self) -> bytes | None:
        try:
            return await asyncio.wait_for(self._audio_queue.get(), timeout=1.0)
        except asyncio.TimeoutError:
            return None

    def pause(self) -> None:
        if self.state.is_playing:
            self.state.is_paused = True

    def resume(self) -> None:
        if self.state.is_playing:
            self.state.is_paused = False

    def stop(self) -> None:
        self.state.is_playing = False
        self.state.is_paused = False
        self.state.progress_seconds = 0.0
        try:
            current_task = asyncio.current_task()
        except RuntimeError:
            current_task = None
        if (
            self._playback_task
            and not self._playback_task.done()
            and self._playback_task is not current_task
        ):
            self._playback_task.cancel()
        while not self._audio_queue.empty():
            try:
                self._audio_queue.get_nowait()
            except asyncio.QueueEmpty:
                break

    def set_volume(self, vol: int) -> int:
        self.state.volume = max(0, min(100, vol))
        return self.state.volume

    def set_repeat(self, repeat: bool) -> bool:
        self.state.repeat = repeat
        return self.state.repeat

    async def next_track(self) -> bool:
        if self.state.queue:
            queued = self.state.queue.pop(0)
            return await self._start_track(queued)
        if self.state.shuffle and self.state.playlist:
            import random
            candidates = [
                index for index, item in enumerate(self.state.playlist)
                if index != self.state.playlist_index and item.playable
            ]
            if candidates:
                index = random.choice(candidates)
                return await self._start_track(self.state.playlist[index])
        if not self.state.playlist:
            return False
        next_index = self.state.playlist_index + 1
        if next_index < len(self.state.playlist):
            return await self._start_track(self.state.playlist[next_index])
        return False

    async def previous_track(self) -> bool:
        if self.state.history:
            previous = self.state.history.pop()
            return await self._start_track(previous)
        if not self.state.playlist:
            return False
        previous_index = self.state.playlist_index - 1
        if previous_index >= 0:
            return await self._start_track(self.state.playlist[previous_index])
        return False

    def set_shuffle(self, enabled: bool) -> bool:
        self.state.shuffle = bool(enabled)
        return self.state.shuffle
