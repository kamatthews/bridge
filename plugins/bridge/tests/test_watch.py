import importlib
import json as _json

def _transcript(tmp_path, title):
    p = tmp_path / "transcript.jsonl"
    p.write_text(_json.dumps({"type": "custom-title", "customTitle": title}) + "\n")
    return str(p)

def _rename_transcript(path, title):
    with open(path, "a") as f:
        f.write(_json.dumps({"type": "custom-title", "customTitle": title}) + "\n")

def _w(tmp_path, monkeypatch):
    monkeypatch.setenv("BRIDGE_BUS", str(tmp_path / "bus"))
    import bridge_core.config as cfg; importlib.reload(cfg)
    import bridge_core.store as store; importlib.reload(store)
    import bridge_core.watch as watch; importlib.reload(watch)
    return cfg, store, watch

def test_poll_once_reports_new_only(tmp_path, monkeypatch):
    _, store, watch = _w(tmp_path, monkeypatch)
    store.send("kyle/a", ["kyle/b"], "t", "first", "ASK", "x")
    seen = set()
    lines = watch.poll_once("kyle/b", seen)
    assert len(lines) == 1 and "first" in lines[0]
    assert watch.poll_once("kyle/b", seen) == []   # nothing new
    store.send("kyle/a", ["kyle/b"], "t", "second", "ASK", "y")
    assert len(watch.poll_once("kyle/b", seen)) == 1

def test_poll_once_marks_nonmatching_files_seen(tmp_path, monkeypatch):
    _, store, watch = _w(tmp_path, monkeypatch)
    store.send("kyle/a", ["kyle/c"], "t", "notme", "FYI", "x")  # not for kyle/b
    seen = set()
    assert watch.poll_once("kyle/b", seen) == []
    assert len(seen) == 1   # non-matching file recorded so it is not re-parsed next poll

def test_tick_heartbeats_presence(tmp_path, monkeypatch):
    cfg, store, watch = _w(tmp_path, monkeypatch)
    import bridge_core.registry as reg; importlib.reload(reg)
    t = _transcript(tmp_path, "alpha")
    watch.tick("sid-1", t, "/cwd", set())
    live = reg.who()
    assert len(live) == 1 and live[0]["name"] == "alpha" and live[0]["session_id"] == "sid-1"

def test_tick_reresolves_rename_no_ghost(tmp_path, monkeypatch):
    cfg, store, watch = _w(tmp_path, monkeypatch)
    import bridge_core.registry as reg; importlib.reload(reg)
    t = _transcript(tmp_path, "alpha")
    seen = set()
    watch.tick("sid-1", t, "/cwd", seen)
    _rename_transcript(t, "beta")
    watch.tick("sid-1", t, "/cwd", seen)
    live = reg.who()
    assert len(live) == 1 and live[0]["name"] == "beta"   # same session updated in place

def test_tick_matches_current_name(tmp_path, monkeypatch):
    cfg, store, watch = _w(tmp_path, monkeypatch)
    import bridge_core.names as names
    t = _transcript(tmp_path, "alpha")
    me = f"{names.namespace()}/alpha"
    store.send(f"{names.namespace()}/peer", [me], "th", "hi", "ASK", "body")
    lines = watch.tick("sid-1", t, "/cwd", set())
    assert len(lines) == 1 and "hi" in lines[0]

def _pid_file(cfg, claude_pid, sid, transcript):
    cfg.ensure_dirs()
    (cfg.sessions_dir() / f"{claude_pid}.pid").write_text(
        _json.dumps({"session_id": sid, "transcript_path": transcript}))

def test_current_session_falls_back_without_pid_file(tmp_path, monkeypatch):
    cfg, store, watch = _w(tmp_path, monkeypatch)
    monkeypatch.setenv("CLAUDE_PID", "4242")
    assert watch.current_session("sid-1", "t1") == ("sid-1", "t1")
    monkeypatch.delenv("CLAUDE_PID")
    _pid_file(cfg, 4242, "sid-2", "t2")
    assert watch.current_session("sid-1", "t1") == ("sid-1", "t1")   # no CLAUDE_PID -> ignore file

def test_current_session_falls_back_on_garbled_pid_file(tmp_path, monkeypatch):
    cfg, store, watch = _w(tmp_path, monkeypatch)
    monkeypatch.setenv("CLAUDE_PID", "4242")
    cfg.ensure_dirs()
    (cfg.sessions_dir() / "4242.pid").write_text("{not json")
    assert watch.current_session("sid-1", "t1") == ("sid-1", "t1")

