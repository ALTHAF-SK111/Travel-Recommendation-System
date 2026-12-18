from __future__ import annotations

import importlib
import sys

from modules import train_india_model


def test_clip_loader_skips_when_models_and_optional_packages_are_unavailable(monkeypatch):
    monkeypatch.setitem(sys.modules, "onnxruntime", None)
    monkeypatch.setitem(sys.modules, "tokenizers", None)

    importlib.reload(train_india_model)
    monkeypatch.setattr(train_india_model, "_resolve_local_clip_dir", lambda: None)

    assert train_india_model.get_onnx_clip_sessions() is None
