import re, time
import bridge_core.ids as ids

def test_format():
    i = ids.new_id()
    assert re.fullmatch(r"\d{19}[0-9a-f]{8}", i), i

def test_uniqueness():
    assert len({ids.new_id() for _ in range(1000)}) == 1000

def test_sorts_chronologically():
    a = ids.new_id(); time.sleep(0.002); b = ids.new_id()
    assert a < b

def test_monotonic_without_sleep():
    seq = [ids.new_id() for _ in range(2000)]
    assert seq == sorted(seq)          # strictly increasing in creation order
    assert len(set(seq)) == 2000       # all unique
