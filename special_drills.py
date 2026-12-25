"""Reproducible first-turn special-hand drills, scored independently of hanchan ratings."""

import argparse
import json
from collections import Counter
from functools import lru_cache
from math import comb
from pathlib import Path
from random import Random
from statistics import mean

from mjai import Player
from mortal import Mortal
from mortal_review import label
from strategy import ORPHANS, RED, Rules, tile
from structure import Structure

STRATA = ["four", "five", "flush", "kyu9", "kyu10", "kyu11"]
DECK = tuple(range(136))


def encode(t):
    k = t // 4
    if k >= 27:
        return "ESWNPFC"[k - 27]
    return str(1 + k % 9) + "mps"[k // 9] + ("r" if t in RED else "")


@lru_cache(None)
def ways(k, n, want):
    if min(n, want) < 0 or want > n:
        return 0
    if k == 34:
        return int(n == want == 0)
    return sum(
        comb(4, h) * ways(k + 1, n - h, want - int(k in ORPHANS and h > 0))
        for h in range(min(4, n) + 1)
    )


def orphan_start(rng, want):
    # Uniform physical hands conditioned on the exact number of distinct terminal/honor types.
    cards = []
    for k in range(34):
        n = 14 - len(cards)
        dist = [
            comb(4, h) * ways(k + 1, n - h, want - int(k in ORPHANS and h > 0))
            for h in range(min(4, n) + 1)
        ]
        h = rng.choices(range(len(dist)), weights=dist)[0]
        cards += rng.sample(range(k * 4, k * 4 + 4), h)
        want -= int(k in ORPHANS and h > 0)
    assert len(cards) == 14 and want == 0
    rng.shuffle(cards)
    return cards


def fixture(rng, group):
    if group.startswith("kyu"):
        cards = orphan_start(rng, int(group[3:]))
    else:
        while True:
            cards = rng.sample(DECK, 14)
            c = Counter(t // 4 for t in cards)
            if len(c.keys() & ORPHANS) >= 9:
                continue
            if group == "flush":
                s = Counter(t // 36 for t in cards if t < 108)
                _main, n = s.most_common(1)[0]
                if (
                    n >= 7
                    and 1 <= sum(s.values()) - n <= 3
                    and any(t >= 108 for t in cards)
                ):
                    break
            elif sum(n >= 2 for n in c.values()) == (4 if group == "four" else 5):
                break
    marker = rng.choice([t for t in DECK if t not in cards])
    return (
        [
            {"type": "start_game"},
            {
                "type": "start_kyoku",
                "bakaze": "E",
                "kyoku": 1,
                "honba": 0,
                "kyotaku": 0,
                "oya": 0,
                "dora_marker": encode(marker),
                "scores": [25000] * 4,
                "tehais": [list(map(encode, sorted(cards[:13])))]
                + [["?"] * 13 for _ in range(3)],
            },
            {"type": "tsumo", "actor": 0, "pai": encode(cards[-1])},
        ],
        cards,
        marker,
    )


def teach(rng, n):
    samples = []
    for group in STRATA:
        j = 0
        while j < n:
            events, cards, marker = fixture(rng, group)
            q = Mortal(0).feed(events).get("meta", {})
            ids = [i for i in range(46) if q.get("mask_bits", 0) >> i & 1]
            if 37 in ids or 43 in ids or 42 in ids or len(ids) < 2:
                continue
            assert (44 in ids) == group.startswith("kyu"), (group, ids, events)
            samples.append(
                {
                    "group": group,
                    "events": events,
                    "cards": cards,
                    "marker": marker,
                    "labels": ids,
                    "q": q["q_values"],
                }
            )
            j += 1
        print(group, j, flush=True)
    return samples


def compare(sample, calibrated=True):
    g = sample["group"]
    p = Player(0)
    p.bot = Rules(temperature=0, calibrated=calibrated)
    for e in sample["events"]:
        a, d = p.feed(e)
    q = dict(zip(sample["labels"], sample["q"], strict=True))
    opt = max(q, key=q.get)
    chosen = label(a)
    assert chosen in q, (g, q, a, d["reason"])
    c = Counter(t // 4 for t in sample["cards"])
    vis = c.copy()
    vis[sample["marker"] // 4] += 1
    reg = Structure(c, 0).after(None)[0]
    pairs = sum(n >= 2 for n in c.values())
    seven = 6 - pairs + max(0, 7 - len(c))
    main = (
        Counter(t // 36 for t in sample["cards"] if t < 108).most_common(1)[0][0]
        if any(t < 108 for t in sample["cards"])
        else -1
    )

    def code(r):
        t = r["id"]
        return 34 + t // 36 if t in RED else t // 4

    def pref(r):
        k = r["id"] // 4
        if g == "flush":
            return (k < 27 and k // 9 != main,)
        z = c.copy()
        z[k] -= 1
        return (
            sum(v >= 2 for v in z.values())
            - max(0, 7 - sum(v > 0 for v in z.values())),
            sum(4 - vis[u] for u, v in z.items() if v == 1),
        )

    forced = 44 if g.startswith("kyu") else code(max(d["rows"], key=pref))

    def string(i):
        if i == 44:
            return "九种九牌"
        return "打" + tile(i * 4 + 1 if i < 34 else (16, 52, 88)[i - 34])

    def loss(i):
        return (q[opt] - q[i]) / max(1e-6, q[opt] - min(q.values()))

    return {
        "group": g,
        "hand": " ".join(map(encode, sorted(sample["cards"][:13])))
        + " + "
        + encode(sample["cards"][-1]),
        "marker": encode(sample["marker"]),
        "preferred": string(opt),
        "choice": string(chosen),
        "forced": string(forced),
        "shanten": [reg, seven],
        "reason": d["reason"],
        "diff": round(q[opt] - q[chosen], 5),
        "regret": round(loss(chosen), 6),
        "forcedRegret": round(loss(forced), 6),
        "draw": chosen == 44,
        "teacherDraw": opt == 44,
    }


def summarize(out):
    summary = {}
    for group in STRATA:
        rows = [row for row in out if row["group"] == group]
        met = {
            "n": len(rows),
            "hits": sum(x["choice"] == x["preferred"] for x in rows),
            "forcedHits": sum(x["forced"] == x["preferred"] for x in rows),
            "changes": sum(x["choice"] != x["forced"] for x in rows),
            "draw": sum(x["draw"] for x in rows),
            "teacherDraw": sum(x["teacherDraw"] for x in rows),
            "error": round(100 * mean(x["regret"] for x in rows), 3),
            "forcedError": round(100 * mean(x["forcedRegret"] for x in rows), 3),
        }
        summary[group] = met
        print(group, met)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=55661)
    parser.add_argument("--count", type=int, default=120)
    parser.add_argument("--name", default="drill")
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--out", type=Path, default=Path("runs/evolve/drills"))
    opts = parser.parse_args()
    out = opts.out
    out.mkdir(parents=True, exist_ok=True)
    path = out / (str(opts.seed) + "-" + str(opts.count) + ".fixtures")
    if not path.exists():
        samples = teach(Random(opts.seed), opts.count)
        path.write_text(json.dumps(samples), encoding="utf8")
    rows = [compare(s, not opts.baseline) for s in json.loads(path.read_bytes())]
    data = {"seed": opts.seed, "n": opts.count, "groups": summarize(rows), "rows": rows}
    (out / (opts.name + ".json")).write_text(
        json.dumps(data, ensure_ascii=False, indent=1), encoding="utf8"
    )