def test_follow_switches_to_resumed_session_and_drops_ghost(tmp_path, monkeypatch):
    cfg, store, watch = _w(tmp_path, monkeypatch)
    import bridge_core.registry as reg; importlib.reload(reg)
    monkeypatch.setenv("CLAUDE_PID", "4242")
    seen = set()
    sid, t = watch.follow("sid-1", None, "sid-1", None)
    watch.tick(sid, t, "/cwd", seen)
    assert [d["session_id"] for d in reg.who()] == ["sid-1"]
    # /resume: the hook records the resumed session for this Claude process
    beta = tmp_path / "beta.jsonl"
    beta.write_text(_json.dumps({"type": "custom-title", "customTitle": "beta"}) + "\n")
    _pid_file(cfg, 4242, "sid-2", str(beta))
    sid, t = watch.follow(sid, t, "sid-1", None)
    watch.tick(sid, t, "/cwd", seen)
    live = reg.who()
    assert len(live) == 1 and live[0]["session_id"] == "sid-2" and live[0]["name"] == "beta"
    assert not (cfg.sessions_dir() / "sid-1.json").exists()

def test_follow_delivers_to_resumed_identity(tmp_path, monkeypatch):
    cfg, store, watch = _w(tmp_path, monkeypatch)
    import bridge_core.names as names
    monkeypatch.setenv("CLAUDE_PID", "4242")
    beta = tmp_path / "beta.jsonl"
    beta.write_text(_json.dumps({"type": "custom-title", "customTitle": "beta"}) + "\n")
    _pid_file(cfg, 4242, "sid-2", str(beta))
    store.send(f"{names.namespace()}/peer", [f"{names.namespace()}/beta"], "th", "hi-beta", "ASK", "b")
    sid, t = watch.follow("sid-1", None, "sid-1", None)
    lines = watch.tick(sid, t, "/cwd", set())
    assert len(lines) == 1 and "hi-beta" in lines[0]

def test_tick_survives_a_failed_heartbeat_and_still_delivers(tmp_path, monkeypatch):
    cfg, store, watch = _w(tmp_path, monkeypatch)
    import bridge_core.names as names
    import bridge_core.registry as reg
    def boom(*a, **k): raise FileNotFoundError("sessions dir hiccup")
    monkeypatch.setattr(reg, "heartbeat", boom)
    t = _transcript(tmp_path, "alpha")
    me = f"{names.namespace()}/alpha"
    store.send(f"{names.namespace()}/peer", [me], "th", "still-here", "ASK", "b")
    lines = watch.tick("sid-1", t, "/cwd", set())
    assert len(lines) == 1 and "still-here" in lines[0]

def test_owner_gone_when_parent_changes(tmp_path, monkeypatch):
    cfg, store, watch = _w(tmp_path, monkeypatch)
    monkeypatch.delenv("CLAUDE_PID", raising=False)
    monkeypatch.setattr(watch.os, "getppid", lambda: 4321)
    assert watch.owner_gone(4321) is False
    assert watch.owner_gone(1234) is True      # reparented: the shell that launched us died

def test_owner_gone_when_claude_process_is_dead(tmp_path, monkeypatch):
    import os, subprocess, sys
    cfg, store, watch = _w(tmp_path, monkeypatch)
    monkeypatch.setattr(watch.os, "getppid", lambda: 1)
    monkeypatch.setenv("CLAUDE_PID", str(os.getpid()))
    assert watch.owner_gone(1) is False        # alive
    dead = subprocess.Popen([sys.executable, "-c", "pass"]); dead.wait()
    monkeypatch.setenv("CLAUDE_PID", str(dead.pid))
    assert watch.owner_gone(1) is True
    monkeypatch.setenv("CLAUDE_PID", "not-a-number")
    assert watch.owner_gone(1) is False        # unparseable: do not guess "dead"

def test_run_exits_when_owner_is_gone(tmp_path, monkeypatch):
    cfg, store, watch = _w(tmp_path, monkeypatch)
    monkeypatch.delenv("CLAUDE_PID", raising=False)
    monkeypatch.setattr(watch, "owner_gone", lambda initial_ppid: True)
    monkeypatch.setattr(watch.time, "sleep", lambda s: (_ for _ in ()).throw(AssertionError("kept looping")))
    watch.run("sid-1", None, "/cwd")           # returns instead of looping forever

def test_watcher_is_silent_for_bystander_posts(tmp_path, monkeypatch):
    cfg, store, watch = _w(tmp_path, monkeypatch)
    import bridge_core.rooms as rooms; importlib.reload(rooms)
    rooms.open_room("sweep", "k/coord", ["k/a", "k/b"])
    store.send("k/coord", ["k/b"], "sweep", "s", "ASK", "x", room="sweep")
    assert watch.poll_once("k/a", set()) == []
    assert len(watch.poll_once("k/b", set())) == 1
