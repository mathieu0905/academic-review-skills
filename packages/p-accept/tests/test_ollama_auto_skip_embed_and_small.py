"""`--model auto` skips Ollama embedding models and tags the capability gate would block."""

from __future__ import annotations

import io
import json

import pytest

from p_accept.evaluators import discovery
from p_accept.evaluators.discovery import resolve_evaluator_spec
from p_accept.sanity import validate_model_gate


def _fake_ollama_tags(monkeypatch, names):
    body = json.dumps({"models": [{"name": n} for n in names]}).encode()

    class Resp(io.BytesIO):
        status = 200

    monkeypatch.setattr(discovery.urllib.request, "urlopen", lambda req, timeout=None: Resp(body))


@pytest.mark.parametrize(
    "installed, expected",
    [
        (["nomic-embed-text:latest", "llama3.3:70b"], "ollama:llama3.3:70b"),
        (["llama3.2:3b", "qwen2.5:72b"], "ollama:qwen2.5:72b"),
        (["mxbai-embed-large:latest", "deepseek-r1:32b", "qwen2.5:72b"], "ollama:qwen2.5:72b"),
    ],
)
def test_auto_picks_first_ollama_chat_model_the_gate_allows(monkeypatch, tmp_path, installed, expected):
    _fake_ollama_tags(monkeypatch, installed)
    spec, _ = resolve_evaluator_spec("auto", env={}, which_fn=lambda _: None, home=tmp_path)
    assert spec == expected
    assert validate_model_gate([spec]) == []


def test_auto_falls_back_to_first_chat_model_when_all_are_blocked(monkeypatch, tmp_path):
    _fake_ollama_tags(monkeypatch, ["nomic-embed-text:latest", "llama3.2:3b"])
    spec, _ = resolve_evaluator_spec("auto", env={}, which_fn=lambda _: None, home=tmp_path)
    assert spec == "ollama:llama3.2:3b"
    assert validate_model_gate([spec])
