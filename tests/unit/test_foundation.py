from dataclasses import replace
import pytest
from voiceflow.config import Config, FeedbackEvent, from_dict, read, save
from voiceflow.models import scan, choose


def test_scan(tmp_path):
    for folder, names in {"甲": ["model.int8.onnx","tokens.txt"], "乙": ["tiny-encoder.int8.onnx","tiny-decoder.int8.onnx","tiny-tokens.txt"], "丙": ["config.json","model.bin"], ".venv/bad":["model.bin","config.json"]}.items():
        path = tmp_path / folder
        path.mkdir(parents=True)
        for n in names:
            (path/n).touch()
    models, issues = scan(tmp_path)
    assert not issues
    assert [m.kind for m in models] == ["sensevoice","whisper","faster-whisper"]
    assert choose(models, models[-1].key) == models[-1]
    assert choose(models, "missing") == models[0]
    assert choose([], None) is None


def test_config(tmp_path):
    path = tmp_path/"config.json"
    cfg = read(path)
    changed = replace(cfg, silence_ms=900)
    save(path, changed)
    with pytest.raises(ValueError):
        save(path, replace(cfg, threads=-1))
    assert read(path) == changed
    path.write_text("{")
    with pytest.raises(ValueError):
        read(path)


def test_config_v2_round_trip_and_v1_migration(tmp_path):
    path = tmp_path / "config.json"
    legacy = {
        "schema_version": 1,
        "hotkey": "alt+c",
        "silence_ms": 900,
        "sound": True,
        "model": "sensevoice/.",
    }
    path.write_text(__import__("json").dumps(legacy), encoding="utf-8")
    migrated = read(path)
    assert migrated.speech_profile == "balanced"
    assert [profile.name for profile in migrated.speech_profiles] == ["响应优先", "均衡", "准确率优先"]
    assert migrated.hotkey == "alt+c"
    assert migrated.silence_ms == 900
    assert migrated.sound
    assert migrated.model == "sensevoice/."
    save(path, migrated)
    raw = __import__("json").loads(path.read_text(encoding="utf-8"))
    assert raw["schema_version"] == 2
    assert raw["hotkey"]["toggle"] == "alt+c"
    assert raw["vad"]["silence_ms"] == 900
    assert read(path) == migrated


def test_feedback_event_validation():
    with pytest.raises(ValueError):
        FeedbackEvent(True, "file", "tick", duration_ms=0).validate()
    with pytest.raises(ValueError):
        from_dict({"schema_version": 3})


def test_single_mixed_precision_pair(tmp_path):
    for name in ("encoder.int8.onnx","decoder.onnx","tokens.txt"):
        (tmp_path/name).touch()
    models, issues = scan(tmp_path)
    assert not issues and models[0].kind == "whisper"


def test_split_sensevoice_root(tmp_path):
    for name in ("SenseVoice-Encoder.fp16.onnx", "SenseVoice-CTC.fp16.onnx"):
        (tmp_path / name).touch()
    assert "tokenizer.bpe.model" in scan(tmp_path)[1][0]
    (tmp_path / "tokenizer.bpe.model").touch()
    models, issues = scan(tmp_path)
    assert not issues and [m.key for m in models] == ["sensevoice/."]
    assert set(models[0].files) == {"encoder", "ctc", "tokenizer"}


def test_qwen_mixed_model_folder(tmp_path):
    for name in ('model.onnx', 'tokens.txt', 'encoder.onnx', 'decoder.onnx',
                 'qwen3_asr_encoder_frontend.onnx', 'qwen3_asr_encoder_backend.onnx'):
        (tmp_path / name).touch()
    models, issues = scan(tmp_path)
    assert [m.kind for m in models] == ['sensevoice', 'whisper']
    assert len(issues) == 1 and 'qwen3_asr_llm.gguf' in issues[0]
    (tmp_path / 'qwen3_asr_llm.gguf').touch()
    models, issues = scan(tmp_path)
    assert not issues
    assert [m.kind for m in models] == ['sensevoice', 'whisper', 'qwen3-asr']
    assert choose(models, 'qwen3-asr/.') == models[-1]
from dataclasses import replace
import pytest

from voiceflow.config import Config, SpeechProfile, from_dict, read, save


def test_speech_profiles_round_trip_and_apply_defaults(tmp_path):
    config = Config()
    raw = config.to_dict()

    assert [profile.name for profile in config.speech_profiles] == [
        "响应优先",
        "均衡",
        "准确率优先",
    ]
    assert config.speech_profile == "balanced"
    assert raw["asr"]["speech_profile"] == "balanced"
    assert raw["asr"]["speech_profiles"][0]["max_segment_ms"] == 6000

    custom = SpeechProfile(
        id="custom-test",
        name="课堂发言",
        silence_ms=900,
        pre_roll_ms=360,
        min_speech_ms=300,
        max_segment_ms=12000,
        vad_mode=1,
    )
    saved = replace(config, speech_profiles=(*config.speech_profiles, custom),
                    speech_profile=custom.id)
    path = tmp_path / "config.json"
    save(path, saved)
    loaded = read(path)

    assert loaded == saved
    assert loaded.speech_profiles[-1].max_segment_ms == 12000


def test_speech_profile_validation_rejects_duplicate_and_missing_active():
    config = Config()
    with pytest.raises(ValueError, match="重复"):
        replace(config, speech_profiles=(*config.speech_profiles, config.speech_profiles[0])).validate()
    with pytest.raises(ValueError, match="当前"):
        replace(config, speech_profile="missing").validate()
