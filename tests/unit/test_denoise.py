import numpy as np

from voiceflow.audio import Capture
from voiceflow.config import Config
from voiceflow.vad_segmenter import FRAME, RATE


def capture_frames(pcm, enabled):
    from voiceflow.vad_segmenter import Segmenter

    class Speech:
        def is_speech(self, frame, rate):
            assert len(frame) == FRAME and rate == RATE
            return True

    results, errors = [], []
    cfg = Config(denoise=enabled, min_speech_ms=1)
    capture = Capture(cfg, results.append, errors.append)
    capture.segment = Segmenter(cfg, Speech())
    for start in range(0, len(pcm), FRAME):
        capture.callback(pcm[start:start + FRAME], 480, None, False)
    capture.pcm.put(None)
    capture.consume()
    return b''.join(results), errors


def test_capture_bypass_and_denoised_tail_alignment():
    t = np.arange(101 * 480) / RATE
    samples = 1800 * np.sin(2 * np.pi * 50 * t)
    samples += np.random.default_rng(7).normal(0, 150, len(t))
    samples[-300:] += 5500 * np.sin(2 * np.pi * 1900 * t[-300:])
    pcm = samples.astype('<i2').tobytes()
    assert capture_frames(pcm, False) == (pcm, [])
    clean, errors = capture_frames(pcm, True)
    assert errors == []
    assert len(clean) == len(pcm)
    out = np.frombuffer(clean, '<i2')
    assert out[16000:-480].std() < samples[16000:-480].std() * 0.5
    assert out[-250:].std() > 1600


def test_capture_recovers_original_pending_audio_when_filter_breaks(monkeypatch):
    import av

    real_graph = av.filter.Graph

    class BrokenGraph:
        def __init__(self):
            self.graph = real_graph()
            self.count = 0

        def __getattr__(self, key):
            return getattr(self.graph, key)

        def push(self, frame):
            self.count += 1
            if self.count == 2:
                raise RuntimeError('simulated filter failure')
            self.graph.push(frame)

    monkeypatch.setattr(av.filter, 'Graph', BrokenGraph)
    pcm = b''.join(bytes([i]) * FRAME for i in range(1, 6))
    received, errors = capture_frames(pcm, True)
    assert received == pcm
    assert len(errors) == 1 and '恢复原声' in errors[0]


def test_capture_gap_clears_filter_history_and_preserves_final_frame():
    samples = np.arange(480 * 7)
    pcm = (6000 * np.sin(2 * np.pi * 800 * samples / RATE)).astype('<i2').tobytes()
    for n in range(1, 7):
        outputs, errors = [], []
        capture = Capture(Config(denoise=True), outputs.append, errors.append)
        capture.segment.feed = lambda frame: frame
        capture.callback(bytes([42]) * FRAME, 480, None, False)
        capture.callback(pcm[:n * FRAME], n * 480, None, True)
        capture.pcm.put(None)
        capture.consume()
        assert len(errors) == 1 and '中断' in errors[0]
        assert len(outputs) == n
        assert b''.join(outputs) == capture_frames(pcm[:n * FRAME], True)[0]
