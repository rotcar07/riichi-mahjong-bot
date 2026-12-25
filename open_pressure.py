"""Adjust push/fold against expensive open hands using only exposed tiles."""

from collections import Counter
from dataclasses import dataclass

RED = {16, 52, 88}
PASS_CREDIT = "副露后跟打"


@dataclass(frozen=True)
class Threat:
    seat: int
    yakuhai: int
    dora: int
    weight: float
    safe: set


def exposed_value(x, p):
    """A double wind counts twice. A kan is one set with four dora slots."""
    roles = (27 + x.round, 27 + (p - x.dealer) % 4, 31, 32, 33)
    yaku = dora = 0
    for group in x.melds[p]:
        if len(group) >= 3 and len({u // 4 for u in group}) == 1:
            yaku += roles.count(group[0] // 4)
        dora += sum(x.bonus[t // 4] + (t in RED) for t in group)
    return yaku, dora


def threats(x):
    if x.base_sh <= 0 or any(x.ready):
        return
    for p, ready, _, safe in x.pressure:
        if not x.opened[p]:
            continue
        yaku, dora = exposed_value(x, p)
        visible = yaku + dora
        if visible < 2:
            continue
        price = {2: 1.65, 3: 2.6, 4: 3.2}[min(visible, 4)]
        # Dora increase potential cost but cannot establish a yaku.
        if not yaku:
            price *= 0.82
        weight = price * ready * (1.35 if p == x.dealer else 1)
        yield Threat(p, yaku, dora, weight, safe)


def apply_pressure(x, rows, terms):
    """One extra defense term per rival. Credit for a recent pass is reversible."""
    from strategy import danger

    rivals = list(threats(x))
    if not rivals:
        return False
    best = max((r["value"] for r in rows if r["sh"] == x.base_sh), default=0)
    push = x.base_sh == 1 and best >= 5200
    weight = 0.45 if push else 0.85 if x.base_sh == 1 else 1.0
    if x.last and x.rank == 4:
        weight *= 0.55
    if x.remaining <= 4 and x.base_sh == 1:
        weight *= 0.5
    counts = Counter(u // 4 for u in x.hand)
    for r, axes in zip(rows, terms, strict=True):
        k = r["id"] // 4
        notes = []
        for t in rivals:
            if k in t.safe or (k >= 27 and x.seen[k] == 4):
                continue
            cost = 4.8 * weight * t.weight * danger(k, t.safe, x.seen)[0]
            if k >= 27 and x.seen[k] >= 3:
                cost *= 0.55
            cost = round(cost, 2)
            # Never award more credit than the added cost. Give a small
            # discount if folding with another copy for the following turn.
            pair = x.mode == "弃和" and counts[k] >= 2
            recent = k in x.reads[t.seat].recent
            discount = round(0.2 * cost, 2) if pair else 0
            credit = round(0.88 * (cost - discount), 2) if recent else 0
            d = axes[3]
            for key, z in (
                ("明示高番副露", -cost),
                ("弃和连切余地", discount),
                (PASS_CREDIT, credit),
            ):
                if z:
                    d[key] = round(d.get(key, 0) + z, 2)
            name = "自下对上"[(t.seat - x.me) % 4] + "家"
            if t.seat == x.dealer:
                name += "（亲家）"
            value = f"役牌{t.yakuhai}番" if t.yakuhai else "役种未定"
            if t.dora:
                value += f"、宝牌{t.dora}枚"
            text = f"{name}已亮出{value}" if t.yakuhai else f"{name}{value}"
            if credit:
                text += "，这张在其上次换牌后已通过，暂时减轻风险"
            if discount:
                text += "，若通过还有同牌可连切"
            text += f"。额外防守扣分 {cost - credit - discount:.2f}，未断定听牌。"
            notes.append(text)
        if notes:
            r["pressure_notes"] = notes
    return True
