"""Validate the plugin and marketplace manifests against Claude Code's expected
shape. These caught nothing when they only had to *parse* — the author-as-string
bug reached install time. Assert the structural contract instead."""
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PLUGIN = REPO / "plugins" / "bridge" / ".claude-plugin" / "plugin.json"
MARKET = REPO / ".claude-plugin" / "marketplace.json"


def test_plugin_manifest_shape():
    d = json.loads(PLUGIN.read_text(encoding="utf-8"))
    assert d["name"] == "bridge"
    assert isinstance(d["version"], str) and d["version"]
    assert isinstance(d["description"], str) and d["description"]
    # author/owner must be OBJECTS, not strings (the install-time bug)
    assert isinstance(d["author"], dict), "author must be an object {name: ...}"
    assert isinstance(d["author"].get("name"), str) and d["author"]["name"]
    # hooks/hooks.json is auto-loaded from the standard path; the manifest must
    # NOT also reference it, or Claude Code errors with a duplicate-hooks load.
    assert "hooks" not in d, "manifest must not declare hooks (auto-loaded from standard path)"
    base = PLUGIN.parent.parent  # plugins/bridge
    assert (base / "hooks" / "hooks.json").is_file()  # standard path still present on disk
    # commands/skills path refs are strings pointing at real dirs
    assert (base / d["commands"]).is_dir()
    assert (base / d["skills"]).is_dir()


def test_marketplace_manifest_shape():
    d = json.loads(MARKET.read_text(encoding="utf-8"))
    assert isinstance(d["name"], str) and d["name"]
    assert isinstance(d["owner"], dict) and isinstance(d["owner"].get("name"), str)
    assert isinstance(d["plugins"], list) and d["plugins"]
    for p in d["plugins"]:
        assert isinstance(p["name"], str) and p["name"]
        assert isinstance(p["source"], str) and p["source"].startswith("./")
        assert (REPO / p["source"]).is_dir()


def test_plugin_version_matches_nothing_stale():
    # version is a plain semver-ish string; guard against accidental object/number
    d = json.loads(PLUGIN.read_text(encoding="utf-8"))
    parts = d["version"].split(".")
    assert len(parts) == 3 and all(x.isdigit() for x in parts), d["version"]

def test_hooks_register_stop():
    d = json.loads((REPO / "plugins/bridge/hooks/hooks.json").read_text())
    assert set(d["hooks"]) == {"SessionStart", "UserPromptSubmit", "Stop"}
    cmds = {entry["hooks"][0]["command"] for entries in d["hooks"].values() for entry in entries}
    assert len(cmds) == 1

def test_new_commands_exist_and_call_the_launcher():
    for name in ("bridge-room", "bridge-wake", "bridge-open"):
        text = (REPO / "plugins/bridge/commands" / f"{name}.md").read_text()
        assert text.startswith("---") and ".bridge-root" in text

def test_skill_states_the_new_rules():
    text = (REPO / "plugins/bridge/skills/bridge/SKILL.md").read_text()
    assert "Don't reply to an FYI or DONE unless you have something new" in text
    assert "or acknowledge" not in text and "--room" in text and "wake-on" in text
    assert "cannot wake an idle" not in text
    from bridge_core.present import RULE
    assert RULE in text and "--to a,b" in text and "--re" in text
