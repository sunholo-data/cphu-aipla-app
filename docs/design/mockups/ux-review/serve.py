"""Serve one design round and save its reviews outside the served directory."""
import argparse
import json
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent
ROUND = "round-2"
SCREENS = {"teacher", "student", "research"}
DECISIONS = {"Approve design", "Request changes", "Leave a comment"}
ASSETS = {"/": ("index.html", "text/html; charset=utf-8"),
          "/mark.svg": ("mark.svg", "image/svg+xml"),
          "/style.css": ("style.css", "text/css; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8")}

for asset in (ROOT / "screens").iterdir():
    mime = {".html": "text/html", ".css": "text/css", ".js": "text/javascript"}.get(asset.suffix)
    if mime and asset.is_file() and not asset.is_symlink():
        ASSETS["/screens/" + asset.name] = ("screens/" + asset.name, mime + "; charset=utf-8")

class Handler(BaseHTTPRequestHandler):
    def respond(self, status, content, mime="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'self'; frame-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; base-uri 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        target = urlsplit(self.path)
        if target.path in ASSETS:
            name, mime = ASSETS[target.path]
            return self.respond(200, (ROOT / name).read_bytes(), mime)
        if target.path != "/reviews":
            return self.respond(404, b"{}")
        screen = parse_qs(target.query).get("screen", [""])[0]
        if screen not in SCREENS:
            return self.respond(400, b"{}")
        with closing(sqlite3.connect(self.server.db_path)) as db:
            row = db.execute("SELECT decision FROM reviews WHERE round=? AND screen=? ORDER BY id DESC LIMIT 1", (ROUND, screen)).fetchone()
        self.respond(200, json.dumps({"decision": row[0] if row else None}).encode())

    def do_POST(self):
        if self.path != "/reviews":
            return self.respond(404, b"{}")
        if self.headers.get("Origin") not in self.server.origins:
            return self.respond(403, b"{}")
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 20000 or self.headers.get_content_type() != "application/json":
                return self.respond(400, b"{}")
            data = json.loads(self.rfile.read(length))
            screen, decision, note = data["screen"], data["decision"], data["note"]
            if screen not in SCREENS or decision not in DECISIONS or not isinstance(note, str) or len(note) > 3000:
                return self.respond(400, b"{}")
            if decision != "Approve design" and not note.strip():
                return self.respond(400, b"{}")
        except (ValueError, KeyError, TypeError):
            return self.respond(400, b"{}")
        with closing(sqlite3.connect(self.server.db_path)) as db, db:
            db.execute("INSERT INTO reviews(round,screen,decision,note) VALUES(?,?,?,?)", (ROUND, screen, decision, note.strip()))
        self.respond(201, b'{"saved":true}')

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--db", type=Path, required=True)
    args = parser.parse_args()
    args.db.parent.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(args.db)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            round TEXT NOT NULL, screen TEXT NOT NULL, decision TEXT NOT NULL, note TEXT NOT NULL)""")
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.db_path = args.db
        server.origins = {args.origin, f"http://127.0.0.1:{args.port}"}
        server.serve_forever()
