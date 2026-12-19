from __future__ import annotations

from pathlib import Path
import threading
from types import SimpleNamespace

import modules.ai_recognition as ai_recognition


def test_http_get_cache_expires_after_thirty_seconds(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(ai_recognition.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(ai_recognition, "_HTTP_CACHE", {})
    monkeypatch.setattr(ai_recognition, "_HTTP_INFLIGHT", {})

    ai_recognition._cache_set("test-get", {"value": "cached"})
    assert ai_recognition._cache_get("test-get") == (True, {"value": "cached"})

    now[0] += 30.1
    assert ai_recognition._cache_get("test-get") == (False, None)


def test_identical_http_get_waits_for_inflight_result(monkeypatch):
    monkeypatch.setattr(ai_recognition, "_HTTP_CACHE", {})
    monkeypatch.setattr(ai_recognition, "_HTTP_INFLIGHT", {})
    assert ai_recognition._cache_get("test-inflight") == (False, None)

    lookup_started = threading.Event()
    result = []

    def wait_for_cached_response():
        lookup_started.set()
        result.append(ai_recognition._cache_get("test-inflight"))

    waiter = threading.Thread(target=wait_for_cached_response)
    waiter.start()
    assert lookup_started.wait(timeout=1)
    ai_recognition._cache_set("test-inflight", {"value": "shared"})
    waiter.join(timeout=1)

    assert not waiter.is_alive()
    assert result == [(True, {"value": "shared"})]


def test_identical_gemini_image_request_uses_bounded_cached_result(monkeypatch, tmp_path: Path):
    image_path = tmp_path / "recognition.jpg"
    image_path.write_bytes(b"same-image-content")
    parsed = {"identified": True, "landmark_name": "Test landmark"}
    generate_calls = []
    configs = []

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            generate_calls.append(model)
            configs.append(config)
            return SimpleNamespace(text='{"identified": true, "landmark_name": "Test landmark"}')

    class FakeClient:
        models = FakeModels()

    monkeypatch.setattr(ai_recognition.Config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(ai_recognition, "_get_gemini_models", lambda: ["gemini-test"])
    monkeypatch.setattr(ai_recognition.genai, "Client", lambda **_kwargs: FakeClient())
    monkeypatch.setattr(ai_recognition, "_GEMINI_CACHE", {})

    first = ai_recognition._recognize_worldwide_with_gemini(image_path, scene_hint="temple")
    second = ai_recognition._recognize_worldwide_with_gemini(image_path, scene_hint="temple")

    assert first[0] == parsed
    assert second == first
    assert generate_calls == ["gemini-test"]
    assert configs[0].max_output_tokens == 512
