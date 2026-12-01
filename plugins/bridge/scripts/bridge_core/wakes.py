"""Wake-on subscriptions: wakes/<id>.json on the bus, fired when a peer posts or finishes a turn."""
from __future__ import annotations   # "str | None" hints need this before Python 3.10
import json, os, re, tempfile, time
from . import compat, config, ids, query, store

SENDER = "bridge/wake"
EVENTS = ("turn-end", "message", "done")
_ID_RE = r"^[0-9a-f]{27}$"
_FIELDS = {"id": str, "by": str, "target": str, "event": str, "once": bool, "note": str}

class WakeError(ValueError):
    pass

def _read(path):
    """Return the subscription in `path`, or None when the file is unreadable or not a subscription."""
    try:
        sub = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(sub, dict) or any(not isinstance(sub.get(k), t) for k, t in _FIELDS.items()):
        return None
    # `thread` must be present (null means any thread), and `id` must look like an id, because
    # firing and `wake list` read both without further checks.
    if "thread" not in sub or (sub["thread"] is not None and not isinstance(sub["thread"], str)):
        return None
    if re.fullmatch(_ID_RE, sub["id"]) is None:
        return None
    return sub

def _all():
    config.ensure_dirs()
    out = []
    # Ids are time-ordered, so name order is oldest first.
    for p in sorted(config.wakes_dir().glob("*.json")):
        sub = _read(p)
        if sub is not None:
            out.append((p, sub))
    return out

def subscribe(by: str, target: str, event: str, thread: str | None = None, once: bool = True,
              note: str = "") -> dict:
    if target == by:
        raise WakeError("a session cannot subscribe to itself")
    if event not in EVENTS:
        raise WakeError("event must be turn-end, message or done")
    if event == "turn-end" and not once:
        raise WakeError("turn-end subscriptions fire once; --repeat is not allowed")
    if target == SENDER:
        raise WakeError(f"{SENDER} is reserved")
    if target not in query.known_names():
        raise WakeError(f"unknown session {target}")
    wake_id: str = ids.new_id()
    sub = dict(id=wake_id, by=by, target=target, event=event, thread=thread, once=once, note=note,
               created=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    config.ensure_dirs()
    p = config.wakes_dir() / (wake_id + ".json")
    # Unique temp name, as in registry.heartbeat; the .tmp suffix keeps it out of the *.json scan.
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=p.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(sub))
        compat.replace(tmp, p)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return sub

def mine(by: str) -> list:
    return [sub for _, sub in _all() if sub["by"] == by]

def cancel(by: str, wake_id: str) -> bool:
    # The id becomes a file name, so anything that is not an id is refused before a path is built.
    if not isinstance(wake_id, str) or re.fullmatch(_ID_RE, wake_id) is None:
        return False
    p = config.wakes_dir() / (wake_id + ".json")
    sub = _read(p)
    if sub is None or sub["by"] != by:
        return False
    try:
        compat.unlink(p)
    except FileNotFoundError:
        return False
    return True

def _claim(path, sub) -> bool:
    """True when this process may send the notice. A `once` file is unlinked first, so of two
    processes firing it only the one whose unlink succeeds sends."""
    if not sub["once"]:
        return True
    try:
        compat.unlink(path)
    except FileNotFoundError:
        return False
    return True

def _notice(sub, thread, subject, lines) -> dict:
    body = [f"FYI: wake {sub['id']} fired.", *lines]
    if sub["note"]:
        body.append(f"Your note: {sub['note']}")
    # Exactly one recipient: the switcher wakes every addressee of a log entry that carries `wake`.
    msg = dict(id=ids.new_id(), v=1, from_=SENDER, to=[sub["by"]], thread=thread, subject=subject,
               ts=store._now(), intent="FYI", status="open", body="\n".join(body), wake=sub["id"])
    # _write, never send: a notice must not fire further subscriptions.
    store._write(msg)
    return msg

def _fire(matches, build) -> list:
    out = []
    for path, sub in matches:
        try:
            if _claim(path, sub):
                out.append(build(sub))
        except OSError:
            # The trigger is already on the bus, so a failed notice must not fail the sender's send.
            continue
    return out

def fire_message(msg: dict) -> list:
    if msg.get("wake") or msg.get("from_") == SENDER:
        return []
    matches = []
    for path, sub in _all():
        if sub["target"] != msg["from_"] or sub["event"] not in ("message", "done"):
            continue
        if sub["event"] == "done" and msg["intent"] != "DONE":
            continue
        if sub["thread"] is not None and sub["thread"] != msg["thread"]:
            continue
        if sub["by"] in msg["to"]:
            # Already an addressee, so it has the message itself; a `once` subscription is used up.
            if sub["once"]:
                try:
                    path.unlink()
                except OSError:
                    pass
            continue
        matches.append((path, sub))
    subject = f"[wake] {msg['from_']} posted {msg['intent']} on {msg['thread']}: {msg['subject']}"
    return _fire(matches, lambda sub: _notice(sub, msg["thread"], subject,
                                              [f"Triggering message: {msg['id']}"]))

def fire_turn_end(target: str) -> list:
    matches = [(p, s) for p, s in _all() if s["target"] == target and s["event"] == "turn-end"]
    return _fire(matches, lambda sub: _notice(sub, "wake", f"[wake] {target} finished a turn", []))
