"""Start a fresh, locally viewable hanchan. Each invocation gets its own directory."""

import argparse
import secrets
import webbrowser
from pathlib import Path
from threading import Thread

from arena import play
from viewer import export, server


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=secrets.randbelow(2**31))
    parser.add_argument(
        "--opponent", choices=["miai", "rules", "mortal"], default="miai"
    )
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    folder = Path("runs/live") / args.opponent / str(args.seed)
    folder.mkdir(exist_ok=True, parents=True)
    http = server(folder, 0)
    url = f"http://127.0.0.1:{http.server_port}/"
    print(url, flush=True)
    thread = Thread(target=http.serve_forever, daemon=True)
    thread.start()
    if not args.no_open:
        webbrowser.open(url)
    try:
        play(args.seed, 0, args.opponent, folder)
        out = folder / "replay.html"
        export(folder, out)
        print(out.resolve(), flush=True)
        if not args.no_open:
            input("Replay saved. Press Enter to close the local server.")
    finally:
        http.shutdown()
        thread.join()
        http.server_close()


if __name__ == "__main__":
    main()
