"""Checks for the language model helper. They do not use the internet."""
import io
import json
import urllib.error

import pytest  # type: ignore

from practicals import local_model

SCHEMA = {"type": "object", "properties": {"summary": {"type": "string"}}, "required": ["summary"]}


def test_without_a_model_and_without_a_key_the_website_uses_the_recording(monkeypatch):
    monkeypatch.setattr(local_model, "installed", list)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert local_model.live_model("llama3.2") is None
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    assert local_model.live_model("llama3.2") == local_model.GEMINI


def test_an_answer_of_gemini_is_read(monkeypatch):
    def gemini(request, timeout):
        assert request.get_header("X-goog-api-key") == "test"
        answer = {"candidates": [{"content": {"parts": [{"text": '{"summary": "All good."}'}]}}]}
        return io.BytesIO(json.dumps(answer).encode())
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr("urllib.request.urlopen", gemini)
    assert local_model.ask(local_model.GEMINI, "Write.", SCHEMA)[0] == {"summary": "All good."}


def test_a_used_up_limit_gives_a_clear_message(monkeypatch):
    def full(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 429, "Too many requests", {}, None)
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr("urllib.request.urlopen", full)
    with pytest.raises(RuntimeError, match="free limit"):
        local_model.ask(local_model.GEMINI, "Write.", SCHEMA)