"""Public constraints on opening a hand: permissions, alternatives, safety and table position."""

from collections import Counter
from math import log1p

from judgement import YAO
from routes import restrict
from structure import Structure


def category(x, rows):
    if any(key == 41 and t // 4 in x.yaku for key, t, _, _ in rows):
        return "call_value"
    if x.opened[x.me]:
        return "call_next"
    return "call_open"


def expand(x, k, pon, hand, after, r, anchors, role, inputs):
    c = hand["counts"]
    total = len(x.melds[x.me])
    normal, m, t, two, pairs, sets = Structure(c, total).after(None)
    left = Counter(z // 4 for z in after)
    sh = r["sh"]
    new, completed, groups, sides, heads, triplets = Structure(left, total + 1).after(
        r["id"] // 4
    )
    dora = hand["bonus"]
    rush = x.turn >= 8
    late = x.remaining <= 18
    ready = x.threat == 1
    target = x.yaku.count(k)
    cheap = not dora and not inputs["鸣入宝牌"]
    gain = x.base_sh - sh
    close = sh <= 1
    cut = r["id"] // 4
    effective = r["live"] if not sh else r["count"]
    neighbors = sum(c[j] for j in range(27) if k // 9 == j // 9 and 0 < abs(k - j) <= 2)
    near_yaku = bool(
        target or inputs["鸣后确保役牌"] or inputs["鸣后断幺"] or inputs["染手已成"]
    )
    full = hand["seven"] <= x.base_sh + 1
    supply = inputs["役牌后付余张"]
    dead = sum(x.seen[z] >= 3 for z in anchors)
    # Alternative paths matter when a new call gives up a strong closed shape.
    args = {
        "门前面子": m,
        "原手两面": two,
        "门前雀头数": pairs,
        "原手四搭": m + t >= 5,
        "原手愚形": max(t - two - pairs, 0),
        "原手对子数": hand["pairs"],
        "无暗刻七对": sets == 0 and hand["pairs"] >= 4,
        "门清向听差": normal - x.base_sh,
        "打后面子": completed,
        "打后两面": sides,
        "打后对子": heads,
        "打后有头": heads > 0,
        "打后好形": sides > 0 and heads > 0,
        "打后愚形": max(0, groups - sides - heads),
        "打后暗刻": triplets,
        "打后差距": new - sh,
        "暗刻留存": triplets - sets,
        "碰役牌后无头": target and not heads,
        "进听前无头": not pairs and x.base_sh == 1,
        "两面损失": max(0, two - sides),
        "边坎张处理": not pon and inputs["处理愚形"] and gain,
        "没提速保两面": not gain and two <= sides,
        "两面有余": two >= 2 and m + t >= 5,
        "七对还原": full and hand["pairs"] >= 5,
        "保对碰潜力": hand["pairs"] >= 4 and not pon,
        "切牌可作役牌": x.yaku.count(cut) if left[cut] >= 2 else 0,
        "自身形状重叠": neighbors,
        "上家切嵌张": not pon and c[k] > 0,
        "同色役牌叠": inputs["染手过渡"] and supply,
        "后付仅一枚": supply == 1,
        "后付活对": supply and not dead,
        "后付第二组": len(anchors) >= 2,
        "单番开门": bool(near_yaku and cheap),
        "门清打点损失": dora >= 2 and m >= 2 and x.base_sh <= 1,
        "宝牌加速": (not cheap) and gain,
        "红宝共存": inputs["鸣入宝牌"] and dora,
        "打点不足不进听": cheap and sh >= 2,
        "三宝速攻": (dora + inputs["鸣入宝牌"] >= 3) and close,
        "一向听两宝": sh == 1 and dora >= 2,
        "非听无役宝牌": bool(sh and not near_yaku and dora),
        "听牌仅一枚": not sh and effective < 2,
        "听牌三枚以内": not sh and effective <= 3,
        "听牌形六枚以上": not sh and r["count"] >= 6,
        "一向听充足": sh == 1 and effective >= 12,
        "一向听狭窄": sh == 1 and effective <= 6,
        "吃碰听没进张": not sh and not effective,
        "面子手靠后": normal > 2,
        "进度不足": sh >= 3,
        "提速收益": gain * (min(3, sh) + 1),
        "一向听推进": sh == 1 and gain,
        "离听牌距离": sh,
        "吃碰后没役": sh > 0 and not near_yaku and not supply,
        "断幺未定": bool("食断方向" in role),
        "打后断幺幺九数": sum(n for z, n in left.items() if z in YAO) - int(cut in YAO),
        "鸣牌后只剩断幺": bool(
            inputs["鸣后断幺"] and not supply and not inputs["鸣后确保役牌"]
        ),
        "役牌原手强": target and x.base_sh == 1 and x.before_uke >= 10,
        "搭好愚形受入": min(4, x.before_uke / 4) if x.base_sh == 1 else 0,
        "鸣前孤立牌": sum(n == 1 and z >= 27 for z, n in c.items()),
        "终局安牌清空": ready and not inputs["安牌留存"],
        "避开危险张": not r["loss"] and ready,
        "立直下鸣听": ready and not sh,
        "立直下未听": ready and bool(sh),
        "被攻时有役": x.threat * near_yaku,
        "被攻时未开门": x.threat * int(not total),
        "八巡后强手": rush and dora >= 2,
        "八巡后进听": rush and not sh,
        "副露紧逼": x.threat >= 0.5 and not ready,
        "亲家受攻": x.threat and x.dealer == x.me,
        "副露对方亲家": x.opened[x.dealer] if x.dealer != x.me else 0,
        "高打点攻击": max(
            (cost * pressure for _, pressure, cost, _ in x.pressure), default=0
        )
        / 8000,
        "终局进听": late and not sh,
        "终局一向听": late and sh == 1,
        "终局是否推进": late and gain,
        "序盘一向听": x.turn <= 4 and sh == 1,
        "序盘非听": x.turn <= 4 and sh >= 2,
        "序盘非役牌": x.turn <= 4 and not target,
        "序盘役牌": x.turn <= 4 and target,
        "中盘强攻": 6 <= x.turn <= 10 and gain,
        "好形一鸣": x.seen[k] == 3 and two >= 2 and sh >= 1,
        "最后一枚": x.seen[k] == 4,
        "宝牌同色鸣": any(
            not y >= 27 and k // 9 == y // 9 for y in x.bonus if x.bonus[y]
        ),
        "南四追分": x.last and x.kyoku % 4 == 3 and x.rank == 4,
        "南三领先": x.last and x.kyoku % 4 == 2 and x.rank == 1,
        "末位差距": max(0, min(3, (sorted(x.scores)[1] - x.scores[x.me]) / 4000))
        if x.rank == 4 and x.last
        else 0,
        "名次竞争": x.rank in (2, 3) and x.last,
        "门清留立直": x.scores[x.me] >= 1000 and not total and x.turn < 14,
        "对子役牌原手": sum(c[j] >= 2 for j in x.yaku),
        "已有进张多": x.before_uke >= 20 and x.base_sh <= 2,
        "平向听受入差": (min(50, effective) - min(50, x.before_uke)) / 10
        if not gain
        else 0,
        "食断开放度": not any(c[j] >= 2 for j in YAO) and not target,
        "早巡弱手": cheap and x.turn <= 6 and sh > 0,
        "早巡已听": x.turn <= 5 and not sh,
        "自家领先": x.rank == 1,
        "自家落后": x.rank == 4,
        "点差守成": x.last and x.rank <= 2 and not sh,
    }
    inputs.update(args)
    left[cut] -= 1
    if not left[cut]:
        del left[cut]
    outsiders = [z for z in left if z in YAO]
    early = x.turn <= 5
    callable_pairs = [z for z, n in left.items() if n == 2 and x.seen[z] < 4]
    yak_pairs = [z for z in callable_pairs if z in x.yaku]
    all_yaku = sum(hand["material"][z] >= 3 for z in x.yaku)
    close_pairs = max(0, len(callable_pairs) - 1)
    smooth = effective >= (5 if sh == 0 else 12 if sh == 1 else 22)
    tanyao = inputs["鸣后断幺"] or "食断方向" in role
    has_yaku = inputs["鸣后确保役牌"]
    good_cost = bool(r["bonus"] >= 2 or (r["bonus"] and (target or has_yaku)))
    benefit = gain > 0
    after_step = min(1, x.turn / 14)
    open_late = total and late
    score_swing = x.scores[x.me] - sorted(x.scores, reverse=True)[min(x.rank, 3)]
    close_lead = x.last and x.rank < 4 and score_swing < 4800
    extra = {
        "吃碰后活对数": len(callable_pairs),
        "碰后有余对": pon and close_pairs,
        "碰后两组活役牌": pon and len(yak_pairs) >= 2,
        "一手多役牌": has_yaku and all_yaku >= 1,
        "役牌碰后有头": target and bool(heads),
        "对对和可连碰": inputs["对对和路线"] and close_pairs,
        "两面起手改吃碰": two >= 2 and not total and not pon,
        "碰对子不拆两面": pon and two == sides and not inputs["重复牌消耗"],
        "碰牌听愚形": pon and not sh and effective <= 4,
        "闭门高受入成本": not total and x.before_uke > 16 and not sh,
        "鸣前一向听速度": x.base_sh == 1 and x.before_uke / 12,
        "鸣前二向听速度": x.base_sh == 2 and x.before_uke / 24,
        "一向听提速听牌": x.base_sh == 1 and not sh and smooth,
        "一向听有头无两面": sh == 1 and heads and not sides,
        "鸣后一向听一面": sh == 1 and heads and sides == 1,
        "鸣后一向听双两面": sh == 1 and heads and sides >= 2,
        "鸣后二向听速度": sh == 2 and effective / 24,
        "副露一向听受入": sh == 1 and min(24, effective) / 12,
        "副露听牌受入": not sh and min(10, effective) / 5,
        "进张受损比": (effective + 1) / (effective + 1 + x.before_uke),
        "推进但不宽": benefit and not smooth,
        "进张好且有役": bool(near_yaku and smooth),
        "鸣后有役有头": bool(near_yaku and heads),
        "远手有役牌": bool(target and sh >= 2),
        "平向听供给": not gain and len(yak_pairs),
        "后付开门提速": benefit and bool(yak_pairs) and not has_yaku,
        "后付可再碰": bool(yak_pairs) and close_pairs and not has_yaku,
        "后付有头两面": bool(yak_pairs and heads >= 2 and sides),
        "后付余一枚听": inputs["鸣后片和"] and r["live"] == 1,
        "后付宝牌": bool(yak_pairs) and good_cost and not has_yaku,
        "早巡保证两番": early and has_yaku and good_cost,
        "巡目推进": benefit and after_step,
        "鸣后无役晚巡": inputs["无役鸣牌"] * after_step,
        "终盘早形听": x.remaining <= 12 and not sh and not r["live"],
        "鸣后余五张": x.remaining <= 5,
        "二副露赶听": open_late and not sh,
        "低打点速和": not sh and cheap and smooth,
        "高打点好形": smooth and good_cost,
        "高打点起手差": good_cost and x.base_sh >= 3,
        "副露留宝": min(4, r["bonus"]),
        "进张后放弃宝牌": max(0, dora + inputs["鸣入宝牌"] - r["bonus"]),
        "已副露提速听": bool(total and benefit and not sh),
        "终盘安牌进听": late and not sh and r["loss"] < 200,
        "强压安全进听": ready and not sh and r["loss"] < 200,
        "强压听牌损失": ready and not sh and r["loss"] / 500,
        "听牌价值与风险": (not sh)
        * (log1p(r["value"] / 1000) - log1p(r["loss"] / 200)),
        "先制威胁": sum(
            (p != x.me and x.opened[p] and rv.swaps > 0 and rv.consecutive >= 2)
            for p, rv in enumerate(x.reads)
        ),
        "对已换牌者刚通过": sum(
            pressure
            for p, pressure, _, safe in x.pressure
            if cut not in safe and cut in x.reads[p].recent and not x.ready[p]
        ),
        "亲家打点提速": x.wind == 0 and good_cost and benefit,
        "南场守微差": close_lead and benefit,
        "南四先和过关": x.last and x.kyoku % 4 == 3 and x.rank == 1 and sh <= 1,
        "末位需番": x.last
        and x.rank == 4
        and (sorted(x.scores)[1] - x.scores[x.me]) > r["value"] * 2,
    }
    if tanyao:
        simple = restrict(left, lambda z: z not in YAO, total + 1).after(None)[0]
        extra.update(
            {
                "食断同向听": simple == sh,
                "食断还差一步": simple == sh + 1,
                "食断含幺九对": any(left[z] >= 2 for z in outsiders),
                "食断剩浮字牌": bool(outsiders)
                and all(z >= 27 and left[z] == 1 for z in outsiders),
                "食断最后一组": len(outsiders) == 1,
                "食断宝牌路线": good_cost,
                "食断一宝": r["bonus"] == 1,
                "食断提速": benefit,
                "食断无头": not heads,
                "食断两面": sides,
                "食断提速听牌": not sh and benefit,
                "食断后半": after_step,
                "食断巡目打点": after_step * r["bonus"],
            }
        )
    inputs.update(extra)
