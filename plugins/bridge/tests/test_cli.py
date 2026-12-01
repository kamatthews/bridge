import importlib, io, getpass
from pathlib import Path

def _cli(tmp_path, monkeypatch):
    monkeypatch.setenv("BRIDGE_BUS", str(tmp_path / "bus"))
    monkeypatch.setenv("BRIDGE_SESSION_ID", "cce00faa1234")
    monkeypatch.delenv("BRIDGE_TRANSCRIPT", raising=False)
    for m in ("config", "query", "rooms", "store", "registry", "names", "cli"):
        importlib.reload(importlib.import_module(f"bridge_core.{m}"))
    import bridge_core.cli as cli; importlib.reload(cli)
    return cli

def test_whoami(tmp_path, monkeypatch, capsys):
    import getpass
    cli = _cli(tmp_path, monkeypatch)
    rc = cli.main(["whoami"])
    assert rc == 0
    assert capsys.readouterr().out.strip() == f"{getpass.getuser()}/s-cce00faa"

def test_whoami_falls_back_to_claude_code_session_id(tmp_path, monkeypatch, capsys):
    import getpass, importlib
    FIX = str(Path(__file__).parent / "fixtures" / "transcript.jsonl")
    monkeypatch.setenv("BRIDGE_BUS", str(tmp_path / "bus"))
    monkeypatch.delenv("BRIDGE_SESSION_ID", raising=False)
    monkeypatch.delenv("BRIDGE_TRANSCRIPT", raising=False)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "cce00faa1234")
    for m in ("config", "store", "registry", "names", "cli"):
        importlib.reload(importlib.import_module(f"bridge_core.{m}"))
    import bridge_core.cli as cli; importlib.reload(cli)
    import bridge_core.names as names_mod
    monkeypatch.setattr(names_mod, "find_transcript", lambda sid, **kw: FIX)
    importlib.reload(cli)
    rc = cli.main(["whoami"])
    assert rc == 0
    assert capsys.readouterr().out.strip() == f"{getpass.getuser()}/bc-bridge"

def test_send_then_inbox(tmp_path, monkeypatch, capsys):
    import getpass
    cli = _cli(tmp_path, monkeypatch)
    me = f"{getpass.getuser()}/s-cce00faa"
    monkeypatch.setattr("sys.stdin", io.StringIO("hello body"))
    assert cli.main(["send", "--to", me, "--thread", "t", "--intent", "FYI", "--subject", "hi"]) == 0
    capsys.readouterr()
    assert cli.main(["inbox"]) == 0
    out = capsys.readouterr().out
    assert "hello body" in out and "hi" in out

def test_send_resolves_bare_recipient_to_namespace(tmp_path, monkeypatch, capsys):
    import getpass, importlib
    cli = _cli(tmp_path, monkeypatch)
    monkeypatch.setattr("sys.stdin", io.StringIO("hi there"))
    # address by a BARE name (no namespace) — must resolve to <user>/<name>
    assert cli.main(["send", "--to", "bc-bridge", "--thread", "t", "--intent", "FYI", "--subject", "s"]) == 0
    capsys.readouterr()
    store = importlib.import_module("bridge_core.store")
    got = store.inbox(f"{getpass.getuser()}/bc-bridge", "cce00faa1234")[0]
    assert [m["subject"] for m in got] == ["s"]  # delivered to the namespaced inbox

def test_register_subcommand_removed(tmp_path, monkeypatch):
    cli = _cli(tmp_path, monkeypatch)
    import pytest
    with pytest.raises(SystemExit):        # argparse rejects unknown subcommand
        cli.main(["register"])

def test_inbox_uses_session_keyed_cursor(tmp_path, monkeypatch, capsys):
    import getpass
    cli = _cli(tmp_path, monkeypatch)      # BRIDGE_SESSION_ID = cce00faa1234
    me = f"{getpass.getuser()}/s-cce00faa"
    monkeypatch.setattr("sys.stdin", io.StringIO("hello body"))
    assert cli.main(["send", "--to", me, "--thread", "t", "--intent", "FYI", "--subject", "hi"]) == 0
    capsys.readouterr()
    assert cli.main(["inbox"]) == 0
    assert "hello body" in capsys.readouterr().out
    # the cursor file is named by the session id, proving session-keying
    import bridge_core.config as cfg
    assert (cfg.sessions_dir() / "cce00faa1234.cursor").exists()

