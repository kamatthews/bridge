import bridge_core.present as present

def test_delivery_states_the_rule_and_drops_acknowledge():
    m = dict(id="1"*27, from_="k/b", to=["k/a"], intent="FYI", subject="s", body="hello", thread="t")
    lines = present.delivery("k/a", [m], [])
    assert present.RULE in lines[0] and "acknowledge" not in "\n".join(lines)
    assert f"===== {'1'*27} from k/b (FYI): s =====" in lines and "hello" in lines

def test_delivery_empty_is_empty():
    assert present.delivery("k/a", [], []) == []

def test_bystander_lines_are_distinct_and_carry_no_body():
    b = dict(id="2"*27, from_="k/coord", to=["k/ad3"], intent="ASK", subject="pin libfoo", body="SECRET-BODY",
             thread="sweep", room="sweep")
    lines = present.delivery("k/a", [], [b])
    text = "\n".join(lines)
    assert f"📎 [room sweep] {'2'*27} k/coord → k/ad3 (ASK): pin libfoo" in lines
    assert "no action for you" in text and "(bodies: /bridge-thread sweep)" in lines
    assert "SECRET-BODY" not in text and "📬" not in text and "=====" not in text

def test_addressed_room_post_header_names_the_room_and_footers_are_per_slug():
    a = dict(id="1"*27, from_="k/coord", to=["k/a"], intent="ASK", subject="s", body="B", thread="sweep", room="sweep")
    b1 = dict(id="2"*27, from_="k/c", to=["k/d"], intent="FYI", subject="x", body="", thread="r2", room="r2")
    b2 = dict(id="3"*27, from_="k/c", to=["k/d", "k/e"], intent="FYI", subject="y", body="", thread="sweep", room="sweep")
    b3 = dict(id="4"*27, from_="k/c", to=["k/d"], intent="FYI", subject="z", body="", thread="r2", room="r2")
    lines = present.delivery("k/a", [a], [b1, b2, b3])
    assert f"===== {'1'*27} from k/coord in room sweep (ASK): s =====" in lines
    assert f"📎 [room sweep] {'3'*27} k/c → k/d, k/e (FYI): y" in lines
    footers = [l for l in lines if l.startswith("(bodies:")]
    assert footers == ["(bodies: /bridge-thread r2)", "(bodies: /bridge-thread sweep)"]
    assert any(l.startswith("📬") for l in lines)

def test_ask_delivery_carries_reply_hint():
    m = dict(id="1"*27, from_="k/b", to=["k/a"], intent="ASK", subject="s", body="x", thread="t")
    lines = present.delivery("k/a", [m], [])
    assert f"(answer with /bridge-reply --id {'1'*27}, intent DONE)" in lines
    assert "--re" not in "\n".join(lines)

def test_fyi_and_bystander_carry_no_reply_hint():
    f = dict(id="1"*27, from_="k/b", to=["k/a"], intent="FYI", subject="s", body="x", thread="t")
    b = dict(id="2"*27, from_="k/c", to=["k/d"], intent="ASK", subject="s", body="", thread="r", room="r")
    assert "answer with" not in "\n".join(present.delivery("k/a", [f], [b]))
