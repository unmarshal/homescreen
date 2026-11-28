"""Serve the page on the home network, and take the owner's A/B votes.

usage: serve.py ADDRESS PORT

Static files from $HOMESCREEN_DATA/public (no directory listings), plus one write: POST /ab/vote, a small form
whose fields are checked before ab.record_vote appends them to ab/votes.jsonl. Bind a LAN address only: the page
names the owner's interests.
"""
import html
import re
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

from ab import page, record_vote
from common import DATA

DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class Handler(SimpleHTTPRequestHandler):
    def list_directory(self, path):
        self.send_error(404)

    def do_POST(self):
        if self.path != "/ab/vote":
            return self.send_error(404)
        origin = self.headers.get("Origin")
        if origin and re.sub(r"^https?://", "", origin) != self.headers.get("Host"):
            return self.send_error(403)  # another site's page posting a vote
        size = int(self.headers.get("Content-Length") or 0)
        if size > 4096:
            return self.send_error(413)
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(size).decode("utf-8", "replace")).items()}
        day, choice, note = form.get("date", ""), form.get("choice", ""), form.get("note", "")[:500]
        result = record_vote(day, choice, note) if DAY.match(day) and choice in ("a", "b", "same") else None
        if result is None:
            return self.send_error(400, "unknown day or choice")
        pair, winner = result
        body = page("Vote recorded", f"<h1>Recorded</h1><p>A was <b>{html.escape(pair['a'])}</b>, B was "
                                     f"<b>{html.escape(pair['b'])}</b>. You chose {html.escape(winner)}.</p>"
                                     f'<p><a href="/ab/">All A/B days</a> · <a href="/">Today\'s page</a></p>')
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    addr, port = sys.argv[1], int(sys.argv[2])
    (DATA / "public").mkdir(parents=True, exist_ok=True)
    ThreadingHTTPServer((addr, port), partial(Handler, directory=str(DATA / "public"))).serve_forever()
