import importlib, getpass

def test_two_session_exchange(tmp_path, monkeypatch):
    monkeypatch.setenv("BRIDGE_BUS", str(tmp_path / "bus"))
    import bridge_core.config as cfg; importlib.reload(cfg)
    import bridge_core.store as store; importlib.reload(store)
    import bridge_core.registry as reg; importlib.reload(reg)
    u = getpass.getuser()
    a, b = f"{u}/sess-a", f"{u}/sess-b"
    reg.heartbeat(a, "ida", "/x"); reg.heartbeat(b, "idb", "/y")
    assert {d["name"] for d in reg.who()} == {"sess-a", "sess-b"}
    store.send(a, [b], "plan", "kickoff", "ASK", "ASK: ready?")
    got = store.inbox(b, "idb")[0]
    assert len(got) == 1 and got[0]["body"] == "ASK: ready?"
    assert store.inbox(b, "idb")[0] == []          # cursor advanced; message not replayed
    store.send(b, [a], "plan", "re: kickoff", "DONE", "DONE: ready")
    assert store.inbox(a, "ida")[0][0]["intent"] == "DONE"


def test_room_ask_is_answered_and_closes(tmp_path):
    import json, os, subprocess, sys
    from pathlib import Path
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    env = dict(os.environ, BRIDGE_BUS=str(tmp_path / "bus"), PYTHONPATH=str(scripts))
    u = getpass.getuser()
    asker, addressee, bystander = f"{u}/s-aaaa1111", f"{u}/s-bbbb2222", f"{u}/s-cccc3333"

    def cli(sid, *args, input=""):
        e = dict(env, BRIDGE_SESSION_ID=sid)
        return subprocess.run([sys.executable, "-m", "bridge_core.cli", *args],
                              input=input, text=True, env=e, check=True, capture_output=True)

    def hook(sid):
        payload = json.dumps({"session_id": sid, "transcript_path": "", "cwd": "/tmp",
                              "hook_event_name": "UserPromptSubmit"})
        r = subprocess.run([sys.executable, str(scripts / "hook.py")], input=payload, text=True,
                           env=env, capture_output=True)
        assert r.returncode == 0
        return r.stdout

    members = ",".join([asker, addressee, bystander])
    assert "opened room sweep (3 members)" in cli("aaaa1111", "room", "open", "sweep", "--members", members).stdout
    for sid in ("aaaa1111", "bbbb2222", "cccc3333"):
        hook(sid)  # register each session and baseline its cursor
    cli("aaaa1111", "send", "--room", "sweep", "--to", addressee, "--intent", "ASK",
        "--subject", "pin libfoo", "--body", "ASK: pin libfoo to 0.40 in repo x")
    got = hook("bbbb2222")
    assert "ASK: pin libfoo to 0.40 in repo x" in got and "/bridge-reply --id " in got
    other = hook("cccc3333")
    assert "📎 [room sweep]" in other and "pin libfoo" in other
    assert "ASK: pin libfoo to 0.40" not in other
    cli("bbbb2222", "reply", "--intent", "DONE", "--subject", "pinned", "--body", "DONE: pinned")
    assert "(nothing open)" in cli("aaaa1111", "open").stdout