def test_thread_shows_conversation_with_seen_state(tmp_path, monkeypatch, capsys):
    import io
    cli = _cli(tmp_path, monkeypatch)              # I am <user>/s-cce00faa
    monkeypatch.setattr("sys.stdin", io.StringIO("body-one"))
    cli.main(["send", "--to", "peer", "--thread", "campaign", "--intent", "ASK", "--subject", "hello"])
    capsys.readouterr()
    assert cli.main(["thread", "campaign"]) == 0
    out = capsys.readouterr().out
    assert "hello" in out and "body-one" in out
    assert "not yet seen" in out                    # peer has no cursor past this id
    assert "done" not in out.lower()                # seen-state is never labeled "done"

def test_history_finds_by_substring(tmp_path, monkeypatch, capsys):
    import io
    cli = _cli(tmp_path, monkeypatch)
    monkeypatch.setattr("sys.stdin", io.StringIO("the PPK2 sample rate is fixed"))
    cli.main(["send", "--to", "peer", "--thread", "t", "--intent", "FYI", "--subject", "power"])
    capsys.readouterr()
    assert cli.main(["history", "ppk2"]) == 0
    assert "power" in capsys.readouterr().out

def test_sent_lists_outbound_with_seen_split(tmp_path, monkeypatch, capsys):
    import io
    cli = _cli(tmp_path, monkeypatch)
    monkeypatch.setattr("sys.stdin", io.StringIO("x"))
    cli.main(["send", "--to", "peer", "--thread", "t", "--intent", "ASK", "--subject", "did-you-see"])
    capsys.readouterr()
    assert cli.main(["sent"]) == 0
    out = capsys.readouterr().out
    assert "did-you-see" in out
    assert "seen by: none" in out            # nobody has read it
    import getpass
    assert f"{getpass.getuser()}/peer" in out # the recipient is listed (on the unseen side)
    assert "done" not in out.lower()

def test_reply_inherits_thread_and_recipient(tmp_path, monkeypatch, capsys):
    import getpass, io, importlib
    cli = _cli(tmp_path, monkeypatch)
    me = f"{getpass.getuser()}/s-cce00faa"
    store = importlib.import_module("bridge_core.store")
    store.send("kyle/peer", [me], "orig-thread", "ping", "ASK", "you there?")
    monkeypatch.setattr("sys.stdin", io.StringIO("yes I am"))
    assert cli.main(["reply", "--intent", "FYI", "--subject", "re: ping"]) == 0
    out = capsys.readouterr().out
    assert "orig-thread" in out and "kyle/peer" in out       # inherited target reported
    got = store.inbox("kyle/peer", "sid-peer")[0]
    assert [m["thread"] for m in got] == ["orig-thread"]

def test_reply_friendly_when_no_inbound(tmp_path, monkeypatch, capsys):
    import io
    cli = _cli(tmp_path, monkeypatch)
    monkeypatch.setattr("sys.stdin", io.StringIO("body"))
    assert cli.main(["reply", "--intent", "FYI", "--subject", "s"]) == 2   # no traceback
    assert "no message to reply to" in capsys.readouterr().out

def test_send_body_flag_supplies_body_without_stdin(tmp_path, monkeypatch, capsys):
    import getpass, importlib, io
    cli = _cli(tmp_path, monkeypatch)
    me = f"{getpass.getuser()}/s-cce00faa"
    # stdin is empty on purpose — the --body flag must be the source, not stdin
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert cli.main(["send", "--to", me, "--thread", "t", "--intent", "FYI",
                     "--subject", "hi", "--body", "FYI: flag body wins"]) == 0
    store = importlib.import_module("bridge_core.store")
    got = store.inbox(me, "cce00faa1234")[0]
    assert [m["body"] for m in got] == ["FYI: flag body wins"]

