"""Choices at tenpai: declaration, dama, a changed wait, or a retreat."""

from math import log1p

from extensions import KIND
from judgement import hand_plan, opposition, read_cut


def wait_quality(x, p, r, k, waiting, b):
    """Public blockers and what the opponents see, separate from safety of the cut."""
    if not waiting or r["furiten"] or not r["live"]:
        return
    c = p["counts"]
    my_river = x.rivers[x.me] | {k}
    bare = len(x.melds[x.me]) == 4
    single = len(waiting) == 1
    seven = p["seven"] == 0
    ready_rivers = [safe for i, _, _, safe in x.pressure if x.ready[i]]
    walls = thin = lines = edge = end = safe_outs = near = 0
    for j in waiting:
        copies = 4 - x.seen[j]
        if any(j in safe for safe in ready_rivers):
            safe_outs += copies
        if j >= 27:
            continue
        edge += int(j % 9 in (1, 7))
        end += int(j % 9 in (0, 8))
        for s in (-1, 1):
            if (j + 3 * s) // 9 != j // 9:
                continue
            lines += int(j + 3 * s in my_river)
            # Opponents cannot see our concealed copies. The candidate cut becomes public.
            visible = [x.seen[z] - c[z] + int(z == k) for z in (j + s, j + 2 * s)]
            walls += max(visible) == 4
            thin += max(visible) == 3
            near += sum(visible)
    b.update(
        {
            "裸单骑": bare,
            "裸单骑中张": bare and not (end or edge) and waiting[0] < 27,
            "裸单骑余张": bare * r["live"],
            "明壁旁听牌": walls,
            "薄壁旁听牌": thin,
            "待牌邻张在外": near / 8,
            "自河筋待": lines,
            "立直家现物待": safe_outs / 3,
            "端张待牌": end,
            "二八待牌": edge,
            "七对字牌待": seven and waiting[0] >= 27,
            "七对中张待": seven and waiting[0] < 27 and 2 <= waiting[0] % 9 <= 6,
            "七对带筋": seven and lines,
            "等待二枚切字牌": single
            and waiting[0] >= 27
            and x.seen[waiting[0]] - c[waiting[0]] == 2,
            "等待一枚切字牌": single
            and waiting[0] >= 27
            and x.seen[waiting[0]] - c[waiting[0]] == 1,
            "等待三元牌": single and waiting[0] >= 31,
            "等待生张客风": single
            and 27 <= waiting[0] <= 30
            and waiting[0] not in x.yaku
            and x.seen[waiting[0]] == 1,
        }
    )
    r["wait_profile"] = {"bare": bare, "walls": walls, "suji": lines, "safe": safe_outs}


