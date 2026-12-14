import struct

import pytest


def sample(name, words, signature=b'DCS'):
    data = bytearray(0x1540)
    data[:8] = b'\x40\x15\x00\x00' + signature + b'\x01'
    struct.pack_into('<II', data, 0x120, len(words), len(words))
    label = name.encode('utf-16-le')
    data[0x130:0x130 + len(label)] = label
    data += struct.pack('<IHH', 1, 0, 2) + b'a\x00'
    for word in words:
        text = word.encode('utf-16-le')
        data += struct.pack('<HHHH', 1, 2, 0, len(text)) + text + struct.pack('<HH', 2, 10)
    return bytes(data)


def test_read_sogou_terms_rejects_wrong_source_and_truncation():
    from voiceflow.industry import read_scel

    for signature in (b'DCS', b'ECS'):
        blob = sample('计算机名词', ['语音识别', '语音识别', '显存'], signature)
        assert read_scel(blob, '计算机名词') == ('语音识别', '显存')
        for bad in (blob[:-1], b'<html>error</html>', sample('其他', ['显存'])):
            with pytest.raises(ValueError):
                read_scel(bad, '计算机名词')


def test_daily_check_manual_refresh_partial_failure_and_restart(tmp_path):
    from voiceflow.industry import IndustryPacks

    it, web = '计算机名词', '网络流行新词'
    feeds = {it: sample(it, ['语音识别', '显存']), web: sample(web, ['热词'])}
    store = IndustryPacks(tmp_path)
    assert not store.due()
    store.configure(True, {it, web})
    assert store.due()
    assert store.update(feeds.__getitem__) == {}
    assert not store.due(store.checked + 86399)
    assert store.due(store.checked + 86400)
    feeds[it] = b'error'
    feeds[web] = sample(web, ['新词'])
    assert set(store.update(feeds.__getitem__)) == {it}
    assert list(store.search('词')) == [('新词', web)]
    assert list(store.search('语音')) == [('语音识别', it)]

    def offline(name):
        raise TimeoutError()

    assert set(store.update(offline)) == {it, web}
    store.configure(False, {it})
    again = IndustryPacks(tmp_path)
    assert not again.due(again.checked + 90000)
    assert again.enabled == {it}
    assert not list(again.search('词'))
    assert list(again.search('显存')) == [('显存', it)]
    assert again.packs[web] == ('新词',)


def test_live_qwen_prefers_personal_terms_and_uses_recent_topic_only(tmp_path):
    from threading import Thread
    from types import SimpleNamespace
    from voiceflow.config import Config
    from voiceflow.controller import Controller
    from voiceflow.lexicon import Lexicon, Rule

    calls = []

    class Engine:
        def decode(self, pcm, hints=()):
            calls.append(hints)
            return '测试语音识别和显卡驱动'

    app = Controller(tmp_path, tmp_path / 'config.json', Config())
    app.model = SimpleNamespace(kind='qwen3-asr')
    app.engine = Engine()
    app.lexicon = Lexicon([Rule('显卡驱动', 'GPU 驱动')], contextual=True)
    Thread(target=app.recognize, daemon=True).start()

    def speak():
        app.submit(b'audio')
        entry, _ = app.output.get(timeout=2)
        assert entry['text'] == '测试语音识别和GPU 驱动'
        app.output.task_done()

    speak()
    app.industry.update(lambda name: sample(name, ['语音识别', '显卡驱动', '陌生词']))
    speak()
    app.industry.configure(False, set())
    speak()
    app.lexicon = Lexicon(app.lexicon.rules, contextual=False)
    speak()
    assert calls == [('GPU 驱动',), ('GPU 驱动', '语音识别'), ('GPU 驱动',), ()]