def test_send_body_flag_takes_precedence_over_stdin(tmp_path, monkeypatch, capsys):
    import getpass, importlib, io
    cli = _cli(tmp_path, monkeypatch)
    me = f"{getpass.getuser()}/s-cce00faa"
    monkeypatch.setattr("sys.stdin", io.StringIO("stdin body should be ignored"))
    assert cli.main(["send", "--to", me, "--thread", "t", "--intent", "FYI",
                     "--subject", "hi", "--body", "flag body"]) == 0
    store = importlib.import_module("bridge_core.store")
    got = store.inbox(me, "cce00faa1234")[0]
    assert [m["body"] for m in got] == ["flag body"]

def test_send_rejects_empty_body(tmp_path, monkeypatch, capsys):
    import getpass, importlib, io
    cli = _cli(tmp_path, monkeypatch)
    me = f"{getpass.getuser()}/s-cce00faa"
    monkeypatch.setattr("sys.stdin", io.StringIO("   \n  "))   # whitespace-only stdin, no --body
    rc = cli.main(["send", "--to", me, "--thread", "t", "--intent", "FYI", "--subject", "hi"])
    assert rc != 0                                              # loud failure, not silent subject-only
    assert "empty body" in capsys.readouterr().out.lower()
    store = importlib.import_module("bridge_core.store")
    assert store.inbox(me, "cce00faa1234")[0] == []               # nothing was delivered

def test_reply_body_flag_supplies_body(tmp_path, monkeypatch, capsys):
    import getpass, importlib
    cli = _cli(tmp_path, monkeypatch)
    me = f"{getpass.getuser()}/s-cce00faa"
    store = importlib.import_module("bridge_core.store")
    store.send("kyle/peer", [me], "orig-thread", "ping", "ASK", "you there?")
    import io; monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert cli.main(["reply", "--intent", "FYI", "--subject", "re: ping",
                     "--body", "FYI: reply via flag"]) == 0
    got = store.inbox("kyle/peer", "sid-peer")[0]
    assert [m["body"] for m in got] == ["FYI: reply via flag"]

def test_reply_rejects_empty_body(tmp_path, monkeypatch, capsys):
    import getpass, importlib, io
    cli = _cli(tmp_path, monkeypatch)
    me = f"{getpass.getuser()}/s-cce00faa"
    store = importlib.import_module("bridge_core.store")
    store.send("kyle/peer", [me], "orig-thread", "ping", "ASK", "you there?")
    monkeypatch.setattr("sys.stdin", io.StringIO(""))          # empty, no --body
    rc = cli.main(["reply", "--intent", "FYI", "--subject", "re: ping"])
    assert rc != 0
    assert "empty body" in capsys.readouterr().out.lower()
    assert store.inbox("kyle/peer", "sid-peer")[0] == []          # no reply delivered

def test_send_prints_nudge_but_still_sends(tmp_path, monkeypatch, capsys):
    import getpass
    cli = _cli(tmp_path, monkeypatch)
    me = f"{getpass.getuser()}/s-cce00faa"
    import bridge_core.store as store
    store.send("k/b", [me], "t", "s", "FYI", "x")
    rc = cli.main(["send", "--to", "k/b", "--thread", "t", "--intent", "FYI", "--subject", "ok", "--body", "ack"])
    out = capsys.readouterr().out
    assert rc == 0 and "sent " in out and "(note: that answered an FYI/DONE" in out

def test_reply_prints_nudge(tmp_path, monkeypatch, capsys):
    import getpass
    cli = _cli(tmp_path, monkeypatch)
    me = f"{getpass.getuser()}/s-cce00faa"
    import bridge_core.store as store
    store.send("k/b", [me], "t", "s", "DONE", "x")
    rc = cli.main(["reply", "--intent", "DONE", "--subject", "ok", "--body", "ack"])
    out = capsys.readouterr().out
    assert rc == 0 and "replied " in out and "(note: that answered an FYI/DONE" in out

def test_send_no_nudge_for_ask(tmp_path, monkeypatch, capsys):
    import getpass
    cli = _cli(tmp_path, monkeypatch)
    me = f"{getpass.getuser()}/s-cce00faa"
    import bridge_core.store as store
    store.send("k/b", [me], "t", "s", "FYI", "x")
    cli.main(["send", "--to", "k/b", "--thread", "t", "--intent", "ASK", "--subject", "q", "--body", "?"])
    assert "(note:" not in capsys.readouterr().out


