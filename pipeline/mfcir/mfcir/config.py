"""Configuration loading and shared helpers."""
from __future__ import annotations
import hashlib, json, logging, os, sys
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent


def load(path: str | os.PathLike | None = None, data_dir: str | None = None) -> dict:
    p = Path(path) if path else ROOT / "config.yaml"
    cfg = yaml.safe_load(p.read_text())
    if data_dir:
        cfg["data_dir"] = data_dir
    d = Path(cfg["data_dir"]).expanduser()
    if not d.is_absolute():
        d = Path.cwd() / d
    cfg["data_dir"] = str(d)
    d.mkdir(parents=True, exist_ok=True)
    if not cfg.get("workers"):
        cfg["workers"] = max(1, (os.cpu_count() or 2) - 2)
    return cfg


def fingerprint(cfg: dict) -> str:
    """Short hash of the detection parameters, stored with every result."""
    c = {k: v for k, v in cfg.items() if k not in ("data_dir", "workers", "study")}
    return hashlib.sha256(json.dumps(c, sort_keys=True).encode()).hexdigest()[:12]


def logger(cfg: dict, name: str) -> logging.Logger:
    log = logging.getLogger("mfcir")
    if not log.handlers:
        log.setLevel(logging.INFO)
        d = Path(cfg["data_dir"]) / "logs"
        d.mkdir(exist_ok=True)
        fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
        for h in (logging.FileHandler(d / f"{name}.log"), logging.StreamHandler(sys.stderr)):
            h.setFormatter(fmt)
            log.addHandler(h)
    return log
