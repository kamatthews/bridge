"""Time-sortable, strictly-monotonic message id generation (stdlib only).

Format: 19-digit nanosecond timestamp + 8 hex random chars (27 chars total).
Lexicographic order == chronological order. A process-local monotonic guard
guarantees that consecutive ids produced by this process strictly increase even
when the system clock does not advance between calls — the inbox cursor relies
on this. (Cross-process ties at the same nanosecond are disambiguated by the
random suffix and are astronomically unlikely.)
"""
import os
import threading
import time

_lock = threading.Lock()
_last = 0


def new_id() -> str:
    global _last
    with _lock:
        ns = time.time_ns()
        if ns <= _last:
            ns = _last + 1
        _last = ns
    return f"{ns:019d}{os.urandom(4).hex()}"
