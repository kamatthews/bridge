import importlib

def _reg(tmp_path, monkeypatch):
    monkeypatch.setenv("BRIDGE_BUS", str(tmp_path / "bus"))
    import bridge_core.config as cfg; importlib.reload(cfg)
    import bridge_core.registry as registry; importlib.reload(registry)
    return cfg, registry

def test_heartbeat_then_who(tmp_path, monkeypatch):
    _, reg = _reg(tmp_path, monkeypatch)
    reg.heartbeat("kyle/bc-bridge", "cce0", "/home/kyle/x")
    live = reg.who()
    assert len(live) == 1 and live[0]["name"] == "bc-bridge"
    assert live[0]["namespace"] == "kyle"

def test_who_excludes_stale(tmp_path, monkeypatch):
    cfg, reg = _reg(tmp_path, monkeypatch)
    reg.heartbeat("kyle/old", "s1", "/x")
    # force last_seen into the past
    import json
    p = next(cfg.sessions_dir().glob("*.json"))
    d = json.loads(p.read_text()); d["last_seen"] = "2000-01-01T00:00:00Z"
    p.write_text(json.dumps(d))
    assert reg.who(ttl=30) == []

def test_heartbeat_preserves_started(tmp_path, monkeypatch):
    import json
    cfg, reg = _reg(tmp_path, monkeypatch)
    reg.heartbeat("kyle/x", "s1", "/a")
    p = next(cfg.sessions_dir().glob("*.json"))
    d = json.loads(p.read_text()); d["started"] = "2000-01-01T00:00:00Z"
    p.write_text(json.dumps(d))
    reg.heartbeat("kyle/x", "s1", "/b")
    d2 = json.loads(p.read_text())
    assert d2["started"] == "2000-01-01T00:00:00Z"   # original started preserved
    assert d2["cwd"] == "/b"                          # other fields refreshed

def test_rename_updates_same_record_no_ghost(tmp_path, monkeypatch):
    cfg, reg = _reg(tmp_path, monkeypatch)
    reg.heartbeat("kyle/s-abc123", "sid-1", "/x")   # pre-rename fallback name
    reg.heartbeat("kyle/bridge", "sid-1", "/x")     # same session, renamed
    files = list(cfg.sessions_dir().glob("*.json"))
    assert len(files) == 1                            # one record, no ghost
    live = reg.who()
    assert len(live) == 1 and live[0]["name"] == "bridge"
    assert live[0]["session_id"] == "sid-1"

def test_concurrent_heartbeats_for_one_session_do_not_collide(tmp_path, monkeypatch):
    # The hook and a watcher both heartbeat the same session; they used to share one temp file.
    import threading
    cfg, reg = _reg(tmp_path, monkeypatch)
    errors = []
    def hammer():
        for _ in range(300):
            try:
                reg.heartbeat("kyle/shared", "same-sid", "/x")
            except Exception as e:
                errors.append(e)
    threads = [threading.Thread(target=hammer) for _ in range(4)]
    [t.start() for t in threads]; [t.join() for t in threads]
    assert errors == []
    assert [d["session_id"] for d in reg.who()] == ["same-sid"]
    assert list(cfg.sessions_dir().glob("*.tmp")) == []     # no temp files left behind

def _age_session(cfg, sid):
    import json
    p = cfg.sessions_dir() / f"{sid}.json"
    d = json.loads(p.read_text()); d["last_seen"] = "2000-01-01T00:00:00Z"
    p.write_text(json.dumps(d))

def _sleep_marker(cfg, sid, text=None):
    import json
    marker = {"name": "x", "pid": 1, "since": "2026-11-11T14:02:00Z", "waker": "switcher"}
    (cfg.sessions_dir() / f"{sid}.asleep").write_text(json.dumps(marker) if text is None else text)

def test_asleep_session_is_listed_and_never_pruned(tmp_path, monkeypatch):
    cfg, reg = _reg(tmp_path, monkeypatch)
    reg.heartbeat("kyle/sleepy", "s1", "/x")
    _age_session(cfg, "s1")
    _sleep_marker(cfg, "s1")
    live = reg.who()
    assert [d["asleep"] for d in live] == ["2026-11-11T14:02:00Z"]
    assert (cfg.sessions_dir() / "s1.json").exists()
    assert (cfg.sessions_dir() / "s1.asleep").exists()

