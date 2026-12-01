import json
import importlib
import pytest

def _store(tmp_path, monkeypatch):
    monkeypatch.setenv("BRIDGE_BUS", str(tmp_path / "bus"))
    import bridge_core.config as cfg; importlib.reload(cfg)
    import bridge_core.store as store; importlib.reload(store)
    return cfg, store

def test_send_writes_message_file(tmp_path, monkeypatch):
    cfg, store = _store(tmp_path, monkeypatch)
    msg = store.send("kyle/a", ["kyle/b"], "t1", "subj", "ASK", "hello")
    files = list(cfg.messages_dir().glob("*.md"))
    assert len(files) == 1
    assert "hello" in files[0].read_text()
    assert msg["id"] in files[0].name

def test_send_appends_log_jsonl(tmp_path, monkeypatch):
    cfg, store = _store(tmp_path, monkeypatch)
    store.send("kyle/a", ["kyle/b"], "t1", "subj", "FYI", "x")
    entry = json.loads(cfg.log_path().read_text().splitlines()[-1])
    assert entry["from"] == "kyle/a" and entry["to"] == ["kyle/b"]

def test_send_no_tmp_left(tmp_path, monkeypatch):
    cfg, store = _store(tmp_path, monkeypatch)
    store.send("kyle/a", ["kyle/b"], "t1", "s", "FYI", "x")
    assert not list(cfg.messages_dir().glob("*.tmp"))

def test_inbox_returns_only_my_messages(tmp_path, monkeypatch):
    _, store = _store(tmp_path, monkeypatch)
    store.send("kyle/a", ["kyle/b"], "t", "for b", "ASK", "1")
    store.send("kyle/a", ["kyle/c"], "t", "for c", "ASK", "2")
    got = store.inbox("kyle/b", "sid-b")[0]
    assert [m["subject"] for m in got] == ["for b"]

def test_inbox_cursor_advances(tmp_path, monkeypatch):
    _, store = _store(tmp_path, monkeypatch)
    store.send("kyle/a", ["kyle/b"], "t", "first", "ASK", "1")
    assert len(store.inbox("kyle/b", "sid-b")[0]) == 1
    assert store.inbox("kyle/b", "sid-b")[0] == []          # cursor advanced
    store.send("kyle/a", ["kyle/b"], "t", "second", "ASK", "2")
    assert [m["subject"] for m in store.inbox("kyle/b", "sid-b")[0]] == ["second"]

def test_inbox_peek_does_not_advance(tmp_path, monkeypatch):
    _, store = _store(tmp_path, monkeypatch)
    store.send("kyle/a", ["kyle/b"], "t", "x", "ASK", "1")
    assert len(store.inbox("kyle/b", "sid-b", peek=True)[0]) == 1
    assert len(store.inbox("kyle/b", "sid-b", peek=True)[0]) == 1

def test_inbox_tolerates_unparseable_file(tmp_path, monkeypatch):
    cfg, store = _store(tmp_path, monkeypatch)
    store.send("kyle/a", ["kyle/b"], "t", "good", "FYI", "ok")
    (cfg.messages_dir() / "9999-garbage-to-kyle_b.md").write_text("not a valid message")
    got = store.inbox("kyle/b", "sid-b")[0]
    assert [m["subject"] for m in got] == ["good"]   # bad file skipped, good one delivered

def test_inbox_skips_old_files_without_parsing(tmp_path, monkeypatch):
    cfg, store = _store(tmp_path, monkeypatch)
    store.send("kyle/a", ["kyle/b"], "t", "first", "FYI", "x")
    store.inbox("kyle/b", "sid-b")[0]  # advance cursor
    # an OLD-id (<= cursor) UNPARSEABLE file must be skipped without raising
    (cfg.messages_dir() / "00000000000000000000000-garbage.md").write_text("not a message")
    assert store.inbox("kyle/b", "sid-b")[0] == []

def test_inbox_cursor_keyed_on_session_id(tmp_path, monkeypatch):
    cfg, store = _store(tmp_path, monkeypatch)
    store.send("kyle/a", ["kyle/b"], "t", "m1", "ASK", "1")
    assert len(store.inbox("kyle/b", "sid-b")[0]) == 1
    cursors = list(cfg.sessions_dir().glob("*.cursor"))
    assert len(cursors) == 1 and cursors[0].name == "sid-b.cursor"

def test_inbox_no_replay_across_rename(tmp_path, monkeypatch):
    _, store = _store(tmp_path, monkeypatch)
    # one message addressed to BOTH names this session holds over its life
    store.send("kyle/a", ["kyle/oldname", "kyle/newname"], "t", "shared", "FYI", "x")
    assert len(store.inbox("kyle/oldname", "sid-1")[0]) == 1   # read under old name
    assert store.inbox("kyle/newname", "sid-1")[0] == []        # renamed: NOT replayed (cursor by sid)

