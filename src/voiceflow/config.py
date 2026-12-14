import json
import os
import sys
import tempfile
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path


PRESETS = ("tick", "rise", "fall", "soft", "low")
EVENT_NAMES = ("start", "stop", "sentence", "error", "model_loaded")


@dataclass(frozen=True)
class FeedbackEvent:
    enabled: bool = False
    kind: str = "preset"
    preset: str = "tick"
    file: str = ""
    duration_ms: int = 80
    volume: float = 0.3

    def validate(self):
        if type(self.enabled) is not bool or self.kind not in ("preset", "file"):
            raise ValueError("提示音启用状态或类型无效")
        if self.preset not in PRESETS:
            raise ValueError("提示音预设无效")
        if type(self.file) is not str:
            raise ValueError("提示音文件路径必须为字符串")
        if type(self.duration_ms) is not int or not 1 <= self.duration_ms <= 5000:
            raise ValueError("提示音时长应为 1–5000 毫秒")
        if type(self.volume) not in (float, int) or not 0 <= self.volume <= 1:
            raise ValueError("事件音量应为 0–1")
        return self


def _default_events():
    return {
        "start": FeedbackEvent(True, "preset", "rise", duration_ms=80, volume=0.35),
        "stop": FeedbackEvent(True, "preset", "fall", duration_ms=80, volume=0.3),
        "sentence": FeedbackEvent(False, "preset", "tick", duration_ms=30, volume=0.2),
        "error": FeedbackEvent(True, "preset", "low", duration_ms=180, volume=0.45),
        "model_loaded": FeedbackEvent(False, "preset", "soft", duration_ms=100, volume=0.3),
    }


@dataclass(frozen=True)
class FeedbackConfig:
    master_volume: float = 0.7
    mute_all: bool = False
    events: dict[str, FeedbackEvent] = field(default_factory=_default_events)

    def validate(self):
        if type(self.mute_all) is not bool:
            raise ValueError("提示音总静音必须为布尔值")
        if type(self.master_volume) not in (float, int) or not 0 <= self.master_volume <= 1:
            raise ValueError("提示音总音量应为 0–1")
        if set(self.events) != set(EVENT_NAMES):
            raise ValueError("提示音事件配置不完整")
        for event in self.events.values():
            event.validate()
        return self


@dataclass(frozen=True)
class SpeechProfile:
    id: str
    name: str
    silence_ms: int
    pre_roll_ms: int = 300
    min_speech_ms: int = 250
    max_segment_ms: int = 15000
    vad_mode: int = 2

    def validate(self):
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValueError("语音预设标识不能为空")
        if not isinstance(self.name, str) or not self.name.strip() or len(self.name) > 32:
            raise ValueError("预设名称须为 1–32 个字符")
        values = (self.silence_ms, self.pre_roll_ms, self.min_speech_ms, self.max_segment_ms)
        if any(type(value) is not int for value in values):
            raise ValueError("预设时长必须为整数")
        if self.silence_ms < 1 or self.pre_roll_ms < 0 or self.min_speech_ms < 1:
            raise ValueError("预设断句时长无效")
        if self.max_segment_ms < self.pre_roll_ms + self.min_speech_ms:
            raise ValueError("最长单句无法容纳预缓冲和最短语音")
        if type(self.vad_mode) is not int or not 0 <= self.vad_mode <= 3:
            raise ValueError("预设 VAD 强度应为 0–3")
        return self


def default_speech_profiles():
    return (
        SpeechProfile("fast", "响应优先", 500, max_segment_ms=6000),
        SpeechProfile("balanced", "均衡", 800),
        SpeechProfile("accurate", "准确率优先", 1000),
    )


@dataclass(frozen=True)
class HudConfig:
    enabled: bool = True
    x: int | None = None
    y: int | None = None
    opacity: float = 0.92
    blur: bool = True
    theme: str = "dark"
    auto_hide_ms: int = 2500
    hide_fullscreen: bool = False
    mouse_passthrough: bool = False
    exclude_capture: bool = False
    history_visible: bool = False

    def validate(self):
        for name in ("enabled", "blur", "hide_fullscreen", "mouse_passthrough", "exclude_capture", "history_visible"):
            if type(getattr(self, name)) is not bool:
                raise ValueError(f"HUD {name} 必须为布尔值")
        for name in ("x", "y"):
            value = getattr(self, name)
            if value is not None and type(value) is not int:
                raise ValueError(f"HUD {name} 必须为整数或 null")
        if type(self.opacity) not in (float, int) or not 0.8 <= self.opacity <= 1:
            raise ValueError("悬浮窗透明度应为 0.8–1")
        if self.theme not in ("dark", "light", "system"):
            raise ValueError("悬浮窗主题无效")
        if type(self.auto_hide_ms) is not int or not 500 <= self.auto_hide_ms <= 10000:
            raise ValueError("悬浮窗自动收起时长应为 500–10000 毫秒")
        return self


