"""Take a consistent copy of a browser's History file while the browser has it open.

usage: snapshot.py SRC DST    exit 1 if no good copy after a few tries (DST is then left as it was)

Chromium holds the database with an exclusive lock, so SQLite cannot read it (a read-only open says "database is
locked") and the backup API is out. A plain copy is all there is, and one taken while a commit is writing pages is
torn. A copy counts only if the file's size and modification time are the same before and after it (no commit
landed during the copy) and SQLite's quick_check passes. Chromium keeps dirty pages in memory until it commits
(every few seconds), so the main file changes only at a commit.
"""
import os
import shutil
import sqlite3
import sys
import time


def stamp(path):
    st = os.stat(path)
    return st.st_size, st.st_mtime_ns


def snapshot(src, dst, tries=5):
    part = dst + ".part"
    for attempt in range(tries):
        if attempt:
            time.sleep(3)
        before = stamp(src)
        shutil.copyfile(src, part)
        if stamp(src) != before:
            continue
        try:
            con = sqlite3.connect(part)
            ok = con.execute("pragma quick_check").fetchone()[0] == "ok"
            con.close()
        except sqlite3.DatabaseError:
            ok = False
        if ok:
            os.replace(part, dst)
            return True
    if os.path.exists(part):
        os.remove(part)
    return False


if __name__ == "__main__":
    sys.exit(0 if snapshot(*sys.argv[1:3]) else 1)