NS = getpass.getuser()

def test_room_open_post_and_list(tmp_path, monkeypatch, capsys):
    cli = _cli(tmp_path, monkeypatch)
    from bridge_core import query
    assert cli.main(["room", "open", "sweep", "--members", "b,c", "--topic", "pins"]) == 0
    assert cli.main(["send", "--room", "sweep", "--to", "b", "--intent", "ASK", "--subject", "s", "--body", "x"]) == 0
    out = capsys.readouterr().out
    assert "opened room sweep (3 members)" in out and f"-> {NS}/b (room sweep)" in out
    msg = query.thread_messages("sweep")[0]
    assert msg["to"] == [f"{NS}/b"] and msg["room"] == "sweep"

def test_room_fanout_addresses_every_other_member(tmp_path, monkeypatch, capsys):
    cli = _cli(tmp_path, monkeypatch)
    from bridge_core import query
    cli.main(["room", "open", "sweep", "--members", "b,c"])
    cli.main(["send", "--room", "sweep", "--intent", "ASK", "--subject", "s", "--body", "x"])
    assert set(query.thread_messages("sweep")[0]["to"]) == {f"{NS}/b", f"{NS}/c"}

def test_room_add_leave_list(tmp_path, monkeypatch, capsys):
    cli = _cli(tmp_path, monkeypatch)
    cli.main(["room", "open", "sweep", "--members", "b", "--topic", "pins"])
    capsys.readouterr()
    assert cli.main(["room", "add", "sweep", "c,d"]) == 0
    assert "room sweep: 4 members" in capsys.readouterr().out
    assert cli.main(["room", "list"]) == 0
    out = capsys.readouterr().out
    assert "sweep  (4 members)  pins" in out and f"{NS}/c" in out
    assert cli.main(["room", "leave", "sweep"]) == 0
    assert "left room sweep" in capsys.readouterr().out
    assert cli.main(["room", "list"]) == 0
    assert "(no rooms)" in capsys.readouterr().out

def test_room_errors_exit_2(tmp_path, monkeypatch, capsys):
    cli = _cli(tmp_path, monkeypatch)
    assert cli.main(["room", "add", "nope", "b"]) == 2
    assert 'no room "nope"' in capsys.readouterr().out

def test_send_guards(tmp_path, monkeypatch, capsys):
    cli = _cli(tmp_path, monkeypatch)
    from bridge_core import query
    cli.main(["room", "open", "sweep", "--members", "b"])
    capsys.readouterr()
    base = ["--intent", "FYI", "--subject", "s", "--body", "x"]
    assert cli.main(["send", "--to", "sweep", "--thread", "t"] + base) == 2
    assert "sweep is a room; use --room sweep" in capsys.readouterr().out
    assert cli.main(["send", "--to", "b", "--thread", "sweep"] + base) == 2
    assert "thread sweep is a room; use --room sweep" in capsys.readouterr().out
    assert cli.main(["send", "--to", "b"] + base) == 2
    assert "give exactly one of --thread or --room" in capsys.readouterr().out
    assert cli.main(["send", "--to", "b", "--thread", "t", "--room", "sweep"] + base) == 2
    assert cli.main(["send", "--to", "bridge/wake", "--thread", "t"] + base) == 2
    assert "bridge/wake is reserved" in capsys.readouterr().out
    assert cli.main(["send", "--room", "nope"] + base) == 2
    assert cli.main(["send", "--room", "sweep", "--to", "zzz"] + base) == 2
    assert query.thread_messages("sweep") == [] and query.thread_messages("t") == []


