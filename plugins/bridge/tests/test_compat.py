import os, subprocess, sys
import pytest
from bridge_core import compat, schema, watch


def test_pid_alive_true_for_this_process():
    assert compat.pid_alive(os.getpid()) is True


def test_pid_alive_false_for_an_exited_process():
    child = subprocess.Popen([sys.executable, "-c", ""])
    child.wait()
    assert compat.pid_alive(child.pid) is False


def test_pid_alive_does_not_end_the_process():
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        assert compat.pid_alive(child.pid) is True
        assert child.poll() is None
    finally:
        child.kill()
        child.wait()


def test_owner_gone_when_claude_pid_has_exited(monkeypatch):
    child = subprocess.Popen([sys.executable, "-c", ""])
    child.wait()
    monkeypatch.setenv("CLAUDE_PID", str(child.pid))
    assert watch.owner_gone(os.getppid()) is True


def test_owner_stays_when_liveness_is_unknown(monkeypatch):
    monkeypatch.setenv("CLAUDE_PID", "1234")
    monkeypatch.setattr(compat, "pid_alive", lambda pid: None)
    assert watch.owner_gone(os.getppid()) is False


def test_lock_exclusive_blocks_a_second_holder(tmp_path):
    lock = tmp_path / "x.lock"
    script = (
        "import sys, time; sys.path.insert(0, sys.argv[2])\n"
        "from bridge_core import compat\n"
        "f = open(sys.argv[1], 'w'); compat.lock_exclusive(f)\n"
        "print('held', flush=True); time.sleep(0.6)\n"
    )
    scripts = os.path.join(os.path.dirname(__file__), "..", "scripts")
    holder = subprocess.Popen([sys.executable, "-c", script, str(lock), scripts], stdout=subprocess.PIPE, text=True)
    assert holder.stdout.readline().strip() == "held"
    with open(lock, "w") as f:
        compat.lock_exclusive(f)          # returns only after the holder exits
        assert holder.wait(timeout=5) == 0


def test_replace_retries_while_windows_refuses(monkeypatch, tmp_path):
    src, dst = tmp_path / "a", tmp_path / "b"
    src.write_text("new"); dst.write_text("old")
    real, calls = os.replace, []
    def flaky(s, d):
        calls.append(1)
        if len(calls) < 3:
            raise PermissionError("in use")
        real(s, d)
    monkeypatch.setattr(compat, "WINDOWS", True)
    monkeypatch.setattr(os, "replace", flaky)
    compat.replace(src, dst)
    assert dst.read_text() == "new" and len(calls) == 3


def test_unlink_retries_while_windows_refuses(monkeypatch, tmp_path):
    target = tmp_path / "a"
    target.write_text("x")
    real, calls = type(target).unlink, []
    def flaky(self, *a, **k):
        calls.append(1)
        if len(calls) < 2:
            raise PermissionError("in use")
        real(self, *a, **k)
    monkeypatch.setattr(compat, "WINDOWS", True)
    monkeypatch.setattr(type(target), "unlink", flaky)
    compat.unlink(target)
    assert not target.exists()


def test_unlink_reports_a_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        compat.unlink(tmp_path / "gone")


@pytest.mark.parametrize("name", ['kyle/fix: thing', 'a\\b', 'what?*', '<x>|"y"', "tab\there"])
def test_message_filename_has_no_character_windows_forbids(name):
    fn = schema.filename({"id": "1", "from_": name, "to": ["kyle/other"]})
    assert not set(fn) & set('<>:"/\\|?*\t')


def test_message_file_is_utf8_whatever_the_locale(tmp_path, monkeypatch):
    monkeypatch.setenv("BRIDGE_BUS", str(tmp_path))
    from bridge_core import store
    msg = store.send("kyle/a", ["kyle/b"], "t", "café 📬", "FYI", "naïve body")
    path = tmp_path / "messages" / schema.filename(msg)
    raw = path.read_bytes()
    assert "café 📬".encode("utf-8") in raw and b"\r\n" not in raw


def test_hook_launcher_runs_the_hook(tmp_path):
    import json
    plugin = os.path.join(os.path.dirname(__file__), "..")
    hooks = json.loads(open(os.path.join(plugin, "hooks", "hooks.json")).read())
    command = hooks["hooks"]["SessionStart"][0]["hooks"][0]["command"].replace("${CLAUDE_PLUGIN_ROOT}", plugin)
    env = dict(os.environ, BRIDGE_BUS=str(tmp_path / "bus"))
    env.pop("PYTHONPATH", None)          # the launcher must supply the path itself
    payload = json.dumps({"session_id": "abc12345", "hook_event_name": "SessionStart", "cwd": str(tmp_path)})
    r = subprocess.run(["bash", "-c", command], input=payload, text=True, env=env, capture_output=True)
    assert r.returncode == 0 and "You are registered as" in r.stdout, r.stderr
    root = (tmp_path / "bus" / ".bridge-root").read_text()
    assert "\\" not in root and os.path.isfile(os.path.join(root, "bridge"))
