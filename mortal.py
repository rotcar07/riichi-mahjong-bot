"""Offline Mortal v4 runtime using the independently trained S42 checkpoint."""

import hashlib
import json
import sys
import urllib.request
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent / ".mortal"
SOURCE = "0cff2b52982be5b1163aa9a62fb01f03ce91e0d2"
REV = "2f7ad48bc29dadd9805b1897f3c5b97b76c0d41a"
FILES = {
    "model.onnx": "30381bf21389e2d25d3edf48fed11bf772336ef3daeee67d1bdae7fb9dd30cb4",
    "NOTICE": "23724aa97bcab1e29695616c0a0ac1bdd1b28517751211c4766b9a8ea0dbf9a9",
    "LICENSE": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
    "LICENSE.AGPL": "8d56b405468aad11f87ab5763f901e276e08d9646ff5c8481b1762b6b789e9ed",
    "model-identity.json": "18b6cee4a6b6a4a7152fa19360dd19cbc6190293851519cebbb87cad3eaf6a7f",
}


def install():
    ROOT.mkdir(exist_ok=True)
    for name, digest in FILES.items():
        path = ROOT / name
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
            continue
        url = f"https://huggingface.co/xzhe121/Mortal-S42-onnx/resolve/{REV}/{name}"
        with urllib.request.urlopen(url, timeout=120) as resp:
            data = resp.read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("Checksum failed: " + name)
        path.write_bytes(data)
    print("Mortal-S42 OK. Build libriichi at", SOURCE)


class Engine:
    name = "Mortal-S42"
    version = 4
    is_oracle = False
    enable_quick_eval = False
    enable_rule_based_agari_guard = True

    def __init__(self):
        import onnxruntime as ort

        path = ROOT / "model.onnx"
        if hashlib.sha256(path.read_bytes()).hexdigest() != FILES[path.name]:
            raise ValueError("Mortal-S42 checksum failed")
        config = ort.SessionOptions()
        config.intra_op_num_threads = 1
        config.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(path), config, providers=["CPUExecutionProvider"]
        )

    def react_batch(self, states, masks, invisible):
        import numpy as np

        mask = np.stack(masks)
        q = self.session.run(["q"], {"obs": np.stack(states), "mask": mask})[0]
        if not mask.any(axis=1).all() or not np.isfinite(q[mask]).all():
            raise ValueError("Invalid Mortal outputs")
        q[~mask] = -np.inf
        return q.argmax(axis=1).tolist(), q.tolist(), mask.tolist(), [True] * len(q)


@lru_cache(maxsize=1)
def runtime():
    sys.path.insert(0, str(ROOT))
    try:
        from libriichi.mjai import Bot
    finally:
        sys.path.pop(0)
    return Bot, Engine()


def masked(e, seat):
    if e["type"] == "start_kyoku":
        return dict(
            e,
            tehais=[h if i == seat else ["?"] * 13 for i, h in enumerate(e["tehais"])],
        )
    if e["type"] == "tsumo" and e["actor"] != seat:
        return dict(e, pai="?")
    return e


class Mortal:
    def __init__(self, seat):
        bot, engine = runtime()
        self.seat = seat
        self.bot = bot(engine, seat)

    def feed(self, events):
        reply = None
        for i, e in enumerate(events):
            reply = self.bot.react(
                json.dumps(masked(e, self.seat)), can_act=i == len(events) - 1
            )
        return json.loads(reply) if reply else {"type": "none"}

    def choose(self, obs):
        reply = self.feed(obs.events)
        reply.pop("meta", None)
        action = obs.select_action_from_mjai(reply)
        if action is None:
            raise ValueError((reply, obs.events[-3:], obs.legal_actions()))
        return action


if __name__ == "__main__":
    install()
