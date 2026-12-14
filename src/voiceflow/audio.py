import queue
import threading
import sounddevice as sd
from .vad_segmenter import Segmenter, FRAME
from .denoise import Denoiser


def devices():
    apis = sd.query_hostapis()
    return {f"{apis[d['hostapi']]['name']} / {d['name']}": i
            for i, d in enumerate(sd.query_devices()) if d["max_input_channels"] > 0}


class Capture:
    def __init__(self, cfg, submit, error):
        self.cfg = cfg
        self.submit = submit
        self.error = error
        self.segment = Segmenter(cfg)
        self.pcm = queue.Queue(256)
        self.dropped = False
        self.stream = None
        self.suppress_frames = 0
        self.suppress_lock = threading.Lock()
        self.denoiser = None
        self.denoise_enabled = cfg.denoise

    def callback(self, data, frames, timing, status):
        try:
            self.pcm.put_nowait((bytes(data), bool(status) or self.dropped))
            self.dropped = False
        except queue.Full:
            self.dropped = True

    def suppress_vad_for(self, milliseconds=120):
        with self.suppress_lock:
            self.suppress_frames = max(self.suppress_frames, (milliseconds + 29) // 30)

    def start(self):
        device = None
        if self.cfg.microphone:
            device = devices().get(self.cfg.microphone)
            if device is None:
                raise RuntimeError("所选麦克风已断开，请重新选择设备")
        self.stream = sd.RawInputStream(samplerate=16000, channels=1, dtype="int16",
                                       blocksize=480, device=device, callback=self.callback)
        self.thread = threading.Thread(target=self.consume, daemon=True)
        self.thread.start()
        try:
            self.stream.start()
        except Exception:
            self.stop()
            raise

    def feed_audio(self, frame):
        if self.denoise_enabled:
            if frame is None and self.denoiser is None:
                return
            try:
                if self.denoiser is None:
                    self.denoiser = Denoiser()
                frames = self.denoiser.process(frame)
            except Exception as exc:
                frames = self.denoiser.pending if self.denoiser is not None else [frame]
                self.denoiser = None
                self.denoise_enabled = False
                self.error(f'麦克风降噪异常，本次监听已恢复原声（{type(exc).__name__}）')
        else:
            frames = () if frame is None else (frame,)
        for audio in frames:
            sentence = self.segment.feed(audio)
            if sentence:
                self.submit(sentence)

    def consume(self):
        pending = bytearray()
        while True:
            packet = self.pcm.get()
            if packet is None:
                self.feed_audio(None)
                tail = self.segment.finish()
                if tail:
                    self.submit(tail)
                return
            data, gap = packet
            if gap:
                self.segment.reset()
                self.denoiser = None
                pending.clear()
                self.error("音频采集中断，已丢弃断点处的残句")
            pending.extend(data)
            while len(pending) >= FRAME:
                frame = bytes(pending[:FRAME])
                del pending[:FRAME]
                with self.suppress_lock:
                    if self.suppress_frames:
                        self.suppress_frames -= 1
                        continue
                self.feed_audio(frame)

    def stop(self):
        try:
            self.stream.abort()
        finally:
            try:
                self.stream.close()
            finally:
                if self.dropped:
                    self.pcm.put((b"", True))
                self.pcm.put(None)
                self.thread.join()
