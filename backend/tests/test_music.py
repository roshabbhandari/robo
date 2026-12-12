import pytest
from app.intents import parse_intent
from app.music.base import TrackInfo
from app.music.providers import JamendoProvider, SoundCloudProvider
from app.music.player import MusicPlayerService
from fastapi.testclient import TestClient
from app.main import app


def test_music_voice_intents_nepali():
    # Search and play in Nepali
    res = parse_intent("गोर्खे, रेशम फिरिरी बजाऊ")
    assert res["intent"] == "music"
    assert res["action"] == "search_play"
    assert res["query"] == "रेशम फिरिरी"

    # Stop music
    res_stop = parse_intent("यो गीत रोक")
    assert res_stop["intent"] == "music"
    assert res_stop["action"] == "stop"

    # Resume music
    res_res = parse_intent("फेरि बजाऊ")
    assert res_res["intent"] == "music"
    assert res_res["action"] == "resume"

    # Next track
    res_next = parse_intent("अर्को गीत बजाऊ")
    assert res_next["intent"] == "music"
    assert res_next["action"] == "next"

    # Previous track
    res_prev = parse_intent("अघिल्लो गीत बजाऊ")
    assert res_prev["intent"] == "music"
    assert res_prev["action"] == "previous"

    # Repeat
    res_rep = parse_intent("यो गीत repeat गर")
    assert res_rep["intent"] == "music"
    assert res_rep["action"] == "repeat"

    # Volume up
    res_vup = parse_intent("आवाज बढाऊ")
    assert res_vup["intent"] == "music"
    assert res_vup["action"] == "volume_up"


def test_music_voice_intents_english():
    res = parse_intent("Play Shape of You by Ed Sheeran")
    assert res["intent"] == "music"
    assert res["action"] == "search_play"
    assert res["song"] == "shape of you"
    assert res["artist"] == "ed sheeran"

    res_stop = parse_intent("stop the music")
    assert res_stop["intent"] == "music"
    assert res_stop["action"] == "stop"


def test_provider_adapter_architecture():
    sc = SoundCloudProvider("fake_sc_key")
    assert sc.name == "SoundCloud"
    assert sc.is_configured() is True

    jm = JamendoProvider("")
    assert jm.name == "Jamendo"
    assert jm.is_configured() is False


def test_player_service_controls():
    player = MusicPlayerService()
    assert player.state.volume == 70
    player.set_volume(85)
    assert player.state.volume == 85
    player.set_repeat(True)
    assert player.state.repeat is True

    # Test PCM volume scaling function
    raw_pcm = b"\x00\x10\x00\x20"
    scaled = player._apply_volume(raw_pcm, 50)
    assert len(scaled) == len(raw_pcm)


def test_player_audio_queue_never_blocks_when_consumer_is_missing():
    player = MusicPlayerService()
    for index in range(player._audio_queue.maxsize + 4):
        player._enqueue_audio_chunk(bytes([index % 256]))
    player._enqueue_eof()
    assert player._audio_queue.full()
    assert player._audio_queue.get_nowait() is not None
    assert player.state.dropped_audio_chunks == 5


def test_music_api_endpoints():
    client = TestClient(app)
    # Get music state
    r = client.get("/api/music/state")
    assert r.status_code == 200
    assert "is_playing" in r.json()

    # Set volume
    r_vol = client.post("/api/music/volume", json={"volume": 80})
    assert r_vol.status_code == 200
    assert r_vol.json()["volume"] == 80

    # Test assistant command routing to music
    r_ast = client.post("/api/assistant/command", json={"text": "यो गीत रोक"})
    assert r_ast.status_code == 200
    data = r_ast.json()
    assert data["intent"]["intent"] == "music"
    assert "संगीत रोकियो" in data["message"]



def test_music_search_all_providers_and_queue_survives_a_new_search():
    import asyncio

    class FakeProvider:
        def __init__(self, provider_name):
            self._name = provider_name

        @property
        def name(self):
            return self._name

        def is_configured(self):
            return True

        async def search(self, query, limit=10):
            return [
                TrackInfo(
                    id=self._name + "-" + query,
                    title=query,
                    artist=self._name + " artist",
                    provider=self._name,
                    playback_url="https://api.example.test/stream",
                )
            ]

        async def resolve_playback_url(self, track):
            return "https://audio.example.test/stream"

    async def run():
        player = MusicPlayerService()
        player.providers = {
            "SoundCloud": FakeProvider("SoundCloud"),
            "Jamendo": FakeProvider("Jamendo"),
        }
        results = await player.search("first song", provider_name="All")
        assert {track.provider for track in results} == {"SoundCloud", "Jamendo"}
        queued = results[0]
        assert player.enqueue_track(queued) is True

        await player.search("second song", provider_name="All")
        started = []

        async def fake_start(track):
            started.append(track)
            return True

        player._start_track = fake_start
        assert await player.next_track() is True
        assert started == [queued]
        assert player.state.queue == []

    asyncio.run(run())


def test_music_rejects_client_supplied_arbitrary_stream_urls():
    import asyncio

    async def run():
        player = MusicPlayerService()
        track = TrackInfo(
            id="external",
            title="External",
            artist="Unknown",
            provider="SoundCloud",
            playback_url="https://attacker.example.test/audio",
        )
        assert await player.play_track(track) is False
        assert "latest search results" in (player.state.last_error or "")

    asyncio.run(run())


def test_music_player_stop_is_safe_without_running_event_loop():
    player = MusicPlayerService()
    player.stop()
    assert player.state.is_playing is False