def conditions(x, rows):
    """Use a single set of coefficients before and after a declaration."""
    p = hand_plan(x)
    rivals = list(opposition(x))
    dama = {r["id"]: r for r in rows if not r["reach"]}
    can_reach = any(r["reach"] for r in rows)
    own_open = x.opened[x.me]
    end = x.last and x.kyoku % 4 == 3
    lead = x.rank == 1
    threat = x.threat
    late = x.remaining <= 16
    dealer = x.wind == 0
    above = min(
        (
            s - x.scores[x.me]
            for i, s in enumerate(x.scores)
            if i != x.me and s >= x.scores[x.me]
        ),
        default=100000,
    )
    below = min(
        (
            x.scores[x.me] - s
            for i, s in enumerate(x.scores)
            if i != x.me and s <= x.scores[x.me]
        ),
        default=100000,
    )
    cheap = 5800 if dealer else 3900
    lim = 11600 if dealer else 7700
    for r in rows:
        t = r["id"]
        k = t // 4
        press = r["reach"]
        sh = r["sh"]
        tempo = sh == 0
        no = tempo and not press
        touch = dama.get(t, r)
        ok = tempo and touch["live"] > 0 and not touch["furiten"]
        full = ok and touch["live"] == touch["count"]
        points = r["value"] if tempo else 0
        concealed = touch["value"] if ok else 0
        outs = r["count"] if tempo else 0
        live = r["live"] if tempo else 0
        good = tempo and live >= 5
        waiting = [KIND[z] for z in r["waits"]] if tempo else []
        wide = len(waiting) >= 2
        bad = tempo and not good
        fur = r["furiten"]
        one = len(waiting) == 1
        end_wait = any(j >= 27 or j % 9 in (0, 8) for j in waiting)
        reach_safety = sum(x.ready[i] and k in safe for i, _, _, safe in x.pressure)
        last = x.turn >= 13
        share = min(1, x.turn / 18)
        a = {
            "原牌效": r["parts"][0] / 25,
            "听牌优先": tempo,
            "退向听": sh,
            "退向听受入": log1p(r["count"]) if sh else 0,
            "听牌枚数": outs / 4,
            "和牌余张": log1p(live),
            "可荣和张数": live / 4 if not fur else 0,
            "和牌种类": len(waiting),
            "等待五枚以上": good,
            "两枚以内": tempo and outs <= 2,
            "一枚以内": tempo and outs <= 1,
            "听牌空听": tempo and not outs,
            "立直宽听": press and good,
            "立直枚数": press * live / 5,
            "立直薄听": press and live <= 2,
            "立直好形多面": press and wide,
            "晚巡无役": last and tempo and not live,
            "晚巡退听": last and bool(sh),
            "终盘形听": x.remaining <= 8 and tempo,
            "立直战听牌": threat == 1 and tempo,
            "受攻保持听牌": threat * tempo,
            "听牌和率巡目": log1p(outs) * share,
            "立直高打点和牌数": press * log1p(live) * bool(points >= lim),
        }
        b = {
            "原牌形": r["parts"][1] / 10,
            "多面听": wide,
            "立直单种等待": press and one,
            "听幺九": end_wait,
            "听字牌": any(j >= 27 for j in waiting),
            "听役牌": any(j in x.yaku for j in waiting),
            "等待宝牌": any(x.bonus[j] for j in waiting),
            "七对单骑": p["seven"] == 0 and one,
            "字牌单骑候选": one and waiting[0] >= 27,
            "中张单种": one and waiting[0] < 27 and 2 <= waiting[0] % 9 <= 6,
            "振听": fur,
            "振听立直": fur and press,
            "振听静观": fur and no,
            "片和": tempo and 0 < live < outs,
            "片和缺口": (outs - live) / 4 if live else 0,
            "舍牌为刚摸入": x.draw is not None and x.draw // 4 == k,
            "听牌改良保门前": no and not own_open and not ok,
            "默听早巡保留变化": no and x.turn <= 5 and bad,
            "单种等待余量": one * live / 4,
            "单听有筋": one
            and any(
                abs(waiting[0] - z) == 3 and z // 9 == waiting[0] // 9 and z < 27
                for z in x.rivers[x.me]
            ),
            "听一四或六九": wide and end_wait,
            "默听仍有荣和": no and ok,
        }
        wait_quality(x, p, r, k, waiting, b)
        v = {
            "原打点": r["parts"][2] / 15,
            "立直宣言": press,
            "立直牌打点": press * log1p(points / 1000),
            "立直增值": press * (log1p(points / 1000) - log1p(concealed / 1000)),
            "可默听打点": press * log1p(concealed / 1000),
            "听牌荣和点数": log1p(points / 1000),
            "满贯以上": points >= lim,
            "可默听立直": press and ok,
            "默听已有高打点": press and concealed >= cheap,
            "默听满贯": press and concealed >= lim,
            "高打点窄听立直": press and bad and concealed >= cheap,
            "高打点宽听立直": press and good and concealed >= cheap,
            "默听可和全部": press and full,
            "默听无役": no and not live,
            "立直取得役": press and not touch["live"],
            "先制立直": press and threat < 0.5,
            "亲家立直": press and dealer,
            "立直七对": press and p["seven"] == 0,
            "牌内宝牌": min(4, r["bonus"]),
            "打宝牌": p["bonus"] - r["bonus"],
            "高点和牌张": log1p(points / 1000) * log1p(live) / 4,
            "早巡立直": press and x.turn <= 5,
            "立直巡目": press * share,
            "晚巡立直": press and last,
            "南场立直": x.last and press,
            "南场领先立直": x.last and lead and press,
            "南四领先立直": end and lead and press,
            "南四立直": end and press,
            "南四亲家立直": end and press and dealer,
            "末位立直": x.last and x.rank == 4 and press,
            "微差立直棒代价": x.last and press and below <= 1000,
            "和牌足够逆转": x.last and tempo and points >= above,
            "默听足够逆转": x.last and press and ok and concealed >= above,
            "末局默听有役": end and no and ok,
        }
        d = read_cut(x, rivals, k, p["counts"][k], tempo)
        d.update(
            {
                "原防守": r["parts"][3] / 20,
                "放铳代价": r["loss"] / 500,
                "立直受攻": press * threat,
                "追立直": press and threat == 1,
                "追立直有现物": press * reach_safety,
                "危险牌追立": press * r["loss"] / 500,
                "受攻有役默听": ok * no * threat,
                "宽听押牌": good * r["loss"] / 500,
                "低打点危险牌": bool(points < cheap) * r["loss"] / 500,
                "窄听追立": press and threat == 1 and bad,
                "打现物退向听": reach_safety * sh,
                "终局领先放铳": x.last * lead * r["loss"] / 500,
                "立直权保留": no and can_reach and late,
                "副露守听": tempo and own_open > 0,
                "晚巡听牌危险度": late * tempo * r["loss"] / 500,
                "越过他家": x.last and x.rank >= 3 and tempo,
            }
        )
        yield a, b, v, dict(d)
