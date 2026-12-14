from collections import deque

RATE = 16000
FRAME = 960


class Segmenter:
    def __init__(self, cfg, vad=None):
        if vad is None:
            import webrtcvad
            vad = webrtcvad.Vad(cfg.vad_mode)
        self.cfg = cfg
        self.vad = vad
        self.pre = deque(maxlen=(cfg.pre_roll_ms + 29) // 30)
        self.reset()

    def reset(self):
        self.pre.clear()
        self.frames = []
        self.voiced = self.quiet = 0
        self.continuation = False

    def finish(self, limit=False):
        valid = self.voiced and (self.continuation or self.voiced * 30 >= self.cfg.min_speech_ms)
        result = b"".join(self.frames) if valid else None
        continuation = bool(limit and valid and self.quiet == 0)
        self.reset()
        self.continuation = continuation
        return result

    def feed(self, frame):
        if len(frame) != FRAME:
            raise ValueError("VAD 输入必须为 960 字节")
        speech = self.vad.is_speech(frame, RATE)
        if not self.frames:
            if not speech:
                self.pre.append(frame)
                self.continuation = False
                return None
            self.frames.extend(self.pre)
            self.pre.clear()
        self.frames.append(frame)
        self.voiced += int(speech)
        self.quiet = 0 if speech else self.quiet + 1
        if self.quiet * 30 >= self.cfg.silence_ms:
            return self.finish()
        if len(self.frames) >= self.cfg.max_segment_ms // 30:
            return self.finish(limit=True)
        return None
