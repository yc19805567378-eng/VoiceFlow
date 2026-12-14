from unittest.mock import patch
from voiceflow.config import storage
from voiceflow.models import scan


def test_storage_fallback(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA",str(tmp_path))
    with patch("voiceflow.config.tempfile.TemporaryFile", side_effect=PermissionError):
        assert storage(tmp_path) == tmp_path/"VoiceFlow"


def test_ambiguous_pairs(tmp_path):
    for name in ("a-encoder.onnx","a-decoder.onnx","a-tokens.txt",
                 "b-encoder.onnx","b-decoder.onnx","b-tokens.txt"):
        (tmp_path/name).touch()
    models, issues = scan(tmp_path)
    assert not models and issues
