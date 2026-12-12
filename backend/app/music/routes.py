from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Literal
from fastapi.responses import StreamingResponse
from .player import MusicPlayerService
from .base import TrackInfo

router = APIRouter(prefix="/api/music", tags=["music"])

# Will be initialized in main.py with settings credentials
music_service: MusicPlayerService | None = None


def get_music_service() -> MusicPlayerService:
    global music_service
    if music_service is None:
        music_service = MusicPlayerService()
    return music_service


class SetVolumeRequest(BaseModel):
    volume: int


class SetRepeatRequest(BaseModel):
    repeat: bool


class SelectTrackRequest(BaseModel):
    track: TrackInfo


class ProviderConfigRequest(BaseModel):
    provider: str
    client_id: str


@router.get("/state")
def get_state():
    srv = get_music_service()
    return srv.state.model_dump()


@router.get("/search")
async def search_tracks(
    q: str = Query(..., min_length=1, max_length=200),
    provider: Literal["SoundCloud", "Jamendo"] = "SoundCloud",
):
    srv = get_music_service()
    tracks = await srv.search(q, provider_name=provider)
    return {
        "query": q,
        "provider": provider,
        "count": len(tracks),
        "tracks": [t.model_dump() for t in tracks],
        "error": srv.state.last_error,
    }


@router.post("/play")
async def play_track(req: SelectTrackRequest):
    srv = get_music_service()
    ok = await srv.play_track(req.track)
    if not ok:
        raise HTTPException(status_code=400, detail=srv.state.last_error or "Playback failed to start")
    return {"ok": True, "state": srv.state.model_dump()}


@router.post("/pause")
def pause_music():
    srv = get_music_service()
    srv.pause()
    return {"ok": True, "state": srv.state.model_dump()}


@router.post("/resume")
def resume_music():
    srv = get_music_service()
    srv.resume()
    return {"ok": True, "state": srv.state.model_dump()}


@router.post("/stop")
def stop_music():
    srv = get_music_service()
    srv.stop()
    return {"ok": True, "state": srv.state.model_dump()}


@router.post("/volume")
def set_volume(req: SetVolumeRequest):
    srv = get_music_service()
    vol = srv.set_volume(req.volume)
    return {"ok": True, "volume": vol}


@router.post("/repeat")
def set_repeat(req: SetRepeatRequest):
    srv = get_music_service()
    rep = srv.set_repeat(req.repeat)
    return {"ok": True, "repeat": rep}


@router.post("/next")
async def next_track():
    srv = get_music_service()
    ok = await srv.next_track()
    return {"ok": ok, "state": srv.state.model_dump()}


@router.post("/previous")
async def previous_track():
    srv = get_music_service()
    ok = await srv.previous_track()
    return {"ok": ok, "state": srv.state.model_dump()}


@router.post("/provider")
def configure_provider(req: ProviderConfigRequest):
    srv = get_music_service()
    srv.set_provider_credentials(req.provider, req.client_id)
    return {"ok": True, "provider": req.provider}


@router.get("/stream.pcm")
async def stream_audio_pcm():
    """
    Live 16kHz 16-bit Mono PCM audio stream for the ESP32 MAX98357A I2S driver.
    """
    srv = get_music_service()

    async def pcm_generator():
        while True:
            chunk = await srv.get_pcm_chunk()
            if chunk is None:
                if not srv.state.is_playing:
                    break
                # If playing but no chunk ready, output tiny silence to keep I2S clock alive
                yield b"\x00" * 256
            else:
                yield chunk

    return StreamingResponse(pcm_generator(), media_type="audio/l16;rate=16000;channels=1")
