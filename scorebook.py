"""Score saved hanchans and check a counterfactual removal of hand-change inputs."""

import json
from collections import Counter
from pathlib import Path
from random import Random
from statistics import mean, median

from mortal_review import label


def row_label(row):
    t = row["id"]
    return 37 if row["reach"] else 34 + t // 36 if t in (16, 52, 88) else t // 4


def result(game):
    seat = game["seat"]
    seed = game["seed"]
    steps = {s["index"]: s for s in game["steps"]}
    events = game["events"]
    c = Counter()
    choices = []
    score = []
    picks = []
    hits = 0
    cursor = 0
    categories = {}
    for i, e in enumerate(events, 1):
        kind = e["type"]
        if kind == "start_kyoku":
            c["hands"] += 1
            called = dealt = False
            rnd = "东南西北"["ESWN".index(e["bakaze"])] + str(e["kyoku"]) + "局"
            if e["honba"]:
                rnd += f" {e['honba']}本"
            continue
        if kind == "end_kyoku":
            cursor += 1
        if kind == "hora":
            if e["actor"] == seat:
                c["wins"] += 1
                c["won"] += e["deltas"][seat]
            elif e["target"] == seat:
                c["lost"] -= e["deltas"][seat]
                if not dealt:
                    c["deals"] += 1
                dealt = True
        if e.get("actor") == seat:
            if kind in ("chi", "pon", "daiminkan") and not called:
                c["open"] += 1
                called = True
            if kind == "reach_accepted":
                c["declared"] += 1
            if kind == "dahai":
                c["cuts"] += 1
        if i not in steps:
            continue
        s = steps[i]
        c["actions"] += 1
        if not s.get("declared"):
            cursor += 1
        assert s["reason"].strip()
        ref = s.get("review")
        if ref:
            q = {label(v["move"]): v["q"] for v in ref}
            chosen = label(s["move"])
            best = max(q, key=q.get)
            scale = max(1e-6, q[best] - min(q.values()))
            assert chosen in q
            matched = s.get("review_equal", chosen == best)
            value = 1 if matched else (q[chosen] - min(q.values())) / scale
            hits += int(matched)
            score.append(value)
            key = (
                "宣言牌"
                if s.get("declared")
                else "立直判断"
                if 37 in q
                else "和牌"
                if 43 in q
                else "副露"
                if 45 in q
                else "杠"
                if 42 in q
                else "舍牌"
            )
            z = categories.setdefault(key, [0, 0, 0.0])
            z[0] += 1
            z[1] += int(matched)
            z[2] += 1 - value
        if s.get("locked") or s.get("declared"):
            continue
        attachment = {
            "seed": seed,
            "step": cursor,
            "idx": i,
            "action": s["action"],
            "when": rnd + " · " + str(s["turn"]) + "巡",
            "text": s["reason"],
        }
        if not s.get("rows"):
            if s.get("call_scores"):
                c["call_rows"] += 1
                if (
                    "双" in s["reason"]
                    and "确保" in s["reason"]
                    and s["move"]["type"] == "pon"
                ):
                    picks.append(dict(attachment, kind="双风一鸣", metric=1))
                if "小和截断" in s["reason"] and s["move"]["type"] in ("chi", "pon"):
                    picks.append(dict(attachment, kind="小和截断", metric=1))
                if "后付" in s["reason"] and s["move"]["type"] in ("chi", "pon"):
                    picks.append(dict(attachment, kind="役牌后付", metric=1))
            if s["action"] == "九种九牌":
                picks.append(dict(attachment, kind="九种九牌", metric=1))
            continue
        c["candidates"] += 1
        rows = s["rows"]
        top = rows[0]
        assert abs(sum(r["prob"] for r in rows) - 1) < 0.0001
        if s.get("chosen", 0) > 0:
            c["sample" + str(s["chosen"] + 1)] += 1
            picks.append(dict(attachment, kind="小概率选牌", metric=s["chosen"]))
        for r in rows:
            assert abs(sum(r["parts"]) - r["score"]) < 0.001
            assert sum(r["waits"].values()) == r["count"]
            if r.get("contributions"):
                c["ledgers"] += 1
                assert len(r["contributions"]) == 4
                for group, part in zip(r["contributions"], r["parts"]):
                    assert abs(sum(z for _, z in group) - part) < 0.001
        if top.get("phase") in ("color", "five", "orphan"):
            category = {"color": "染手取舍", "five": "五对子", "orphan": "国士成形"}[
                top["phase"]
            ]
            c[top["phase"]] += 1
            picks.append(
                dict(attachment, kind=category, metric=ref[0]["prob"] if ref else 0)
            )
        if "二度受" in s["reason"]:
            picks.append(
                dict(attachment, kind="二度受", metric=ref[0]["prob"] if ref else 0)
            )
        if ref and chosen != best and not s.get("chosen") and value < 0.5:
            picks.append(
                dict(
                    attachment,
                    kind="分歧练习",
                    metric=q[best] - q[chosen],
                    teacher=ref[0]["move"],
                )
            )
        if any(r.get("read_terms") for r in rows):
            c["read_any"] += 1
        if not top.get("read_flip"):
            continue
        c["flip"] += 1
        other = max(rows, key=lambda r: r["plain_score"])
        a, b = row_label(top), row_label(other)
        assert other["plain_score"] > top["plain_score"]
        if not ref or a == b or a not in q or b not in q:
            continue
        c["measured"] += 1
        c["original_hits"] += int(b == best)
        c["new_hits"] += int(a == best)
        diff = (q[a] - q[b]) / scale
        c["better" if diff > 1e-7 else "worse" if diff < -1e-7 else "tie"] += 1
        c["net"] += diff
        c["plain_regret"] += (q[best] - q[b]) / scale
        c["now_regret"] += (q[best] - q[a]) / scale
        example = dict(
            attachment,
            top=top["tile"],
            alt=other["tile"],
            delta=round(diff, 5),
            teacher=ref[0]["move"],
            info=top["read_flip"],
        )
        choices.append(example)
        if not s.get("chosen"):
            picks.append(
                dict(
                    example,
                    kind="读牌改对"
                    if a == best
                    else "读牌改错"
                    if b == best
                    else "读牌分歧",
                    metric=abs(diff),
                )
            )
    rating = game.get("rating")
    if score:
        assert rating and rating["total"] == len(score) and rating["matches"] == hits
        tolerance = (
            1e-6 if any("review_expected" in s for s in steps.values()) else 1e-10
        )
        assert abs(rating["value"] - (sum(score) / len(score)) ** 2) < tolerance
    return {
        "seed": seed,
        "seat": seat,
        "rank": game["ranks"][seat],
        "score": game["scores"][seat],
        "rating": rating,
        "counts": dict(c),
        "categories": categories,
        "examples": picks,
        "swaps": choices,
    }


