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
    progress_seconds: float = 0.0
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

    async def search(self, query: str, provider_name: str | None = None) -> list[TrackInfo]:
        prov = self.get_provider(provider_name)
        self.state.active_provider = prov.name
        if not prov.is_configured():
            self.state.last_error = f"{prov.name} API credentials not configured."
            self.state.playlist = []
            self.state.playlist_index = -1
            return []
        try:
            results = await prov.search(query)
            self.state.playlist = results
            self.state.playlist_index = -1
            if not results:
                self.state.last_error = f"No results found for '{query}' on {prov.name}."
            return results
        except Exception as exc:
            self.state.last_error = f"Search error on {prov.name}: {exc}"
            self.state.playlist = []
            self.state.playlist_index = -1
            return []

    async def play_track(self, track: TrackInfo) -> bool:
        if not track.playable:
            self.state.last_error = f"Track is unplayable: {track.reason_unplayable}"
            return False

        prov = self.get_provider(track.provider)
        try:
            direct_url = await prov.resolve_playback_url(track)
            if not direct_url:
                self.state.last_error = f"Could not resolve direct playback URL for {track.title}"
                return False

            self.stop()
            matching_index = next(
                (index for index, item in enumerate(self.state.playlist) if item.id == track.id and item.provider == track.provider),
                None,
            )
            if matching_index is None:
                self.state.playlist = [track]
                matching_index = 0
            self.state.playlist_index = matching_index
            self.state.current_track = track
            self.state.is_playing = True
            self.state.is_paused = False
            self.state.progress_seconds = 0.0
            self.state.last_error = None

            # Spawn ffmpeg transcode task to stream 16-bit 16kHz mono PCM
            self._playback_task = asyncio.create_task(self._stream_audio(direct_url))
            return True
        except Exception as exc:
            self.state.last_error = f"Playback resolution failed: {exc}"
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
                await self.play_track(self.state.current_track)
            elif self.state.playlist_index + 1 < len(self.state.playlist):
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
        if self._playback_task and not self._playback_task.done():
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
        if not self.state.playlist:
            return False
        next_idx = self.state.playlist_index + 1
        if next_idx < len(self.state.playlist):
            self.state.playlist_index = next_idx
            return await self.play_track(self.state.playlist[next_idx])
        return False

    async def previous_track(self) -> bool:
        if not self.state.playlist:
            return False
        prev_idx = self.state.playlist_index - 1
        if prev_idx >= 0:
            self.state.playlist_index = prev_idx
            return await self.play_track(self.state.playlist[prev_idx])
        return False
