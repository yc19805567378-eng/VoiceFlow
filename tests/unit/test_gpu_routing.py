from types import SimpleNamespace
from dataclasses import replace
import pytest
from voiceflow.config import Config, from_dict
from voiceflow.asr import routing


@pytest.fixture
def environment(tmp_path, monkeypatch):
    events = []
    sample = [6000, 0, 'GPU-test']
    class Driver:
        def sample(self, uuid=None):
            return tuple(sample)
        def close(self):
            pass
    class Process:
        alive = True
        def __init__(self, model, cfg, uuid=None):
            self.status = 'CUDA' if uuid else 'CPU'
            events.append(('load', self.status))
        def decode(self, pcm):
            events.append((pcm, self.status))
            if self.status == 'CUDA' and pcm == b'fail':
                raise EOFError()
            return pcm
        def close(self):
            events.append(('close', self.status))
    monkeypatch.setattr(routing, 'Nvidia', Driver)
    monkeypatch.setattr(routing, 'Worker', Process)
    model_file = tmp_path/'model.gguf'
    model_file.touch()
    return SimpleNamespace(kind='qwen3-asr', files={'llm':model_file}), sample, events


def test_retry_same_pcm_once(environment):
    model, _, events = environment
    router = routing.RoutedQwen(model, Config())
    try:
        assert [router.decode(x) for x in (b'first', b'fail', b'last')] == [b'first', b'fail', b'last']
        assert events == [('load','CUDA'),(b'first','CUDA'),(b'fail','CUDA'),('close','CUDA'),('load','CPU'),(b'fail','CPU'),(b'last','CPU')]
    finally:
        router.close()


def test_pressure_and_recovery(environment, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(routing, 'time', SimpleNamespace(monotonic=lambda: clock[0]))
    model, sample, events = environment
    sample[0] = 1024
    router = routing.RoutedQwen(model, Config())
    try:
        assert events == [('load','CPU')]
        sample[0] = 6000
        router.cooldown = 0
        router.decode(b'free')
        sample[1] = 95
        router.decode(b'short spike')
        assert events[-1] == (b'short spike', 'CUDA')
        clock[0] += 2.1
        router.decode(b'busy')
        assert events[-3:] == [('close','CUDA'),('load','CPU'),(b'busy','CPU')]
    finally:
        router.close()


def test_split_fp16_uses_same_gpu_and_releases_at_low_memory(environment, tmp_path):
    _, sample, events = environment
    model = SimpleNamespace(kind='sensevoice', files={'encoder': tmp_path/'encoder.onnx', 'ctc': tmp_path/'ctc.onnx'})
    for file in model.files.values():
        file.touch()
    router = routing.RoutedASR(model, Config())
    try:
        assert router.status == 'CUDA'
        sample[0] = 1300
        assert router.decode(b'low') == b'low'
        assert events[-3:] == [('close', 'CUDA'), ('load', 'CPU'), (b'low', 'CPU')]
    finally:
        router.close()


@pytest.mark.parametrize('kind,keys', [('sensevoice', ('model',)), ('whisper', ('encoder', 'decoder')),
                                      ('faster-whisper', ())])
def test_generic_model_admission_and_retry(environment, tmp_path, kind, keys):
    from voiceflow.models import Model
    _, sample, events = environment
    files = {key: tmp_path / f'{key}.onnx' for key in keys}
    for path in list(files.values()) or [tmp_path / 'model.bin']:
        with path.open('wb') as file:
            file.truncate(1024 * 1024)
    model = Model(kind, tmp_path, kind + '/test', files)
    assert routing.supports_cuda(model)
    sample[0] = routing.RESERVE_MIB + routing.WORKSPACE_MIB
    router = routing.RoutedASR(model, Config())
    try:
        assert events == [('load','CPU')]
        sample[0] = 6000
        router.cooldown = 0
        assert router.decode(b'fail') == b'fail'
        assert events[-4:] == [(b'fail','CUDA'),('close','CUDA'),('load','CPU'),(b'fail','CPU')]
    finally:
        router.close()


def test_faster_reports_runtime_device_and_refuses_silent_cpu(tmp_path, monkeypatch):
    import sys
    from voiceflow.asr.faster_whisper import Faster
    from voiceflow.models import Model
    (tmp_path / 'tokenizer.json').touch()
    calls = []
    runtime = SimpleNamespace(device='cuda', compute_type='float16')

    def loader(folder, **kwargs):
        calls.append(kwargs)
        return SimpleNamespace(model=runtime)

    monkeypatch.setitem(sys.modules, 'faster_whisper', SimpleNamespace(WhisperModel=loader))
    monkeypatch.setitem(sys.modules, 'ctranslate2', SimpleNamespace(get_supported_compute_types=lambda *_: {'float16'}))
    model = Model('faster-whisper', tmp_path, 'faster-whisper/local', {})
    backend = Faster(model, Config(), cuda=True)
    assert calls[-1]['device'] == 'cuda' and calls[-1]['local_files_only']
    assert backend.status.startswith('CUDA')
    runtime.device = 'cpu'
    with pytest.raises(RuntimeError, match='CUDA'):
        Faster(model, Config(), cuda=True)
    assert Faster(model, Config()).status == 'CPU'
    assert calls[-1]['device'] == 'cpu' and calls[-1]['compute_type'] == 'int8'


@pytest.mark.parametrize('kind', ['sensevoice', 'whisper'])
def test_sherpa_keeps_cpu_and_requires_active_cuda(tmp_path, monkeypatch, kind):
    from voiceflow.asr import sherpa
    from voiceflow.models import Model
    calls = []

    def create(**opts):
        calls.append(opts['provider'])
        return object()

    factories = SimpleNamespace(from_sense_voice=create, from_whisper=create)
    monkeypatch.setattr(sherpa.sherpa_onnx, 'OfflineRecognizer', factories)
    monkeypatch.setattr(sherpa, 'cuda_session_active', lambda: False, raising=False)
    files = {'model': 'model.onnx'} if kind == 'sensevoice' else {'encoder': 'encoder.onnx', 'decoder': 'decoder.onnx'}
    model = Model(kind, tmp_path, kind+'/test', files)
    with pytest.raises(RuntimeError, match='CUDA'):
        sherpa.Sherpa(model, Config(), cuda=True)
    monkeypatch.setattr(sherpa, 'cuda_session_active', lambda: True)
    assert sherpa.Sherpa(model, Config(), cuda=True).status.startswith('CUDA')
    assert sherpa.Sherpa(model, Config()).status == 'CPU'
    assert calls == ['cuda', 'cuda', 'cpu']


def test_device_config():
    assert from_dict({'schema_version':2}).qwen_device == 'auto'
    assert from_dict(replace(Config(),qwen_device='cpu').to_dict()).qwen_device == 'cpu'
    with pytest.raises(ValueError):
        replace(Config(),qwen_device='invalid').validate()
