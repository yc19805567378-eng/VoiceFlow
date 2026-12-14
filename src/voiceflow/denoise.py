from collections import deque
from fractions import Fraction

from .vad_segmenter import FRAME, RATE


class Denoiser:
    """Convert FFmpeg's variable output blocks back to complete 30 ms frames."""

    def __init__(self):
        import av

        self.av = av
        self.graph = av.filter.Graph()
        self.graph.threads = 1
        self.clock = Fraction(1, RATE)
        self.position = 0
        source = self.graph.add_abuffer(sample_rate=RATE, format='s16', layout='mono',
                                        time_base=self.clock)
        self.graph.link_nodes(
            source,
            self.graph.add('highpass', 'f=85:p=2'),
            self.graph.add('afftdn', 'nr=10:nf=-38:tn=1:gs=5'),
            self.graph.add('equalizer', 'f=2300:t=q:w=0.85:g=1.5'),
            self.graph.add('lowpass', 'f=6900:p=2'),
            self.graph.add('aformat', 'sample_fmts=s16'),
            self.graph.add('abuffersink'),
        )
        self.graph.configure()
        # afftdn buffers two 12.5 ms hops. Drop only the initial delay.
        self.skip_bytes = 2 * (RATE // 40)
        self.output = bytearray()
        self.pending = deque()

    def process(self, frame):
        if frame is not None:
            self.pending.append(frame)
        elif not self.pending:
            return []

        # Push enough silence to release the last hop, never send padding to VAD.
        data = frame if frame is not None else bytes(2 * FRAME)
        audio = self.av.AudioFrame(format='s16', layout='mono', samples=len(data) // 2)
        audio.planes[0].update(data)
        audio.sample_rate = RATE
        audio.time_base = self.clock
        audio.pts = self.position
        self.position += audio.samples
        self.graph.push(audio)
        while True:
            try:
                block = self.graph.pull()
            except self.av.error.BlockingIOError:
                break
            size = block.samples * 2
            skip = min(self.skip_bytes, size)
            self.skip_bytes -= skip
            self.output.extend(memoryview(block.planes[0])[skip:size])

        count = min(len(self.pending), len(self.output) // FRAME)
        if len(self.pending) - count > 2 or (frame is None and count < len(self.pending)):
            raise RuntimeError('降噪滤镜输出不足')
        ready = []
        for _ in range(count):
            ready.append(bytes(self.output[:FRAME]))
            del self.output[:FRAME]
            self.pending.popleft()
        return ready
