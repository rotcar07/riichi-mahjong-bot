"""Named decisions over public, verifiable shapes. All deltas use policy points."""

from collections import Counter
from functools import lru_cache


@lru_cache(maxsize=8192)
def _groups(tiles):
    """Pare down equivalent partitions, retaining one for each group count."""
    if not tiles:
        return (((0, 0, 0), ()),)
    k, *tail = tiles
    choices = [(k,), (k, k), (k, k, k)]
    if k < 27:
        if k % 9 <= 7:
            choices.append((k, k + 1))
        if k % 9 <= 6:
            choices.extend([(k, k + 2), (k, k + 1, k + 2)])
    variants = {}
    for group in choices:
        left = tail.copy()
        for t in group[1:]:
            if t not in left:
                break
            left.remove(t)
        else:
            for (m, t, p), parts in _groups(tuple(left)):
                key = (
                    m + (len(group) == 3),
                    t + (len(group) == 2),
                    p + (group == (k, k)),
                )
                variants.setdefault(key, (group, *parts))
    return tuple(variants.items())


def blocks(hand, opened, sh):
    """Describe one regular-hand decomposition only if it attains actual shanten."""
    if sh not in (1, 2, 3):
        return ""
    options = []
    for (m, t, p), groups in _groups(tuple(sorted(x // 4 for x in hand))):
        made = m + opened
        if (
            p
            and made <= 4
            and 7 - 2 * made - min(t - 1, 4 - made) == sh
            and made + t >= 5
        ):
            options.append((made, made + t, groups))
    if not options:
        return ""
    made, n, groups = max(options)

    def fmt(g):
        if g[0] >= 27:
            return "东南西北白发中"[g[0] - 27] * len(g)
        return "".join(str(i % 9 + 1) for i in g) + "万筒索"[g[0] // 9]

    pairs = [g for g in groups if len(g) == 2 and g[0] == g[1]]
    shapes = [fmt(g) for g in groups if len(g) > 1]
    leftover = [fmt(g) for g in groups if len(g) == 1]
    title = "五块形" if n == 5 else f"{n}块形，搭子过剩"
    head = f"{fmt(pairs[0])}作雀头" if len(pairs) == 1 else "有多组对子可作雀头"
    shown = f"另有{opened}组已固定，" if opened else ""
    extra = ("，余下" + "、".join(leftover)) if leftover else ""
    return f"{title}。可拆作{' / '.join(shapes)}，{shown}{head}{extra}。"


def retained_ryanmen(hand, k, waits):
    """A 134 or 679 loses no unique immediate endpoint by trimming the terminal."""
    if k >= 27 or k % 9 not in (0, 8):
        return
    step = 1 if k % 9 == 0 else -1
    counts = Counter(t // 4 for t in hand)
    # Reject duplicates, longer composites, dead outs and purely local waits.
    if [counts[k + i * step] for i in range(6)] != [0, 0, 1, 1, 0, 0]:
        return
    a, b = k + step, k + 4 * step
    if a not in waits or b not in waits:
        return
    suit = "万筒索"[k // 9]
    shape, keep = ("134", "34") if step == 1 else ("679", "67")
    return (
        f"{shape}{suit}切{k % 9 + 1}{suit}，留下{keep}{suit}两面。"
        f"嵌张所需的{a % 9 + 1}{suit}也能进这组两面，"
        f"{min(a, b) % 9 + 1}、{max(a, b) % 9 + 1}{suit}合计{waits[a] + waits[b]}枚有效。"
    )


def trace(row, weights):
    """Break out actual weighted subterms; the residual remains in the four totals."""
    records = []

    def add(name, axis, points, why, limit):
        records.append(
            {
                "name": name,
                "axis": axis,
                "points": round(points, 2),
                "why": why,
                "limit": limit,
            }
        )

    if row.get("ryanmen"):
        add(
            "复合形 · 固定两面",
            1,
            row.get("relief_points", row["relief"] * weights[1]),
            row["ryanmen"],
            "仅回补幺九牌的连接扣分。缺一端进张、切宝牌或受明显威胁时不回补。",
        )
    if row.get("honor"):
        h = row["honor"]
        add(
            "役牌重叠" if h["held"] == 1 else "拆役牌对子",
            1,
            -h["penalty"] * weights[1],
            h["note"],
            "一向听降低孤张价值。剩余张数不足以成刻、已听牌或强压下不计。",
        )
    if row.get("after") is not None and row.get("phase") != "orphan":
        add(
            "二向听 · 后续受入",
            1,
            1.18 * row["after"] * weights[1],
            f"按有效摸牌的未见枚数加权，进到一向听后平均还有{row['after']}枚进张。",
            "分支选择考虑宝牌损失。未模拟其他家先和或不降向听的改良。",
        )
    if row.get("width") is not None and row.get("phase") != "orphan":
        add(
            "一向听 · 好形率",
            1,
            (2.8 * row["width"] + 0.13 * row["good"]) * weights[1],
            f"进张后平均折算听{row['width']}枚，其中{row['good']}枚进张可听至少5枚且不振听。",
            "以听牌宽度近似好形。振听分支宽度按四成折算。",
        )
    if row["sh"] == 0 and 0 < row["live"] < row["count"]:
        add(
            "片和",
            0,
            -2.5 * (row["count"] - row["live"]) * weights[0],
            f"牌形上听{row['count']}枚，只有{row['live']}枚满足荣和役条件。",
            "若另有舍牌振听，整组等待均不能荣和。",
        )
    if row.get("control"):
        c = row["control"]
        add(
            "絞り · 扣牌",
            3,
            -c["cost"]
            * (1 if c.get("critical") else row.get("base_scale", [1] * 4)[3]),
            c["note"],
            "一般不为扣牌退向听或减少进张。该项估计吃碰机会，未确认对手手牌。",
        )
    for name, i, here, there in row.get("comparison", []):
        current = ("立直打" if row.get("reach") else "打") + row["tile"]
        other = ("立直打" if row.get("versus_reach") else "打") + row["versus"]
        limit = "与" + other + f"相比，此项差值 {here - there:+.2f} 分。"
        why = f"{current}计 {here:+.2f} 分，{other}计 {there:+.2f} 分。"
        if name in row.get("read_terms", {}) and row.get("read"):
            why += row["read"]
        if "二度受" in name:
            why += row.get("overlap", "")
            limit += "只在同一种最低向听拆法里，两个搭子都需要同一张牌时计。"
        if name.startswith("原"):
            limit += "这项汇总基础规则，含上面列出的同维度子项。"
        add(name, i, here, why, limit)
    return records