def summarize(entries):
    n = len(entries)
    c = Counter()
    for e in entries:
        c.update(e["counts"])
    ranks = [e["rank"] for e in entries]
    ratings = [e["rating"]["value"] for e in entries if e.get("rating")]
    cats = {}
    for e in entries:
        for name, items in e["categories"].items():
            t = cats.setdefault(name, [0, 0, 0.0])
            for j, v in enumerate(items):
                t[j] += v
    out = {
        "games": n,
        "rank": mean(ranks),
        "counts": dict(c),
        "categories": cats,
        "places": [ranks.count(i) for i in range(1, 5)],
        "points": mean(e["score"] for e in entries),
        "win_rate": c["wins"] / c["hands"],
        "deal_rate": c["deals"] / c["hands"],
        "open_rate": c["open"] / c["hands"],
        "reach_rate": c["declared"] / c["hands"],
    }
    if ratings:
        assert n == len(ratings)
        out.update(
            avg=mean(ratings),
            lo=min(ratings),
            hi=max(ratings),
            median=median(ratings),
            pass93=sum(v >= 0.93 for v in ratings),
            hits=sum(e["rating"]["matches"] for e in entries),
            total=sum(e["rating"]["total"] for e in entries),
            skipped=sum(e["rating"].get("skipped", 0) for e in entries),
        )
    return out


def paired_ci(before, after, n=10000):
    """Stratified paired bootstrap. Walls, not individual discards, are resampled."""
    assert len(after) == len(before)
    indices = [
        [j for j, e in enumerate(after) if e["seat"] == seat] for seat in range(4)
    ]
    rng = Random(841969)

    def quantities(e):
        c = Counter(e["counts"])
        return (
            e["rating"]["value"],
            e["rank"],
            e["score"],
            c["wins"],
            c["deals"],
            c["hands"],
        )

    vals = [[quantities(e) for e in a] for a in [before, after]]
    for a, b in zip(before, after, strict=True):
        assert (a["seed"], a["seat"]) == (b["seed"], b["seat"])
    records = [[] for _ in range(6)]
    for _ in range(n):
        ids = [i for group in indices for i in rng.choices(group, k=len(group))]

        def estimate(x, ids=ids):
            r, place, pts, win, deal, hands = map(sum, zip(*(x[i] for i in ids)))
            return (
                r / len(ids),
                place / len(ids),
                pts / len(ids),
                win / hands,
                deal / hands,
            )

        a, b = map(estimate, vals)
        for j, z in enumerate([b[0]] + [v - u for u, v in zip(a, b)]):
            records[j].append(z)
    return {
        k: [sorted(x)[int(n * p)] for p in [0.025, 0.975]]
        for k, x in zip(("mean", "rating", "place", "points", "win", "deal"), records)
    }


def collect(folder, seed, count):
    folder = Path(folder)
    entries = []
    for i in range(count):
        g = json.loads((folder / f"{seed + i}.json").read_bytes())
        assert g["done"] and g["seed"] == seed + i and g["seat"] == i % 4
        entries.append(result(g))
    return entries
