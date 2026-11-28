"""Search the owner's Markdown notes (an Obsidian vault, say). Only matching excerpts reach the model.

Set notes.repo to a Git clone URL or notes.path to a local Markdown folder. A remote vault is fetched into a
private bare repository under the data directory. HOMESCREEN_NOTES_REV pins the commit for a pipeline run.
notes.exclude lists top-level folders and file names to omit.
A note with `private: true` in its frontmatter is never read.
"""
import fcntl
import io
import os
import re
import sqlite3
import subprocess
import sys
from datetime import date
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

from common import DATA, config

FIELDS = re.compile(r"^(title|created|updated|url|source|private):[ \t]*(.+)$", re.M)


CACHE = DATA / "cache" / "notes.git"


def remote_source(notes):
    if notes.get("repo"):
        return notes["repo"], "HEAD"
    if notes.get("path") and notes.get("pull"):
        # Older configs name a checkout. Read its upstream without updating its files or Git refs.
        checkout = Path(notes["path"]).expanduser()
        git = ["git", "-C", checkout]
        branch = subprocess.check_output([*git, "symbolic-ref", "HEAD"], text=True).strip()
        upstream = subprocess.check_output([*git, "for-each-ref", "--format=%(upstream:remotename) %(upstream:remoteref)",
                                            branch], text=True).strip().split()
        if len(upstream) != 2:
            raise ValueError("notes.path has no tracking upstream; set notes.repo to its clone URL")
        remote, ref = upstream
        url = str(checkout) if remote == "." else subprocess.check_output([*git, "remote", "get-url", remote], text=True).strip()
        return url, ref
    return None


def refresh(source):
    url, ref = source
    CACHE.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Diagnostic score runs may build inputs concurrently with the scheduled pipeline.
    with (CACHE / "refresh.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        git = ["git", "--git-dir", CACHE]
        if not (CACHE / "HEAD").exists():
            subprocess.run([*git, "init", "--bare", "--quiet", "--initial-branch=notes"], check=True)
        print("notes: fetching vault into the homescreen cache", file=sys.stderr)
        subprocess.run([*git, "fetch", "--quiet", "--depth=1", "--no-tags", "--", url, f"+{ref}:refs/heads/notes"],
                       env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}, timeout=180, check=True)
        return subprocess.check_output([*git, "rev-parse", "refs/heads/notes^{commit}"], text=True).strip()


def note_fields(path, text):
    """(page, title, body, created, updated, url) for a note, or None for a private one."""
    header = re.match(r"\A---\n(.*?)\n---(?:\n|$)", text, re.S)
    fields = {}
    if header:
        for key, value in FIELDS.findall(header[1]):
            fields[key] = value.strip().strip("\"'")
        text = text[header.end():]
    if fields.get("private", "").lower() in ("true", "yes"):
        return None

    def day(key):
        try:
            return date.fromisoformat(fields[key][:10]).isoformat()
        except (KeyError, ValueError):
            return None

    url = None
    for key in ("url", "source"):
        value = fields.get(key)
        if value and re.fullmatch(r"https?://\S+", value):
            try:
                if urlsplit(value).hostname:
                    url = value
                    break
            except ValueError:
                continue
    heading = re.search(r"^# (.+)$", text, re.M)
    title = fields.get("title") or (heading[1] if heading else path.stem)
    return str(path), title, " ".join(text.split()), day("created"), day("updated"), url


def wanted(path, exclude):
    return (path.suffix.lower() == ".md" and not any(p.startswith(".") for p in path.parts)
            and path.parts[0] not in exclude and path.name not in exclude)


def committed_notes(revision, exclude):
    git = ["git", "--git-dir", CACHE]
    tree = subprocess.check_output([*git, "ls-tree", "-rz", revision])
    blobs = []
    for entry in tree.split(b"\0"):
        if not entry:
            continue
        info, filename = entry.split(b"\t", 1)
        mode, _, oid = info.split()
        path = PurePosixPath(os.fsdecode(filename))
        if mode in (b"100644", b"100755") and wanted(path, exclude):
            blobs.append((oid, path))
    # Read immutable blobs by id, so local edits and symlinks cannot change this run's inputs.
    data = io.BytesIO(subprocess.check_output([*git, "cat-file", "--batch"],
                                              input=b"".join(oid + b"\n" for oid, _ in blobs)))
    for _, path in blobs:
        size = int(data.readline().split()[2])
        text = data.read(size).decode("utf-8-sig", errors="replace")
        data.read(1)  # git ends each blob with a newline
        yield path, text


def folder_notes(vault, exclude):
    for p in sorted(vault.rglob("*.md")):
        rel = PurePosixPath(p.relative_to(vault).as_posix())
        if p.is_file() and not p.is_symlink() and wanted(rel, exclude):
            yield rel, p.read_text(encoding="utf-8-sig", errors="replace")


def notes():
    cfg = config().get("notes", {})
    exclude = set(cfg.get("exclude", []))
    remote = remote_source(cfg)
    if remote:
        revision = os.environ.get("HOMESCREEN_NOTES_REV") or refresh(remote)
        source = committed_notes(revision, exclude)
    elif cfg.get("path"):
        source = folder_notes(Path(cfg["path"]).expanduser(), exclude)
    else:
        return
    for path, text in source:
        row = note_fields(path, text.replace("\r\n", "\n"))
        if row:
            yield row


class Vault:
    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.execute("""CREATE VIRTUAL TABLE notes USING fts5(
            page UNINDEXED, title, body, saved UNINDEXED, updated UNINDEXED, url UNINDEXED)""")
        self.db.executemany("INSERT INTO notes VALUES (?,?,?,?,?,?)", notes())
        self.size = self.db.execute("SELECT count(*) FROM notes").fetchone()[0]

    def matches(self, query, *, url=None, dated=False, limit=4):
        fields = "page, title, saved, url"
        rows = []
        if url:
            rows = self.db.execute(f"SELECT {fields}, substr(body,1,300) AS excerpt FROM notes "
                                   "WHERE url = ? ORDER BY page LIMIT 1", (url,)).fetchall()
        words = dict.fromkeys(re.findall(r"[^\W_]+", query.casefold()))
        terms = " OR ".join(f'"{w}"' for w in list(words)[:64] if len(w) > 1)
        if terms:
            rows += self.db.execute(f"SELECT {fields}, snippet(notes,2,'','',' … ',36) AS excerpt FROM notes "
                                    "WHERE notes MATCH ? AND (? = 0 OR saved IS NOT NULL) "
                                    "ORDER BY bm25(notes,0,6,1), page LIMIT ?", (terms, dated, limit)).fetchall()
        unique = {}
        for row in rows:
            unique.setdefault(row["page"], {**row, "excerpt": row["excerpt"][:350]})
        return list(unique.values())[:limit]

    def recent(self, limit=8):
        rows = self.db.execute("SELECT page, title, coalesce(updated,saved) AS last_edit, substr(body,1,300) AS excerpt "
                               "FROM notes WHERE coalesce(updated,saved) IS NOT NULL ORDER BY last_edit DESC, page LIMIT ?",
                               (limit,))
        return [dict(row) for row in rows]


if __name__ == "__main__":
    if sys.argv[1:] != ["sync"]:
        sys.exit("usage: obsidian.py sync")
    source = remote_source(config().get("notes", {}))
    if source:
        try:
            print(refresh(source))
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            sys.exit("notes: could not refresh the vault cache")
