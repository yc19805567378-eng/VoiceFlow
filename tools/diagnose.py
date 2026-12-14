from voiceflow.config import home, read, storage
from voiceflow.models import scan, choose

if __name__ == "__main__":
    base = home()
    cfg = read(storage(base) / "config.json")
    models, issues = scan(base / "models")
    selected = choose(models, cfg.model)
    print("模型", [m.label for m in models], "当前", selected.key if selected else "无", "诊断", issues)
