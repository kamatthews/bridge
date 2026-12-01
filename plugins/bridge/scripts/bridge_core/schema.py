"""Stdlib-only message frontmatter render/parse (no PyYAML)."""
import re

FIELDS = ["id", "v", "from_", "to", "thread", "subject", "ts", "intent", "status"]
OPTIONAL = ["room", "re", "wake"]

def _oneline(val) -> str:
    """Collapse CR/LF to spaces so a header field stays on one line."""
    return str(val).replace("\r", " ").replace("\n", " ")

def render(msg: dict) -> str:
    """Render a message dict to file text (frontmatter + body). Header fields are coerced to a single line (newlines/carriage returns replaced with spaces to prevent frontmatter injection). Body is written as-is and preserves all newlines. Always appends a trailing newline."""
    lines = ["---"]
    for k in FIELDS:
        key = "from" if k == "from_" else k
        val = msg[k]
        if k == "to":
            val = ", ".join(_oneline(v) for v in val)
        else:
            val = _oneline(val)
        lines.append(f"{key}: {val}")
    for k in OPTIONAL:
        if msg.get(k):
            lines.append(f"{k}: {_oneline(msg[k])}")
    lines.append("---")
    lines.append("")
    lines.append(msg["body"])
    return "\n".join(lines) + "\n"

def parse(text: str) -> dict:
    """Parse file text back to a message dict. Body trailing newlines are normalized (stripped); round-trips as parse(render(x)) == x for bodies without significant trailing blank lines."""
    lines = text.split("\n")
    assert lines[0] == "---", "missing frontmatter open"
    end = lines.index("---", 1)
    out = {}
    for line in lines[1:end]:
        key, _, val = line.partition(": ")
        if key == "to":
            out["to"] = [s.strip() for s in val.split(",")]
        elif key == "v":
            out["v"] = int(val)
        elif key == "from":
            out["from_"] = val
        else:
            out[key] = val
    body = "\n".join(lines[end + 1:])
    if body.startswith("\n"):
        body = body[1:]
    out["body"] = body.rstrip("\n")
    return out

def _slug(s: str) -> str:
    # A session title is free text, and Windows refuses these characters in a file name.
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", s)

def filename(msg: dict) -> str:
    """Build the message filename from id + slugged from_/to[0]."""
    return f"{msg['id']}-{_slug(msg['from_'])}-to-{_slug(msg['to'][0])}.md"
