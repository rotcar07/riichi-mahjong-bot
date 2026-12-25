"""Local Miai Mahjong by nanomena. No model code is imported by the rule player."""

import hashlib
import json
import platform
import subprocess
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent / ".miai"
EXE = ROOT / "native/Mikiri-2613-win-x64/mikiri-cli.exe"
MODEL = ROOT / "model.safetensors"
ASSETS = {
    "license": (
        919850630,
        "b11e4bdff0567412fb02aa0825bf3b4ffed9e3bde3f2703544c394a20b8e2f3b",
    ),
    "win.zip": (
        920155757,
        "9c40d954cf04392f0bb0b7adcc03cab0420d55049a28c196c39d40feaef88815",
    ),
    MODEL.name: (
        919850671,
        "18fcb4e40aab77cb4d652614c27719f87ad446c97b5a6a218fa3cb1c30ef6a69",
    ),
}


def install():
    if platform.system() != "Windows":
        raise SystemExit("This downloader targets Windows x64.")
    ROOT.mkdir(exist_ok=True)
    for name, (asset, digest) in ASSETS.items():
        path = ROOT / name
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
            continue
        url = f"https://api.github.com/repos/nanomena/mikiri/releases/assets/{asset}"
        req = urllib.request.Request(
            url, headers={"Accept": "application/octet-stream"}
        )
        with urllib.request.urlopen(req, timeout=120) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("Mikiri 2613 checksum failed: " + name)
        path.write_bytes(data)
    with zipfile.ZipFile(ROOT / "win.zip") as archive:
        archive.extractall(ROOT / "native")
    print("Miai Mahjong by nanomena · https://riichi.miai.moe/", ROOT / "license")


class Miai:
    def __init__(self, seat, review=False):
        args = [str(EXE), "--model", str(MODEL), "--seat", str(seat), "--bot", "C"]
        if review:
            args += ["--analyze", "--top-k", "36"]
        self.proc = subprocess.Popen(
            args,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf8",
            bufsize=1,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    def feed(self, events):
        response = None
        for event in events:
            self.proc.stdin.write(json.dumps(event) + "\n")
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError(f"Mikiri stopped at {event}")
            response = json.loads(line)
        return response

    def choose(self, obs):
        reply = self.feed(obs.events)
        action = obs.select_action_from_mjai(reply)
        if action is None:
            raise ValueError((reply, obs.events[-3:], obs.legal_actions()))
        return action

    def close(self):
        self.proc.stdin.close()
        self.proc.wait(timeout=10)
        self.proc.stdout.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


if __name__ == "__main__":
    install()