def test_reply_id_answers_that_message_and_errors_exit_2(tmp_path, monkeypatch, capsys):
    import getpass, io, importlib
    cli = _cli(tmp_path, monkeypatch)
    me = f"{getpass.getuser()}/s-cce00faa"
    store = importlib.import_module("bridge_core.store")
    first = store.send("kyle/peer", [me], "t1", "one", "ASK", "a")
    store.send("kyle/other", [me], "t2", "two", "ASK", "b")
    monkeypatch.setattr("sys.stdin", io.StringIO("ans"))
    assert cli.main(["reply", "--id", first["id"], "--subject", "s"]) == 0
    assert "kyle/peer" in capsys.readouterr().out
    monkeypatch.setattr("sys.stdin", io.StringIO("ans"))
    assert cli.main(["reply", "--id", "0" * 27, "--subject", "s"]) == 2
    assert "no message" in capsys.readouterr().out

def test_open_and_close(tmp_path, monkeypatch, capsys):
    import getpass
    cli = _cli(tmp_path, monkeypatch)
    me = f"{getpass.getuser()}/s-cce00faa"
    monkeypatch.setattr("sys.stdin", io.StringIO("body"))
    assert cli.main(["send", "--to", "other", "--thread", "t", "--intent", "ASK", "--subject", "q"]) == 0
    msg_id = capsys.readouterr().out.split()[1]
    assert cli.main(["open"]) == 0
    out = capsys.readouterr().out
    assert "Waiting on others:" in out and "Waiting on me:" not in out and "0/1 answered" in out
    assert msg_id in out and "(t)" in out
    assert cli.main(["close", msg_id, "--note", "n"]) == 0
    assert capsys.readouterr().out.strip() == f"closed {msg_id}"
    assert cli.main(["open"]) == 0
    assert "(nothing open)" in capsys.readouterr().out

def test_close_error_is_one_line_exit_2(tmp_path, monkeypatch, capsys):
    cli = _cli(tmp_path, monkeypatch)
    assert cli.main(["close", "nope"]) == 2
    assert capsys.readouterr().out.strip() == "no message nope"

def test_sent_shows_answered_count_and_closed(tmp_path, monkeypatch, capsys):
    cli = _cli(tmp_path, monkeypatch)
    monkeypatch.setattr("sys.stdin", io.StringIO("body"))
    assert cli.main(["send", "--to", "a,b", "--thread", "t", "--intent", "ASK", "--subject", "q"]) == 0
    msg_id = capsys.readouterr().out.split()[1]
    assert cli.main(["sent"]) == 0
    assert "0/2 answered" in capsys.readouterr().out
    import getpass, importlib
    store = importlib.import_module("bridge_core.store")
    store.send(f"{getpass.getuser()}/a", [f"{getpass.getuser()}/s-cce00faa"], "t", "d", "DONE", "y", re=msg_id)
    assert cli.main(["sent"]) == 0
    assert "1/2 answered" in capsys.readouterr().out
    assert cli.main(["close", msg_id]) == 0
    capsys.readouterr()
    assert cli.main(["sent"]) == 0
    assert "· closed" in capsys.readouterr().out

