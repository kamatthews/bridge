"""The few operating-system calls that differ between Linux/macOS and Windows."""
import os, sys, time

WINDOWS = os.name == "nt"

if WINDOWS:
    import ctypes, msvcrt
else:
    import fcntl


def lock_exclusive(f) -> None:
    """Block until this process holds the lock on an open file; closing the file releases it."""
    if not WINDOWS:
        fcntl.flock(f, fcntl.LOCK_EX)
        return
    while True:
        try:
            # Windows locks a byte range, and gives up after ten seconds instead of waiting.
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
            return
        except OSError:
            continue


def pid_alive(pid: int):
    """True if the process exists, False if it is gone, None when that cannot be told."""
    if WINDOWS:
        return _pid_alive_windows(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except (PermissionError, OverflowError):
        return None
    return True


def _pid_alive_windows(pid: int):
    # os.kill(pid, 0) is not a harmless probe on Windows: it ends the process.
    query_limited_information, still_active, invalid_parameter = 0x1000, 259, 87
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.OpenProcess.argtypes = (ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32)
    kernel32.GetExitCodeProcess.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32))
    kernel32.CloseHandle.argtypes = (ctypes.c_void_p,)
    try:
        handle = kernel32.OpenProcess(query_limited_information, 0, pid)
    except (ctypes.ArgumentError, OverflowError):
        return None
    if not handle:
        return False if ctypes.get_last_error() == invalid_parameter else None
    try:
        code = ctypes.c_uint32()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return None
        return code.value == still_active
    finally:
        kernel32.CloseHandle(handle)


def replace(src, dst) -> None:
    """os.replace that waits out Windows refusing to replace a file another process has open."""
    if not WINDOWS:
        os.replace(src, dst)
        return
    for attempt in range(40):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == 39:
                raise
            time.sleep(0.025)


def unlink(path) -> None:
    """Path.unlink that waits out Windows refusing to delete a file another process has open."""
    if not WINDOWS:
        path.unlink()
        return
    for attempt in range(40):
        try:
            path.unlink()
            return
        except PermissionError:
            if attempt == 39:
                raise
            time.sleep(0.025)


def utf8_stdio() -> None:
    """Windows consoles default to a legacy code page that cannot print the mailbox emoji."""
    if not WINDOWS:
        return
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass   # replaced by a test harness or already closed
