"""Portable stand-ins for flock(1) and timeout(1), which macOS does not ship. Standard library only.

usage: proc.py lock FD SECONDS        take an exclusive lock on the caller's open file descriptor FD, waiting up
                                      to SECONDS; exit 1 if another process still holds it
       proc.py timeout SECONDS CMD... run CMD; after SECONDS, stop it and everything it started, and exit 124

The lock belongs to the open file description, not to this process: it stays held after this exits, for as long
as the caller keeps FD open (as flock(1) with a descriptor number does). The driver opens the lock file on fd 9
and holds it for the whole run.
"""
import fcntl
import os
import signal
import subprocess
import sys
import time


def lock(fd, seconds):
    deadline = time.monotonic() + seconds
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return 0
        except BlockingIOError:
            if time.monotonic() >= deadline:
                return 1
            time.sleep(1)


def timeout(seconds, cmd):
    # Its own process group, so the whole tree (claude starts node, uv starts python) is stopped together.
    p = subprocess.Popen(cmd, start_new_session=True)

    def stop(sig):
        try:
            os.killpg(p.pid, sig)
        except ProcessLookupError:
            pass

    # Interrupting the driver (Ctrl-C, a stopped job) reaches the group too.
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lambda s, _: (stop(s), sys.exit(128 + s)))
    try:
        return p.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        stop(signal.SIGTERM)
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            stop(signal.SIGKILL)
            p.wait()
        print(f"timeout: {cmd[0]} stopped after {seconds} s", file=sys.stderr)
        return 124


if __name__ == "__main__":
    what, *rest = sys.argv[1:] or [""]
    if what == "lock" and len(rest) == 2:
        sys.exit(lock(int(rest[0]), float(rest[1])))
    if what == "timeout" and len(rest) >= 2:
        sys.exit(timeout(float(rest[0]), rest[1:]))
    sys.exit(__doc__.split("\n\n")[1])
