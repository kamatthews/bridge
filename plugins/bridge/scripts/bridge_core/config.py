import os
from pathlib import Path

def bus_dir() -> Path:
    env = os.environ.get("BRIDGE_BUS")
    return Path(env) if env else Path.home() / ".claude" / "bridge"

def messages_dir() -> Path: return bus_dir() / "messages"
def sessions_dir() -> Path: return bus_dir() / "sessions"
def rooms_dir() -> Path: return bus_dir() / "rooms"
def wakes_dir() -> Path: return bus_dir() / "wakes"
def closed_dir() -> Path: return bus_dir() / "closed"
def log_path() -> Path: return bus_dir() / "log.jsonl"
def thread_path() -> Path: return bus_dir() / "THREAD.md"

def ensure_dirs() -> None:
    messages_dir().mkdir(parents=True, exist_ok=True)
    sessions_dir().mkdir(parents=True, exist_ok=True)
    rooms_dir().mkdir(parents=True, exist_ok=True)
    wakes_dir().mkdir(parents=True, exist_ok=True)
    closed_dir().mkdir(parents=True, exist_ok=True)
