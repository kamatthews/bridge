import json, os, time
from . import compat, config, schema, names, registry

def poll_once(me, seen_ids):
    lines = []
    for f in sorted(config.messages_dir().glob("*.md")):
        fid = f.name.split("-", 1)[0]
        if fid in seen_ids:
            continue
        seen_ids.add(fid)          # mark processed regardless of recipient
        try:
            msg = schema.parse(f.read_text(encoding="utf-8"))
        except (AssertionError, OSError, ValueError):
            continue
        if me in msg["to"]:
            lines.append(f"📬 {msg['id']} from {msg['from_']} ({msg['intent']}): {msg['subject']}")
    return lines

def tick(session_id, transcript, cwd, seen_ids):
    me = names.identity(transcript, session_id)
    try:
        registry.heartbeat(me, session_id, cwd)
    except OSError:
        pass   # presence is best-effort; one missed beat must not stop message delivery
    return poll_once(me, seen_ids)

def owner_gone(initial_ppid) -> bool:
    """True once the Claude session that started this watcher has exited.
    Claude Code does not always stop a plugin monitor when its session ends, and a leftover
    watcher keeps heartbeating a presence record for a session nobody is running."""
    if os.getppid() != initial_ppid:
        return True                       # the launching shell died and we were reparented
    claude_pid = os.environ.get("CLAUDE_PID")
    if not claude_pid:
        return False
    try:
        alive = compat.pid_alive(int(claude_pid))
    except ValueError:
        return False
    return alive is False                 # cannot tell: assume alive rather than quit wrongly

def current_session(fallback_sid, fallback_transcript):
    """The session this watcher's Claude process is running now.
    The plugin starts the watcher with the startup session id, but /resume switches the
    process to another session; the hook records that switch per CLAUDE_PID."""
    claude_pid = os.environ.get("CLAUDE_PID")
    if not claude_pid:
        return fallback_sid, fallback_transcript
    try:
        rec = json.loads((config.sessions_dir() / f"{claude_pid}.pid").read_text(encoding="utf-8"))
        return rec["session_id"], rec.get("transcript_path") or None
    except (OSError, ValueError, KeyError, TypeError):
        return fallback_sid, fallback_transcript

def follow(cur_sid, cur_transcript, env_sid, env_transcript):
    sid, transcript = current_session(env_sid, env_transcript)
    if sid != cur_sid:
        # The old id's record would otherwise linger in `who` as a ghost session.
        (config.sessions_dir() / f"{cur_sid}.json").unlink(missing_ok=True)
    return sid, transcript

def run(session_id, transcript, cwd) -> None:
    config.ensure_dirs()
    seen = set()
    initial_ppid = os.getppid()
    sid, t = follow(session_id, transcript, session_id, transcript)
    tick(sid, t, cwd, seen)   # prime: heartbeat + don't replay backlog
    while not owner_gone(initial_ppid):
        sid, t = follow(sid, t, session_id, transcript)
        for line in tick(sid, t, cwd, seen):
            print(line, flush=True)
        time.sleep(4)
