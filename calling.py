"""Explainable call choices. Compare each legal chi / pon with leaving the hand closed."""

from collections import Counter
from math import log1p

from judgement import RED, YAO, hand_plan


def pattern_roles(fixed, old_melds, called_group, c):
    """Require a compatible open group and actual tiles in the missing parts."""
    roles = []
    groups = [sorted(t // 4 for t in m) for m in old_melds] + [sorted(called_group)]
    if all(g[0] != g[-1] for g in groups):
        bases = [g[0] for g in groups]
        first = bases[0]
        if all(j % 9 == first % 9 for j in bases):
            needed = [9 * s + first % 9 for s in range(3)]
            if all(sum(bool(c[j + n]) for n in range(3)) >= 2 for j in needed):
                roles.append("三色同顺方向")
        if all(j // 9 == first // 9 and j % 3 == 0 for j in bases):
            needed = [9 * (first // 9) + 3 * n for n in range(3)]
            if all(sum(bool(c[j + n]) for n in range(3)) >= 2 for j in needed):
                roles.append("一气通贯方向")
    if (
        all(any(j in YAO for j in g) for g in groups)
        and sum(n for j, n in c.items() if j < 27 and 3 <= j % 9 <= 5) <= 1
        and sum(n for j, n in c.items() if j in YAO) >= 6
        and any(n >= 2 and j in YAO for j, n in c.items() if j not in fixed)
    ):
        roles.append("全带幺方向")
    return roles


def offer(x, code, tile, use, options):
    """Pick a feasible first cut for an open-hand route, then compare that route with pass."""
    if not options:
        return None
    pon = code == 41
    called = tile // 4
    yak = x.yaku.count(called) if pon else 0
    old_melds = x.melds[x.me]
    fixed = (
        [t // 4 for group in old_melds for t in group]
        + [t // 4 for t in use]
        + [called]
    )
    closed = not x.opened[x.me]
    available = list(x.hand)
    for t in use:
        available.remove(t)
    menzen = hand_plan(x)
    opened = len(old_melds)
    before = x.base_sh
    remaining = x.remaining
    pressure = x.threat
    allp = Counter(fixed + [t // 4 for t in available])
    simple_open = not set(fixed).intersection(YAO)
    suits = {k // 9 for k in fixed if k < 27}
    possible = []
    for r in options:
        k = r["id"] // 4
        sh = r["sh"]
        if sh > before and not (
            pon
            and not opened
            and before > 0
            and menzen["seven"] == before
            and sh == before + 1
            and menzen["pairs"] >= 4
        ):
            continue
        c = allp.copy()
        c[k] -= 1
        yaku = sum(c[j] >= 3 for j in x.yaku)
        outside = sum(n for u, n in c.items() if u in YAO)
        colors = Counter()
        for u, n in c.items():
            if u < 27:
                colors[u // 9] += n
        foreign = sum(colors.values()) - max(colors.values(), default=0)
        target = colors.most_common(1)[0][0] if colors else -1
        can_flush = not suits or suits == {target}
        anchors = [u for u in set(x.yaku) if c[u] == 2 and x.seen[u] < 4]
        supply = sum(4 - x.seen[u] for u in anchors)
        pairs = sum(n == 2 for n in c.values())
        sets = sum(n >= 3 for n in c.values())
        toitoi = (
            pon
            and all(len({t // 4 for t in m}) == 1 for m in old_melds)
            and sets + pairs >= 5
        )
        if sh > before and not (toitoi or yak):
            continue
        roles = []
        if yaku:
            roles.append("役牌")
        if outside == 0:
            roles.append("断幺")
        if foreign == 0:
            roles.append("染手")
        if not roles and sh > 0:
            if toitoi:
                roles.append("对对和方向")
            if supply:
                roles.append("役牌后付")
            if can_flush and foreign <= 2 and colors[target] >= 7:
                roles.append("混一色方向")
            if simple_open and outside <= 2:
                roles.append("食断方向")
            if not roles and sh <= 2 and not pon:
                roles.extend(
                    pattern_roles(fixed, old_melds, [called] + [u // 4 for u in use], c)
                )
        keiten = sh == 0 and before > 0 and remaining <= 12
        if sh == 0:
            if not r["live"] or r["furiten"]:
                if not keiten:
                    continue
                roles = ["形式听牌"]
            elif not roles:
                roles = ["有役听牌"]
        if not roles:
            continue
        count = r["live"] if sh == 0 and not keiten else r["count"]
        hand_value = r["value"]
        # Legal post-call continuations only. No red-five or yaku giveaways
        # to gain one or two cosmetic outs.
        quality = (
            -sh * 24
            + min(22, count) * 0.74
            + log1p(hand_value / 1000) * 4
            + 1.8 * r["bonus"]
            - r["loss"] / 100
        )
        quality += 2.0 * yaku + 2 * (not outside) + 1.7 * (not foreign)
        if not yaku and sh and foreign and outside:
            quality -= min(
                6,
                2 * outside if simple_open else 6,
                2 * foreign if can_flush else 6,
                3 if anchors else 6,
            )
        possible.append(
            (
                quality,
                r,
                roles,
                anchors,
                supply,
                foreign,
                outside,
                toitoi,
                can_flush,
                yaku,
                keiten,
                count,
            )
        )
    if not possible:
        return None
    (
        _,
        r,
        roles,
        anchors,
        supply,
        foreign,
        outside,
        toitoi,
        can_flush,
        yaku,
        keiten,
        count,
    ) = max(possible, key=lambda z: z[0])
    sh = r["sh"]
    gain = before - sh
    value_pon = yak > 0
    turn = x.turn
    red = tile in RED
    dora = x.bonus[called] + red
    shift = x.last and x.rank == 4
    protect = x.last and x.rank <= 2
    simple = not outside
    high = menzen["bonus"] + dora >= 2
    established = bool(
        yaku or simple or not foreign or (sh == 0 and r["live"] and not r["furiten"])
    )
    needs = not established
    # A middle tile is kanchan. 3 from 12 and 7 from 89 complete penchan.
    bad_shape = not pon and (
        code == 39
        or (code == 40 and called % 9 == 2)
        or (code == 38 and called % 9 == 6)
    )
    left = Counter(u // 4 for u in available)
    chances = sum(
        left[u] for u in range(27) if u // 9 == called // 9 and abs(u - called) <= 2
    )
    double = any(x.yaku.count(j) >= 2 for j in anchors)
    points = r["value"]
    best_elsewhere = sum(max(z - x.scores[x.me], 0) > 8000 for z in x.scores)
    below = max((z for z in x.scores if z < x.scores[x.me]), default=-100000)
    lead = x.scores[x.me] - below
    race = any(o >= 2 for j, o in enumerate(x.opened) if j != x.me)
    xtra = 4 - x.seen[called]
    danger = r["loss"] / 500
    safer = min((z["loss"] for z in options if z["sh"] <= sh), default=r["loss"])
    opportunity = menzen["pairs"] >= 4 and menzen["seven"] <= before
    open_count = sum(x.opened[j] for j in range(4) if j != x.me)
    two_sided = not pon and not bad_shape
    effective = min(30, count)
    before_uke = x.before_uke
    inputs = {
        "副露基准": 1,
        "碰牌": pon,
        "是役牌碰": value_pon,
        "鸣后确保役牌": yaku > 0,
        "双风一鸣": yak == 2,
        "役牌最后一枚": value_pon and xtra == 0,
        "已另有役牌": menzen["strong"],
        "役牌后付": supply > 0,
        "役牌后付余张": min(4, supply),
        "后付双风": double,
        "鸣后断幺": simple,
        "食断余一幺九": simple_open and outside == 1,
        "染手已成": not foreign,
        "染手过渡": can_flush and foreign in (1, 2),
        "对对和路线": toitoi,
        "门清成本": closed,
        "已开门": not closed,
        "推进向听": gain,
        "能吃碰听": sh == 0,
        "一向听副露": sh == 1,
        "未提速": not gain,
        "无役鸣牌": needs,
        "无役非听": sh > 0 and needs,
        "鸣后有效张": log1p(effective),
        "鸣后受入": min(effective, 12) / 6,
        "鸣后空听": not count,
        "鸣牌质量": effective / (6 + sh * 6),
        "鸣前受入": min(50, before_uke) / 10,
        "鸣前受入对数": log1p(before_uke),
        "门前好形一向听": closed and before == 1 and before_uke >= 12,
        "鸣前听牌": not before,
        "门清两面": closed and two_sided,
        "拆两面": two_sided,
        "处理愚形": bad_shape,
        "改良搭子": chances / 2,
        "手中宝牌": min(3, menzen["bonus"]),
        "手中一宝": menzen["bonus"] == 1,
        "手中两宝": menzen["bonus"] == 2,
        "高打点": high,
        "鸣入宝牌": dora,
        "鸣入赤五": red,
        "鸣后打点": log1p(points / 1000),
        "听牌打点": log1p(points / 1000) if not sh else 0,
        "鸣牌破坏七对": opportunity,
        "七对退向听可碰": gain < 0,
        "七对转对对和": opportunity and toitoi,
        "七对有役牌对子": opportunity and value_pon,
        "七对退向听速度": gain < 0 and bool(yaku) and supply > 0,
        "三色鸣牌构想": "三色同顺方向" in roles,
        "一通鸣牌构想": "一气通贯方向" in roles,
        "全带幺构想": "全带幺方向" in roles,
        "末巡形式听牌": keiten and remaining <= 5,
        "距流局巡数": keiten * remaining / 4,
        "已受攻": pressure,
        "他家立直": pressure == 1,
        "鸣后放铳": min(3, danger),
        "鸣后最小失点": min(safer / 500, 2),
        "受压进听": (not sh) * pressure,
        "高打点受压": high * pressure,
        "受攻碰役牌": value_pon * pressure,
        "已有副露受压": (not closed) * pressure,
        "安牌留存": sum(
            1
            for u in left
            if any(ready == 1 and u in safe for _, ready, cost, safe in x.pressure)
        ),
        "对手已副露": min(3, open_count),
        "对手两副露": race,
        "副露场提速": race and gain,
        "终盘形式听牌": keiten,
        "鸣牌巡目": min(turn, 18) / 6,
        "早巡": turn <= 5,
        "中盘": 6 <= turn <= 11,
        "提前听牌": (not sh) * min(turn, 16) / 8,
        "一向听进度": (sh == 1) * min(turn, 16) / 8,
        "终盘非听": sh > 0 and remaining <= 10,
        "早巡役牌碰": value_pon and turn <= 5,
        "本家庄家": x.wind == 0,
        "南场收尾": x.last,
        "守位": protect,
        "追分": shift,
        "亲家续庄": x.wind == 0 and x.last,
        "末位亲家": x.wind == 0 and shift,
        "点差紧张": lead <= 4000,
        "大幅落后": best_elsewhere >= 2,
        "南四领先": x.last and x.kyoku % 4 == 3 and x.rank == 1,
        "顺位末位轻手": shift and not high and x.wind != 0,
        "副露已多": opened >= 2,
        "晚巡机会": remaining <= 15,
        "切断先和": gain and (race or turn >= 9) and sh <= 1,
        "形听役不足": keiten and (not r["live"] or r["furiten"]),
        "一向听不进": not gain and sh == 1,
        "远手役牌碰": value_pon and before >= 3,
        "碰掉唯一雀头": pon and menzen["pairs"] == 1,
        "重复牌消耗": any(u // 4 in left for u in use),
        "鸣后片和": sh == 0 and r["live"] < r["count"],
        "宽听五枚以上": sh == 0 and count >= 5,
        "已暗刻可鸣": bool(menzen["strong"]) and gain,
        "门前受入保留": closed and not gain,
    }
    from call_shape import expand

    expand(x, called, pon, menzen, available, r, anchors, roles, inputs)
    return {
        "inputs": inputs,
        "row": r,
        "roles": roles,
        "supply": supply,
        "anchors": sorted(anchors),
        "han": yak,
        "last": xtra == 0,
        "ready": established,
        "keiten": keiten,
        "benefit": gain,
    }


def decide(table, options, data, reading, remaining):
    from position import call_options, position
    from rule_weights import POINTS
    from strategy import A, efficiency, sh_label, tile

    x = position(table, reading, remaining)
    x.before_uke = sum(efficiency(x.hand, table.seen)[1].values())
    passing = next(a for a in options if a.action_type == A.PASS)
    choices = []
    notes = []
    for a in options:
        if a.action_type == A.DAIMINKAN:
            notes.append("大明杠会开放手牌并增加全场宝牌。")
            continue
        if a.action_type not in (A.CHI, A.PON):
            continue
        pon = a.action_type == A.PON
        code = 41 if pon else 38 + sum(t // 4 < a.tile // 4 for t in a.consume_tiles)
        name = (
            ("碰" if pon else "吃")
            + tile(a.tile)
            + "（用"
            + "、".join(map(tile, a.consume_tiles))
            + "）"
        )
        if name in notes:
            continue
        notes.append(name)
        y = offer(x, code, a.tile, a.consume_tiles, call_options(table, a))
        if y is None:
            continue
        row = y["row"]
        sh = row["sh"]
        weights = POINTS[
            "call_value"
            if pon and a.tile // 4 in table.yaku
            else "call_next"
            if x.opened[x.me]
            else "call_open"
        ]
        terms = {
            k: v * weights[k] for k, v in y["inputs"].items() if v and k in weights
        }
        risk = table.control.penalty(row["id"], sh)
        if risk and risk["critical"]:
            continue
        if risk:
            terms["防止助攻"] = -risk["cost"] * 0.25
        if table.threat >= 0.8 and sh >= 2:
            continue
        if (
            sh
            and y["inputs"]["已另有役牌"]
            and row["bonus"] >= 2
            and row["count"] >= 12
            and y["benefit"]
            and table.threat < 0.4
        ):
            terms["暗刻有役且高打点"] = 2.2
        quick = table.control.quick(row, x.base_sh, y["roles"])
        if quick:
            terms["小和截断"] = 2.3
            if row["count"] >= 16:
                terms["宽受入截断"] = 0.7
        score = sum(terms.values())
        choices.append((score, name, a, y, terms))
    if not choices:
        return passing, dict(
            data,
            action="过",
            reason="考虑了"
            + "、".join(notes)
            + "。没有兼顾向听、役种和安全的副露路线，选择过。",
            alternatives=notes,
        )
    score, name, a, y, terms = max(choices, key=lambda z: z[0])
    picked = score > 0
    row = y["row"]
    sh = row["sh"]
    main = sorted(terms.items(), key=lambda p: -abs(p[1]))
    reason = (name if picked else "过") + "。"
    reason += (
        ("可打" if picked else name + "后可打")
        + tile(row["id"])
        + "，从"
        + sh_label(x.base_sh)
        + "到"
        + sh_label(sh)
        + "，"
        + str(row["count"])
        + "枚进张。"
    )
    reason += "保留" + "、".join(y["roles"]) + "路线。"
    if y["han"]:
        reason += (
            ("双" if y["han"] == 2 else "")
            + tile(a.tile)
            + f"确保{y['han']}番，之后还可吃碰。"
        )
        if y["last"]:
            reason += "这是最后一枚。"
    if "役牌后付" in y["roles"]:
        reason += f"役牌还要成刻，合计{y['supply']}枚未见。"
    if "小和截断" in terms:
        reason += table.control.race + (
            "，争取小和截断。" if picked else "，小和截断的收益仍不足以开门。"
        )
    if "鸣后片和" in terms:
        reason += f"片和，{row['live']}枚能荣和。"
    positive = next(((k, z) for k, z in main if z > 0), None)
    negative = next(((k, z) for k, z in main if z < 0), None)
    if not y["ready"] and not y["keiten"]:
        reason += "这个方向仍要补役，不能保证吃碰后能荣和。"
    reason += f"相对过牌，副露净分{score:+.2f}。"
    if positive:
        reason += f"最大加分项是「{positive[0]}」{positive[1]:+.2f}。"
    if negative:
        reason += f"最大扣分项是「{negative[0]}」{negative[1]:+.2f}。"
    return a if picked else passing, dict(
        data,
        action=name if picked else "过",
        reason=reason,
        alternatives=notes,
        call_scores=[
            {
                "action": z[1],
                "discard": tile(z[3]["row"]["id"]),
                "outs": z[3]["row"]["count"],
                "sh": z[3]["row"]["sh"],
                "roles": z[3]["roles"],
                "score": round(z[0], 3),
                "terms": {k: round(v, 3) for k, v in z[4].items()},
            }
            for z in choices
        ],
    )
