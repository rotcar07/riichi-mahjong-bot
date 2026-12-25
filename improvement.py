"""Compare near-tied two-shanten discards via non-advancing changes in ukeire."""

from collections import Counter
from functools import lru_cache

from riichienv import calculate_shanten


def upgrades(x, rows):
    """For each candidate, enumerate draws that preserve shanten but widen outs.

    A draw already counted in immediate ukeire never receives a second credit.
    Two consecutive cuts leave the same concealed multiset in either order.
    Only this shape calculation is cached. A tile's value or safety is not.
    """
    from strategy import KINDS

    unseen = [(i, 4 - x.seen[i]) for i in range(34) if x.seen[i] < 4]
    pool = sum(n for _, n in unseen)
    counts = Counter(t // 4 for t in x.hand)

    @lru_cache(None)
    def branches(k, u):
        left = [v * 4 for v in counts for _ in range(counts[v] - (v == k) - (v == u))]
        for_draw = {}
        for v, _ in unseen:
            hand = left + [v * 4]
            if calculate_shanten(hand) != 2:
                continue
            for_draw[v] = sum(
                n - (w == v)
                for w, n in unseen
                if n > (v == w) and calculate_shanten(hand + [w * 4]) < 2
            )
        return for_draw

    for row in rows:
        k = row["id"] // 4
        best = {}
        for u in counts:
            if u == k and counts[u] < 2:
                continue
            for v, n in branches(min(u, k), max(u, k)).items():
                if n > best.get(v, (row["count"], None))[0]:
                    best[v] = (n, u)
        gains = [
            (n, best[v][0] - row["count"], v, best[v][1])
            for v, n in unseen
            if v in best and KINDS[v] not in row["waits"]
        ]
        mean = sum(n * g for n, g, _, _ in gains) / max(1, pool)
        example = ""
        if gains:
            _, g, v, u = max(gains, key=lambda a: a[1])
            example = f"例如摸{KINDS[v]}再打{KINDS[u]}，仍二向听，受入由{row['count']}枚增至{row['count'] + g}枚。"
        yield mean, sum(n for n, _, _, _ in gains), example


def apply_improvements(x, rows, terms):
    """Bounded second opinion. Protect dora, double winds and current defense."""
    if x.turn >= 12 or x.threat >= 0.5 or x.base_sh != 2:
        return
    scores = [sum(round(sum(axis.values()), 2) for axis in t) for t in terms]
    order = sorted(range(len(rows)), key=lambda i: -round(scores[i], 2))
    top = order[0]
    b = rows[top]
    if b["sh"] != 2:
        return
    candidates = [
        i
        for i in order[:4]
        if scores[i] >= scores[top] - 7.501
        and rows[i]["sh"] == 2
        and rows[i]["count"] >= b["count"] - 1
        and rows[i]["bonus"] >= b["bonus"]
        and rows[i]["loss"] <= b["loss"] + 130
        and (i == top or (rows[i].get("honor") or {}).get("han", 0) < 2)
        and not (rows[i].get("control") or {}).get("critical")
    ]
    if len(candidates) < 2 or top not in candidates:
        return
    results = list(upgrades(x, [rows[i] for i in candidates]))
    reference = results[0][0]
    for i, (mean, copies, example) in zip(candidates, results, strict=True):
        points = round(2.5 * max(0, min(3, mean - reference)), 2)
        if points:
            terms[i][1]["二向听改良"] = points
        rows[i]["upgrade"] = {
            "copies": copies,
            "gain": round(mean, 3),
            "points": points,
            "against": b["tile"],
            "reference": round(reference, 3),
            "example": example,
        }


def upgrade_reason(r):
    z = r["upgrade"]
    text = (
        f"另有{z['copies']}枚未见牌能在二向听时扩大受入。"
        if z["copies"]
        else "未找到维持二向听又能扩大受入的摸牌。"
    )
    text += z["example"]
    if z["points"]:
        text += f"按全部未见牌平均，受入增量 {z['gain']:.2f} 枚，打{z['against']}为 {z['reference']:.2f} 枚，牌形加 {z['points']:.2f} 分。"
    return text
