import json, sys, subprocess, os, getpass
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"

def test_hook_emits_inbox_and_advances(tmp_path):
    env = dict(os.environ, BRIDGE_BUS=str(tmp_path / "bus"), PYTHONPATH=str(SCRIPTS))
    # seed a message to me
    me_session = "cce00faa1234"
    # send via CLI as someone else to my fallback identity
    me = f"{getpass.getuser()}/s-cce00faa"
    subprocess.run([sys.executable, "-m", "bridge_core.cli", "send", "--to", me,
                    "--thread", "t", "--intent", "ASK", "--subject", "ping"],
                   input="hello", text=True, env=env, check=True)
    payload = json.dumps({"session_id": me_session, "transcript_path": "",
                          "cwd": "/tmp", "hook_event_name": "UserPromptSubmit"})
    r = subprocess.run([sys.executable, str(SCRIPTS / "hook.py")],
                       input=payload, text=True, env=env, capture_output=True)
    assert r.returncode == 0
    assert "ping" in r.stdout and "Answer ASKs." in r.stdout

def test_hook_writes_bridge_root(tmp_path):
    import subprocess, sys, json as _json, os as _os
    env = dict(_os.environ, BRIDGE_BUS=str(tmp_path / "bus"), PYTHONPATH=str(SCRIPTS))
    payload = _json.dumps({"session_id":"abcd1234","transcript_path":"","cwd":"/tmp","hook_event_name":"SessionStart"})
    r = subprocess.run([sys.executable, str(SCRIPTS / "hook.py")], input=payload, text=True, env=env, capture_output=True)
    assert r.returncode == 0
    root_file = tmp_path / "bus" / ".bridge-root"
    assert root_file.is_file()
    assert root_file.read_text().endswith("scripts")

def test_hook_sessionstart_does_not_ask_agent_to_launch_watcher(tmp_path):
    env = dict(os.environ, BRIDGE_BUS=str(tmp_path / "bus"), PYTHONPATH=str(SCRIPTS))
    payload = json.dumps({"session_id": "abcd1234", "transcript_path": "",
                          "cwd": "/tmp", "hook_event_name": "SessionStart"})
    r = subprocess.run([sys.executable, str(SCRIPTS / "hook.py")],
                       input=payload, text=True, env=env, capture_output=True)
    assert r.returncode == 0
    assert "registered as" in r.stdout
    # The plugin monitor owns the watcher; an agent-launched second one would double-notify.
    assert "Monitor tool" not in r.stdout
    assert "/scripts/bridge" not in r.stdout

def test_hook_records_current_session_for_claude_pid(tmp_path):
    env = dict(os.environ, BRIDGE_BUS=str(tmp_path / "bus"), PYTHONPATH=str(SCRIPTS), CLAUDE_PID="4242")
    payload = json.dumps({"session_id": "resumed-sid", "transcript_path": "/x/resumed-sid.jsonl",
                          "cwd": "/tmp", "hook_event_name": "SessionStart", "source": "resume"})
    r = subprocess.run([sys.executable, str(SCRIPTS / "hook.py")],
                       input=payload, text=True, env=env, capture_output=True)
    assert r.returncode == 0
    rec = json.loads((tmp_path / "bus" / "sessions" / "4242.pid").read_text())
    assert rec == {"session_id": "resumed-sid", "transcript_path": "/x/resumed-sid.jsonl"}

