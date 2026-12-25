"""Public-information estimates of feeding opponents. Scores are policy units."""

from functools import lru_cache
from math import comb


@lru_cache(maxsize=4096)
def pair_chance(pool, size, copies):
    """Random-hand reference only. This does not estimate willingness to pon."""
    if size < 2 or copies < 2 or pool < size:
        return 0
    return sum(
        comb(copies, n) * comb(pool - copies, size - n)
        for n in range(2, min(copies, size) + 1)
    ) / comb(pool, size)


@lru_cache(maxsize=4096)
def both_chance(pool, size, a, b):
    if not a or not b or size < 2 or pool < size:
        return 0
    return 1 - (
        comb(pool - a, size) + comb(pool - b, size) - comb(pool - a - b, size)
    ) / comb(pool, size)


def chi_chance(table, k, size):
    """Strongest single possible chi, avoiding overlap between adjacent shapes."""
    if k >= 27:
        return 0
    pool = 136 - len(table.visible)
    suit = k // 9 * 9
    return max(
        both_chance(pool, size, 4 - table.seen[a], 4 - table.seen[b])
        for start in range(max(suit, k - 2), min(k, suit + 6) + 1)
        for a, b in [tuple(x for x in range(start, start + 3) if x != k)]
    )


def placement(table, p, han):
    """Stress-test tsumo and ron from each OTHER seat at illustrative 30 fu."""
    if not table.late:
        return 1, ""
    o, me = table.o, table.me
    base = (240, 480, 960, 1920, 2000, 3000, 3000, 4000)[min(8, max(1, han)) - 1]
    honba = getattr(o, "honba", 0)
    shifts = []
    for loser in [None] + [i for i in range(4) if i not in (p, me)]:
        scores = list(o.scores)
        scores[p] += 1000 * getattr(o, "riichi_sticks", 0)
        for i in range(4):
            if i == p or (loser is not None and loser != i):
                continue
            factor = (
                (6 if p == o.oya else 4)
                if loser is not None
                else (2 if o.oya in (i, p) else 1)
            )
            pay = (
                (base * factor + 99) // 100 + honba * (3 if loser is not None else 1)
            ) * 100
            scores[i] -= pay
            scores[p] += pay
        rank = sorted(range(4), key=lambda i: (-scores[i], i)).index(me) + 1
        shifts.append(rank - table.rank)
    if max(shifts) > 0:
        return 1.65, "按假设打点，他家自摸或横移可能让本家掉位"
    gap = o.scores[p] - o.scores[me]
    if 0 <= gap <= 8000:
        return 1.25, "与上位分差较小"
    if gap < -8000 and table.rank == 1 and p != o.oya:
        return 0.55, "远离首位的闲家，降低扣牌权重"
    return 1, ""


