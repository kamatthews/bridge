#!/usr/bin/env python3
import json, os, sys
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS_DIR)
from bridge_core import compat, names, store, registry, config, present, wakes

def main() -> int:
    try:
        compat.utf8_stdio()
        data = json.loads(sys.stdin.read() or "{}")
        sid = data.get("session_id", "unknown")
        transcript = data.get("transcript_path") or None
        cwd = data.get("cwd", os.getcwd())
        event = data.get("hook_event_name", "")
        me = names.identity(transcript, sid)
        config.ensure_dirs()
        registry.heartbeat(me, sid, cwd)
        if event == "Stop":
            # Stop output can feed back into the session and the inbox cursor
            # must stay put, so this branch only fires wakes and prints nothing.
            wakes.fire_turn_end(me)
            return 0
        # Not on Stop: it runs at every turn end, and the other events keep the root current.
        (config.bus_dir() / ".bridge-root").write_bytes(SCRIPTS_DIR.replace("\\", "/").encode("utf-8"))
        claude_pid = os.environ.get("CLAUDE_PID")
        if claude_pid:
            # The watcher reads this to follow the session across /resume.
            rec = config.sessions_dir() / f"{claude_pid}.pid"
            tmp = rec.with_suffix(".pid.tmp")
            tmp.write_bytes(json.dumps({"session_id": sid, "transcript_path": transcript}).encode("utf-8"))
            compat.replace(tmp, rec)
        addressed, bystander = store.inbox(me, sid)
        out = present.delivery(me, addressed, bystander)
        if event == "SessionStart":
            out.append(f'[cc-bridge] You are registered as "{me}". '
                       f'The live watcher runs automatically as a plugin monitor; do not start another.')
        if out:
            print("\n".join(out))
    except Exception:
        pass
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
