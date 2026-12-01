import importlib

def _q(tmp_path, monkeypatch):
    monkeypatch.setenv("BRIDGE_BUS", str(tmp_path / "bus"))
    cfg = importlib.reload(importlib.import_module("bridge_core.config"))
    importlib.reload(importlib.import_module("bridge_core.schema"))
    importlib.reload(importlib.import_module("bridge_core.ids"))
    registry = importlib.reload(importlib.import_module("bridge_core.registry"))
    store = importlib.reload(importlib.import_module("bridge_core.store"))
    query = importlib.reload(importlib.import_module("bridge_core.query"))
    return cfg, store, registry, query

def test_thread_messages_filters_and_orders(tmp_path, monkeypatch):
    _, store, _, query = _q(tmp_path, monkeypatch)
    store.send("kyle/a", ["kyle/b"], "t1", "first", "ASK", "1")
    store.send("kyle/a", ["kyle/b"], "other", "nope", "FYI", "x")
    store.send("kyle/b", ["kyle/a"], "t1", "second", "FYI", "2")
    got = query.thread_messages("t1")
    assert [m["subject"] for m in got] == ["first", "second"]  # only t1, id-ascending

def test_search_is_case_insensitive_over_subject_and_body(tmp_path, monkeypatch):
    _, store, _, query = _q(tmp_path, monkeypatch)
    store.send("kyle/a", ["kyle/b"], "t", "PPK2 rate", "FYI", "unrelated body")
    store.send("kyle/a", ["kyle/b"], "t", "unrelated subj", "FYI", "the PPK2 sample rate is fixed")
    store.send("kyle/a", ["kyle/b"], "t", "nothing", "FYI", "here")
    got = query.search("ppk2")
    assert len(got) == 2
    assert all("ppk2" in (m["subject"] + m["body"]).lower() for m in got)

def test_last_inbound_returns_highest_id_addressed_to_me(tmp_path, monkeypatch):
    _, store, _, query = _q(tmp_path, monkeypatch)
    store.send("kyle/a", ["kyle/b"], "t1", "older", "ASK", "1")
    store.send("kyle/a", ["kyle/b"], "t2", "newest", "ASK", "2")
    store.send("kyle/a", ["kyle/c"], "t3", "not for b", "ASK", "3")
    got = query.last_inbound("kyle/b")
    assert got["subject"] == "newest" and got["thread"] == "t2"

def test_last_inbound_none_when_empty(tmp_path, monkeypatch):
    _, store, _, query = _q(tmp_path, monkeypatch)
    store.send("kyle/a", ["kyle/c"], "t", "not for b", "ASK", "1")
    assert query.last_inbound("kyle/b") is None

def test_sent_by_returns_my_messages_newest_first(tmp_path, monkeypatch):
    _, store, _, query = _q(tmp_path, monkeypatch)
    store.send("kyle/a", ["kyle/b"], "t", "mine-1", "ASK", "1")
    store.send("kyle/z", ["kyle/b"], "t", "theirs", "ASK", "x")
    store.send("kyle/a", ["kyle/b"], "t", "mine-2", "FYI", "2")
    got = query.sent_by("kyle/a")
    assert [m["subject"] for m in got] == ["mine-2", "mine-1"]  # newest first

def test_queries_tolerate_unparseable_file(tmp_path, monkeypatch):
    cfg, store, _, query = _q(tmp_path, monkeypatch)
    store.send("kyle/a", ["kyle/b"], "t1", "good", "FYI", "ok")
    (cfg.messages_dir() / "9999-garbage-to-kyle_b.md").write_text("not a valid message")
    assert [m["subject"] for m in query.thread_messages("t1")] == ["good"]

def test_read_by_false_before_read_true_after(tmp_path, monkeypatch):
    _, store, registry, query = _q(tmp_path, monkeypatch)
    registry.heartbeat("kyle/b", "sid-b", "/tmp")          # b known to registry
    msg = store.send("kyle/a", ["kyle/b"], "t", "s", "ASK", "body")
    assert query.read_by(msg) == {"kyle/b": False}         # not yet read
    store.inbox("kyle/b", "sid-b")                          # b consumes inbox -> cursor advances
    assert query.read_by(msg) == {"kyle/b": True}          # now seen

def test_read_by_unknown_recipient_is_unseen(tmp_path, monkeypatch):
    _, store, _, query = _q(tmp_path, monkeypatch)
    msg = store.send("kyle/a", ["kyle/ghost"], "t", "s", "ASK", "body")
    assert query.read_by(msg) == {"kyle/ghost": False}     # no registry record -> unseen

def test_read_by_split_across_recipients(tmp_path, monkeypatch):
    _, store, registry, query = _q(tmp_path, monkeypatch)
    registry.heartbeat("kyle/b", "sid-b", "/tmp")
    registry.heartbeat("kyle/c", "sid-c", "/tmp")
    msg = store.send("kyle/a", ["kyle/b", "kyle/c"], "t", "s", "ASK", "body")
    store.inbox("kyle/b", "sid-b")                          # only b reads
    assert query.read_by(msg) == {"kyle/b": True, "kyle/c": False}

def test_read_by_ambiguous_duplicate_name_is_unseen(tmp_path, monkeypatch):
    cfg, store, registry, query = _q(tmp_path, monkeypatch)
    # two DIFFERENT sessions registered under the SAME display name
    registry.heartbeat("kyle/dup", "sid-1", "/tmp")
    registry.heartbeat("kyle/dup", "sid-2", "/tmp")
    msg = store.send("kyle/a", ["kyle/dup"], "t", "s", "ASK", "body")
    store.inbox("kyle/dup", "sid-1")   # one of the two reads it
    assert query.read_by(msg) == {"kyle/dup": False}   # ambiguous -> conservatively unseen