def test_reply_inherits_recipient_and_thread(tmp_path, monkeypatch):
    _, store = _store(tmp_path, monkeypatch)
    store.send("kyle/a", ["kyle/b"], "job-campaign", "ping", "ASK", "you there?")
    msg = store.reply("kyle/b", "re: ping", "FYI", "yes")
    assert msg["to"] == ["kyle/a"]              # replies to the original sender
    assert msg["thread"] == "job-campaign"      # inherits the original thread (kills label-drift)

def test_reply_thread_override(tmp_path, monkeypatch):
    _, store = _store(tmp_path, monkeypatch)
    store.send("kyle/a", ["kyle/b"], "t1", "ping", "ASK", "x")
    msg = store.reply("kyle/b", "s", "FYI", "y", thread="t2")
    assert msg["thread"] == "t2"
    assert msg["to"] == ["kyle/a"]

def test_reply_raises_when_no_inbound(tmp_path, monkeypatch):
    _, store = _store(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="no message to reply to"):
        store.reply("kyle/b", "s", "FYI", "y")

def test_send_writes_room_and_re_headers(tmp_path, monkeypatch):
    cfg, store = _store(tmp_path, monkeypatch)
    store.send("k/a", ["k/b"], "sweep", "s", "ASK", "x", room="sweep", re="9" * 27)
    text = next(cfg.messages_dir().glob("*.md")).read_text()
    assert "room: sweep" in text and f"re: {'9' * 27}" in text

def test_send_refuses_empty_recipients(tmp_path, monkeypatch):
    cfg, store = _store(tmp_path, monkeypatch)
    with pytest.raises(ValueError):
        store.send("k/a", [], "t", "s", "FYI", "x")
    assert list(cfg.messages_dir().glob("*.md")) == []

def _rooms(tmp_path, monkeypatch):
    cfg, store = _store(tmp_path, monkeypatch)
    import bridge_core.rooms as rooms; importlib.reload(rooms)
    return cfg, store, rooms

def test_inbox_splits_addressed_and_bystander(tmp_path, monkeypatch):
    cfg, store, rooms = _rooms(tmp_path, monkeypatch)
    rooms.open_room("sweep", "k/coord", ["k/a", "k/b"])
    store.send("k/coord", ["k/a"], "sweep", "for a", "ASK", "x", room="sweep")
    store.send("k/coord", ["k/b"], "sweep", "for b", "ASK", "y", room="sweep")
    addressed, bystander = store.inbox("k/a", "sid-a")
    assert [m["subject"] for m in addressed] == ["for a"]
    assert [m["subject"] for m in bystander] == ["for b"]

def test_poster_and_non_members_are_not_bystanders(tmp_path, monkeypatch):
    cfg, store, rooms = _rooms(tmp_path, monkeypatch)
    rooms.open_room("sweep", "k/coord", ["k/a"])
    store.send("k/coord", ["k/a"], "sweep", "s", "FYI", "x", room="sweep")
    assert store.inbox("k/coord", "sid-c") == ([], [])
    assert store.inbox("k/outsider", "sid-o") == ([], [])

def test_cursor_advances_on_bystander_only(tmp_path, monkeypatch):
    cfg, store, rooms = _rooms(tmp_path, monkeypatch)
    rooms.open_room("sweep", "k/coord", ["k/a", "k/b"])
    store.send("k/coord", ["k/b"], "sweep", "s", "FYI", "x", room="sweep")
    assert len(store.inbox("k/a", "sid-a")[1]) == 1
    assert store.inbox("k/a", "sid-a") == ([], [])

def test_peek_does_not_advance_on_bystander_only(tmp_path, monkeypatch):
    cfg, store, rooms = _rooms(tmp_path, monkeypatch)
    rooms.open_room("sweep", "k/coord", ["k/a", "k/b"])
    store.send("k/coord", ["k/b"], "sweep", "s", "FYI", "x", room="sweep")
    assert len(store.inbox("k/a", "sid-a", peek=True)[1]) == 1
    assert len(store.inbox("k/a", "sid-a", peek=True)[1]) == 1

def test_prefix_name_gets_neither_copy(tmp_path, monkeypatch):
    cfg, store, rooms = _rooms(tmp_path, monkeypatch)
    rooms.open_room("docs", "k/coord", ["k/doc-gen-flux-templates"])
    store.send("k/coord", ["k/doc-gen-flux-templates"], "docs", "s", "ASK", "x", room="docs")
    assert store.inbox("k/doc-gen", "sid-d") == ([], [])

def test_post_to_deleted_room_is_ignored_for_bystanders(tmp_path, monkeypatch):
    cfg, store, rooms = _rooms(tmp_path, monkeypatch)
    rooms.open_room("sweep", "k/coord", ["k/a", "k/b"])
    (cfg.rooms_dir() / "sweep.json").unlink()
    store.send("k/coord", ["k/b"], "sweep", "s", "FYI", "x", room="sweep")
    assert store.inbox("k/a", "sid-a") == ([], [])


