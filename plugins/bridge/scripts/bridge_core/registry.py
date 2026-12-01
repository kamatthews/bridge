import calendar, json, os, tempfile, time
from . import compat, config, names

def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

def _epoch(ts: str) -> float:
    return calendar.timegm(time.strptime(ts, "%Y-%m-%dT%H:%M:%SZ"))

def _path(session_id):
    return config.sessions_dir() / (session_id + ".json")

def heartbeat(identity, session_id, cwd) -> None:
    config.ensure_dirs()
    ns, _, name = identity.partition("/")
    p = _path(session_id)
    started = _now()
    if p.exists():
        try:
            started = json.loads(p.read_text(encoding="utf-8")).get("started", started)
        except (json.JSONDecodeError, OSError):
            pass
    data = dict(name=name, namespace=ns, session_id=session_id, cwd=cwd,
                started=started, last_seen=_now())
    # A unique temp name per call: the hook and a watcher can heartbeat the same session at once,
    # and with a shared name one of them finds its temp file already renamed away and fails.
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=p.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(data))
        compat.replace(tmp, p)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise

def _asleep_since(p):
    """Sleep time from the switcher's marker next to session file p, or None if absent or unusable."""
    try:
        m = json.loads(p.with_suffix(".asleep").read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None
    since = m.get("since") if isinstance(m, dict) else None
    return since if isinstance(since, str) else None

def sleepers_without_record() -> list:
    """Sessions the switcher holds asleep whose session file is gone.
    A session file is pruned five minutes after its last heartbeat unless a marker protects it,
    so a marker written later than that has no file beside it. The marker carries the switcher's
    name for the session, so the namespace is the local one; older markers carry no folder."""
    out = []
    for p in config.sessions_dir().glob("*.asleep"):
        if p.with_suffix(".json").exists():
            continue
        since = _asleep_since(p.with_suffix(".json"))
        try:
            m = json.loads(p.read_text(encoding="utf-8"))
            name, folder = m.get("name"), m.get("dir")
        except (ValueError, OSError, AttributeError):
            continue
        if since is not None and isinstance(name, str) and name:
            out.append(dict(name=name, namespace=names.namespace(), session_id=p.stem,
                            cwd=folder if isinstance(folder, str) else "", asleep=since))
    return out

def who(ttl: int = 30):
    config.ensure_dirs()
    now = time.time()
    live = []
    for p in config.sessions_dir().glob("*.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            age = now - _epoch(d["last_seen"])
            # A sleeping session has stopped heartbeating but the switcher wakes it on an ASK,
            # so it stays reachable. The bridge only reads the marker; the switcher owns it.
            since = _asleep_since(p)
            if since is not None:
                d["asleep"] = since
                live.append(d)
            elif age <= ttl:
                live.append(d)
            elif age > 10 * ttl:
                p.unlink(missing_ok=True)
        except (json.JSONDecodeError, OSError, KeyError, ValueError):
            continue
    # A record wins over a marker of the same name, so one session never shows as two rows.
    taken = {(d["namespace"], d["name"]) for d in live}
    live.extend(d for d in sleepers_without_record() if (d["namespace"], d["name"]) not in taken)
    return sorted(live, key=lambda d: (d["namespace"], d["name"]))
