from app.config import Settings


def test_agentrouter_models_are_configurable(monkeypatch):
    monkeypatch.setenv("AGENTROUTER_MODEL", "custom-text-model")
    monkeypatch.setenv("AGENTROUTER_VISION_MODEL", "custom-vision-model")

    settings = Settings(_env_file=None)

    assert settings.agentrouter_model == "custom-text-model"
    assert settings.agentrouter_vision_model == "custom-vision-model"


def test_network_bind_requires_long_admin_token():
    from pydantic import ValidationError
    import pytest

    with pytest.raises(ValidationError, match="ADMIN_API_TOKEN"):
        Settings(backend_host="0.0.0.0", admin_api_token="")
    settings = Settings(backend_host="0.0.0.0", admin_api_token="x" * 32)
    assert settings.admin_api_token == "x" * 32
