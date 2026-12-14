"""Paths and config loading. Stdlib only."""
import json
import os
from pathlib import Path

ROOT = Path(os.environ.get("JOBHUNT_HOME") or Path(__file__).resolve().parent.parent)
ME = ROOT / "me"
DATA = ROOT / "data"
OUTPUT = ROOT / "output"
CONFIG = ROOT / "config"
TEMPLATES = ROOT / "templates"
DASHBOARD = ROOT / "dashboard"

JOBS_FILE = DATA / "jobs.json"
RUNS_FILE = DATA / "runs.json"


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def save_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def load_profile():
    p = load_json(ME / "profile.json")
    if p is None:
        p = load_json(ROOT / "profile.example.json")
        p["_is_example"] = True
    return p


def load_companies():
    return (load_json(CONFIG / "companies.json", {}) or {}).get("companies", [])
