"""Build a portable replay or follow a running series on localhost."""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from theory import trace

TEMPLATE = Path(__file__).with_name("viewer.html")


def payload(folder):
    return packed_games(
        sorted(
            (p for p in folder.glob("*.json") if p.stem.isdigit()),
            key=lambda p: int(p.stem),
        )
    )


def packed_games(paths):
    games = []
    for path in paths:
        g = json.loads(path.read_text(encoding="utf8"))
        # The paired experiment predates inline traces. Recover only recorded
        # scoring terms and never apply a new strategy to historical actions.
        if "control" in g and "composite" not in g:
            for step in g["steps"]:
                if not step.get("locked"):
                    for row in step.get("rows", []):
                        row["trace"] = trace(row, step["weights"])
        # Strip private hands and draws even when exporting completed games.
        for e in g["events"]:
            e.pop("tehais", None)
            if e["type"] == "tsumo" and e["actor"] != g["seat"]:
                e.pop("pai", None)
        games.append(g)
    return json.dumps(games, ensure_ascii=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    )


def export(folder, destination):
    destination.write_text(
        TEMPLATE.read_text(encoding="utf8").replace("/*GAMES*/null", payload(folder)),
        encoding="utf8",
    )


def server(folder, port):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/":
                body = TEMPLATE.read_bytes()
                mime = "text/html"
            elif self.path == "/games":
                body = payload(folder).encode()
                mime = "application/json"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path, nargs="?", default=Path("runs/new"))
    parser.add_argument("--html", type=Path)
    parser.add_argument("--port", type=int, default=8791)
    args = parser.parse_args()
    if args.html:
        export(args.folder, args.html)
    else:
        print(f"http://127.0.0.1:{args.port}/", flush=True)
        server(args.folder, args.port).serve_forever()
