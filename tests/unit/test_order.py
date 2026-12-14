import queue
import threading
import time
from dataclasses import replace
from voiceflow.config import Config
from voiceflow.controller import Controller
from voiceflow import injector


def test_slow_asr_and_session_order(tmp_path, monkeypatch):
    app = Controller(tmp_path,tmp_path/"config.json",Config())
    entered = threading.Event()
    proceed = threading.Event()
    completed = threading.Event()
    output = []

    class Slow:
        def decode(self, pcm):
            entered.set()
            assert proceed.wait(2)
            return pcm.decode()

    def capture(text, cfg):
        output.append(text)
        if len(output)==3:
            completed.set()

    monkeypatch.setattr(injector,"inject",capture)
    app.engine = Slow()
    for target in (app.recognize,app.deliver):
        threading.Thread(target=target,daemon=True).start()
    app.session = 1
    app.submit(b"first")
    assert entered.wait(2)
    app.submit(b"tail")
    app.session = 2
    app.sequence = 0
    app.submit(b"next")
    assert not output
    proceed.set()
    assert completed.wait(2)
    assert output == ["first","tail","next"]
