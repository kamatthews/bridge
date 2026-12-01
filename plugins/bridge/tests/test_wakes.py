import importlib, multiprocessing
import pytest

def _w(tmp_path, monkeypatch):
    monkeypatch.setenv("BRIDGE_BUS", str(tmp_path / "bus"))
    cfg = importlib.reload(importlib.import_module("bridge_core.config"))
    for m in ("schema", "ids", "registry", "store", "query", "rooms", "wakes"):
        importlib.reload(importlib.import_module("bridge_core." + m))
    store = importlib.import_module("bridge_core.store")
    query = importlib.import_module("bridge_core.query")
    rooms = importlib.import_module("bridge_core.rooms")
    wakes = importlib.import_module("bridge_core.wakes")
    cfg.ensure_dirs()
    # Seeds k/a, k/b and k/c as known names, so subscriptions to them are accepted.
    store.send("k/a", ["k/b", "k/c"], "seed", "seed", "FYI", "x")
    return cfg, store, query, rooms, wakes

def test_done_subscription_fires_for_message_not_addressed_to_me(tmp_path, monkeypatch):
    _, store, _, _, wakes = _w(tmp_path, monkeypatch)
    w = wakes.subscribe("k/a", "k/b", "done", thread="rig", note="then start my run")
    store.send("k/b", ["k/c"], "rig", "freed", "FYI", "x")
    assert store.inbox("k/a", "sid-a")[0] == []
    trigger = store.send("k/b", ["k/c"], "rig", "rig free", "DONE", "x")
    notices, _ = store.inbox("k/a", "sid-a")
    assert len(notices) == 1
    n = notices[0]
    assert n["from_"] == "bridge/wake" and n["wake"] == w["id"] and n["intent"] == "FYI"
    assert n["to"] == ["k/a"] and n["thread"] == "rig"
    assert n["subject"] == "[wake] k/b posted DONE on rig: rig free"
    assert n["body"] == (f"FYI: wake {w['id']} fired.\nTriggering message: {trigger['id']}\n"
                         "Your note: then start my run")
    assert wakes.mine("k/a") == []

def test_thread_filter_and_other_targets_do_not_fire(tmp_path, monkeypatch):
    _, store, _, _, wakes = _w(tmp_path, monkeypatch)
    wakes.subscribe("k/a", "k/b", "done", thread="rig")
    store.send("k/b", ["k/c"], "other", "s", "DONE", "x")
    store.send("k/c", ["k/z"], "rig", "s", "DONE", "x")
    assert store.inbox("k/a", "sid-a")[0] == []
    assert len(wakes.mine("k/a")) == 1

def test_no_duplicate_when_already_addressed(tmp_path, monkeypatch):
    _, store, _, _, wakes = _w(tmp_path, monkeypatch)
    wakes.subscribe("k/a", "k/b", "message")
    store.send("k/b", ["k/a"], "t", "s", "FYI", "x")
    assert len(store.inbox("k/a", "sid-a")[0]) == 1
    assert wakes.mine("k/a") == []

def test_bystander_subscriber_still_gets_notice(tmp_path, monkeypatch):
    _, store, _, rooms, wakes = _w(tmp_path, monkeypatch)
    rooms.open_room("sweep", "k/b", ["k/a", "k/c"])
    wakes.subscribe("k/a", "k/b", "message", thread="sweep")
    store.send("k/b", ["k/c"], "sweep", "s", "FYI", "x", room="sweep")
    addressed, bystander = store.inbox("k/a", "sid-a")
    assert len(addressed) == 1 and addressed[0]["from_"] == "bridge/wake" and len(bystander) == 1

def test_notices_never_fire_other_wakes(tmp_path, monkeypatch):
    _, store, query, _, wakes = _w(tmp_path, monkeypatch)
    wakes.subscribe("k/a", "k/c", "message", once=False)
    wakes.subscribe("k/b", "k/c", "message", once=False)
    store.send("k/c", ["k/z"], "t", "s", "FYI", "x")
    assert len(query._all_messages()) == 1 + 1 + 2

