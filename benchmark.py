"""Offline evaluator for the public kobalab UZAKU fixtures. Never run the JS."""

import argparse
import ast
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from urllib.request import urlopen

from riichienv import Action, Meld, MeldType, check_riichi_candidates
from riichienv import ActionType as A

from strategy import KINDS, RED, Rules, efficiency, tile

REV = "e75a9720a12b84c03e6c61c3960c1844b8982eb4"
URL = f"https://raw.githubusercontent.com/kobalab/majiang-ai/{REV}/dev/select_dapai.js"
SHA = "598a5468fbecbd5ddce63cfc1dbfdcd3437f57d82d8498659f3a7cfeac60b556"
DIR = Path("runs/bench")


def questions():
    DIR.mkdir(parents=True, exist_ok=True)
    path = DIR / "select_dapai.js"
    raw = path.read_bytes() if path.exists() else urlopen(URL, timeout=30).read()
    raw = raw.replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError("Unexpected test data digest")
    if not path.exists():
        path.write_bytes(raw)
    data = ast.literal_eval(raw.decode().split("const test_data = ")[1].split(";")[0])
    assert [q[0] for q in data] == [f"Q-{n:03}" for n in range(302)]
    return data[1:]


def index(suit, n):
    return "mpsz".index(suit) * 9 + (int(n) or 5) - 1


def tiles(text, used):
    for suit, ds in re.findall(r"([mpsz])([0-9]+)", text):
        for n in ds:
            k = index(suit, n)
            ts = [
                x
                for x in range(k * 4, k * 4 + 4)
                if x not in used and (x in RED) == (n == "0")
            ]
            if not ts:
                raise ValueError((text, suit, n))
            used.add(ts[0])
            yield ts[0]


def situation(text, round_wind, wind, turn, indicator):
    used = set()
    closed, *opened = text.split(",")
    h = list(tiles(closed, used))
    ms = [Meld(MeldType.Pon, list(tiles(m, used)), True) for m in opened]
    marker = list(tiles(indicator, used))
    assert len(h) + len(ms) * 3 == 14 and len(marker) == 1
    actions = [Action(A.DISCARD, t, actor=0) for t in h]
    if not ms and check_riichi_candidates(h):
        actions.append(Action(A.RIICHI, actor=0))
    for k, n in Counter(t // 4 for t in h).items():
        if n == 4:
            group = [t for t in h if t // 4 == k]
            actions.append(Action(A.ANKAN, group[0], group, actor=0))
    return SimpleNamespace(
        hand=h,
        melds=[ms, [], [], []],
        dora_indicators=marker,
        player_id=0,
        problem_turn=turn,
        drawn_tile=h[-1],
        oya=(-wind) % 4,
        round_wind=round_wind,
        kyoku_index=(-wind) % 4,
        scores=[25000] * 4,
        events=[],
        riichi_declared=[False] * 4,
        discards=[[], [], [], []],
        legal_actions=lambda: actions,
    )


def answer_label(code):
    return (
        ("暗杠" if len(code) == 5 else "")
        + ("赤" if code[1] == "0" else "")
        + KINDS[index(*code[:2])]
    )


def evaluate(question, *, tactics=False):
    key, text, round_wind, wind, turn, indicator, answer = question
    o = situation(text, round_wind, wind, turn, indicator)
    a, d = Rules(temperature=0, tactics=tactics).choose(o)
    if a.action_type == A.RIICHI:
        pick = d["rows"][d["chosen"]]["tile"]
    elif a.action_type == A.DISCARD:
        pick = tile(a.tile)
    else:
        pick = d["action"]
    ordered = list(dict.fromkeys([pick] + [r["tile"] for r in d.get("rows", [])]))
    seen = Counter(
        t // 4
        for t in o.hand + o.dora_indicators + [u for m in o.melds[0] for u in m.tiles]
    )
    simple = []
    for t in o.hand:
        sh, waits = efficiency([u for u in o.hand if u != t], seen)
        simple.append((sh, -sum(waits.values()), t))
    simple.sort()
    target = answer_label(answer)
    return {
        "id": key,
        "hand": text,
        "wind": wind,
        "turn": turn,
        "indicator": indicator,
        "target": target,
        "pick": pick,
        "hit": pick == target,
        "top3": target in ordered[:3],
        "simple": tile(simple[0][-1]),
        "sh": simple[0][0],
        "reason": d["reason"],
        "rows": d.get("rows", []),
        "weights": d.get("weights", []),
        "chosen": d.get("chosen", 0),
        "meld": [tile(t) for m in o.melds[0] for t in m.tiles],
        "dora": tile(o.dora_indicators[0]),
        "tiles": [tile(t) for t in o.hand],
        "draw": len(re.findall(r"[mpsz][0-9]+", text.split(",")[0])[-1]) == 2,
    }


def run(part, name, *, tactics=False):
    data = questions()
    if part == "dev":
        data = data[:200]
    if part == "test":
        data = data[200:]
    results = [evaluate(q, tactics=tactics) for q in data]
    (DIR / f"{name}-{part}.json").write_text(
        json.dumps(results, ensure_ascii=False), encoding="utf8"
    )
    if part == "all":
        from viewer import TEMPLATE

        cards = [
            dict(r, number=i + 1, hand=r["tiles"], roundIndex=i)
            for i, r in enumerate(results)
        ]
        summary = f"首选 {sum(r['hit'] for r in cards)}/301 · 前三 {sum(r['top3'] for r in cards)}/301"
        packed = json.dumps(
            [{"quiz": True, "summary": summary, "steps": cards}],
            ensure_ascii=False,
            separators=(",", ":"),
        )
        (DIR / f"{name}.html").write_text(
            TEMPLATE.read_text(encoding="utf8").replace("/*GAMES*/null", packed),
            encoding="utf8",
        )
    for sh in [None, 0, 1, 2, 3, 4, 5]:
        subset = [x for x in results if sh is None or x["sh"] == sh]
        if subset:
            print(
                part,
                sh,
                len(subset),
                "top1",
                sum(r["hit"] for r in subset),
                "top3",
                sum(r["top3"] for r in subset),
                "simple",
                sum(r["simple"] == r["target"] for r in subset),
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--part", choices=["dev", "test", "all"], default="all")
    parser.add_argument("--name")
    parser.add_argument("--tactics", action="store_true")
    args = parser.parse_args()
    name = args.name or ("tactical" if args.tactics else "current")
    run(args.part, name, tactics=args.tactics)
