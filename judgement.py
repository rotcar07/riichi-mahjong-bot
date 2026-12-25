"""Named, additive mahjong criteria. A positive input always means a larger quantity.

All information is from a single player's position before committing the move.
The four dictionaries are efficiency, flexibility, hand value and defense.
"""

from collections import Counter
from math import log1p

RED = {16, 52, 88}
YAO = {0, 8, 9, 17, 18, 26, *range(27, 34)}


def same_suit(k, u):
    return u is not None and k < 27 and u < 27 and k // 9 == u // 9


def nine_terminals(table):
    """Only called when the rules engine offers the first-turn abort."""
    from structure import Structure

    c = Counter(t // 4 for t in table.o.hand)
    distinct = len(YAO.intersection(c))
    ordinary = Structure(c, 0).after(None)[0]
    seven = 6 - sum(n >= 2 for n in c.values()) + max(0, 7 - len(c))
    orphan = 13 - distinct - int(any(c[u] >= 2 for u in YAO))
    blocked = any(not c[u] and table.seen[u] >= 4 for u in YAO)
    detail = (
        f"首巡有{distinct}种幺九，面子手{ordinary}向听、七对子{seven}向听、"
        f"国士无双{orphan}向听。"
    )
    if min(ordinary, seven) <= 1:
        return False, detail + "常规路线已经接近和牌，放弃途中流局。"
    if distinct >= 11 and not blocked:
        return False, detail + "已集齐至少十一种，缺门的幺九尚未绝张，继续。"
    return True, detail + (
        "国士所缺的牌已经绝张，选择九种九牌。"
        if blocked
        else "通常优先重发，选择九种九牌。"
    )


def hand_plan(x):
    closed = not x.melds[x.me]
    counts = Counter(t // 4 for t in x.hand)
    all_tiles = x.hand + [u for m in x.melds[x.me] for u in m]
    material = Counter(u // 4 for u in all_tiles)
    suits = [sum(v for u, v in material.items() if u // 9 == s) for s in range(3)]
    main = suits.index(max(suits))
    off = sum(suits) - max(suits)
    foreigners = any(u < 108 and u // 36 != main for m in x.melds[x.me] for u in m)
    pairs = sum(n >= 2 for n in counts.values())
    seven = 6 - pairs + max(0, 7 - len(counts)) if closed else 9
    bonus = sum(x.bonus[u // 4] + (u in RED) for u in all_tiles)
    orphan = sum(u in YAO for u in counts)
    possible = closed and not any(not counts[u] and x.seen[u] == 4 for u in YAO)
    kokushi = 13 - orphan - int(any(counts[u] >= 2 for u in YAO)) if possible else 14
    strong = any(material[u] >= 3 for u in x.yaku)
    return {
        "counts": counts,
        "material": material,
        "suits": suits,
        "main": main,
        "off": off,
        "flush": not foreigners and max(suits) >= 6 and off <= 4,
        "pairs": pairs,
        "seven": seven,
        "kokushi": kokushi,
        "orphan_types": orphan,
        "bonus": bonus,
        "outside": sum(material[u] for u in YAO),
        "strong": strong,
    }


def opposition(x):
    """Only the indicated public evidence can increase or decrease a read."""
    for p, ready, cost, safe in x.pressure:
        river = x.reads[p]
        opened = x.opened[p]
        ms = x.melds[p]
        suits = {u // 36 for m in ms for u in m if u < 108}
        flush = next(iter(suits)) if len(suits) == 1 and opened >= 2 else None
        if flush is not None and any(u // 9 == flush for u in river.first[:4]):
            flush = None
        yaku = {31, 32, 33, 27 + x.round, 27 + (p - x.dealer) % 4}
        shown = sum(x.bonus[u // 4] + (u in RED) for m in ms for u in m)
        yield p, ready, cost, safe, river, opened, flush, yaku, shown


def read_cut(x, rivals, k, n, effective):
    """Evidence weighted by each rival's pressure. A read is never a safety guarantee."""
    d = Counter()
    number = k < 27
    central = number and 2 <= k % 9 <= 6
    copies = 4 - x.seen[k]
    for p, ready, cost, safe, river, opened, flush, yaku, shown in rivals:
        locked = x.ready[p]
        pressure = ready * (1.18 if p == x.dealer else 1) * (1 + 0.16 * min(shown, 4))
        if k in safe:
            d["现物"] += pressure
            d["立直现物"] += int(locked)
            d["可连切现物"] += pressure * (n >= 2)
            d["现物进攻"] += pressure * effective
            continue
        if k in river.recent and not locked:
            d["未再手出前通过"] += min(1, ready * 2)
        if flush is not None:
            d["两副露同色"] += pressure * (
                1 if k // 9 == flush else 0.65 if k >= 27 else 0
            )
        if not number:
            d["字牌对他家有役"] += pressure * (k in yaku) * (copies >= 2)
            d["生张字牌"] += pressure * (copies == 3)
            d["字牌仅余一枚"] += pressure * (copies <= 1)
            d["字牌两枚未见"] += pressure * (copies == 2)
            continue
        directions = [1] if k % 9 <= 2 else [-1] if k % 9 >= 6 else [-1, 1]
        lines = len(directions)
        suji = wall = thin = 0
        for step in directions:
            line = k + step * 3 in safe
            suji += line
            block = max(x.seen[k + step], x.seen[k + step * 2])
            wall += block >= 4 and not line
            thin += block == 3 and not line
        d["双向无筋"] += pressure * (lines == 2 and not suji)
        d["无筋三七"] += pressure * (k % 9 in (2, 6) and not suji)
        d["全筋"] += pressure * (suji == lines)
        d["筋幺九"] += pressure * (suji == lines and k in YAO)
        d["壁"] += pressure * wall / lines
        d["薄壁"] += pressure * thin / lines
        d["中张无筋"] += pressure * central * (suji == 0)
        d["亮牌后的危险"] += pressure * (shown >= 2 or bool(river.pushing)) * central
        if not locked and opened:
            d["副露后连续摸切"] += pressure * central * (river.consecutive >= 2)
            u = river.last_change
            if same_suit(k, u) and abs(k - u) <= 2:
                d["副露末次手出邻张"] += pressure
                d["吃后手出邻张"] += pressure * (
                    river.last_call == "chi"
                    and river.after_call == u
                    and not river.swaps
                )
        if (
            locked
            and river.declaration_draw is False
            and same_suit(k, river.declaration_cut)
        ):
            d["手切立直牌邻张"] += pressure * (abs(k - river.declaration_cut) <= 2)
    return d


def signals(x, rows, *, extended=True):
    from extensions import Extensions

    plan = hand_plan(x)
    rivals = list(opposition(x))
    c = plan["counts"]
    material = plan["material"]
    sh = min(r["sh"] for r in rows)
    uk = max((r["count"] for r in rows if r["sh"] == sh), default=0)
    best_val = max((r["value"] for r in rows if r["sh"] == sh), default=0)
    valuable = best_val >= 5200 or plan["bonus"] >= 2
    ten = sh <= 1
    close = sh <= 2
    future = sh >= 2
    wide = sh == 1 and uk >= 12
    late = x.turn >= 11
    preserve = x.last and x.rank <= 2
    closed = not x.opened[x.me]
    before7 = plan["seven"]
    rival_pressure = x.threat
    defensive = rival_pressure >= 0.5
    extra = Extensions(x, plan, rows, rivals) if extended else None
    for r in rows:
        t = r["id"]
        k = t // 4
        n = c[k]
        count = r["count"]
        shift = r["sh"] - sh
        honor = k >= 27
        val = x.yaku.count(k)
        copies = 4 - x.seen[k]
        central = not honor and 2 <= k % 9 <= 6
        terminal = not honor and k % 9 in (0, 8)
        y = k in YAO
        dora = x.bonus[k] + int(t in RED)
        # The base terms retain the earlier rule engine's danger, expected
        # value, second-draw calculation and call-prevention checks.
        a = {
            "原牌效": r["parts"][0] / 25,
            "退向听": shift,
            "退近听": shift * ten,
            "退向听保打点": shift * valuable,
            "受压退向听": shift * rival_pressure,
            "终盘退向听": shift * late,
            "顺位守成退向听": shift * preserve,
            "一向听受入": count / 10 if sh == 1 and not shift else 0,
            "二向听受入": count / 20 if sh == 2 and not shift else 0,
            "远手受入": count / 40 if sh >= 3 and not shift else 0,
            "有效种类": len(r["waits"]) / 8 if not shift else 0,
            "受入对数": log1p(count) if not shift else 0,
            "受压受入": rival_pressure * log1p(count) if not shift else 0,
            "空听或枯竭": not count,
            "好形进张": (r["good"] or 0) / 10,
            "听牌枚数": count if r["sh"] == 0 else 0,
            "下一步宽度": (r["width"] or 0) / 4,
            "下一步受入": (r["after"] or 0) / 12,
            "折损进张": min(6, uk - count) if not shift else 0,
        }
        flank = [
            c[k + j] if same_suit(k, k + j) and k + j >= 0 else 0
            for j in (-2, -1, 1, 2)
        ]
        near, far = flank[1] + flank[2], flank[0] + flank[3]
        isolated = n == 1 and not near and not far
        free = 0
        if not honor:
            for j in (-2, -1, 1, 2):
                u = k + j
                if not (0 <= u < 27 and same_suit(k, u)):
                    continue
                if c[u] or any(
                    c[u + z]
                    for z in (-1, 1)
                    if 0 <= u + z < 27 and same_suit(u, u + z) and u + z != k
                ):
                    continue
                free += (4 - x.seen[u]) * (
                    1 if abs(j) == 1 and not terminal and u % 9 not in (0, 8) else 0.4
                )
        b = {
            "原牌形": r["parts"][1] / 10,
            "孤立": isolated,
            "幺九数牌": terminal,
            "二八": not honor and k % 9 in (1, 7),
            "三七": not honor and k % 9 in (2, 6),
            "中张": central,
            "五": not honor and k % 9 == 4,
            "孤立中张": central and isolated,
            "孤立幺九": terminal and isolated,
            "孤张横向改良": free / 6,
            "两向相邻": bool(flank[1] and flank[2]),
            "相邻": min(2, near),
            "隔张": min(2, far),
            "拆对子": n == 2,
            "拆暗刻": n >= 3,
            "仅有雀头": n == 2 and plan["pairs"] == 1,
            "三对子": n == 2 and plan["pairs"] == 3,
            "对子复合形": n == 2 and near > 0,
            "自持以外可见": x.seen[k] - n,
            "重叠枯竭": not copies,
            "字牌": honor,
            "早巡字牌": honor and x.turn <= 4,
            "中盘字牌": honor and 5 <= x.turn <= 9,
            "近听字牌": honor and ten,
            "字牌枯竭": honor and copies <= 1,
            "一枚切字牌": honor and copies == 2,
            "每手可替代安牌": (honor or terminal) and wide,
            "预先处理": central and wide and not shift and count == uk,
            "纵向发展": (copies / 3 if not honor else 0) * future,
            "役牌机会": bool(val),
            "役牌对子": val * (n == 2),
            "双风": val == 2,
            "纯自风": val == 1 and k == 27 + x.wind,
            "纯场风": val == 1 and k == 27 + x.round,
            "役牌尚生": val > 0 and copies == 3,
            "远手役牌": val > 0 and future,
            "自风尚生": k == 27 + x.wind and copies == 3,
            "役牌已足": honor and val and plan["strong"],
            "字牌留作单骑": honor and before7 <= 1,
            "七对拆对": n == 2 and before7 <= sh + 1 and plan["pairs"] >= 4,
            "七对余张": (copies if n == 1 and before7 == sh and before7 <= 2 else 0),
            "七对牌张": (honor or terminal) and before7 == sh and before7 <= 2,
            "国士关键种": y
            and n == 1
            and plan["orphan_types"] >= 9
            and plan["kokushi"] <= sh,
        }
        flush = plan["flush"]
        main = plan["main"]
        bonus_adj = sum(x.bonus[k + j] for j in (-1, 1) if same_suit(k, k + j))
        bonus_far = sum(x.bonus[k + j] for j in (-2, 2) if same_suit(k, k + j))
        outside = plan["outside"]
        simple = outside <= 3
        tactical = 0
        if not honor:
            tactical = sum(
                min(
                    material[u]
                    for u in [
                        s * 9 + j
                        for s in range(3)
                        if s != k // 9
                        for j in range(z, z + 3)
                    ]
                )
                > 0
                for z in range(max(0, k % 9 - 2), min(k % 9, 6) + 1)
            )
        v = {
            "原打点": r["parts"][2] / 15,
            "条件打点": log1p(r["value"] / 1000),
            "一向听打点": log1p(r["value"] / 1000) if not shift and sh == 1 else 0,
            "打宝牌": dora,
            "字牌宝牌": dora * honor,
            "孤立宝牌": dora * isolated,
            "赤五": t in RED,
            "宝牌邻接": bonus_adj,
            "宝牌隔张": bonus_far,
            "有役荣和": r["sh"] == 0 and r["live"] > 0,
            "振听": r["furiten"],
            "片和": r["sh"] == 0 and 0 < r["live"] < r["count"],
            "断幺最后一张": y and outside == 1,
            "断幺方向": y and simple,
            "食断": y and simple and not closed,
            "役未定食断": y and simple and not closed and not plan["strong"],
            "清混一色本色": flush and k // 9 == main,
            "染手多余花色": flush and not honor and k // 9 != main,
            "染手副露": flush and not honor and k // 9 != main and not closed,
            "门前本色浓度": plan["suits"][k // 9] / 9 if not honor else 0,
            "三色潜力": tactical,
            "门前役牌": closed and val and not plan["strong"],
        }
        d = read_cut(x, rivals, k, n, not shift)
        d.update(
            {
                "原防守": r["parts"][3] / 20,
                "放铳代价": r["loss"] / 500,
                "提前切生牌": central and future and isolated,
                "手牌较好时失点": r["loss"] / 500 * valuable,
                "近听时失点": r["loss"] / 500 * ten,
                "安全牌储备": (honor or terminal) and not defensive and close,
                "防守字牌": honor and defensive,
                "防守幺九": terminal and defensive,
                "防守退牌": r["loss"] / 500 * (x.mode == "弃和"),
                "先切危险牌": r["early"],
                "终盘字牌": late and honor,
                "扣牌": min(1.5, (r.get("control") or {}).get("cost", 0)),
            }
        )
        if extra:
            extra.add(r, a, b, v, d)
        yield a, b, v, dict(d)