@dataclass(frozen=True)
class Config:
    # Flat runtime properties keep audio, VAD, ASR and injector call sites simple.
    # to_dict() writes the nested v2 format, while from_dict() also migrates v1.
    schema_version: int = 2
    hotkey: str = "ctrl+shift+space"
    microphone: str | None = None
    denoise: bool = False
    silence_ms: int = 800
    pre_roll_ms: int = 300
    min_speech_ms: int = 250
    max_segment_ms: int = 15000
    vad_mode: int = 2
    model: str | None = None
    language: str = "auto"
    threads: int = 2
    qwen_device: str = "auto"
    speech_profiles: tuple[SpeechProfile, ...] = field(default_factory=default_speech_profiles)
    speech_profile: str = "balanced"
    itn: bool = True
    output_mode: str = "paste"
    restore_clipboard: bool = True
    autostart: bool = False
    notifications: bool = True
    reduce_motion: bool = False
    feedback: FeedbackConfig = field(default_factory=FeedbackConfig)
    hud: HudConfig = field(default_factory=HudConfig)

    @property
    def sound(self):
        """Compatibility for older callers that only checked a single sound flag."""
        return self.feedback.events["start"].enabled or self.feedback.events["stop"].enabled

    def validate(self):
        if self.schema_version != 2 or not isinstance(self.hotkey, str) or not self.hotkey.strip():
            raise ValueError("配置版本或快捷键无效")
        if self.microphone is not None and type(self.microphone) is not str:
            raise ValueError("麦克风名称必须为字符串或 null")
        if type(self.denoise) is not bool:
            raise ValueError("麦克风降噪开关必须为布尔值")
        if self.model is not None and type(self.model) is not str:
            raise ValueError("模型标识必须为字符串或 null")
        if self.qwen_device not in ("auto", "cpu"):
            raise ValueError("推理设备无效")
        if not isinstance(self.speech_profiles, tuple) or not self.speech_profiles:
            raise ValueError("至少需要一个语音预设")
        for profile in self.speech_profiles:
            profile.validate()
        profile_ids = [profile.id for profile in self.speech_profiles]
        profile_names = [profile.name.strip().casefold() for profile in self.speech_profiles]
        if len(profile_ids) != len(set(profile_ids)) or len(profile_names) != len(set(profile_names)):
            raise ValueError("语音预设标识或名称重复")
        required_profiles = {profile.id for profile in default_speech_profiles()}
        if not required_profiles.issubset(profile_ids):
            raise ValueError("内置语音预设不能删除")
        if self.speech_profile not in profile_ids:
            raise ValueError("当前语音预设不存在")
        if self.language not in ("auto", "zh", "en", "ja", "ko", "yue"):
            raise ValueError("识别语言无效")
        if self.output_mode not in ("paste", "unicode", "wm_char"):
            raise ValueError("上屏方式无效")
        if type(self.itn) is not bool or type(self.restore_clipboard) is not bool:
            raise ValueError("识别或上屏开关必须为布尔值")
        if type(self.autostart) is not bool or type(self.notifications) is not bool or type(self.reduce_motion) is not bool:
            raise ValueError("常规设置必须为布尔值")
        if type(self.vad_mode) is not int or not 0 <= self.vad_mode <= 3:
            raise ValueError("VAD 强度应为 0–3")
        if type(self.threads) is not int or not 1 <= self.threads <= 128:
            raise ValueError("推理线程数应为 1–128")
        if any(type(value) is not int for value in (self.silence_ms, self.pre_roll_ms, self.min_speech_ms, self.max_segment_ms)):
            raise ValueError("音频时长必须为整数")
        if min(self.silence_ms, self.min_speech_ms) < 1 or self.pre_roll_ms < 0:
            raise ValueError("断句时长无效")
        if self.max_segment_ms // 30 < (self.min_speech_ms + 29) // 30 + (self.pre_roll_ms + 29) // 30:
            raise ValueError("最长单句太短，无法容纳预缓冲与最短语音")
        self.feedback.validate()
        self.hud.validate()
        return self

    def to_dict(self):
        self.validate()
        return {
            "schema_version": 2,
            "hotkey": {"toggle": self.hotkey},
            "vad": {
                "silence_ms": self.silence_ms,
                "pre_roll_ms": self.pre_roll_ms,
                "min_speech_ms": self.min_speech_ms,
                "max_segment_ms": self.max_segment_ms,
                "mode": self.vad_mode,
            },
            "audio": {"sample_rate": 16000, "channels": 1, "frame_ms": 30,
                      "microphone": self.microphone, "denoise": self.denoise},
            "injection": {"mode": self.output_mode, "restore_clipboard": self.restore_clipboard},
            "asr": {
                "model": self.model,
                "language": self.language,
                "threads": self.threads,
                "qwen_device": self.qwen_device,
                "speech_profile": self.speech_profile,
                "speech_profiles": [asdict(profile) for profile in self.speech_profiles],
                "itn": self.itn,
            },
            "feedback": {
                "master_volume": self.feedback.master_volume,
                "mute_all": self.feedback.mute_all,
                "events": {name: asdict(event) for name, event in self.feedback.events.items()},
            },
            "hud": asdict(self.hud),
            "ui": {"autostart": self.autostart, "notifications": self.notifications, "reduce_motion": self.reduce_motion},
        }


