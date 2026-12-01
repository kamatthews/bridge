import os
from pathlib import Path
import importlib

def test_bus_dir_honors_env(tmp_path, monkeypatch):
    monkeypatch.setenv("BRIDGE_BUS", str(tmp_path / "bus"))
    import bridge_core.config as cfg
    importlib.reload(cfg)
    assert cfg.bus_dir() == tmp_path / "bus"

def test_default_bus_dir(monkeypatch):
    monkeypatch.delenv("BRIDGE_BUS", raising=False)
    import bridge_core.config as cfg
    importlib.reload(cfg)
    assert cfg.bus_dir() == Path.home() / ".claude" / "bridge"

def test_ensure_dirs_creates_subdirs(tmp_path, monkeypatch):
    monkeypatch.setenv("BRIDGE_BUS", str(tmp_path / "bus"))
    import bridge_core.config as cfg
    importlib.reload(cfg)
    cfg.ensure_dirs()
    assert cfg.messages_dir().is_dir()
    assert cfg.sessions_dir().is_dir()

def test_ensure_dirs_creates_side_dirs(tmp_path, monkeypatch):
    monkeypatch.setenv("BRIDGE_BUS", str(tmp_path / "bus"))
    import bridge_core.config as cfg
    importlib.reload(cfg)
    cfg.ensure_dirs()
    assert cfg.rooms_dir().is_dir() and cfg.wakes_dir().is_dir() and cfg.closed_dir().is_dir()