def test_wake_on_list_cancel(tmp_path, monkeypatch, capsys):
    cli = _cli(tmp_path, monkeypatch)
    import bridge_core.store as store
    store.send(f"{NS}/b", [f"{NS}/c"], "seed", "s", "FYI", "x")
    assert cli.main(["wake", "list"]) == 0
    assert capsys.readouterr().out.strip() == "(no wakes)"
    assert cli.main(["wake-on", "b", "--on", "done", "--thread", "rig", "--note", "start run"]) == 0
    out = capsys.readouterr().out.strip()
    wid = out.split()[1]
    assert out == f"wake {wid} set: tell me when {NS}/b done"
    assert cli.main(["wake-on", "c", "--on", "message", "--repeat"]) == 0
    capsys.readouterr()
    assert cli.main(["wake", "list"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == f"{wid}  {NS}/b done on rig  once  set 0m ago  start run"
    assert lines[1].endswith(f"  {NS}/c message  repeat  set 0m ago  ")
    assert cli.main(["wake", "cancel", wid]) == 0
    assert capsys.readouterr().out.strip() == f"cancelled {wid}"
    assert cli.main(["wake", "cancel", wid]) == 2
    assert capsys.readouterr().out.strip() == f"no wake {wid} of yours"

def test_wake_on_errors_exit_2(tmp_path, monkeypatch, capsys):
    cli = _cli(tmp_path, monkeypatch)
    import bridge_core.store as store
    store.send(f"{NS}/b", [f"{NS}/c"], "seed", "s", "FYI", "x")
    assert cli.main(["wake-on", "b", "--on", "turn-end", "--repeat"]) == 2
    assert capsys.readouterr().out.strip() == "turn-end subscriptions fire once; --repeat is not allowed"
    assert cli.main(["wake-on", "nobody", "--on", "done"]) == 2
    assert capsys.readouterr().out.strip() == f"unknown session {NS}/nobody"
    assert cli.main(["wake-on", "b", "--on", "idle"]) == 2
    assert capsys.readouterr().out.strip() == "event must be turn-end, message or done"

def test_who_shows_asleep_line(tmp_path, monkeypatch, capsys):
    import json
    cli = _cli(tmp_path, monkeypatch)
    import bridge_core.config as cfg, bridge_core.registry as registry
    registry.heartbeat("kyle/sleepy", "s1", "/work/x")
    p = cfg.sessions_dir() / "s1.json"
    d = json.loads(p.read_text()); d["last_seen"] = "2000-01-01T00:00:00Z"
    p.write_text(json.dumps(d))
    (cfg.sessions_dir() / "s1.asleep").write_text(json.dumps(
        {"name": "sleepy", "pid": 1, "since": "2026-11-11T14:02:00Z", "waker": "switcher"}))
    assert cli.main(["who"]) == 0
    assert capsys.readouterr().out.strip() == "kyle/sleepy  (asleep since 2026-11-11T14:02:00Z)  /work/x"

def test_send_refuses_a_to_that_names_no_one(tmp_path, monkeypatch, capsys):
    cli = _cli(tmp_path, monkeypatch)
    from bridge_core import query
    cli.main(["room", "open", "sweep", "--members", "b,c"])
    capsys.readouterr()
    base = ["--intent", "FYI", "--subject", "s", "--body", "x"]
    for to in ("", ",", " , "):
        assert cli.main(["send", "--room", "sweep", "--to", to] + base) == 2
        assert capsys.readouterr().out.strip() == "--to names no one"
        assert cli.main(["send", "--thread", "t", "--to", to] + base) == 2
        assert capsys.readouterr().out.strip() == "--to names no one"
    assert query.thread_messages("sweep") == [] and query.thread_messages("t") == []

def test_room_fanout_post_gets_no_nudge_but_addressed_post_does(tmp_path, monkeypatch, capsys):
    cli = _cli(tmp_path, monkeypatch)
    import bridge_core.store as store
    me = f"{NS}/s-cce00faa"
    cli.main(["room", "open", "sweep", "--members", "b,c"])
    store.send(f"{NS}/b", [me], "sweep", "result", "FYI", "x", room="sweep")
    capsys.readouterr()
    base = ["--intent", "FYI", "--subject", "ruling", "--body", "everyone: use 0.40"]
    assert cli.main(["send", "--room", "sweep"] + base) == 0
    out = capsys.readouterr().out
    assert "sent " in out and "(note:" not in out
    assert cli.main(["send", "--room", "sweep", "--to", "b"] + base) == 0
    assert "(note: that answered an FYI/DONE" in capsys.readouterr().out

def test_nudge_failure_is_silent_and_send_still_succeeds(tmp_path, monkeypatch, capsys):
    cli = _cli(tmp_path, monkeypatch)
    import bridge_core.config as cfg, bridge_core.store as store
    me = f"{NS}/s-cce00faa"
    store.send(f"{NS}/b", [me], "t", "s", "FYI", "x")
    # A stray file that parses but has no id once crashed the nudge after `sent` had printed.
    (cfg.messages_dir() / "9999999999999999999zzzzzzzz-x-to-y.md").write_text(
        f"---\nfrom: {NS}/b\nto: {me}\nthread: t\nintent: FYI\n---\n\nbody\n")
    assert cli.main(["send", "--to", "b", "--thread", "t", "--intent", "FYI", "--subject", "k", "--body", "y"]) == 0
    assert capsys.readouterr().out.startswith("sent ")
    # reply reads the stray file before it sends, so its nudge guard is checked with a failing query.
    (cfg.messages_dir() / "9999999999999999999zzzzzzzz-x-to-y.md").unlink()
    def boom(*a, **k):
        raise RuntimeError("nudge broke")
    monkeypatch.setattr(cli.query, "ack_of_ack", boom)
    assert cli.main(["reply", "--intent", "FYI", "--subject", "k", "--body", "y"]) == 0
    assert capsys.readouterr().out.startswith("replied ")
    assert cli.main(["send", "--to", "b", "--thread", "t", "--intent", "FYI", "--subject", "k", "--body", "y"]) == 0
    assert capsys.readouterr().out.startswith("sent ")

def test_open_skips_asks_with_non_numeric_ids(tmp_path, monkeypatch, capsys):
    cli = _cli(tmp_path, monkeypatch)
    import bridge_core.config as cfg, bridge_core.store as store
    me = f"{NS}/s-cce00faa"
    good = store.send(f"{NS}/b", [me], "t", "real", "ASK", "x")
    bad = dict(good, id="notanumber-at-all-123456789", subject="stray")
    store._write(bad)
    (cfg.messages_dir() / "zzz-no-id.md").write_text(
        f"---\nfrom: {NS}/b\nto: {me}\nthread: t\nsubject: noid\nintent: ASK\n---\n\nbody\n")
    for argv in (["open"], ["open", "--all"]):
        assert cli.main(argv) == 0
        out = capsys.readouterr().out
        assert good["id"] in out and "stray" not in out and "noid" not in out

def test_wake_list_survives_an_id_with_letters_in_its_timestamp(tmp_path, monkeypatch, capsys):
    import json
    cli = _cli(tmp_path, monkeypatch)
    import bridge_core.config as cfg
    cfg.ensure_dirs()
    wid = "abcdef" + "0" * 21
    (cfg.wakes_dir() / f"{wid}.json").write_text(json.dumps(dict(
        id=wid, by=f"{NS}/s-cce00faa", target=f"{NS}/b", event="done", thread=None, once=True, note="")))
    assert cli.main(["wake", "list"]) == 0
    assert wid in capsys.readouterr().out

def test_open_omits_an_empty_section_heading(tmp_path, monkeypatch, capsys):
    cli = _cli(tmp_path, monkeypatch)
    import bridge_core.store as store
    store.send(f"{NS}/b", [f"{NS}/s-cce00faa"], "t", "theirs", "ASK", "x")
    assert cli.main(["open"]) == 0
    out = capsys.readouterr().out
    assert "Waiting on me:" in out and "Waiting on others:" not in out
    assert cli.main(["send", "--to", "c", "--thread", "t", "--intent", "ASK", "--subject", "mine", "--body", "x"]) == 0
    from bridge_core import query
    store.send(f"{NS}/s-cce00faa", [f"{NS}/b"], "t", "done", "DONE", "y", re=query.thread_messages("t")[0]["id"])
    capsys.readouterr()
    assert cli.main(["open"]) == 0
    out = capsys.readouterr().out
    assert "Waiting on others:" in out and "Waiting on me:" not in out

def test_thread_header_carries_the_message_id(tmp_path, monkeypatch, capsys):
    cli = _cli(tmp_path, monkeypatch)
    import bridge_core.store as store
    m = store.send(f"{NS}/b", [f"{NS}/c"], "t", "s", "FYI", "x")
    assert cli.main(["thread", "t"]) == 0
    assert f"] {m['id']} {NS}/b -> {NS}/c · FYI: s" in capsys.readouterr().out

def test_who_shows_sleeper_that_has_no_record(tmp_path, monkeypatch, capsys):
    import json
    cli = _cli(tmp_path, monkeypatch)
    import bridge_core.config as cfg
    monkeypatch.setattr("bridge_core.names.namespace", lambda: "kyle")
    cfg.ensure_dirs()
    (cfg.sessions_dir() / "s9.asleep").write_text(json.dumps(
        {"name": "sleepy", "pid": 0, "since": "2026-11-13T21:49:20Z", "waker": "switcher"}))
    assert cli.main(["who"]) == 0
    assert capsys.readouterr().out.strip() == "kyle/sleepy  (asleep since 2026-11-13T21:49:20Z)"

def test_sent_resolves_a_sleeper_that_has_no_record(tmp_path, monkeypatch):
    import json
    _cli(tmp_path, monkeypatch)
    import bridge_core.config as cfg, bridge_core.query as query
    monkeypatch.setattr("bridge_core.names.namespace", lambda: "kyle")
    cfg.ensure_dirs()
    (cfg.sessions_dir() / "s9.asleep").write_text(json.dumps(
        {"name": "sleepy", "pid": 0, "since": "2026-11-13T21:49:20Z", "waker": "switcher"}))
    (cfg.sessions_dir() / "s9.cursor").write_text("5")
    assert query.read_by({"id": "4", "to": ["kyle/sleepy"]}) == {"kyle/sleepy": True}
    assert "kyle/sleepy" in query.known_names()

def test_sent_prefers_the_record_over_a_marker_of_the_same_name(tmp_path, monkeypatch):
    import json
    _cli(tmp_path, monkeypatch)
    import bridge_core.config as cfg, bridge_core.query as query, bridge_core.registry as registry
    monkeypatch.setattr("bridge_core.names.namespace", lambda: "kyle")
    registry.heartbeat("kyle/sleepy", "s1", "/x")
    (cfg.sessions_dir() / "old-id.asleep").write_text(json.dumps(
        {"name": "sleepy", "pid": 0, "since": "2026-11-13T21:49:20Z", "waker": "switcher"}))
    (cfg.sessions_dir() / "s1.cursor").write_text("5")
    assert query.read_by({"id": "4", "to": ["kyle/sleepy"]}) == {"kyle/sleepy": True}

def _send(cli, to, extra=()):
    return cli.main(["send", "--to", to, "--intent", "ASK", "--subject", "s", "--body", "b", *extra])

def test_send_flags_a_recipient_who_does_not_list(tmp_path, monkeypatch, capsys):
    cli = _cli(tmp_path, monkeypatch)
    assert _send(cli, "typo", ["--thread", "t"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("sent ")
    assert lines[1].startswith(f"(not listed by `who`: {NS}/typo.")
    # One send must not make the name look known to the next one.
    assert _send(cli, "typo", ["--thread", "t"]) == 0
    assert "(not listed by `who`:" in capsys.readouterr().out

def test_send_to_live_or_sleeping_recipient_has_no_flag(tmp_path, monkeypatch, capsys):
    import json
    cli = _cli(tmp_path, monkeypatch)
    import bridge_core.config as cfg, bridge_core.registry as registry
    registry.heartbeat(f"{NS}/live", "sid-live", "/tmp")
    (cfg.sessions_dir() / "s9.asleep").write_text(json.dumps(
        {"name": "sleepy", "pid": 0, "since": "2026-11-13T21:49:20Z", "waker": "switcher"}))
    assert _send(cli, "live,sleepy", ["--thread", "t"]) == 0
    assert "not listed" not in capsys.readouterr().out
    assert _send(cli, "live,gone", ["--thread", "t"]) == 0
    assert f"(not listed by `who`: {NS}/gone." in capsys.readouterr().out

def test_room_post_flags_only_the_recipients_it_names(tmp_path, monkeypatch, capsys):
    cli = _cli(tmp_path, monkeypatch)
    cli.main(["room", "open", "sweep", "--members", "b,c"])
    capsys.readouterr()
    assert cli.main(["send", "--room", "sweep", "--intent", "FYI", "--subject", "s", "--body", "b"]) == 0
    assert "not listed" not in capsys.readouterr().out
    assert _send(cli, "b", ["--room", "sweep"]) == 0
    assert f"(not listed by `who`: {NS}/b." in capsys.readouterr().out

def test_unlisted_check_failure_is_silent_and_send_still_succeeds(tmp_path, monkeypatch, capsys):
    cli = _cli(tmp_path, monkeypatch)
    def boom(*a, **k):
        raise RuntimeError("who broke")
    monkeypatch.setattr(cli.registry, "who", boom)
    assert _send(cli, "b", ["--thread", "t"]) == 0
    assert capsys.readouterr().out.strip().startswith("sent ")
