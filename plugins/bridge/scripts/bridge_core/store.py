import json, os, sys, time
from . import compat, config, ids, schema, query, rooms

def _atomic_write(path, text):
    tmp = path.parent / (path.name + ".tmp")
    tmp.write_bytes(text.encode("utf-8"))   # bytes, so Windows cannot turn "\n" into "\r\n"
    compat.replace(tmp, path)

def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

def _write(msg: dict) -> None:
    """Persist a message (file, log line, thread line) with no other side effects."""
    config.ensure_dirs()
    _atomic_write(config.messages_dir() / schema.filename(msg), schema.render(msg))
    entry = {k: msg[k] for k in ("id", "ts", "thread", "subject", "intent")}
    entry["from"] = msg["from_"]; entry["to"] = msg["to"]
    # The sleep/wake switcher reads these from the log, so it need not open each message file.
    for k in ("room", "re", "wake"):
        if msg.get(k):
            entry[k] = msg[k]
    with open(config.log_path(), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(entry) + "\n")
    with open(config.thread_path(), "a", encoding="utf-8", newline="\n") as f:
        f.write(f"[{msg['ts']}] {msg['id']}  {msg['from_']} -> {', '.join(msg['to'])}  ({msg['thread']}): {msg['subject']}\n")

def send(from_, to, thread, subject, intent, body, room=None, re=None) -> dict:
    if not to:
        raise ValueError("no recipients")
    config.ensure_dirs()
    msg = dict(id=ids.new_id(), v=1, from_=from_, to=list(to), thread=thread,
               subject=subject, ts=_now(), intent=intent, status="open", body=body)
    if room:
        msg["room"] = room
    if re:
        msg["re"] = re
    _write(msg)
    # Imported here because wakes imports this module.
    from . import wakes
    try:
        wakes.fire_message(msg)
    except Exception as e:
        # The message is already written; failing here would make the sender resend a duplicate.
        print(f"cc-bridge: wake firing failed: {e}", file=sys.stderr)
    return msg

def _cursor_path(session_id):
    return config.sessions_dir() / (session_id + ".cursor")

def inbox(me, session_id, peek: bool = False):
    """Return (addressed, bystander) messages above this session's cursor."""
    config.ensure_dirs()
    cur = _cursor_path(session_id)
    last = cur.read_text(encoding="utf-8").strip() if cur.exists() else ""
    my_rooms = {r["slug"] for r in rooms.mine(me) if "slug" in r}
    addressed, bystander, newmax = [], [], last
    for f in sorted(config.messages_dir().glob("*.md")):
        fid = f.name.split("-", 1)[0]
        if fid <= last:            # already past the cursor — skip without reading
            continue
        try:
            msg = schema.parse(f.read_text(encoding="utf-8"))
        except (AssertionError, OSError, ValueError):
            continue  # skip stray/partial/unparseable files
        if me in msg["to"]:
            addressed.append(msg)
        elif msg.get("room") in my_rooms and msg["from_"] != me:
            bystander.append(msg)
        else:
            continue
        if msg["id"] > newmax:
            newmax = msg["id"]
    # Cursor is a single high-water mark by id. IDs are monotonic within a
    # process, so a single sender is never skipped. Cross-process, a slower
    # sender's message can land with an id below an already-advanced cursor and
    # be missed (microsecond window, two senders to one recipient). Acceptable
    # for Phase 1; revisit for cross-machine (Phase 2).
    if (addressed or bystander) and not peek:
        _atomic_write(cur, newmax)
    return addressed, bystander

def reply(me, subject, intent, body, thread=None, msg_id=None) -> dict:
    """Answer `msg_id`, or me's latest addressed message, recording it in `re`.
    A reply to a room post stays in that room and its thread."""
    if msg_id:
        target = query.get(msg_id)
        if target is None:
            raise ValueError(f"no message {msg_id}")
    else:
        target = query.last_inbound(me)
        if target is None:
            raise ValueError("no message to reply to")
    if target.get("wake"):
        raise ValueError("cannot reply to a wake notice")
    room = target.get("room")
    if room:
        if thread is not None:
            raise ValueError("a room reply stays on the room thread")
        rooms.resolve_post(room, me, [target["from_"]])
        th = target["thread"]
    elif thread is not None and rooms.is_room(thread):
        raise ValueError(f"thread {thread} is a room; use --room {thread}")
    else:
        th = target["thread"] if thread is None else thread
    return send(me, [target["from_"]], th, subject, intent, body, room=room, re=target["id"])
