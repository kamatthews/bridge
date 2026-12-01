"""Room membership files: rooms/<slug>.json on the bus."""
import contextlib, json, os, re, tempfile, time
from . import compat, config, query

SLUG_RE = r"^[A-Za-z0-9][A-Za-z0-9._-]*$"

class RoomError(ValueError):
    pass

def _valid(slug) -> bool:
    return isinstance(slug, str) and re.fullmatch(SLUG_RE, slug) is not None

def _path(slug):
    # The slug becomes a file name, so it is checked before any path is built.
    if not _valid(slug):
        raise RoomError(f'invalid room name "{slug}": use letters, digits, ".", "_" and "-"')
    return config.rooms_dir() / (slug + ".json")

@contextlib.contextmanager
def _locked(slug: str):
    """Serialise read-modify-write on one room; the dot prefix keeps the lock file out of `mine()`."""
    _path(slug)
    config.ensure_dirs()
    with open(config.rooms_dir() / f".{slug}.lock", "w") as lf:
        compat.lock_exclusive(lf)
        yield

def _write(data: dict, exclusive: bool = False) -> None:
    config.ensure_dirs()
    p = _path(data["slug"])
    # Unique temp name, as in registry.heartbeat: two writers must not share one temp file.
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=p.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(data))
        if exclusive:
            # link() fails if the target exists, so a second creator can never overwrite the first.
            try:
                os.link(tmp, p)
            except FileExistsError:
                raise RoomError(f'room "{data["slug"]}" already exists') from None
            os.unlink(tmp)
        else:
            compat.replace(tmp, p)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise

def get(slug: str):
    if not _valid(slug):
        return None
    try:
        d = json.loads((config.rooms_dir() / (slug + ".json")).read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        return None
    if not isinstance(d, dict) or not isinstance(d.get("members"), list):
        return None
    return d

def is_room(slug: str) -> bool:
    return get(slug) is not None

def _dedupe(names) -> list:
    out = []
    for n in names:
        if n not in out:
            out.append(n)
    return out

def open_room(slug: str, opener: str, members: list, topic: str = "") -> dict:
    with _locked(slug):
        if is_room(slug):
            raise RoomError(f'room "{slug}" already exists')
        if any(n.split("/")[-1] == slug for n in query.known_names()):
            raise RoomError(f'"{slug}" is a session name; pick another room name')
        if query.thread_messages(slug):
            raise RoomError(f'"{slug}" is already used as a thread; pick another room name')
        room = _new_room(slug, opener, members, topic)
        _write(room, exclusive=True)
    return room

def _new_room(slug, opener, members, topic) -> dict:
    return dict(slug=slug, topic=topic, members=_dedupe([*members, opener]),
                created_by=opener, created=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))

def _member_room(slug: str, who: str) -> dict:
    room = get(slug)
    if room is None:
        raise RoomError(f'no room "{slug}"')
    if who not in room["members"]:
        raise RoomError(f'you are not in room "{slug}"; ask a member to add you')
    return room

def add(slug: str, by: str, names: list) -> dict:
    with _locked(slug):
        room = _member_room(slug, by)
        room["members"] = _dedupe([*room["members"], *names])
        _write(room)
    return room

def leave(slug: str, me: str) -> dict:
    with _locked(slug):
        room = _member_room(slug, me)
        room["members"] = [m for m in room["members"] if m != me]
        _write(room)
    return room

def mine(me: str) -> list:
    out = []
    for p in config.rooms_dir().glob("*.json"):
        r = get(p.stem)
        if r is not None and me in r["members"]:
            out.append(r)
    return sorted(out, key=lambda r: r.get("slug", ""))

def resolve_post(slug: str, sender: str, to) -> list:
    room = _member_room(slug, sender)
    if to is None:
        out = [m for m in room["members"] if m != sender]
    else:
        for n in to:
            if n not in room["members"]:
                raise RoomError(f'{n} is not in room "{slug}"')
        out = _dedupe(to)
    if not out:
        raise RoomError(f'room "{slug}" has no one else in it')
    return out
