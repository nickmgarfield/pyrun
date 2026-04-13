"""Persistence helpers for PYRUN: recent scripts, last inputs, credentials."""

import json
import hashlib
from pathlib import Path

_DIR     = Path.home() / ".pyrun"
_RECENT  = _DIR / "recent.json"
_INPUTS  = _DIR / "inputs"
MAX_RECENT = 10


def _init():
    _DIR.mkdir(exist_ok=True)
    _INPUTS.mkdir(exist_ok=True)


# ── Recent scripts ─────────────────────────────────────────────────────────

def load_recent() -> list[str]:
    try:
        if _RECENT.exists():
            data = json.loads(_RECENT.read_text())
            if isinstance(data, list):
                return [p for p in data if Path(p).exists()]
    except Exception:
        pass
    return []


def push_recent(path: str):
    _init()
    existing = load_recent()
    updated = [path] + [p for p in existing if p != path]
    _RECENT.write_text(json.dumps(updated[:MAX_RECENT]))


# ── Last inputs ────────────────────────────────────────────────────────────

def _inputs_path(script_path: str) -> Path:
    h = hashlib.md5(script_path.encode()).hexdigest()[:12]
    return _INPUTS / f"{h}.json"


def load_inputs(script_path: str) -> dict:
    try:
        f = _inputs_path(script_path)
        if f.exists():
            return json.loads(f.read_text())
    except Exception:
        pass
    return {}


def save_inputs(script_path: str, kwargs: dict):
    _init()
    safe = {}
    for k, v in kwargs.items():
        if isinstance(v, Path):
            safe[k] = str(v)
        elif isinstance(v, (str, int, float, bool)) or v is None:
            safe[k] = v
    _inputs_path(script_path).write_text(json.dumps(safe))