def test_broken_asleep_marker_is_ignored(tmp_path, monkeypatch):
    cfg, reg = _reg(tmp_path, monkeypatch)
    reg.heartbeat("kyle/sleepy", "s1", "/x")
    _age_session(cfg, "s1")
    _sleep_marker(cfg, "s1", "{nope")
    assert reg.who() == []
    assert not (cfg.sessions_dir() / "s1.json").exists()

def test_non_dict_asleep_marker_is_ignored(tmp_path, monkeypatch):
    cfg, reg = _reg(tmp_path, monkeypatch)
    reg.heartbeat("kyle/sleepy", "s1", "/x")
    _age_session(cfg, "s1")
    _sleep_marker(cfg, "s1", "[1, 2]")
    assert reg.who() == []

def test_fresh_session_has_no_asleep_key(tmp_path, monkeypatch):
    _, reg = _reg(tmp_path, monkeypatch)
    reg.heartbeat("kyle/awake", "s1", "/x")
    assert "asleep" not in reg.who()[0]

def test_undecodable_marker_keeps_fresh_session_listed(tmp_path, monkeypatch):
    cfg, reg = _reg(tmp_path, monkeypatch)
    reg.heartbeat("kyle/awake", "s1", "/x")
    (cfg.sessions_dir() / "s1.asleep").write_bytes(b"\xff\xfe")
    live = reg.who()
    assert len(live) == 1 and "asleep" not in live[0]

def test_undecodable_marker_stale_session_is_pruned(tmp_path, monkeypatch):
    cfg, reg = _reg(tmp_path, monkeypatch)
    reg.heartbeat("kyle/sleepy", "s1", "/x")
    _age_session(cfg, "s1")
    (cfg.sessions_dir() / "s1.asleep").write_bytes(b"\xff\xfe")
    assert reg.who() == []
    assert not (cfg.sessions_dir() / "s1.json").exists()

def test_marker_without_since_is_ignored(tmp_path, monkeypatch):
    cfg, reg = _reg(tmp_path, monkeypatch)
    reg.heartbeat("kyle/sleepy", "s1", "/x")
    _age_session(cfg, "s1")
    _sleep_marker(cfg, "s1", '{"name": "x"}')
    assert reg.who() == []
    assert not (cfg.sessions_dir() / "s1.json").exists()

def test_sleeper_without_a_record_is_listed(tmp_path, monkeypatch):
    cfg, reg = _reg(tmp_path, monkeypatch)
    monkeypatch.setattr("bridge_core.names.namespace", lambda: "kyle")
    cfg.ensure_dirs()
    _sleep_marker(cfg, "s9")
    assert reg.who() == [dict(name="x", namespace="kyle", session_id="s9", cwd="",
                              asleep="2026-11-11T14:02:00Z")]

def test_sleeper_with_a_record_is_listed_once(tmp_path, monkeypatch):
    cfg, reg = _reg(tmp_path, monkeypatch)
    reg.heartbeat("kyle/sleepy", "s1", "/x")
    _sleep_marker(cfg, "s1")
    assert [d["name"] for d in reg.who()] == ["sleepy"]

def test_recordless_marker_without_a_name_is_ignored(tmp_path, monkeypatch):
    cfg, reg = _reg(tmp_path, monkeypatch)
    cfg.ensure_dirs()
    _sleep_marker(cfg, "s9", text='{"since": "2026-11-11T14:02:00Z"}')
    _sleep_marker(cfg, "s8", text="not json")
    assert reg.who() == []

def test_record_wins_over_a_recordless_marker_of_the_same_name(tmp_path, monkeypatch):
    cfg, reg = _reg(tmp_path, monkeypatch)
    monkeypatch.setattr("bridge_core.names.namespace", lambda: "kyle")
    reg.heartbeat("kyle/x", "s1", "/x")
    _sleep_marker(cfg, "old-id")
    assert [d["session_id"] for d in reg.who()] == ["s1"]

def test_recordless_sleeper_shows_the_folder_from_its_marker(tmp_path, monkeypatch):
    import json
    cfg, reg = _reg(tmp_path, monkeypatch)
    monkeypatch.setattr("bridge_core.names.namespace", lambda: "kyle")
    cfg.ensure_dirs()
    _sleep_marker(cfg, "s9", text=json.dumps({"name": "x", "since": "2026-11-11T14:02:00Z", "dir": "/work/x"}))
    _sleep_marker(cfg, "s8", text=json.dumps({"name": "y", "since": "2026-11-11T14:02:00Z", "dir": 7}))
    assert [(d["name"], d["cwd"]) for d in reg.who()] == [("x", "/work/x"), ("y", "")]
