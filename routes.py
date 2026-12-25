"""Competing routes. All comparisons use only the current player's public position."""

from collections import Counter
from math import log1p

from judgement import YAO
from structure import Structure


def restrict(counts, allowed, opened):
    """Minimum normal shanten after treating the other tiles as disposable."""
    return Structure(Counter({i: n for i, n in counts.items() if allowed(i)}), opened)


def yaku_links(material):
    """Tiles of an almost complete sanshoku, straight or iipeikou."""
    active = {k for k in material if k < 27}
    patterns = [set(), set(), set()]
    if len(active) >= 7:
        for s in range(3):
            wanted = set(range(9 * s, 9 * s + 9))
            if len(active & wanted) >= 7:
                patterns[0].update(active & wanted)
        for start in range(7):
            wanted = {i + s * 9 for i in range(start, start + 3) for s in range(3)}
            if len(active & wanted) >= 7:
                patterns[1].update(active & wanted)
    for k in active:
        if (
            k % 9 <= 6
            and material[k + 1]
            and material[k + 2]
            and sum(min(material[q], 2) for q in range(k, k + 3)) >= 5
        ):
            patterns[2].update(range(k, k + 3))
    return patterns


class Routes:
    def __init__(self, x, plan, shape, rows):
        self.x = x
        self.plan = plan
        self.c = plan["counts"]
        self.shape = shape
        self.sh = min(r["sh"] for r in rows)
        self.ordinary = min(shape.after(t)[0] for t in self.c)
        self.concentrated = False
        total = len(x.melds[x.me])
        exposure = [t // 4 for ms in x.melds[x.me] for t in ms]
        self.menzen = not x.opened[x.me]
        self.main = plan["main"]
        self.trim = None
        self.pure = None
        self.half = None
        self.links = yaku_links(plan["material"])
        self.threat = x.threat
        self.honors = sum(n for k, n in self.c.items() if k >= 27)
        self.off = plan["off"]
        if plan["outside"] <= 4 and not any(k in YAO for k in exposure):
            self.trim = restrict(self.c, lambda k: k not in YAO, total)
        if plan["flush"]:
            self.half = restrict(
                self.c, lambda k: k >= 27 or k // 9 == self.main, total
            )
            self.concentrated = self.half.after(None)[0] <= self.sh + 1
            if self.honors + self.off <= 4 and all(k < 27 for k in exposure):
                self.pure = restrict(self.c, lambda k: k // 9 == self.main, total)
        self.pair_case = plan["pairs"] >= 4 and plan["seven"] <= self.sh + 1
        self.pair_only = self.pair_case and plan["seven"] < self.ordinary
        self.live_pairs = {
            k: 4 - x.seen[k] for k, n in self.c.items() if n == 1 and x.seen[k] < 4
        }
        self.ground = min((r["loss"] for r in rows if r["sh"] == self.sh), default=0)
        self.max_outs = max(r["count"] for r in rows if r["sh"] == self.sh)
        self.max_value = max(r["value"] for r in rows if r["sh"] == self.sh)
        self.early = x.turn <= 6 and x.threat < 0.35

    def add(self, r, a, b, v, d, regular, seven, two, pairs):
        x, plan, c = self.x, self.plan, self.c
        k = r["id"] // 4
        n = c[k]
        value = x.yaku.count(k)
        honor = k >= 27
        outer = k in YAO
        middle = not honor and 2 <= k % 9 <= 6
        unseen = 4 - x.seen[k]
        excess = r["sh"] - self.sh
        uk = r["count"]
        progress = not excess
        relief = max(0, self.max_outs - uk) if progress else 0
        ordinary = regular == self.ordinary
        live = k in self.live_pairs
        relevant = self.early and self.sh <= 2
        overlap = self.shape.overlap(k) if regular <= 3 else None
        r["paths"] = {"面子手": regular}
        if self.pair_case:
            r["paths"]["七对子"] = seven
        a.update(
            {
                "常规退向听": regular - self.ordinary,
                "多出六枚以上受入差": max(0, relief - 6) / 5,
                "相对受入缺口": relief / max(1, self.max_outs),
                "同向听最佳受入": progress and uk == self.max_outs,
                "同向听窄手": progress and self.max_outs <= 9 and uk == self.max_outs,
                "中途受入缺口": relief * (x.turn >= 7) / 6,
                "高压受入差距": relief * x.threat / 6,
                "无役鸣后张数": log1p(uk)
                if progress and not self.menzen and not plan["strong"]
                else 0,
                "常规形二度受": bool(overlap and ordinary),
                "重叠两面并存": bool(overlap and two >= 2),
                "最大打点同受入": r["value"] == self.max_value
                and self.max_outs == uk
                and progress,
                "一向听进张质量": progress
                * (r.get("width") or 0)
                * min(1, uk / 12)
                / 4,
                "受入和后续兼顾": progress
                * (r.get("after") or 0)
                * min(1, uk / 24)
                / 12,
                "早巡舍宽取形": relevant * relief * (r.get("width") or 0) / 30,
                "无雀头两面": two * int(not pairs),
            }
        )
        if overlap:
            s, left, right, common = overlap

            def fmt(digits):
                return "".join(str(z + 1) for z in digits) + "万筒索"[s]

            r["overlap"] = (
                f"有一种拆法是{fmt(left)}和{fmt(right)}，都要用到{fmt(common)}。"
            )
        if self.pair_case:
            gap = regular - seven
            preferred = self.pair_only
            b.update(
                {
                    "五对拆对": n == 2 and plan["pairs"] == 5,
                    "七对领先拆对": preferred and n == 2,
                    "七对保暗刻": preferred and n >= 3,
                    "七对唯一近路": preferred and progress,
                    "七对单骑生张": preferred and live and unseen == 3,
                    "七对单骑见切": preferred and n == 1 and unseen <= 1,
                    "七对留端张": preferred and live and outer,
                    "七对留字牌": preferred and live and honor,
                    "七对避开中张": preferred and middle and n == 1,
                    "七对留客风": preferred and live and honor and not value,
                    "七对振听候选": n == 1 and k in x.rivers[x.me],
                    "七对与面子并行": gap == 0 and progress,
                    "七对有两面备选": preferred and two >= 1 and ordinary,
                    "七对备选余量": sum(z for j, z in self.live_pairs.items() if j != k)
                    / 6
                    if progress
                    else 0,
                    "七对复合鸣牌权": n >= 2 and bool(value and unseen),
                    "四对拆顺": n == 1 and plan["pairs"] == 4 and not ordinary,
                    "七对重叠剩张": unseen * int(preferred and n == 1),
                    "七对孤张被切": n == 1 and preferred and not unseen,
                }
            )
            v["七对牺牲宝牌"] = preferred * (plan["bonus"] - r["bonus"])
        if self.half:
            other = not honor and k // 9 != self.main
            sh = self.half.after(None if other else k)[0]
            r["paths"]["混一色或清一色"] = sh
            route = self.concentrated
            v.update(
                {
                    "混一色差距": sh - self.sh,
                    "混一色也进": sh == self.sh,
                    "混一色远张": other and sh > self.sh + 1,
                    "混一色切杂色": route and other,
                    "混一色副露潜力": route and other and bool(self.honors),
                    "混一色生字牌": route and live and honor,
                    "染手役牌可碰": route and bool(value) and n == 2 and unseen > 0,
                    "染手客风对子": route and not value and honor and n >= 2,
                    "染手杂色复数": route and other and n >= 2,
                    "主色已有八枚": other and plan["suits"][self.main] >= 8,
                    "混一色有役牌": other
                    and (plan["strong"] or any(c[i] >= 2 for i in x.yaku)),
                    "有余力做染手": other and self.early and self.sh >= 3,
                    "混一色最后异色": other and self.off == 1,
                    "杂色可作雀头": other and n == 2 and not pairs,
                }
            )
            if self.pure:
                full = self.pure.after(k if k // 9 == self.main else None)[0]
                r["paths"]["清一色"] = full
                v["清一色差距"] = full - self.sh
                v["清一色同向听"] = full == self.sh
        if self.trim:
            t = self.trim.after(None if outer else k)[0]
            r["paths"]["断幺九"] = t
            v.update(
                {
                    "断幺差距": t - self.sh,
                    "断幺同向听": t == self.sh,
                    "断幺可再鸣": not self.menzen and t == self.sh,
                    "断幺切孤幺九": n == 1 and outer and t <= self.sh + 1,
                    "断幺拆幺九对": n == 2 and outer and t <= self.sh + 1,
                    "断幺手牌有宝": t == self.sh and plan["bonus"] > 0,
                    "断幺兼顾两面": t == self.sh and two >= 2,
                }
            )
        straight, triple, twins = self.links
        v["一通缺至多两张"] = n == 1 and k in straight
        v["三色缺至多两张"] = n == 1 and k in triple
        v["一杯口缺至多一张"] = self.menzen and k in twins and n <= 2
        v["一杯口可作七对"] = self.pair_case and k in twins and n == 2
        d.update(
            {
                "推进行牌的额外风险": (r["loss"] - self.ground) / 500
                if progress
                else 0,
                "守位切现物": int(x.last and x.rank <= 2)
                * sum(k in safe for _, _, _, safe in x.pressure),
                "自家开门后危险牌": (not self.menzen) * r["loss"] / 500,
                "亲家有价值攻": (x.wind == 0) * (self.max_value >= 5800) * excess,
                "晚巡弃和拆暗刻": x.turn >= 11 and n >= 3 and x.threat >= 0.5,
            }
        )
