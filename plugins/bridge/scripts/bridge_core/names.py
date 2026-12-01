from __future__ import annotations   # "str | None" hints need this before Python 3.10
import getpass, glob, json, os
from pathlib import Path

def namespace() -> str:
    return getpass.getuser()

def find_transcript(session_id: str, projects_root=None) -> str | None:
    """Locate a session transcript by id: <projects_root>/*/<session_id>.jsonl.
    Defaults projects_root to ~/.claude/projects. Returns the path string or None."""
    if not session_id or session_id == "unknown":
        return None
    root = Path(projects_root) if projects_root else Path.home() / ".claude" / "projects"
    matches = sorted(glob.glob(str(root / "*" / f"{session_id}.jsonl")))
    return matches[0] if matches else None

# transcript path -> [inode, size seen, offset after the last complete line, title].
# The watcher resolves the name every few seconds, and transcripts reach hundreds of MB, so
# each call must cost a stat() when nothing changed and only the appended bytes otherwise.
_TITLE_CACHE: dict = {}

def _latest_title(transcript_path: str) -> str | None:
    try:
        st = os.stat(transcript_path)
    except OSError:
        return None
    entry = _TITLE_CACHE.get(transcript_path)
    if entry is None or entry[0] != st.st_ino or st.st_size < entry[1]:
        entry = [st.st_ino, 0, 0, None]   # new, replaced or truncated file: scan from the start
        _TITLE_CACHE[transcript_path] = entry
    if st.st_size == entry[1]:
        return entry[3]
    try:
        with open(transcript_path, "rb") as f:
            f.seek(entry[2])
            for line in f:
                complete = line.endswith(b"\n")
                if complete:
                    entry[2] += len(line)
                if b"customTitle" not in line:      # cheap prefilter — skip JSON parse
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue                          # incomplete line: retried once finished
                if isinstance(obj, dict) and obj.get("type") == "custom-title" and obj.get("customTitle"):
                    entry[3] = obj["customTitle"]
        entry[1] = st.st_size
    except OSError:
        pass
    return entry[3]

def resolve_name(transcript_path: str | None, session_id: str) -> str:
    title = _latest_title(transcript_path) if transcript_path else None
    return title if title else f"s-{session_id[:8]}"

def identity(transcript_path: str | None, session_id: str) -> str:
    return f"{namespace()}/{resolve_name(transcript_path, session_id)}"
