import logging
from collections import OrderedDict
import threading
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import sounddevice as sd


PRESET_FREQUENCIES = {
    "tick": (880,),
    "rise": (520, 760),
    "fall": (760, 520),
    "soft": (620,),
    "low": (260,),
}


@dataclass
class Playback:
    name: str
    config: object
    done: threading.Event


def synthesize_preset(name, duration_ms, volume=1.0, sample_rate=44100):
    frequencies = PRESET_FREQUENCIES[name]
    count = max(1, round(sample_rate * duration_ms / 1000))
    time_axis = np.arange(count, dtype=np.float32) / sample_rate
    samples = np.zeros(count, dtype=np.float32)
    if len(frequencies) == 2:
        split = count // 2
        samples[:split] = np.sin(2 * np.pi * frequencies[0] * time_axis[:split])
        samples[split:] = np.sin(2 * np.pi * frequencies[1] * time_axis[split:])
    else:
        samples = np.sin(2 * np.pi * frequencies[0] * time_axis)
    fade = min(round(sample_rate * 0.008), count)
    envelope = np.ones(count, dtype=np.float32)
    if fade:
        envelope[:fade] = np.linspace(0, 1, fade, dtype=np.float32)
        envelope[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)
    if name == "soft":
        envelope *= np.linspace(0.55, 0.3, count, dtype=np.float32)
    return (samples * envelope * volume * 0.22).astype(np.float32)


def load_pcm_wav(path, duration_ms):
    with wave.open(str(path), "rb") as source:
        if source.getcomptype() != "NONE":
            raise ValueError("自定义提示音必须是未压缩 PCM WAV")
        channels = source.getnchannels()
        width = source.getsampwidth()
        rate = source.getframerate()
        frames = source.readframes(min(source.getnframes(), max(1, round(rate * duration_ms / 1000))))
    if channels not in (1, 2) or width not in (1, 2, 3, 4) or rate < 8000:
        raise ValueError("WAV 必须为 8–32 位、单声道或双声道 PCM")
    if width == 1:
        values = np.frombuffer(frames, dtype=np.uint8).astype(np.float32)
        values = (values - 128.0) / 128.0
    elif width == 2:
        values = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 3:
        raw = np.frombuffer(frames, dtype=np.uint8).reshape(-1, 3)
        signed = raw[:, 0].astype(np.int32) | (raw[:, 1].astype(np.int32) << 8) | (raw[:, 2].astype(np.int32) << 16)
        signed = (signed ^ 0x800000) - 0x800000
        values = signed.astype(np.float32) / 8388608.0
    else:
        values = np.frombuffer(frames, dtype="<i4").astype(np.float32) / 2147483648.0
    if channels == 2:
        values = values.reshape(-1, 2).mean(axis=1)
    limit = max(1, round(rate * duration_ms / 1000))
    values = values[:limit].copy()
    fade = min(round(rate * 0.008), len(values))
    if fade:
        values[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)
    return values, rate


class FeedbackPlayer:
    """Serial, interruptible sounddevice playback on one daemon worker."""

    def __init__(self, config, notify=None, sentence_started=None):
        self.config = config
        self.notify = notify or (lambda _message: None)
        self.sentence_started = sentence_started or (lambda _ms: None)
        self.condition = threading.Condition()
        self.pending = None
        self.generation = 0
        self.closed = False
        self.cache = OrderedDict()
        self.thread = threading.Thread(target=self._run, name="voiceflow-feedback", daemon=True)
        self.thread.start()

    def update(self, config):
        self.config = config

    def play(self, name, wait=False, config=None, preview=False):
        config = config or self.config
        event = config.events[name]
        if config.mute_all or (not event.enabled and not preview):
            return
        request = Playback(name, config, threading.Event())
        with self.condition:
            if self.closed:
                return
            self.generation += 1
            if self.pending:
                self.pending.done.set()
            self.pending = request
            self.condition.notify()
        if wait:
            request.done.wait()

    def _audio(self, request):
        event = request.config.events[request.name]
        key = ("preset", event.preset, event.duration_ms)
        rate = 44100
        if event.kind == "file":
            try:
                path = Path(event.file)
                file_key = (str(path), path.stat().st_mtime_ns, event.duration_ms)
                if file_key not in self.cache:
                    self.cache[file_key] = load_pcm_wav(path, event.duration_ms)
                key = file_key
            except (OSError, EOFError, wave.Error, ValueError):
                self.notify("无法读取所选 PCM WAV，已改用内置提示音。")
        if key not in self.cache:
            self.cache[key] = synthesize_preset(event.preset, event.duration_ms), rate
        self.cache.move_to_end(key)
        while len(self.cache) > 32:
            self.cache.popitem(last=False)
        samples, rate = self.cache[key]
        return samples * (request.config.master_volume * event.volume), rate

    def _run(self):
        while True:
            with self.condition:
                self.condition.wait_for(lambda: self.closed or self.pending)
                if self.closed:
                    return
                request, self.pending = self.pending, None
                generation = self.generation
            try:
                samples, rate = self._audio(request)
                block = max(1, rate // 100)
                with sd.OutputStream(samplerate=rate, channels=1, dtype="float32", latency="low") as stream:
                    self.sentence_started(round(1000 * (len(samples)/rate + stream.latency)) + 120)
                    for offset in range(0, len(samples), block):
                        if self.generation != generation:
                            stream.abort()
                            break
                        stream.write(samples[offset:offset+block])
            except Exception as exc:
                logging.warning("提示音播放失败 %s", type(exc).__name__)
                self.notify("提示音播放失败，请检查 Windows 输出设备。")
            finally:
                request.done.set()

    def close(self):
        with self.condition:
            self.closed = True
            self.generation += 1
            if self.pending:
                self.pending.done.set()
            self.condition.notify()
        self.thread.join(timeout=2)
