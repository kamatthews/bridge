"""Run every bridge invocation that commands/*.md tells a session to run, so a doc cannot name a
broken command line. Each invocation gets its own bus, because the templates in one file are
alternatives (leave, then post, would fail on a shared bus)."""
import getpass, os, re, subprocess, sys
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1]
SCRIPTS = PLUGIN / "scripts"
COMMANDS = PLUGIN / "commands"
SID = "cce00faa1234"
NS = getpass.getuser()
ME = f"{NS}/s-cce00faa"

# Sample values for each placeholder; `<id>` is filled per command (see _fill).
SAMPLES = {
    "slug": "sweep", "a,b,c": "a,b,c", "a,b": "d,e", "topic": "pins", "addressee": "a",
    "intent": "ASK", "subject": "sample subject", "body": "ASK: sample body", "recipient": "a",
    "thread": "t", "target": "a", "reminder to myself": "start the run",
    "why it needs no reply": "answered in person",
    # Not turn-end, which refuses the template's optional --repeat.
    "turn-end|message|done": "message",
}
ARGUMENTS = {"bridge-history": "sample", "bridge-thread": "t"}


def _invocations():
    out = []
    for md in sorted(COMMANDS.glob("*.md")):
        text = md.read_text()
        found = [m.group(1) for m in re.finditer(r"^!`(.*)`\s*$", text, re.M)]
        for block in re.findall(r"^```\n(.*?)^```", text, re.M | re.S):
            lines, i = block.splitlines(), 0
            while i < len(lines):
                line = lines[i]
                i += 1
                if ".bridge-root" not in line:
                    continue
                m = re.search(r"<<'(\w+)'", line)
                if m:
                    # Keep the heredoc body and terminator with the command that reads it.
                    end = lines.index(m.group(1), i)
                    line = "\n".join([line, *lines[i:end + 1]])
                    i = end + 1
                found.append(line)
        assert found, f"{md.name} names no bridge invocation"
        # A fence this parser does not recognise must fail loudly, not be skipped.
        assert len(found) == text.count(".bridge-root"), f"{md.name}: an invocation was not collected"
        out += [pytest.param(md.stem, cmd, id=f"{md.stem}-{n}") for n, cmd in enumerate(found)]
    return out


def _cli(env, *args):
    return subprocess.run([sys.executable, "-m", "bridge_core.cli", *args], text=True, env=env,
                          capture_output=True, check=True).stdout


def _bus(tmp_path, cmd):
    bus = tmp_path / "bus"
    env = dict(os.environ, BRIDGE_BUS=str(bus), HOME=str(tmp_path / "home"), PYTHONPATH=str(SCRIPTS),
               BRIDGE_SESSION_ID=SID)
    env.pop("BRIDGE_TRANSCRIPT", None)
    peer = dict(env, BRIDGE_SESSION_ID="aaaa00001111")
    # A message from `a` makes it a known session and gives `reply` something to answer.
    _cli(peer, "send", "--to", ME, "--thread", "t", "--intent", "ASK", "--subject", "q", "--body", "x")
    ids = {"ask": _cli(env, "send", "--to", "a", "--thread", "t", "--intent", "ASK", "--subject", "q",
                       "--body", "x").split()[1]}
    if " room open " not in cmd:
        _cli(env, "room", "open", "sweep", "--members", "a,b")
    if " wake cancel " in cmd:
        ids["wake"] = _cli(env, "wake-on", "a", "--on", "done").split()[1]
    (bus / ".bridge-root").write_text(str(SCRIPTS))
    return env, ids


def _fill(stem, cmd, ids):
    cmd = cmd.replace("$ARGUMENTS", ARGUMENTS.get(stem, ""))
    cmd = re.sub(r"\[(--[^\]]*)\]", r"\1", cmd)  # include every optional flag
    values = dict(SAMPLES, id=ids["wake"] if " wake cancel " in cmd else ids["ask"])
    cmd = re.sub(r"<([^<>\n]+)>", lambda m: values.get(m.group(1), m.group(0)), cmd)
    assert not re.search(r"<[^<>\n]+>", cmd), f"unfilled placeholder in: {cmd}"
    return cmd


@pytest.mark.parametrize("stem,template", _invocations())
def test_command_template_runs(tmp_path, stem, template):
    env, ids = _bus(tmp_path, template)
    cmd = _fill(stem, template, ids)
    r = subprocess.run(["bash", "-c", cmd], text=True, env=env, capture_output=True)
    assert r.returncode == 0, f"{cmd}\n--- stdout\n{r.stdout}--- stderr\n{r.stderr}"
