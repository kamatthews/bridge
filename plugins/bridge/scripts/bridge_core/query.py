"""Read-only queries over the bus. No writes, no cursor mutation."""
import json, time
from . import config, registry, schema

def _all_messages() -> list:
    msgs = []
    for f in sorted(config.messages_dir().glob("*.md")):
        try:
            msgs.append(schema.parse(f.read_text(encoding="utf-8")))
        except (AssertionError, OSError, ValueError):
            continue  # skip stray/partial/unparseable files
    return msgs

def thread_messages(slug: str) -> list:
    out = [m for m in _all_messages() if m.get("thread") == slug]
    return sorted(out, key=lambda m: m["id"])

def search(query: str) -> list:
    q = query.lower()
    out = [m for m in _all_messages() if q in (m.get("subject", "") + "\n" + m.get("body", "")).lower()]
    return sorted(out, key=lambda m: m["id"])

def get(msg_id: str):
    for m in _all_messages():
        if m["id"] == msg_id:
            return m
    return None

def last_inbound(me: str):
    mine = [m for m in _all_messages() if me in m.get("to", []) and not m.get("wake")]
    return max(mine, key=lambda m: m["id"]) if mine else None

def sent_by(me: str) -> list:
    out = [m for m in _all_messages() if m.get("from_") == me]
    return sorted(out, key=lambda m: m["id"], reverse=True)

def _name_to_session() -> dict:
    out = {}
    for p in config.sessions_dir().glob("*.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            key = f"{d['namespace']}/{d['name']}"
        except (json.JSONDecodeError, OSError, KeyError):
            continue
        # Two live records under the same display name are ambiguous — we cannot
        # tell which is the intended recipient, so resolve to None. read_by then
        # treats it as unseen (never falsely claim "seen").
        out[key] = None if key in out else d["session_id"]
    for d in registry.sleepers_without_record():
        out.setdefault(f"{d['namespace']}/{d['name']}", d["session_id"])
    return out

# Note: read-state matches on the display name captured at send time. A recipient
# rename after delivery yields a conservative false-"not yet seen", never a false "seen".
def read_by(msg: dict) -> dict:
    name_to_sid = _name_to_session()
    result = {}
    for name in msg.get("to", []):
        sid = name_to_sid.get(name)
        seen = False
        if sid:
            cur = config.sessions_dir() / (sid + ".cursor")
            if cur.exists():
                try:
                    seen = cur.read_text(encoding="utf-8").strip() >= msg["id"]
                except OSError:
                    pass
        result[name] = seen
    return result

# An FYI/DONE answered within this window is probably a courtesy ack.
NUDGE_WINDOW_S = 600

def ack_of_ack(me: str, to: list, thread: str, intent: str, now_ns: int = None) -> bool:
    """True when `intent` FYI/DONE answers a fresh FYI/DONE from one of `to` on the same thread."""
    if intent not in ("FYI", "DONE"):
        return False
    now_ns = time.time_ns() if now_ns is None else now_ns
    # Wake notices are tool-made, so they are never the message being answered.
    mine = [m for m in _all_messages() if me in m.get("to", []) and not m.get("wake")]
    for r in to:
        last = max((m for m in mine if m.get("from_") == r), key=lambda m: m["id"], default=None)
        if (last and last["intent"] in ("FYI", "DONE") and last.get("thread") == thread
                and now_ns - int(last["id"][:19]) <= NUDGE_WINDOW_S * 10**9):
            return True
    return False

def known_names() -> set:
    """Every identity that has registered a session or appears in the message history."""
    names = set()
    for p in config.sessions_dir().glob("*.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            names.add(f"{d['namespace']}/{d['name']}")
        except (json.JSONDecodeError, OSError, KeyError, TypeError):
            continue
    names.update(f"{d['namespace']}/{d['name']}" for d in registry.sleepers_without_record())
    for m in _all_messages():
        if m.get("from_"):
            names.add(m["from_"])
        names.update(m.get("to", []))
    return names
