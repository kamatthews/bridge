import getpass
from pathlib import Path
import bridge_core.names as names

FIX = Path(__file__).parent / "fixtures" / "transcript.jsonl"

def test_resolve_uses_last_custom_title():
    assert names.resolve_name(str(FIX), "cce00faa1234") == "bc-bridge"

def test_resolve_fallback_when_no_transcript():
    assert names.resolve_name(None, "cce00faa1234") == "s-cce00faa"

def test_resolve_fallback_when_no_title(tmp_path):
    p = tmp_path / "t.jsonl"
    p.write_text('{"type":"user","content":"hi"}\n')
    assert names.resolve_name(str(p), "abcd1234 effff") .startswith("s-abcd1234")

def test_identity_namespaced():
    assert names.identity(str(FIX), "cce00faa1234") == f"{getpass.getuser()}/bc-bridge"

def test_find_transcript_by_id(tmp_path):
    proj = tmp_path / "proj-a"; proj.mkdir()
    (proj / "abc123.jsonl").write_text('{"type":"custom-title","customTitle":"x"}\n')
    found = names.find_transcript("abc123", projects_root=str(tmp_path))
    assert found and found.endswith("abc123.jsonl")

def test_find_transcript_missing_returns_none(tmp_path):
    assert names.find_transcript("nope", projects_root=str(tmp_path)) is None
    assert names.find_transcript("unknown", projects_root=str(tmp_path)) is None

def test_resolve_name_skips_non_title_lines(tmp_path):
    p = tmp_path / "t.jsonl"
    p.write_text('garbage not json\n{"type":"user"}\n{"type":"custom-title","customTitle":"real"}\n')
    assert names.resolve_name(str(p), "abcd1234") == "real"

def _title(t):
    return '{"type":"custom-title","customTitle":"%s"}\n' % t

def _count_bytes_read(monkeypatch):
    """Total bytes names.py pulls from transcript files via open()."""
    import builtins
    total = {"n": 0}
    real_open = builtins.open
    class Counting:
        def __init__(self, f): self._f = f
        def __enter__(self): self._f.__enter__(); return self
        def __exit__(self, *a): return self._f.__exit__(*a)
        def __iter__(self):
            for line in self._f:
                total["n"] += len(line); yield line
        def read(self, *a):
            d = self._f.read(*a); total["n"] += len(d); return d
        def seek(self, *a): return self._f.seek(*a)
        def tell(self): return self._f.tell()
    monkeypatch.setattr(builtins, "open", lambda *a, **k: Counting(real_open(*a, **k)) if "b" in (a[1] if len(a) > 1 else k.get("mode", "")) else real_open(*a, **k))
    return total

def test_unchanged_transcript_is_not_reread(tmp_path, monkeypatch):
    names._TITLE_CACHE.clear()
    p = tmp_path / "t.jsonl"
    p.write_text('{"type":"user","content":"' + "x" * 50000 + '"}\n' + _title("alpha"))
    assert names.resolve_name(str(p), "abcd1234") == "alpha"
    total = _count_bytes_read(monkeypatch)
    for _ in range(5):
        assert names.resolve_name(str(p), "abcd1234") == "alpha"
    assert total["n"] == 0

def test_appended_title_reads_only_the_new_tail(tmp_path, monkeypatch):
    names._TITLE_CACHE.clear()
    p = tmp_path / "t.jsonl"
    p.write_text('{"type":"user","content":"' + "x" * 50000 + '"}\n' + _title("alpha"))
    assert names.resolve_name(str(p), "abcd1234") == "alpha"
    with open(p, "a") as f:
        f.write(_title("beta"))
    total = _count_bytes_read(monkeypatch)
    assert names.resolve_name(str(p), "abcd1234") == "beta"
    assert 0 < total["n"] < 200      # the 50 KB prefix is not re-read

def test_appended_non_title_lines_keep_cached_title(tmp_path):
    names._TITLE_CACHE.clear()
    p = tmp_path / "t.jsonl"
    p.write_text(_title("alpha"))
    assert names.resolve_name(str(p), "abcd1234") == "alpha"
    with open(p, "a") as f:
        f.write('{"type":"user","content":"more"}\n')
    assert names.resolve_name(str(p), "abcd1234") == "alpha"

def test_partial_trailing_line_is_picked_up_once_complete(tmp_path):
    names._TITLE_CACHE.clear()
    p = tmp_path / "t.jsonl"
    p.write_text(_title("alpha"))
    assert names.resolve_name(str(p), "abcd1234") == "alpha"
    full = _title("beta")
    with open(p, "a") as f:
        f.write(full[:20])                       # writer is mid-line
    assert names.resolve_name(str(p), "abcd1234") == "alpha"
    with open(p, "a") as f:
        f.write(full[20:])
    assert names.resolve_name(str(p), "abcd1234") == "beta"

def test_truncated_or_replaced_transcript_is_rescanned(tmp_path):
    names._TITLE_CACHE.clear()
    p = tmp_path / "t.jsonl"
    p.write_text('{"type":"user","content":"' + "x" * 500 + '"}\n' + _title("alpha"))
    assert names.resolve_name(str(p), "abcd1234") == "alpha"
    p.write_text(_title("gamma"))                # shorter than the cached offset
    assert names.resolve_name(str(p), "abcd1234") == "gamma"

def test_cache_is_per_transcript_path(tmp_path):
    names._TITLE_CACHE.clear()
    a = tmp_path / "a.jsonl"; a.write_text(_title("one"))
    b = tmp_path / "b.jsonl"; b.write_text(_title("two"))
    assert names.resolve_name(str(a), "s1") == "one"
    assert names.resolve_name(str(b), "s2") == "two"
    assert names.resolve_name(str(a), "s1") == "one"
