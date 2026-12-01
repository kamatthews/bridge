import importlib
import pytest

def _r(tmp_path, monkeypatch):
    monkeypatch.setenv("BRIDGE_BUS", str(tmp_path / "bus"))
    cfg = importlib.reload(importlib.import_module("bridge_core.config"))
    importlib.reload(importlib.import_module("bridge_core.schema"))
    importlib.reload(importlib.import_module("bridge_core.ids"))
    importlib.reload(importlib.import_module("bridge_core.registry"))
    store = importlib.reload(importlib.import_module("bridge_core.store"))
    importlib.reload(importlib.import_module("bridge_core.query"))
    rooms = importlib.reload(importlib.import_module("bridge_core.rooms"))
    cfg.ensure_dirs()
    return cfg, store, rooms

def test_open_adds_opener_and_persists(tmp_path, monkeypatch):
    _, _, rooms = _r(tmp_path, monkeypatch)
    r = rooms.open_room("sweep", "k/coord", ["k/a", "k/b"], topic="pin versions")
    assert set(r["members"]) == {"k/a", "k/b", "k/coord"}
    assert rooms.get("sweep")["topic"] == "pin versions" and rooms.is_room("sweep")

@pytest.mark.parametrize("slug", ["../x", "a/b", "", ".hidden", "a b", "a\n"])
def test_open_refuses_unsafe_slugs(slug, tmp_path, monkeypatch):
    cfg, _, rooms = _r(tmp_path, monkeypatch)
    with pytest.raises(rooms.RoomError):
        rooms.open_room(slug, "k/a", ["k/b"])
    assert list(cfg.rooms_dir().iterdir()) == []
    assert not (tmp_path / "bus" / "x.json").exists()

def test_get_refuses_unsafe_slug(tmp_path, monkeypatch):
    _, _, rooms = _r(tmp_path, monkeypatch)
    assert rooms.get("../x") is None and not rooms.is_room("a/b")

def test_open_refuses_existing_room_session_name_and_used_thread(tmp_path, monkeypatch):
    _, store, rooms = _r(tmp_path, monkeypatch)
    rooms.open_room("sweep", "k/a", ["k/b"])
    with pytest.raises(rooms.RoomError, match="already exists"):
        rooms.open_room("sweep", "k/a", ["k/b"])
    store.send("k/a", ["k/worker-3"], "old-thread", "s", "FYI", "x")
    with pytest.raises(rooms.RoomError, match="session name"):
        rooms.open_room("worker-3", "k/a", ["k/b"])
    with pytest.raises(rooms.RoomError, match="already used as a thread"):
        rooms.open_room("old-thread", "k/a", ["k/b"])

def test_open_refuses_registered_session_name(tmp_path, monkeypatch):
    _, _, rooms = _r(tmp_path, monkeypatch)
    registry = importlib.import_module("bridge_core.registry")
    registry.heartbeat("k/live-one", "sid1", "/tmp")
    with pytest.raises(rooms.RoomError, match="session name"):
        rooms.open_room("live-one", "k/a", ["k/b"])

def test_open_dedupes_members_in_order(tmp_path, monkeypatch):
    _, _, rooms = _r(tmp_path, monkeypatch)
    r = rooms.open_room("sweep", "k/a", ["k/b", "k/a", "k/b", "k/c"])
    assert r["members"] == ["k/b", "k/a", "k/c"]

def test_membership_is_exact_not_prefix(tmp_path, monkeypatch):
    _, _, rooms = _r(tmp_path, monkeypatch)
    rooms.open_room("docs", "k/coord", ["k/doc-gen-flux-templates"])
    assert rooms.mine("k/doc-gen") == []
    with pytest.raises(rooms.RoomError):
        rooms.resolve_post("docs", "k/doc-gen", None)

def test_add_leave_and_non_member_rules(tmp_path, monkeypatch):
    _, _, rooms = _r(tmp_path, monkeypatch)
    rooms.open_room("sweep", "k/a", ["k/b"])
    with pytest.raises(rooms.RoomError, match="ask a member"):
        rooms.add("sweep", "k/z", ["k/c"])
    with pytest.raises(rooms.RoomError, match='no room "nope"'):
        rooms.add("nope", "k/a", ["k/c"])
    rooms.add("sweep", "k/b", ["k/c", "k/a"])
    assert rooms.get("sweep")["members"] == ["k/b", "k/a", "k/c"]
    rooms.leave("sweep", "k/b")
    assert rooms.get("sweep")["members"] == ["k/a", "k/c"]
    with pytest.raises(rooms.RoomError, match="ask a member"):
        rooms.leave("sweep", "k/b")

def test_resolve_post(tmp_path, monkeypatch):
    _, _, rooms = _r(tmp_path, monkeypatch)
    rooms.open_room("sweep", "k/a", ["k/b", "k/c"])
    assert set(rooms.resolve_post("sweep", "k/a", None)) == {"k/b", "k/c"}
    assert rooms.resolve_post("sweep", "k/a", ["k/b"]) == ["k/b"]
    with pytest.raises(rooms.RoomError, match="is not in room"):
        rooms.resolve_post("sweep", "k/a", ["k/z"])
    rooms.open_room("solo", "k/a", [])
    with pytest.raises(rooms.RoomError, match="no one else"):
        rooms.resolve_post("solo", "k/a", None)

def test_broken_room_file_is_skipped(tmp_path, monkeypatch):
    cfg, _, rooms = _r(tmp_path, monkeypatch)
    rooms.open_room("sweep", "k/a", ["k/b"])
    (cfg.rooms_dir() / "bad.json").write_text("{not json")
    (cfg.rooms_dir() / "odd.json").write_text("[1, 2]")
    assert [r["slug"] for r in rooms.mine("k/a")] == ["sweep"] and rooms.get("bad") is None
    assert rooms.get("odd") is None and not rooms.is_room("bad")

def test_exclusive_create_never_overwrites(tmp_path, monkeypatch):
    cfg, _, rooms = _r(tmp_path, monkeypatch)
    rooms.open_room("sweep", "k/a", ["k/b"])
    path = cfg.rooms_dir() / "sweep.json"
    before = path.read_text()
    with pytest.raises(rooms.RoomError, match="already exists"):
        rooms._write(dict(slug="sweep", topic="", members=["k/z"]), exclusive=True)
    assert path.read_text() == before
    assert not list(cfg.rooms_dir().glob("*.tmp"))

def test_lock_file_is_not_a_room(tmp_path, monkeypatch):
    cfg, _, rooms = _r(tmp_path, monkeypatch)
    rooms.open_room("sweep", "k/a", ["k/b"])
    rooms.add("sweep", "k/a", ["k/c"])
    assert (cfg.rooms_dir() / ".sweep.lock").exists()
    assert [r["slug"] for r in rooms.mine("k/a")] == ["sweep"]
    assert not rooms.is_room(".sweep")
