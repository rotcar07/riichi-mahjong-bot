"""Compare two deterministic rule policies on the same saved Mortal decisions.

Inputs are local arena JSONs with sibling .report files. There is no upload.
The opponent's unseen draws are masked, even when replaying our own simulator.
"""

import argparse
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

from mjai import Player
from mortal import masked
from mortal_review import import_report, label
from strategy import Rules


def compare(path, *, current=False):
    game = json.loads(path.read_bytes())
    report = json.loads(path.with_suffix(".report").read_bytes())
    if not (report.get("show_rating") and report["review"]["model_tag"] == "4.1b"):
        raise ValueError(f"{path}: expected a rated 4.1b report")
    import_report(game, report)
    seat = game["seat"]
    agents = [Player(seat), Player(seat)]
    for i, p in enumerate(agents):
        p.bot = (
            Rules(temperature=0, tactics=bool(i))
            if current
            else Rules(temperature=0, revised=bool(i))
        )
    rows = []
    cursor = 0
    steps = {s["index"]: s for s in game["steps"]}
    for index, event in enumerate(game["events"], 1):
        decisions = [p.feed(masked(event, seat)) for p in agents]
        if event["type"] == "end_kyoku":
            cursor += 1
        s = steps.get(index)
        if not s:
            continue
        cursor += int(not s.get("declared"))
        if not s.get("review"):
            continue
        q = {label(z["move"]): z["q"] for z in s["review"]}
        if len(q) != len(s["review"]):
            continue
        expected = label(s["review_expected"])
        old, new = [label(d[0]) for d in decisions]
        if not {old, new} <= q.keys():
            continue
        floor = min(q.values())
        scale = max(max(q.values()) - floor, 1e-6)
        first = 0 if old == expected else 1 - (q[old] - floor) / scale
        second = 0 if new == expected else 1 - (q[new] - floor) / scale
        rows.append(
            {
                "source": path.stem,
                "index": index,
                "step": cursor,
                "seed": game["seed"],
                "group": "副露"
                if 45 in q
                else "和牌"
                if 43 in q
                else "立直"
                if 37 in q
                else "舍牌",
                "wall": game["seed"],
                "hand": s["hand"],
                "when": [s["round"], s["honba"], s["turn"]],
                "q": q,
                "b": expected,
                "old": old,
                "new": new,
                "loss1": first,
                "loss2": second,
                "delta": first - second,
                "reason": (decisions[1][1] or {}).get("reason", ""),
                "was": (decisions[0][1] or {}).get("reason", ""),
            }
        )
    return rows, game["rating"]["total"] - len(rows)


def compare_many(paths, jobs, *, current=False):
    seen = set()
    out = []
    stats = Counter()
    skipped = duplicates = 0
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        for items, miss in pool.map(partial(compare, current=current), paths):
            skipped += miss
            for item in items:
                key = (
                    item["seed"],
                    item["index"],
                    tuple(item["hand"]),
                    tuple(sorted(item["q"].items())),
                )
                if key in seen:
                    duplicates += 1
                    continue
                seen.add(key)
                out.append(item)
                stats[item["seed"]] += item["delta"]
    print(
        "paired",
        len(out),
        "skipped",
        skipped,
        "duplicates",
        duplicates,
        "by seed",
        dict(stats),
    )
    for k in ["old", "new"]:
        print(
            k,
            sum(x[k] == x["b"] for x in out),
            sum(x["loss1" if k == "old" else "loss2"] for x in out),
        )
    print(
        Counter(
            ("better" if x["delta"] > 0 else "worse" if x["delta"] < 0 else "equal")
            for x in out
            if x["old"] != x["new"]
        )
    )
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("games", nargs="+", type=Path)
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--current",
        action="store_true",
        help="Compare release baseline and tactical rules on identical input",
    )
    args = parser.parse_args()
    if args.out.resolve() in {x.resolve() for x in args.games}:
        parser.error("use a separate output path")
    results = compare_many(args.games, args.jobs, current=args.current)
    args.out.write_text(json.dumps(results, ensure_ascii=False), encoding="utf8")