def _rstore(tmp_path, monkeypatch):
    cfg, store = _store(tmp_path, monkeypatch)
    ids = importlib.import_module("bridge_core.ids")
    rooms = importlib.reload(importlib.import_module("bridge_core.rooms"))
    return cfg, store, rooms, ids

def test_reply_sets_re_and_skips_wake_notices(tmp_path, monkeypatch):
    _, store, _, ids = _rstore(tmp_path, monkeypatch)
    ask = store.send("k/b", ["k/a"], "t", "q", "ASK", "x")
    store._write(dict(ask, id=ids.new_id(), from_="bridge/wake", to=["k/a"], wake="w1", intent="FYI"))
    r = store.reply("k/a", "ans", "DONE", "y")
    assert r["to"] == ["k/b"] and r["re"] == ask["id"]

def test_reply_in_room_stays_in_room(tmp_path, monkeypatch):
    _, store, rooms, _ = _rstore(tmp_path, monkeypatch)
    rooms.open_room("sweep", "k/coord", ["k/a", "k/b"])
    ask = store.send("k/coord", ["k/a", "k/b"], "sweep", "survey", "ASK", "x", room="sweep")
    r = store.reply("k/a", "mine", "DONE", "y")
    assert (r["room"], r["thread"], r["to"], r["re"]) == ("sweep", "sweep", ["k/coord"], ask["id"])
    with pytest.raises(ValueError, match="stays on the room thread"):
        store.reply("k/a", "s", "FYI", "y", thread="other")

def test_reply_by_id_can_answer_a_bystander_post(tmp_path, monkeypatch):
    _, store, rooms, _ = _rstore(tmp_path, monkeypatch)
    rooms.open_room("sweep", "k/coord", ["k/a", "k/b"])
    post = store.send("k/b", ["k/coord"], "sweep", "my answer", "DONE", "x", room="sweep")
    r = store.reply("k/a", "conflict", "FYI", "mine differs", msg_id=post["id"])
    assert r["to"] == ["k/b"] and r["room"] == "sweep"

def test_reply_errors(tmp_path, monkeypatch):
    _, store, _, ids = _rstore(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="no message to reply to"):
        store.reply("k/a", "s", "FYI", "y")
    with pytest.raises(ValueError, match="no message"):
        store.reply("k/a", "s", "FYI", "y", msg_id="0" * 27)
    ask = store.send("k/b", ["k/a"], "t", "q", "ASK", "x")
    w = dict(ask, id=ids.new_id(), from_="bridge/wake", wake="w1")
    store._write(w)
    with pytest.raises(ValueError, match="cannot reply to a wake notice"):
        store.reply("k/a", "s", "FYI", "y", msg_id=w["id"])

def test_reply_in_room_requires_membership(tmp_path, monkeypatch):
    _, store, rooms, _ = _rstore(tmp_path, monkeypatch)
    rooms.open_room("sweep", "k/coord", ["k/a"])
    post = store.send("k/coord", ["k/a"], "sweep", "x", "ASK", "x", room="sweep")
    with pytest.raises(rooms.RoomError):
        store.reply("k/z", "s", "FYI", "y", msg_id=post["id"])

def test_log_entry_carries_room_re_wake_only_when_present(tmp_path, monkeypatch):
    cfg, store, rooms, ids = _rstore(tmp_path, monkeypatch)
    rooms.open_room("sweep", "k/coord", ["k/a"])
    plain = store.send("k/b", ["k/a"], "t", "q", "ASK", "x")
    rm = store.send("k/coord", ["k/a"], "sweep", "x", "ASK", "x", room="sweep", re=plain["id"])
    store._write(dict(plain, id=ids.new_id(), from_="bridge/wake", wake="w1"))
    lines = [json.loads(l) for l in cfg.log_path().read_text().splitlines()]
    assert not {"room", "re", "wake"} & set(lines[0])
    assert lines[1]["room"] == "sweep" and lines[1]["re"] == plain["id"] and "wake" not in lines[1]
    assert lines[2]["wake"] == "w1"

def test_reply_refuses_a_room_slug_as_thread_for_a_non_room_target(tmp_path, monkeypatch):
    cfg, store, rooms, _ = _rstore(tmp_path, monkeypatch)
    rooms.open_room("sweep", "k/coord", ["k/a"])
    store.send("k/b", ["k/a"], "t", "q", "ASK", "x")
    before = sorted(p.name for p in cfg.messages_dir().glob("*.md"))
    with pytest.raises(ValueError, match="^thread sweep is a room; use --room sweep$"):
        store.reply("k/a", "s", "FYI", "y", thread="sweep")
    assert sorted(p.name for p in cfg.messages_dir().glob("*.md")) == before
