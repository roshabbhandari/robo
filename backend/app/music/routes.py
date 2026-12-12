from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Literal
from fastapi.responses import StreamingResponse
from .player import MusicPlayerService

router = APIRouter(prefix="/api/music", tags=["music"])

music_service: MusicPlayerService | None = None


def get_music_service() -> MusicPlayerService:
    global music_service
    if music_service is None:
        music_service = MusicPlayerService()
    return music_service


class SetVolumeRequest(BaseModel):
    volume: int = Field(ge=0, le=100)


class SetRepeatRequest(BaseModel):
    repeat: bool


class SetShuffleRequest(BaseModel):
    shuffle: bool


class TrackReferenceRequest(BaseModel):
    track_id: str = Field(min_length=1, max_length=128)
    provider: Literal["SoundCloud", "Jamendo"]


class QueueIndexRequest(BaseModel):
    index: int = Field(ge=0, le=49)


class ProviderConfigRequest(BaseModel):
    provider: Literal["SoundCloud", "Jamendo"]
    client_id: str = Field(max_length=300)


def _safe_track(track):
    data = track.model_dump()
    data.pop("playback_url", None)
    return data


def _find_current_search_result(service: MusicPlayerService, req: TrackReferenceRequest):
    return next(
        (
            track for track in service.state.playlist
            if track.id == req.track_id and track.provider == req.provider
        ),
        None,
    )


@router.get("/state")
def get_state():
    return get_music_service().public_state()


@router.get("/providers")
def get_providers():
    service = get_music_service()
    return {
        "providers": [
            {"name": name, "configured": provider.is_configured()}
            for name, provider in service.providers.items()
        ],
        "multi_provider_search": True,
    }


@router.get("/search")
async def search_tracks(
    q: str = Query(..., min_length=1, max_length=160),
    provider: Literal["All", "SoundCloud", "Jamendo"] = "All",
    limit: int = Query(12, ge=1, le=20),
):
    service = get_music_service()
    try:
        tracks = await service.search(q, provider_name=provider, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "query": q,
        "provider": provider,
        "count": len(tracks),
        "playable_count": sum(1 for track in tracks if track.playable),
        "tracks": [_safe_track(track) for track in tracks],
        "error": service.state.last_error,
    }


@router.post("/play")
async def play_track(req: TrackReferenceRequest):
    service = get_music_service()
    track = _find_current_search_result(service, req)
    if track is None:
        raise HTTPException(status_code=404, detail="Track is not in the current search results. Search again before playing.")
    ok = await service.play_track(track)
    if not ok:
        raise HTTPException(status_code=400, detail=service.state.last_error or "Playback failed to start")
    return {"ok": True, "state": service.public_state()}


@router.post("/queue/add")
def queue_add(req: TrackReferenceRequest):
    service = get_music_service()
    track = _find_current_search_result(service, req)
    if track is None:
        raise HTTPException(status_code=404, detail="Track is not in the current search results. Search again before queueing.")
    if not service.enqueue_track(track):
        raise HTTPException(status_code=400, detail=service.state.last_error or "Track could not be queued.")
    return {"ok": True, "queue": [_safe_track(item) for item in service.state.queue]}


@router.post("/queue/remove")
def queue_remove(req: QueueIndexRequest):
    service = get_music_service()
    if not service.remove_queued_track(req.index):
        raise HTTPException(status_code=404, detail="Queued track not found.")
    return {"ok": True, "queue": [_safe_track(item) for item in service.state.queue]}


@router.post("/queue/clear")
def queue_clear():
    service = get_music_service()
    count = service.clear_queue()
    return {"ok": True, "removed": count, "queue": []}


@router.post("/shuffle")
def set_shuffle(req: SetShuffleRequest):
    service = get_music_service()
    enabled = service.set_shuffle(req.shuffle)
    return {"ok": True, "shuffle": enabled}


@router.post("/pause")
def pause_music():
    service = get_music_service()
    service.pause()
    return {"ok": True, "state": service.public_state()}


@router.post("/resume")
def resume_music():
    service = get_music_service()
    service.resume()
    return {"ok": True, "state": service.public_state()}


@router.post("/stop")
def stop_music():
    service = get_music_service()
    service.stop()
    return {"ok": True, "state": service.public_state()}


@router.post("/volume")
def set_volume(req: SetVolumeRequest):
    service = get_music_service()
    volume = service.set_volume(req.volume)
    return {"ok": True, "volume": volume}


@router.post("/repeat")
def set_repeat(req: SetRepeatRequest):
    service = get_music_service()
    repeat = service.set_repeat(req.repeat)
    return {"ok": True, "repeat": repeat}


@router.post("/next")
async def next_track():
    service = get_music_service()
    ok = await service.next_track()
    return {"ok": ok, "state": service.public_state()}


@router.post("/previous")
async def previous_track():
    service = get_music_service()
    ok = await service.previous_track()
    return {"ok": ok, "state": service.public_state()}


@router.post("/provider")
def configure_provider(req: ProviderConfigRequest):
    service = get_music_service()
    service.set_provider_credentials(req.provider, req.client_id)
    return {"ok": True, "provider": req.provider}


@router.get("/stream.pcm")
async def stream_audio_pcm():
    """Live 16-kHz, 16-bit mono PCM stream for the ESP32 MAX98357A I2S driver."""
    service = get_music_service()

    async def pcm_generator():
        while True:
            chunk = await service.get_pcm_chunk()
            if chunk is None:
                if not service.state.is_playing:
                    break
                yield b"\x00" * 256
            else:
                yield chunk

    return StreamingResponse(pcm_generator(), media_type="audio/l16;rate=16000;channels=1")
