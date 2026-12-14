from dataclasses import replace
from voiceflow.config import Config
from voiceflow.vad_segmenter import Segmenter


class Fake:
    def is_speech(self, frame, rate):
        assert rate == 16000
        return frame[0] != 0


quiet = bytes(960)
voice = bytes([1]) * 960


def segment(**kw):
    return Segmenter(replace(Config(), **kw), Fake())


def test_silence_reset_and_cut():
    s = segment()
    for f in [voice]*9 + [quiet]*26 + [voice] + [quiet]*26:
        assert s.feed(f) is None
    assert s.feed(quiet)
    assert s.finish() is None


def test_pre_roll():
    s = segment()
    for f in [quiet]*14 + [voice]*9:
        s.feed(f)
    assert s.finish() == quiet*10 + voice*9


def test_noise_and_flush():
    s = segment()
    for f in [voice]*8 + [quiet]*27:
        assert s.feed(f) is None
    for _ in range(9):
        s.feed(voice)
    assert s.finish() == voice*9
    assert s.finish() is None


def test_max_and_short_continuation():
    s = segment()
    for _ in range(499):
        assert s.feed(voice) is None
    assert s.feed(voice) == voice*500
    s.feed(voice)
    assert s.finish() == voice


def test_real_vad_silence():
    s = Segmenter(Config())
    for _ in range(50):
        assert s.feed(quiet) is None
    assert s.finish() is None


def test_frame_identity_across_limit():
    s = segment()
    inputs = [bytes([1]) + i.to_bytes(2, "little") + bytes(957) for i in range(504)]
    parts = [part for frame in inputs if (part := s.feed(frame))]
    parts.append(s.finish())
    assert [len(p)//960 for p in parts] == [500,4]
    assert b"".join(parts) == b"".join(inputs)
