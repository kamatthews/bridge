"""Which ASKs are answered or closed. Derived on read; message files are never edited."""
import json, os, tempfile, time
from . import compat, config, query

LOOKBACK_DAYS = 14

def _marker(msg_id: str):
    return config.closed_dir() / f"{msg_id}.json"

def _manually_closed(msg_id: str) -> bool:
    try:
        return isinstance(json.loads(_marker(msg_id).read_text(encoding="utf-8")), dict)
    except (OSError, ValueError):
        return False  # a truncated or stray marker must never break listing or sending

def done_index(msgs: list) -> set:
    """(answered ASK id, answerer) for every DONE that carries `re`, built in one pass so a
    command checks each addressee with a set lookup instead of rescanning every message."""
    return {(m["re"], m.get("from_")) for m in msgs if m.get("intent") == "DONE" and m.get("re")}

def state(ask: dict, done: set) -> dict:
    """`done` is done_index() over the messages to judge against."""
    to = ask.get("to", [])
    answered = sum(1 for who in to if (ask["id"], who) in done)
    manual = _manually_closed(ask["id"])
    return dict(answered=answered, total=len(to), closed=manual or answered == len(to), manual=manual)

def close(me: str, msg_id: str, note: str = "") -> None:
    ask = query.get(msg_id)
    if ask is None:
        raise ValueError(f"no message {msg_id}")
    if ask.get("intent") != "ASK":
        raise ValueError(f"{msg_id} is not an ASK")
    if ask.get("from_") != me:
        raise ValueError("only the sender can close an ASK")
    config.ensure_dirs()
    p = _marker(msg_id)
    data = dict(id=msg_id, by=me, note=note, closed=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    # Unique temp name, as in registry.heartbeat, so concurrent writers never share a temp file.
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

def _sent_ns(msg: dict):
    """Nanosecond send time from the id, or None for a stray file whose id is missing or malformed."""
    try:
        return int(msg["id"][:19])
    except (KeyError, TypeError, ValueError):
        return None

def open_for(me: str, days=LOOKBACK_DAYS):
    """Return (mine, to_me): lists of (ask, state) still open, oldest first."""
    msgs = query._all_messages()
    done = done_index(msgs)
    # Ids start with a nanosecond timestamp; `ts` only has second resolution and is not the sort key.
    cutoff = None if days is None else time.time_ns() - days * 86400 * 10**9
    asks = sorted((m for m in msgs if m.get("intent") == "ASK" and _sent_ns(m) is not None
                   and (cutoff is None or _sent_ns(m) > cutoff)), key=lambda m: m["id"])
    mine, to_me = [], []
    for a in asks:
        if a.get("from_") == me:
            st = state(a, done)
            if not st["closed"]:
                mine.append((a, st))
        elif me in a.get("to", []) and (a["id"], me) not in done:
            st = state(a, done)
            if not st["manual"]:
                to_me.append((a, st))
    return mine, to_me
