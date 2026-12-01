import importlib
import pytest

def _r(tmp_path, monkeypatch):
    monkeypatch.setenv("BRIDGE_BUS", str(tmp_path / "bus"))
    cfg = importlib.reload(importlib.import_module("bridge_core.config"))
    importlib.reload(importlib.import_module("bridge_core.schema"))
    importlib.reload(importlib.import_module("bridge_core.ids"))
    importlib.reload(importlib.import_module("bridge_core.registry"))
    store = importlib.reload(importlib.import_module("bridge_core.store"))
    query = importlib.reload(importlib.import_module("bridge_core.query"))
    closure = importlib.reload(importlib.import_module("bridge_core.closure"))
    cfg.ensure_dirs()
    return cfg, store, query, closure

def test_fanout_ask_closes_per_addressee(tmp_path, monkeypatch):
    _, store, query, closure = _r(tmp_path, monkeypatch)
    ask = store.send("k/coord", ["k/a", "k/b"], "t", "survey", "ASK", "x")
    store.send("k/a", ["k/coord"], "t", "mine", "DONE", "y", re=ask["id"])
    st = closure.state(ask, closure.done_index(query._all_messages()))
    assert (st["answered"], st["total"], st["closed"]) == (1, 2, False)
    store.send("k/b", ["k/coord"], "other-thread", "mine", "DONE", "y", re=ask["id"])
    assert closure.state(ask, closure.done_index(query._all_messages()))["closed"] is True

def test_bystander_and_fyi_do_not_close(tmp_path, monkeypatch):
    _, store, query, closure = _r(tmp_path, monkeypatch)
    ask = store.send("k/coord", ["k/a"], "t", "q", "ASK", "x")
    store.send("k/z", ["k/coord"], "t", "s", "DONE", "y", re=ask["id"])
    store.send("k/a", ["k/coord"], "t", "s", "FYI", "y", re=ask["id"])
    assert closure.state(ask, closure.done_index(query._all_messages()))["answered"] == 0

def test_manual_close_only_by_sender(tmp_path, monkeypatch):
    _, store, query, closure = _r(tmp_path, monkeypatch)
    ask = store.send("k/coord", ["k/a"], "t", "q", "ASK", "x")
    with pytest.raises(ValueError, match="only the sender"):
        closure.close("k/a", ask["id"])
    closure.close("k/coord", ask["id"], note="withdrawn")
    st = closure.state(ask, closure.done_index(query._all_messages()))
    assert st["closed"] and st["manual"]

def test_close_refuses_unknown_and_non_ask(tmp_path, monkeypatch):
    _, store, _, closure = _r(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="no message nope"):
        closure.close("k/a", "nope")
    f = store.send("k/a", ["k/b"], "t", "s", "FYI", "x")
    with pytest.raises(ValueError, match="is not an ASK"):
        closure.close("k/a", f["id"])

def test_open_for_lists_both_directions_and_honours_lookback(tmp_path, monkeypatch):
    _, store, _, closure = _r(tmp_path, monkeypatch)
    a1 = store.send("k/me", ["k/a"], "t", "mine", "ASK", "x")
    a2 = store.send("k/b", ["k/me"], "t", "theirs", "ASK", "x")
    mine, to_me = closure.open_for("k/me")
    assert [a["id"] for a, _ in mine] == [a1["id"]] and [a["id"] for a, _ in to_me] == [a2["id"]]
    assert to_me[0][1] == dict(answered=0, total=1, closed=False, manual=False)
    assert closure.open_for("k/me", days=0) == ([], [])

def test_open_for_excludes_answered_and_closed(tmp_path, monkeypatch):
    _, store, _, closure = _r(tmp_path, monkeypatch)
    a1 = store.send("k/b", ["k/me"], "t", "answered", "ASK", "x")
    a2 = store.send("k/c", ["k/me"], "t", "withdrawn", "ASK", "x")
    a3 = store.send("k/me", ["k/a"], "t", "mine", "ASK", "x")
    store.send("k/me", ["k/b"], "t", "r", "DONE", "y", re=a1["id"])
    closure.close("k/c", a2["id"])
    closure.close("k/me", a3["id"])
    assert closure.open_for("k/me") == ([], [])

def test_broken_closed_marker_is_ignored(tmp_path, monkeypatch):
    cfg, store, query, closure = _r(tmp_path, monkeypatch)
    ask = store.send("k/coord", ["k/a"], "t", "q", "ASK", "x")
    (cfg.closed_dir() / f"{ask['id']}.json").write_text("{nope")
    assert closure.state(ask, closure.done_index(query._all_messages()))["closed"] is False
    assert closure.open_for("k/coord")[0]

def test_done_index_holds_only_done_answers(tmp_path, monkeypatch):
    _, store, query, closure = _r(tmp_path, monkeypatch)
    ask = store.send("k/coord", ["k/a", "k/b"], "t", "q", "ASK", "x")
    store.send("k/a", ["k/coord"], "t", "s", "DONE", "y", re=ask["id"])
    store.send("k/b", ["k/coord"], "t", "s", "FYI", "y", re=ask["id"])
    store.send("k/b", ["k/coord"], "t", "s", "DONE", "y")
    assert closure.done_index(query._all_messages()) == {(ask["id"], "k/a")}

def test_open_for_skips_asks_with_bad_ids(tmp_path, monkeypatch):
    cfg, store, _, closure = _r(tmp_path, monkeypatch)
    good = store.send("k/b", ["k/me"], "t", "real", "ASK", "x")
    store._write(dict(good, id="notanumber-at-all-123456789"))
    (cfg.messages_dir() / "zzz-no-id.md").write_text("---\nfrom: k/b\nto: k/me\nintent: ASK\n---\n\nx\n")
    for days in (closure.LOOKBACK_DAYS, None):
        mine, to_me = closure.open_for("k/me", days=days)
        assert mine == [] and [a["id"] for a, _ in to_me] == [good["id"]]
