from dataclasses import replace
import pytest
from voiceflow import controller
from voiceflow.config import Config, read
from voiceflow.models import Model


class Engine:
    alive = True
    def __init__(self, model, cfg):
        self.closed = False
        if model.key.endswith("bad"):
            raise ValueError("fixture: damaged model")
    def close(self):
        self.closed = True


def test_switch_rolls_back(tmp_path, monkeypatch):
    app = controller.Controller(tmp_path, tmp_path/"config.json", Config())
    monkeypatch.setattr(controller, "Worker", Engine)
    monkeypatch.setattr(app.hotkey, "bind", lambda _: None)
    app.catalog = [Model("sensevoice",tmp_path,"sensevoice/ok",{}),
                   Model("whisper",tmp_path,"whisper/bad",{})]
    app.apply(app.cfg)
    old = app.engine
    with pytest.raises(ValueError):
        app.apply(replace(app.cfg,model="whisper/bad"))
    assert app.engine is old and not old.closed
    assert read(app.path).model == "sensevoice/ok"


def test_force_reload_replaces_current_engine_after_success(tmp_path, monkeypatch):
    app = controller.Controller(tmp_path, tmp_path/'config.json', Config())
    monkeypatch.setattr(controller, 'Worker', Engine)
    monkeypatch.setattr(app.hotkey, 'bind', lambda _: None)
    app.catalog = [Model('sensevoice', tmp_path, 'sensevoice/ok', {})]
    app.apply(app.cfg)
    old = app.engine
    app.apply(app.cfg, force_reload=True)
    assert app.engine is not old and old.closed
    assert read(app.path).model == 'sensevoice/ok'