class Control:
    def __init__(self, table, remaining):
        self.table = table
        self.targets = []
        self.cache = {}
        self.race = ""
        o = table.o
        if remaining <= 0 or hasattr(o, "problem_turn"):
            return
        for p, ready, _, _ in table.pressure:
            if o.riichi_declared[p]:
                continue
            groups = o.melds[p]
            size = 13 - 3 * len(groups)
            if size < 2:
                continue
            wind = (p - o.oya) % 4
            yaku = [27 + wind, 27 + o.round_wind, 31, 32, 33]
            tiles = [t for m in groups for t in m.tiles]
            sets = {
                m.tiles[0] // 4 for m in groups if len({t // 4 for t in m.tiles}) == 1
            }
            bonus = sum(table.bonus[t // 4] + (t in (16, 52, 88)) for t in tiles)
            han = sum(k in sets for k in yaku) + bonus
            colors = {t // 36 for t in tiles if t < 108}
            flush = None
            if len(colors) == 1:
                color = next(iter(colors))
                river = [t // 36 for t in o.discards[p] if t < 108]
                if (
                    len(groups) >= 2
                    and len(river) >= 3
                    and river.count(color) * 4 <= len(river)
                    or len(river) >= 5
                    and color not in river
                ):
                    flush = color
            name = ("下家", "对家", "上家")[(p - table.me) % 4 - 1] + (
                "（亲家）" if not wind else ""
            )
            if (
                len(groups) >= 2
                and (han >= 3 or (flush is not None and han >= 1))
                and ready < 0.8
                and not self.race
            ):
                self.race = (
                    name
                    + "已有多组副露，"
                    + ("有染手迹象" if flush is not None else "明牌打点高")
                )
            self.targets.append((p, size, yaku, sets, han, flush, name))

    def assess(self, t):
        if t in self.cache:
            return self.cache[t]
        table = self.table
        k = t // 4
        threats = []
        for p, size, yaku, sets, han, flush, name in self.targets:
            pon = pair_chance(136 - len(table.visible), size, 4 - table.seen[k])
            chi = chi_chance(table, k, size) if p == (table.me + 1) % 4 else 0
            if not (pon or chi):
                continue
            family = set(range(31, 34)) if k >= 31 else set(range(27, 31))
            if pon and k in family and family - sets == {k}:
                role = "大三元" if k >= 31 else "大四喜"
                threats.append(
                    {
                        "seat": p,
                        "cost": 40,
                        "critical": True,
                        "note": f"{name}若碰出这张，将凑齐{role}所需的刻子。",
                    }
                )
                continue
            matches = flush is not None and (k >= 27 or k // 9 == flush)
            add = yaku.count(k)
            dora = table.bonus[k] + (t in (16, 52, 88))
            groups = len(table.o.melds[p])
            if not (matches or add or (groups and (han >= 2 or dora or groups >= 2))):
                continue
            if flush is not None and not matches:
                continue
            route = "碰" if pon >= chi else "吃"
            if chi and pon:
                route = "吃碰"
            # A pon of a dora uses two more copies, a chi might use none.
            value = max(
                1,
                han
                + add
                + dora
                + (2 * table.bonus[k] if pon and not chi else 0)
                + (2 if matches else 0),
            )
            scale, rank_note = placement(table, p, value)
            # Without a signal, holding an ordinary honor can just delay our
            # own hand while either of the other players feeds it instead.
            if not groups and add < 2 and not dora and scale <= 1:
                continue
            # A neutral prior alone isn't enough to spend much on denial.
            severity = 1 + min(value - 1, 5) * 0.38
            pressure = (1 + groups * 0.4) * (1.35 if p == table.o.oya else 1)
            prior = max(pon, chi * 0.65)
            cost = prior * severity * pressure * scale * (9 if matches else 6)
            if k in table.rivers[p]:
                cost *= 0.35
            tags = []
            if matches:
                tags.append("疑似染" + "万筒索"[flush])
            if add:
                tags.append(f"碰成役牌可加{add}番")
            if dora:
                tags.append("这张带宝牌")
            if groups:
                tags.append(f"已有{groups}组明示面子")
            if rank_note:
                tags.append(rank_note)
            threats.append(
                {
                    "seat": p,
                    "cost": round(cost, 3),
                    "critical": False,
                    "note": f"{name}可能{route}，" + "，".join(tags) + "。",
                }
            )
        self.cache[t] = max(threats, key=lambda x: x["cost"], default=None)
        return self.cache[t]

    def penalty(self, t, sh, folding=False):
        risk = self.assess(t)
        if not risk:
            return None
        if risk["critical"]:
            cost = risk["cost"]
        else:
            cap = 0.15 if sh == 0 else 0.65 if sh == 1 else 2.4
            cost = min(
                cap, risk["cost"] * (0.12 if sh == 0 else 0.45 if sh == 1 else 1)
            )
            if folding or self.table.threat >= 0.74:
                cost = min(cost, 0.15)
        return dict(risk, cost=round(cost, 2)) if cost >= 0.05 else None

    def apply(self, rows, folding):
        if self.table.o.riichi_declared[self.table.me]:
            return
        original = max(rows, key=lambda r: r["score"])
        original_risk = self.penalty(original["id"], original["sh"], folding)
        for row in rows:
            risk = self.penalty(row["id"], row["sh"], folding)
            charge = 0
            if risk:
                row["control"] = risk
                charge = risk["cost"]
                row["safety"].append(f"限制鸣牌 −{charge:g} 分。" + risk["note"])
            if original_risk and charge < original_risk["cost"]:
                unsafe = (folding and row["loss"] > original["loss"]) or any(
                    "立直" in a and "现物" in a and "现物" not in b
                    for a, b in zip(original["safety"][:3], row["safety"][:3])
                )
                slower = row["sh"] > original["sh"] or (
                    row["sh"] == original["sh"]
                    and (
                        row["count"] < original["count"]
                        or row["live"] < original["live"]
                        or (row["furiten"] and not original["furiten"])
                    )
                )
                if unsafe or (slower and not original_risk["critical"]):
                    # Equalize the deduction so the pre-control ordering holds.
                    extra = original_risk["cost"] - charge
                    why = "现物或失点" if unsafe else "向听、进张或听牌质量"
                    row["safety"].append(
                        f"优先保留原方案的{why}优势，抵消扣牌收益 −{extra:g} 分"
                    )
                    charge = original_risk["cost"]
            if charge:
                row["parts"][3] = round(row["parts"][3] - charge, 2)
                row["score"] = round(sum(row["parts"]), 2)

    def quick(self, row, before, roles):
        """Only discount the early closed-hand premium for real progress with yaku."""
        t = self.table
        return (
            self.race
            and t.threat < 0.55
            and not (t.late and t.rank == 4)
            and row["sh"] == 1
            and before == 2
            and row["count"] >= 12
            and row["loss"] < 200
            and ("断幺" in roles or "役牌" in roles)
        )
