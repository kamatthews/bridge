import bridge_core.schema as schema

MSG = dict(id="0000000000001abcd123ef", v=1, from_="kyle/bc-bridge",
           to=["kyle/gear-connect", "kyle/gw"], thread="t1",
           subject="hello: world", ts="2026-06-29T17:40:00Z",
           intent="ASK", status="open", body="line1\nline2")

def test_roundtrip():
    out = schema.parse(schema.render(MSG))
    assert out == MSG

def test_filename():
    fn = schema.filename(MSG)
    assert fn == "0000000000001abcd123ef-kyle_bc-bridge-to-kyle_gear-connect.md"

def test_body_with_dashes_preserved():
    m = dict(MSG, body="---\nnot frontmatter\n---")
    assert schema.parse(schema.render(m))["body"] == "---\nnot frontmatter\n---"

def test_render_sanitizes_newlines_in_header():
    m = dict(MSG, subject="line1\nline2: still subject", from_="kyle/a\ninjected: x")
    out = schema.parse(schema.render(m))
    assert out["subject"] == "line1 line2: still subject"   # newline collapsed, not split
    assert out["from_"] == "kyle/a injected: x"             # no injected frontmatter key
    assert out["thread"] == m["thread"] and out["to"] == m["to"]  # other fields intact

def test_render_preserves_multiline_body():
    m = dict(MSG, body="para one\n\npara two\nwith: colon")
    assert schema.parse(schema.render(m))["body"] == "para one\n\npara two\nwith: colon"

def test_optional_headers_round_trip():
    msg = dict(id="1"*27, v=1, from_="k/a", to=["k/b"], thread="t", subject="s", ts="2026-11-11T00:00:00Z",
               intent="ASK", status="open", body="x", room="sweep", re="2"*27, wake="3"*27)
    out = schema.parse(schema.render(msg))
    assert (out["room"], out["re"], out["wake"]) == ("sweep", "2"*27, "3"*27)

def test_absent_optional_headers_are_not_written():
    msg = dict(id="1"*27, v=1, from_="k/a", to=["k/b"], thread="t", subject="s", ts="2026-11-11T00:00:00Z",
               intent="FYI", status="open", body="x")
    text = schema.render(msg)
    assert "room:" not in text and "re:" not in text and "wake:" not in text
    assert "room" not in schema.parse(text)

def test_optional_header_newlines_are_collapsed():
    msg = dict(id="1"*27, v=1, from_="k/a", to=["k/b"], thread="t", subject="s", ts="2026-11-11T00:00:00Z",
               intent="FYI", status="open", body="x", room="a\nfrom: k/evil")
    assert schema.parse(schema.render(msg))["from_"] == "k/a"
