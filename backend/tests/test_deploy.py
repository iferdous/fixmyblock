"""Verify Stage 12 deployment config invariants without making live cloud requests."""

import re
import tomllib
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from app.classify import load_classifier
from app.config import Settings

ROOT = Path(__file__).resolve().parents[2]


def test_prod_deploy_configs_reject_wildcard_allowed_origins():
    fly_config = tomllib.loads((ROOT / "fly.toml").read_text(encoding="utf-8"))
    origins = fly_config["env"]["ALLOWED_ORIGINS"]
    assert "*" not in origins
    assert "vercel.app" in origins

    env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
    for line in env_example.splitlines():
        if line.startswith("ALLOWED_ORIGINS="):
            assert "*" not in line

    compose = (ROOT / "deploy/docker-compose.yml").read_text(encoding="utf-8")
    assert "ALLOWED_ORIGINS" in compose
    assert "ALLOWED_ORIGINS: *" not in compose

    for bad_origins in ("*", "https://*.vercel.app"):
        with pytest.raises(ValidationError):
            Settings(allowed_origins=bad_origins)


def test_dockerfile_exposes_8000_uses_cpu_wheels_and_never_copies_weights_or_data():
    dockerfile = ROOT / "backend/Dockerfile"
    assert dockerfile.is_file()
    text = dockerfile.read_text(encoding="utf-8")

    assert "EXPOSE 8000" in text
    assert "https://download.pytorch.org/whl/cpu" in text
    assert "USER appuser" in text

    copy_lines = [
        line.strip() for line in text.splitlines() if line.strip().upper().startswith("COPY ")
    ]
    assert copy_lines
    for line in copy_lines:
        lowered = line.lower()
        assert "data/" not in lowered
        assert "models/" not in lowered
        for ext in (".safetensors", ".pt", ".pth", ".bin"):
            assert ext not in lowered

    dockerignore = (ROOT / ".dockerignore").read_text(encoding="utf-8")
    for ignored in ("data/", "models/", "*.safetensors", "*.pilot.jsonl", ".env"):
        assert ignored in dockerignore


def test_weekly_refresh_workflow_uses_cron_and_database_url_secret():
    workflow_path = ROOT / ".github/workflows/weekly-refresh.yml"
    assert workflow_path.is_file()
    raw = workflow_path.read_text(encoding="utf-8")
    parsed = yaml.safe_load(raw)

    # PyYAML parses bare `on:` as boolean True unless quoted.
    triggers = parsed.get(True) or parsed.get("on")
    assert "schedule" in triggers
    assert triggers["schedule"][0]["cron"] == "0 6 * * 0"

    assert "secrets.DATABASE_URL" in raw
    assert not re.search(r"postgresql://\S+", raw)
    assert "pipeline.refresh_311" in raw


def test_frontend_and_fly_deploy_configs_match_stage12_plan():
    fly_config = tomllib.loads((ROOT / "fly.toml").read_text(encoding="utf-8"))
    assert fly_config["build"]["dockerfile"] == "backend/Dockerfile"
    assert fly_config["http_service"]["internal_port"] == 8000
    assert fly_config["vm"][0]["memory"] == "1gb"
    assert fly_config["swap_size_mb"] == 512
    assert fly_config["env"]["ALLOW_MODEL_DOWNLOAD"] == "true"

    vercel_text = (ROOT / "vercel.json").read_text(encoding="utf-8")
    assert "npm --prefix frontend run build" in vercel_text
    assert "frontend/dist" in vercel_text

    pages_text = (ROOT / ".github/workflows/pages.yml").read_text(encoding="utf-8")
    assert "VITE_BASE_PATH" in pages_text
    assert "frontend/dist" in pages_text


def test_allow_model_download_flag_triggers_hub_load_without_local_checkpoint(monkeypatch):
    seen = {}

    class FakeModel:
        def requires_grad_(self, _flag):
            return self

    def fake_load_model(model_id, pretrained, *, checkpoint=None):
        seen["checkpoint"] = checkpoint
        return FakeModel(), lambda img: img, lambda texts: texts

    monkeypatch.setattr("app.classify.load_model", fake_load_model)
    monkeypatch.setattr(
        "app.classify.encode_prompts", lambda _m, _t, prompts: dict.fromkeys(prompts)
    )

    # Disabled cleanly when local checkpoint is absent and download is off
    assert load_classifier(Settings(allow_model_download=False, model_path=None)) is None

    # Enabled cleanly when allow_model_download=True
    clf = load_classifier(Settings(allow_model_download=True, model_path=None))
    assert clf is not None
    assert seen["checkpoint"] is None