def test_message_carrying_wake_never_matches(tmp_path, monkeypatch):
    _, store, _, _, wakes = _w(tmp_path, monkeypatch)
    wakes.subscribe("k/a", "k/b", "message")
    msg = store.send("k/c", ["k/z"], "t", "s", "FYI", "x")
    assert wakes.fire_message(dict(msg, from_="k/b", wake="w1")) == []
    assert len(wakes.mine("k/a")) == 1

def test_repeat_keeps_subscription_and_once_is_claimed_once(tmp_path, monkeypatch):
    _, store, _, _, wakes = _w(tmp_path, monkeypatch)
    wakes.subscribe("k/a", "k/b", "message")
    msg = store.send("k/c", ["k/z"], "t", "s", "FYI", "x")
    fake = dict(msg, from_="k/b")
    assert len(wakes.fire_message(fake)) == 1
    assert wakes.fire_message(fake) == []
    wakes.subscribe("k/a", "k/b", "message", once=False)
    assert len(wakes.fire_message(fake)) == 1 and len(wakes.fire_message(fake)) == 1

def test_once_claimed_by_another_process_first_is_skipped(tmp_path, monkeypatch):
    _, store, _, _, wakes = _w(tmp_path, monkeypatch)
    wakes.subscribe("k/a", "k/b", "message")
    msg = store.send("k/c", ["k/z"], "t", "s", "FYI", "x")
    real_read = wakes._read
    def read_then_lose_race(path):
        sub = real_read(path)
        path.unlink()  # another process claims it after we read it but before our unlink
        return sub
    monkeypatch.setattr(wakes, "_read", read_then_lose_race)
    assert wakes.fire_message(dict(msg, from_="k/b")) == []

def _race(wakes, fake, barrier, out):
    barrier.wait()
    out.put(len(wakes.fire_message(fake)))

def test_two_processes_fire_one_once_wake_exactly_once(tmp_path, monkeypatch):
    _, store, query, _, wakes = _w(tmp_path, monkeypatch)
    ctx = multiprocessing.get_context("fork")
    msg = store.send("k/c", ["k/z"], "t", "s", "FYI", "x")
    fake = dict(msg, from_="k/b")
    for _ in range(5):
        wakes.subscribe("k/a", "k/b", "message")
        n = 6
        barrier, out = ctx.Barrier(n), ctx.Queue()
        procs = [ctx.Process(target=_race, args=(wakes, fake, barrier, out)) for _ in range(n)]
        for p in procs:
            p.start()
        for p in procs:
            p.join(10)
        assert all(p.exitcode == 0 for p in procs)
        assert sum(out.get(timeout=5) for _ in procs) == 1
    assert len([m for m in query._all_messages() if m.get("wake")]) == 5

def test_turn_end_fires_once_with_its_own_subject(tmp_path, monkeypatch):
    _, store, _, _, wakes = _w(tmp_path, monkeypatch)
    w = wakes.subscribe("k/a", "k/b", "turn-end", note="go")
    wakes.subscribe("k/a", "k/b", "message")
    wakes.subscribe("k/a", "k/c", "turn-end")
    got = wakes.fire_turn_end("k/b")
    assert len(got) == 1
    n = got[0]
    assert n["from_"] == "bridge/wake" and n["to"] == ["k/a"] and n["wake"] == w["id"]
    assert n["thread"] == "wake" and n["intent"] == "FYI"
    assert n["subject"] == "[wake] k/b finished a turn"
    assert n["body"] == f"FYI: wake {w['id']} fired.\nYour note: go"
    assert store.inbox("k/a", "sid-a")[0][0]["id"] == n["id"]
    assert wakes.fire_turn_end("k/b") == []
    assert sorted(s["event"] for s in wakes.mine("k/a")) == ["message", "turn-end"]

