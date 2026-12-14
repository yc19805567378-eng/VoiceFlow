import wave

import numpy as np

from voiceflow.feedback import load_pcm_wav, synthesize_preset


def test_builtin_feedback_lengths_and_envelope():
    for name in ("tick", "rise", "fall", "soft", "low"):
        samples = synthesize_preset(name, 80, 0.5, 16000)
        assert len(samples) == 1280
        assert samples.dtype == np.float32
        assert np.max(np.abs(samples)) <= 0.12
        assert abs(samples[0]) < 0.001
        assert abs(samples[-1]) < 0.001


def test_pcm_wav_is_trimmed_and_faded(tmp_path):
    path = tmp_path / "tone.wav"
    source = np.full(8000, 16000, dtype="<i2")
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(16000)
        output.writeframes(source.tobytes())
    samples, rate = load_pcm_wav(path, 100)
    assert rate == 16000
    assert len(samples) == 1600
    assert samples[0] > 0.4
    assert abs(samples[-1]) < 0.001