def _require_mapping(value, name):
    if not isinstance(value, dict):
        raise ValueError(f"配置 {name} 必须为对象")
    return value


def _from_v2(data):
    hotkey = _require_mapping(data.get("hotkey", {"toggle": "ctrl+shift+space"}), "hotkey")
    vad = _require_mapping(data.get("vad", {}), "vad")
    audio = _require_mapping(data.get("audio", {}), "audio")
    injection = _require_mapping(data.get("injection", {}), "injection")
    asr = _require_mapping(data.get("asr", {}), "asr")
    ui = _require_mapping(data.get("ui", {}), "ui")
    feedback_data = _require_mapping(data.get("feedback", {}), "feedback")
    event_data = _require_mapping(feedback_data.get("events", {}), "feedback.events")
    events = _default_events()
    for name, values in event_data.items():
        if name not in events:
            continue
        values = _require_mapping(values, f"feedback.events.{name}")
        events[name] = FeedbackEvent(**{f.name: values.get(f.name, getattr(events[name], f.name)) for f in fields(FeedbackEvent)})
    feedback = FeedbackConfig(
        master_volume=feedback_data.get("master_volume", 0.7),
        mute_all=feedback_data.get("mute_all", False),
        events=events,
    )
    hud_data = _require_mapping(data.get("hud", {}), "hud")
    hud = HudConfig(**{f.name: hud_data.get(f.name, getattr(HudConfig(), f.name)) for f in fields(HudConfig)})
    config = Config(
        hotkey=hotkey.get("toggle", "ctrl+shift+space"),
        microphone=audio.get("microphone"),
        denoise=audio.get("denoise", False),
        silence_ms=vad.get("silence_ms", 800),
        pre_roll_ms=vad.get("pre_roll_ms", 300),
        min_speech_ms=vad.get("min_speech_ms", 250),
        max_segment_ms=vad.get("max_segment_ms", 15000),
        vad_mode=vad.get("mode", 2),
        model=asr.get("model"),
        language=asr.get("language", "auto"),
        qwen_device=asr.get("qwen_device", "auto"),
        speech_profile=asr.get("speech_profile", "balanced"),
        speech_profiles=tuple(
            SpeechProfile(**_require_mapping(item, "asr.speech_profiles[]"))
            for item in asr.get("speech_profiles", [asdict(profile) for profile in default_speech_profiles()])
        ),
        threads=asr.get("threads", 2),
        itn=asr.get("itn", True),
        output_mode=injection.get("mode", "paste"),
        restore_clipboard=injection.get("restore_clipboard", True),
        autostart=ui.get("autostart", False),
        notifications=ui.get("notifications", True),
        reduce_motion=ui.get("reduce_motion", False),
        feedback=feedback,
        hud=hud,
    )
    return config.validate()


def from_dict(data):
    data = _require_mapping(data, "root")
    version = data.get("schema_version")
    if version == 2:
        return _from_v2(data)
    if version not in (None, 1):
        raise ValueError(f"不支持配置版本 {version}")

    # v1 used a flat object and a single sound switch. Preserve its behavior.
    values = dict(data)
    values.pop("schema_version", None)
    old_sound = values.pop("sound", False)
    allowed = {f.name for f in fields(Config)} - {"schema_version", "feedback", "hud"}
    config = Config(**{name: value for name, value in values.items() if name in allowed})
    if type(old_sound) is not bool:
        raise ValueError("旧版提示音配置必须为布尔值")
    events = _default_events()
    events["start"] = FeedbackEvent(old_sound, "preset", "rise", duration_ms=80, volume=0.35)
    events["stop"] = FeedbackEvent(old_sound, "preset", "fall", duration_ms=80, volume=0.3)
    return replace(config, schema_version=2, feedback=FeedbackConfig(events=events)).validate()


def home():
    return Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]


def storage(base):
    try:
        with tempfile.TemporaryFile(dir=base):
            pass
        if (base / "config.json").exists():
            with (base / "config.json").open("r+b"):
                pass
        return base
    except OSError:
        fallback = Path(os.environ["APPDATA"]) / "VoiceFlow"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def save(path, config):
    data = json.dumps(config.to_dict(), ensure_ascii=False, indent=2) + "\n"
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_text(data, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def read(path):
    if not path.exists():
        save(path, Config())
        return Config()
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    config = from_dict(raw)
    if raw.get("schema_version", 1) == 1:
        save(path, config)
    return config