def test_subscribe_writes_file_and_refusals(tmp_path, monkeypatch):
    cfg, _, _, _, wakes = _w(tmp_path, monkeypatch)
    w = wakes.subscribe("k/a", "k/b", "done", thread="rig", note="n")
    assert set(w) == {"id", "by", "target", "event", "thread", "once", "note", "created"}
    assert (cfg.wakes_dir() / f"{w['id']}.json").exists() and wakes.mine("k/a") == [w]
    with pytest.raises(wakes.WakeError, match="a session cannot subscribe to itself"):
        wakes.subscribe("k/a", "k/a", "done")
    with pytest.raises(wakes.WakeError, match="event must be turn-end, message or done"):
        wakes.subscribe("k/a", "k/b", "idle")
    with pytest.raises(wakes.WakeError, match="turn-end subscriptions fire once; --repeat is not allowed"):
        wakes.subscribe("k/a", "k/b", "turn-end", once=False)
    with pytest.raises(wakes.WakeError, match="bridge/wake is reserved"):
        wakes.subscribe("k/a", "bridge/wake", "done")
    with pytest.raises(wakes.WakeError, match="unknown session k/nobody"):
        wakes.subscribe("k/a", "k/nobody", "done")
    assert len(list(cfg.wakes_dir().iterdir())) == 1

@pytest.mark.parametrize("junk", [
    "{nope", "[]", '{"by": "k/a"}', "",
    '{"id": "1234567890123456789abcdef01", "by": "k/a", "target": "k/b", "event": "message", "once": true, "note": ""}',
    '{"id": "x", "by": "k/a", "target": "k/b", "event": "message", "thread": null, "once": true, "note": ""}',
])
def test_broken_wake_file_does_not_break_send(junk, tmp_path, monkeypatch):
    cfg, store, _, _, wakes = _w(tmp_path, monkeypatch)
    (cfg.wakes_dir() / "bad.json").write_text(junk)
    w = wakes.subscribe("k/a", "k/b", "message")
    assert wakes.mine("k/a") == [w]
    assert store.send("k/b", ["k/c"], "t", "s", "FYI", "x")["id"]
    assert store.inbox("k/a", "sid-a")[0][0]["wake"] == w["id"]
    assert wakes.mine("k/a") == [] and wakes.fire_turn_end("k/b") == []

def test_mine_is_oldest_first_and_only_mine(tmp_path, monkeypatch):
    _, _, _, _, wakes = _w(tmp_path, monkeypatch)
    first = wakes.subscribe("k/a", "k/b", "done")
    wakes.subscribe("k/c", "k/b", "done")
    second = wakes.subscribe("k/a", "k/c", "message")
    assert [s["id"] for s in wakes.mine("k/a")] == [first["id"], second["id"]]

def test_cancel_only_own(tmp_path, monkeypatch):
    _, _, _, _, wakes = _w(tmp_path, monkeypatch)
    w = wakes.subscribe("k/a", "k/b", "done")
    assert wakes.cancel("k/z", w["id"]) is False and wakes.cancel("k/a", w["id"]) is True
    assert wakes.cancel("k/a", w["id"]) is False
    assert wakes.cancel("k/a", "../rooms/x") is False

def test_firing_error_never_fails_a_send(tmp_path, monkeypatch, capsys):
    cfg, store, _, _, wakes = _w(tmp_path, monkeypatch)
    def boom(msg):
        raise RuntimeError("disk on fire")
    monkeypatch.setattr(wakes, "fire_message", boom)
    msg = store.send("k/b", ["k/c"], "t", "s", "FYI", "x")
    assert msg["subject"] == "s"
    assert list(cfg.messages_dir().glob(msg["id"] + "-*.md"))
    assert capsys.readouterr().err == "cc-bridge: wake firing failed: disk on fire\n"