def test_hook_skips_pid_record_without_claude_pid(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PID"}
    env.update(BRIDGE_BUS=str(tmp_path / "bus"), PYTHONPATH=str(SCRIPTS))
    payload = json.dumps({"session_id": "s1", "transcript_path": "", "cwd": "/tmp",
                          "hook_event_name": "UserPromptSubmit"})
    r = subprocess.run([sys.executable, str(SCRIPTS / "hook.py")],
                       input=payload, text=True, env=env, capture_output=True)
    assert r.returncode == 0
    assert not list((tmp_path / "bus" / "sessions").glob("*.pid"))

def test_hook_shows_bystander_header_not_body(tmp_path):
    env = dict(os.environ, BRIDGE_BUS=str(tmp_path / "bus"), PYTHONPATH=str(SCRIPTS))
    me = f"{getpass.getuser()}/s-cce00faa"
    def cli(*args, **kw):
        return subprocess.run([sys.executable, "-m", "bridge_core.cli", *args], text=True, env=env, check=True, **kw)
    cli("room", "open", "sweep", "--members", f"{me},kyle/other", input="")
    cli("send", "--room", "sweep", "--to", "kyle/other", "--intent", "ASK", "--subject", "pin libfoo",
        "--body", "SECRET-BODY")
    payload = json.dumps({"session_id": "cce00faa1234", "transcript_path": "",
                          "cwd": "/tmp", "hook_event_name": "UserPromptSubmit"})
    r = subprocess.run([sys.executable, str(SCRIPTS / "hook.py")],
                       input=payload, text=True, env=env, capture_output=True)
    assert r.returncode == 0
    assert "📎 [room sweep]" in r.stdout and "pin libfoo" in r.stdout
    assert "SECRET-BODY" not in r.stdout

def run_hook(env, sid, event):
    payload = json.dumps({"session_id": sid, "transcript_path": "", "cwd": "/tmp", "hook_event_name": event})
    return subprocess.run([sys.executable, str(SCRIPTS / "hook.py")],
                          input=payload, text=True, env=env, capture_output=True)

def _cli(env, *args, input=""):
    return subprocess.run([sys.executable, "-m", "bridge_core.cli", *args],
                          input=input, text=True, env=env, check=True, capture_output=True)

def test_stop_does_not_consume_unread_messages(tmp_path):
    env = dict(os.environ, BRIDGE_BUS=str(tmp_path / "bus"), PYTHONPATH=str(SCRIPTS))
    me = f"{getpass.getuser()}/s-cce00faa"
    _cli(env, "send", "--to", me, "--thread", "t", "--intent", "ASK", "--subject", "ping", input="hello")
    r_stop = run_hook(env, "cce00faa1234", "Stop")
    assert r_stop.returncode == 0 and r_stop.stdout == "" and r_stop.stderr == ""
    r_prompt = run_hook(env, "cce00faa1234", "UserPromptSubmit")
    assert "ping" in r_prompt.stdout  # Stop left the cursor alone

def test_stop_fires_turn_end_wake_once(tmp_path):
    env = dict(os.environ, BRIDGE_BUS=str(tmp_path / "bus"), PYTHONPATH=str(SCRIPTS))
    me = f"{getpass.getuser()}/s-cce00faa"
    sub = f"{getpass.getuser()}/s-aaaa1111"
    sub_env = dict(env, BRIDGE_SESSION_ID="aaaa1111bbbb")
    _cli(sub_env, "send", "--to", me, "--thread", "t", "--intent", "FYI", "--subject", "hi", input="x")
    _cli(sub_env, "wake-on", me, "--on", "turn-end")
    r1 = run_hook(env, "cce00faa1234", "Stop")
    run_hook(env, "cce00faa1234", "Stop")
    assert r1.returncode == 0 and r1.stdout == "" and r1.stderr == ""
    from bridge_core import schema
    msgs = [schema.parse(f.read_text()) for f in (tmp_path / "bus" / "messages").glob("*.md")]
    notices = [m for m in msgs if m.get("wake")]
    assert len(notices) == 1 and notices[0]["to"] == [sub]
    assert notices[0]["subject"] == f"[wake] {me} finished a turn"
    assert not list((tmp_path / "bus" / "sessions").glob("*.pid"))

def test_stop_does_not_rewrite_bridge_root(tmp_path):
    env = dict(os.environ, BRIDGE_BUS=str(tmp_path / "bus"), PYTHONPATH=str(SCRIPTS))
    root = tmp_path / "bus" / ".bridge-root"
    assert run_hook(env, "cce00faa1234", "UserPromptSubmit").returncode == 0
    assert root.read_text().endswith("scripts")
    root.write_text("/elsewhere")
    assert run_hook(env, "cce00faa1234", "Stop").returncode == 0
    assert root.read_text() == "/elsewhere"  # Stop runs every turn end, so it leaves the root alone
    assert run_hook(env, "cce00faa1234", "UserPromptSubmit").returncode == 0
    assert root.read_text().endswith("scripts")
