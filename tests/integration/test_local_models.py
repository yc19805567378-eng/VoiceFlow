import re
import os
import sys
from pathlib import Path
import pytest
from voiceflow.config import home
from voiceflow.models import scan

sys.path.insert(0, str(home()/"tools"))
from asr_wav import recognize


@pytest.mark.parametrize("kind", ["sensevoice", "whisper", "faster-whisper", "qwen3-asr"])
def test_chinese_transcription(kind):
    models, _ = scan(Path(os.environ.get("VOICEFLOW_TEST_MODELS", home()/"models")))
    model = next((m for m in models if m.kind == kind), None)
    if model is None:
        pytest.skip(f"缺少本地 {kind} 模型")
    wav = model.folder / "test_wavs" / "zh.wav"
    if wav.exists() and kind == "sensevoice":
        words = recognize(model, wav)
        assert re.search(r"[\u3400-\u9fff]{2}", words), "官方 WAV 未产生可辨识中文"
        reference = wav.with_suffix(".txt")
        if reference.is_file():
            assert re.sub(r"[^\w]", "", reference.read_text(encoding="utf-8-sig")) == re.sub(r"[^\w]", "", words)
        return
    else:
        wav = home()/".work"/"fixtures"/"sapi-zh.wav"
        expected = ("你好", "今天天气不错")
    if not wav.is_file():
        pytest.skip("缺少官方 zh.wav 和备用 SAPI 中文 WAV")
    words = re.sub(r"[^\w]", "", recognize(model, wav))
    assert all(word in words for word in expected)