def test_read_by_true_even_when_session_idle(tmp_path, monkeypatch):
    cfg, store, registry, query = _q(tmp_path, monkeypatch)
    registry.heartbeat("kyle/b", "sid-b", "/tmp")
    msg = store.send("kyle/a", ["kyle/b"], "t", "s", "ASK", "body")
    store.inbox("kyle/b", "sid-b")                          # b read it
    # simulate b going idle: stomp last_seen far in the past
    import json
    rec = cfg.sessions_dir() / "sid-b.json"
    d = json.loads(rec.read_text()); d["last_seen"] = "2000-01-01T00:00:00Z"
    rec.write_text(json.dumps(d))
    assert query.read_by(msg) == {"kyle/b": True}           # read-state ignores liveness TTL

def test_ack_of_ack_true_for_fyi_answering_fresh_fyi(tmp_path, monkeypatch):
    _, store, _, query = _q(tmp_path, monkeypatch)
    store.send("k/b", ["k/a"], "t", "s", "FYI", "x")
    assert query.ack_of_ack("k/a", ["k/b"], "t", "FYI") is True

def test_ack_of_ack_false_cases(tmp_path, monkeypatch):
    import time
    _, store, _, query = _q(tmp_path, monkeypatch)
    store.send("k/b", ["k/a"], "t", "s", "ASK", "x")
    assert query.ack_of_ack("k/a", ["k/b"], "t", "DONE") is False        # answering an ASK
    store.send("k/b", ["k/a"], "t", "s", "FYI", "x")
    assert query.ack_of_ack("k/a", ["k/b"], "t", "ASK") is False         # an ASK is never an ack
    assert query.ack_of_ack("k/a", ["k/b"], "other", "FYI") is False     # different thread
    late = time.time_ns() + (query.NUDGE_WINDOW_S + 1) * 10**9
    assert query.ack_of_ack("k/a", ["k/b"], "t", "FYI", now_ns=late) is False

def test_ack_of_ack_ignores_wake_notices(tmp_path, monkeypatch):
    _, store, _, query = _q(tmp_path, monkeypatch)
    store.send("k/b", ["k/a"], "t", "real", "ASK", "x")
    ids = importlib.import_module("bridge_core.ids")
    # A newer FYI carrying a wake header must be ignored, so the older ASK stays the latest real one.
    store._write(dict(id=ids.new_id(), v=1, from_="k/b", to=["k/a"], thread="t", subject="notice",
                      ts=store._now(), intent="FYI", status="open", body="x", wake="w1"))
    assert query.ack_of_ack("k/a", ["k/b"], "t", "FYI") is False

def test_known_names_covers_sessions_and_message_history(tmp_path, monkeypatch):
    _, store, registry, query = _q(tmp_path, monkeypatch)
    registry.heartbeat("k/live", "sid1", "/tmp")
    store.send("k/a", ["k/b", "k/c"], "t", "s", "FYI", "x")
    assert query.known_names() == {"k/live", "k/a", "k/b", "k/c"}


def test_get_returns_message_or_none_and_last_inbound_skips_wake(tmp_path, monkeypatch):
    monkeypatch.setenv("BRIDGE_BUS", str(tmp_path / "bus"))
    import importlib
    for m in ("config", "schema", "ids", "store", "query"):
        importlib.reload(importlib.import_module("bridge_core." + m))
    store = importlib.import_module("bridge_core.store")
    ids = importlib.import_module("bridge_core.ids")
    query = importlib.import_module("bridge_core.query")
    ask = store.send("k/b", ["k/a"], "t", "q", "ASK", "x")
    store._write(dict(ask, id=ids.new_id(), from_="bridge/wake", wake="w1"))
    assert query.get(ask["id"])["id"] == ask["id"]
    assert query.get("0" * 27) is None
    assert query.last_inbound("k/a")["id"] == ask["id"]

def test_ack_of_ack_window_boundary(tmp_path, monkeypatch):
    _, store, _, query = _q(tmp_path, monkeypatch)
    m = store.send("k/b", ["k/a"], "t", "s", "FYI", "x")
    edge = int(m["id"][:19]) + query.NUDGE_WINDOW_S * 10**9
    assert query.ack_of_ack("k/a", ["k/b"], "t", "FYI", now_ns=edge) is True        # just inside
    assert query.ack_of_ack("k/a", ["k/b"], "t", "FYI", now_ns=edge + 1) is False   # just outside

def test_ack_of_ack_multi_recipient(tmp_path, monkeypatch):
    _, store, _, query = _q(tmp_path, monkeypatch)
    store.send("k/b", ["k/a"], "t", "q", "ASK", "x")
    assert query.ack_of_ack("k/a", ["k/b", "k/c"], "t", "FYI") is False   # b asked; c sent nothing
    store.send("k/c", ["k/a"], "other", "s", "FYI", "x")
    assert query.ack_of_ack("k/a", ["k/b", "k/c"], "t", "FYI") is False   # c's FYI is on another thread
    store.send("k/c", ["k/a"], "t", "s", "DONE", "x")
    assert query.ack_of_ack("k/a", ["k/b", "k/c"], "t", "FYI") is True    # any one fresh FYI/DONE is enough
    assert query.ack_of_ack("k/a", ["k/b"], "t", "FYI") is False
