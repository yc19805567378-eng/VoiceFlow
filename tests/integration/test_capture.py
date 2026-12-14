import wave
import threading
import pytest
from voiceflow.config import Config, home
from voiceflow.audio import Capture


def test_two_sentences_then_flush():
    wav = home()/".work"/"fixtures"/"sapi-zh.wav"
    if not wav.exists():
        pytest.skip("请先运行 tools/sapi_sample.ps1")
    with wave.open(str(wav),"rb") as f:
        assert (f.getframerate(),f.getnchannels(),f.getsampwidth()) == (16000,1,2)
        data = f.readframes(f.getnframes())
    # 用同一条 SAPI 语音构造两句话，最后一段不补静音。
    frame = 960
    data = data[:len(data)//frame*frame]
    # 去掉 SAPI 自带的末尾零填充。
    while data.endswith(bytes(frame)):
        data = data[:-frame]
    parts, errors = [], []
    capture = Capture(Config(), parts.append, errors.append)
    capture.thread = threading.Thread(target=capture.consume)
    capture.thread.start()
    for packet in (data, bytes(frame*40), data):
        # 可变块长度也应被重组为精确的 960 字节帧。
        capture.pcm.put((packet, False))
    capture.pcm.put(None)
    capture.thread.join(3)
    assert not capture.thread.is_alive() and not errors
    assert len(parts) == 2
    assert all(len(p) % frame == 0 for p in parts)
