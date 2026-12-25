"""Additional hand-level criteria common to test fixtures and actual play."""

from math import log1p

from routes import Routes
from structure import Structure

NAMES = [str(i % 9 + 1) + "万筒索"[i // 9] for i in range(27)] + list("东南西北白发中")
KIND = {n: i for i, n in enumerate(NAMES)}


def phase(x):
    if any(p != x.me and x.ready[p] for p in range(4)):
        return "riichi"
    if x.threat >= 0.5:
        return "open"
    if x.base_sh == 1:
        return "near"
    return "middle" if x.base_sh == 2 else "far"


class Extensions:
    def __init__(self, x, plan, rows, rivals):
        self.x = x
        self.plan = plan
        self.counts = plan["counts"]
        self.rivals = rivals
        self.shapes = Structure(self.counts, len(x.melds[x.me]))
        self.routes = Routes(x, plan, self.shapes, rows)
        self.early = x.turn <= 5
        self.before = min(r["sh"] for r in rows)
        self.uk = max(r["count"] for r in rows if r["sh"] == self.before)
        self.worth = max(r["value"] for r in rows if r["sh"] == self.before)
        self.upgraded = plan["bonus"] >= 2 or self.worth >= 5200
        self.close = x.base_sh <= 1
        self.locked = sum(x.ready) > 0
        self.late = x.turn >= 10
        self.closed = not x.opened[x.me]
        self.yak = any(self.counts[i] >= 2 for i in x.yaku)
        self.n_open = sum(x.opened) - x.opened[x.me]
        self.cheap = self.worth < 3900
        self.top = x.last and x.rank <= 2
        self.chase = x.last and x.rank == 4
        self.min_loss = min(r["loss"] for r in rows)
        self.cards_in_play = any(x.rivers)
        self.dual = plan["seven"] <= x.base_sh + 1
        self.dealer = x.wind == 0
        self.safe_exists = any(
            all(k in r[3] for r in rivals if x.ready[r[0]]) for k in self.counts
        )
        self.have_dora = bool(plan["bonus"])
        self.known_dangerous = sum(
            1 for u in self.counts if u < 27 and u % 9 in (2, 3, 4, 5, 6)
        )
        self.suit_weight = [
            sum(1 for t in self.counts if t // 9 == s) for s in range(3)
        ]

    def add(self, r, a, b, v, d):
        x = self.x
        k = r["id"] // 4
        h = k >= 27
        c = self.counts
        n = c[k]
        edge = 0 if h else min(k % 9, 8 - k % 9)
        center = not h and edge >= 2
        term = not h and edge == 0
        drawn = x.draw is not None and x.draw // 4 == k
        post = r["sh"]
        change = post - self.before
        progress = not change
        uk = r["count"]
        regular, m, t, two, head, sets = self.shapes.after(k)
        pairs = self.plan["pairs"] - (n == 2)
        seven = 6 - pairs + max(0, 7 - len(c) + (n == 1)) if not x.melds[x.me] else 9
        twins = self.dual and self.plan["pairs"] >= 4
        seen = x.seen[k] - n
        val = x.yaku.count(k)
        dora = x.bonus[k] + (r["id"] in (16, 52, 88))
        late = self.late
        multiple = self.n_open >= 2
        # Ukeire from pairs can be completed via pon when there is a yaku.
        pon = hon = high = old = free = 0
        for name, num in r["waits"].items():
            u = KIND[name]
            if c[u] - (k == u) >= 2:
                pon += num
                if u in x.yaku:
                    hon += num
            if u in x.rivers[x.me] or u == k:
                old += num
            if x.bonus[u]:
                high += num
            if u < 27 and u % 9 >= 1 and u % 9 <= 7:
                free += num
        a.update(
            {
                "通常形向听": min(regular, 4),
                "面子手也进": regular == post,
                "固定面子": m,
                "足五块": m + t >= 5 and head > 0,
                "搭子余量": max(0, m + t - 5),
                "无头形": not head,
                "两面搭子数": two,
                "两面有雀头": two * bool(head),
                "刻子保留": sets,
                "搭子总数": t,
                "愚形搭子": max(0, t - two - head),
                "双向推进": regular == seven,
                "进张衰减": (uk / max(1, self.uk)) if progress else 0,
                "自身振听进张": old / 4 if progress else 0,
                "中张受入": free / 10 if progress else 0,
                "可碰进张": pon / 4 if progress else 0,
                "已副露可碰": pon / 4 if progress and not self.closed else 0,
                "役牌进张": hon / 3 if progress else 0,
                "摸宝进张": high / 4 if progress else 0,
                "最后一巡听牌": post == 0 and x.remaining <= 4,
                "终局受入": progress and x.remaining <= 7,
                "近巡受入": log1p(uk) * progress * (x.turn / 12),
                "高价值受入": log1p(uk) * progress * self.upgraded,
                "退向听避险": change * int(r["loss"] == 0),
                "保牌效": progress * self.closed,
                "鸣后受入宽度": log1p(uk) * progress * int(not self.closed),
                "高价值退向听": change * int(self.worth >= 8000),
                "晚巡高价值受入": progress * late * self.upgraded,
                "终盘受入代价": change * (x.remaining <= 12),
                "二次改良空间": (r["after"] or 0) * self.early / 12,
                "好形比率": (r["good"] or 0) / max(uk, 1),
                "听牌后剩余宽度": (r["width"] or 0) * self.upgraded / 5,
                "受入不足": progress and uk <= 4,
                "受入六枚以下": progress and uk <= 6,
                "中后巡好形": two * late,
                "受压保两面": two * x.threat,
                "未见一枚": progress and uk == 1,
            }
        )

        # Relative tile patterns are mirrored, never tied to a suit or seed.
        def offset(j):
            return c[k + j] if not h and k // 9 == (k + j) // 9 else 0

        p1, p2, p3, p4 = (offset(j) for j in (1, 2, 3, 4))
        m1, m2, m3, m4 = (offset(j) for j in (-1, -2, -3, -4))
        alone = not (p1 or p2 or m1 or m2) and n == 1
        plus = p1 and p2
        minus = m1 and m2
        seq = bool(plus or minus or (p1 and m1))
        at_side = bool((p1 and k % 9 in range(1, 7)) or (m1 and k % 9 in range(2, 8)))
        step = bool((p2 and not p1) or (m2 and not m1))
        bridge = bool((p2 and m2) or (m1 and p2) or (p1 and m2))
        fresh = 4 - x.seen[k]
        side_uke = 0
        open_adj = 0
        if not h:
            for delta in (-1, 1):
                u = k + delta
                if k // 9 != u // 9:
                    continue
                if offset(delta) and not offset(2 * delta) and not offset(-delta):
                    for step1 in (2 * delta, -delta):
                        w = k + step1
                        if k // 9 == w // 9:
                            side_uke += 4 - x.seen[w]
                if 0 < k % 9 < 8 and 0 < u % 9 < 8 and not c[u]:
                    open_adj += 4 - x.seen[u]
        b.update(
            {
                "孤立受入": alone and not h and progress,
                "未见重叠": fresh * (n == 2),
                "复合搭子中间": bridge,
                "完整顺子": seq,
                "可作两面": at_side,
                "连形两端": bool(plus and p3 or minus and m3),
                "五连形": bool(plus and p3 and p4 or minus and m3 and m4),
                "断开孤立两面": at_side and not seq and n == 1 and not step,
                "嵌张搭子": step,
                "可补两面邻张": open_adj / 4,
                "两面剩余进张": side_uke / 4,
                "边搭外侧": term and bool(p1 or m1),
                "边搭内侧": edge == 1
                and bool((p1 and k % 9 == 7) or (m1 and k % 9 == 1)),
                "边张复合形": term
                and bool((p2 and p3 and not p1) or (m2 and m3 and not m1)),
                "两嵌一体": bool((p2 and p4 and not p1) or (m2 and m4 and not m1)),
                "切对子固定两面": n == 2 and at_side,
                "切搭固定雀头": n == 1 and (p1 >= 2 or m1 >= 2 or p2 >= 2 or m2 >= 2),
                "四枚复合形": (p1 >= 2 or m1 >= 2) and n >= 2,
                "独立暗刻": n == 3 and not seq,
                "切第四枚": n == 4,
                "孤立的对子": n == 2 and not any((p1, p2, m1, m2)),
                "拆浮牌作雀头": alone and not head,
                "保留两暗刻": sets >= 2,
                "拆七对": n == 2 and twins and seven > regular,
                "七对优势": twins and seven < regular,
                "四对以上纵向": twins and n == 2,
                "七对子单骑字牌": twins and h and n == 1 and fresh > 0,
                "七对边张": twins and term and n == 1,
                "七对留对": twins and n >= 3,
                "七对重叠": twins * fresh * (n == 1),
                "七对单张宝牌": twins and dora and n == 1,
                "七对转面子": twins * regular,
                "新摸孤张": drawn and alone,
                "摸切同效": drawn and progress and uk == self.uk,
                "本巡摸切": drawn,
                "不再手出保形": drawn and late,
                "离散数牌": not h and self.suit_weight[k // 9] == 1,
                "暗刻相邻": p1 >= 3 or m1 >= 3,
                "分离搭子": bool(not (p1 or m1) and (p3 or m3)),
                "缺雀头孤张": alone and self.plan["pairs"] == 0,
                "头重叠候选": not head and n == 1 and seen == 0,
                "远手对子": n == 2 and self.before >= 3,
                "同色中张冗余": center and self.suit_weight[k // 9] >= 5,
            }
        )
        early = self.early
        honors = self.yak
        dead = seen >= 2
        cheap = self.cheap
        b.update(
            {
                "场风一枚切": k == 27 + x.round and seen == 1,
                "中盘生字牌": h and not seen and not early,
                "无役风": h and not val,
                "无役风生张": h and not val and not seen,
                "无役风一枚切": h and not val and seen == 1,
                "中盘客风": h and not val and not early,
                "中盘已切字牌": h and seen >= 1 and not early,
                "自风首巡": k == 27 + x.wind and x.turn == 1,
                "已开门孤字": h and not self.closed and n == 1,
                "重复役牌": bool(val) and n > 1,
                "同役牌对子": h and honors and n == 1,
                "役牌对子余张": val * fresh * (n == 2),
                "已具打点的役牌": bool(val and self.upgraded),
                "重叠机会": val * int(n == 1) * (fresh / 3) * max(0, 1 - x.turn / 12),
                "首巡字牌": h and x.turn == 1,
                "首巡幺九": term and x.turn == 1,
                "役牌紧缺": bool(val and n == 1 and not honors and not self.have_dora),
                "手牌价值低留自风": cheap and k == 27 + x.wind,
                "作雀头役牌": val and not head,
                "字牌摸切": h and drawn,
                "数牌生张": not h and not seen,
                "重叠仅一枚": n == 1 and fresh == 1,
                "早巡过熟字牌": h and dead and early,
                "字牌改良少": h and fresh == 0,
                "役牌未失效": h and val and not dead,
                "中盘字牌无进张": h and uk == self.uk and late,
                "孤立中张早切": early and center and alone,
                "一九先切": term and alone and not late,
                "孤张二八": alone and edge == 1,
                "孤张三七": alone and edge == 2,
                "孤张五": alone and edge == 4,
            }
        )
        foreign = self.plan["off"]
        main = self.plan["main"]
        dy = not h and k // 9 != main
        fl = self.plan["flush"]
        outside = self.plan["outside"]
        opened_last = not self.closed and not self.plan["strong"]
        v.update(
            {
                "断幺最后两张": (term or h) and outside <= 2,
                "两面断幺": (term or h) and outside <= 3 and two >= 1,
                "断幺字牌": h and outside <= 3,
                "已有役牌近听": (term or h) and self.plan["strong"],
                "副露消幺": (term or h) and opened_last,
                "手役未定役牌对": bool(opened_last and val and n == 2),
                "高价值打点": self.upgraded * log1p(r["value"] / 1000),
                "做染孤字": fl and h and n == 1,
                "混一色字牌对": fl and h and n >= 2,
                "强染异色": dy and fl and foreign <= 2,
                "染手异色宝牌": dy and fl and bool(dora),
                "多色孤张": dy and foreign >= 5 and alone,
                "役牌宝牌": bool(val) * dora,
                "早巡宝牌": dora * early,
                "中盘宝牌": dora * late,
                "本手超过两宝": dora * (self.plan["bonus"] >= 3),
                "宝牌复合形": dora * at_side,
                "对子宝牌": dora * (n >= 2),
                "暗刻拆宝": dora * (n >= 3),
                "摸来宝牌": dora * drawn,
                "一杯口邻接": n == 2 and seq,
                "三暗刻倾向": n >= 2 and sets >= 2,
                "可役雀头": head
                and any(self.counts[j] >= 2 and j != k for j in x.yaku),
                "一色通贯": not h and self.suit_weight[k // 9] >= 7 and n == 1,
            }
        )
        # Safe exits are valued more in a hand worth folding, less when pushing.
        d.update(
            {
                "多家副露下中张": multiple and center,
                "巡目压力": center * (x.turn / 12),
                "较大失点": log1p(r["loss"] / 100),
                "超出最低风险": log1p(max(0, r["loss"] - self.min_loss) / 100),
                "最低失点": r["loss"] == self.min_loss,
                "无估计失点": not r["loss"],
                "对手多家副露": multiple and h,
                "争一留安牌": self.top and (h or term),
                "领先失点": self.top * r["loss"] / 500,
                "追赶失点": self.chase * r["loss"] / 500,
                "押好形": self.upgraded * progress * (self.uk >= 10),
                "余四巡失点": r["loss"] / 500 * (x.remaining < 16),
                "弱手受攻维持向听": not self.upgraded
                and self.before >= 2
                and bool(x.threat >= 0.5)
                and progress,
                "安牌足时退向听": change and self.safe_exists and self.locked,
                "有牌可退时冒险": r["loss"] / 500 * (self.locked and self.safe_exists),
                "两副露以上失点": r["loss"] / 500 * multiple,
                "押听代价": r["loss"]
                / 500
                * (uk >= 9 and progress and self.before == 1),
            }
        )
        for p, ready, cost, safe, river, opened, flush, yaku, shown in self.rivals:
            reach = x.ready[p]
            recent = k in river.recent
            gen = k in safe
            if gen:
                d["有现物时牌效"] += int(reach and progress) * (log1p(uk) if uk else 0)
                d["立直现物退向听"] += reach * change
                d["现物为字牌"] += h * ready
                d["现物打中张"] += center * ready
                d["现物保留"] += ready * (self.before >= 2)
                d["庄家现物"] += ready * (p == x.dealer)
            elif recent:
                d["副露后未换牌"] += min(0.9, 0.2 + ready) * (opened > 0)
                d["通牌后连续摸切"] += min(0.9, 0.2 + ready) * (river.consecutive >= 2)
            if opened and not gen:
                d["他家已明示宝牌"] += min(4, shown) * int(center)
                d["疑似混一色字牌"] += bool(flush is not None and h and fresh >= 2)
                d["副露后换牌"] += bool(river.swaps and center)
                d["连摸切后未通过中张"] += bool(
                    k not in river.recent and center and river.consecutive >= 2
                )
            if reach and not gen:
                d["对立直无现物字牌"] += h
                d["切对立直生牌"] += not seen
                d["切对立直役牌"] += int(k in yaku)
                d["立直宣言牌相邻"] += int(
                    not h
                    and river.declaration_cut is not None
                    and k // 9 == river.declaration_cut // 9
                    and abs(k - river.declaration_cut) == 1
                )
                d["现物枯竭去对子"] += n >= 2 and not self.safe_exists
                d["立直无筋退向听"] += change * int(center)
                d["立直且本家远"] += int(center and self.before >= 2)
            if gen:
                continue
            # The last hand change resets the observation window. Do not adjust
            # locked safety or assume that a player must take a legal ron.
            if not reach:
                q = min(1, ready + 0.09 * min(3, opened))
                d["对手手出后通牌"] += q * recent * (river.last_change is not None)
                d["手出后未动牌"] += q * recent * min(river.consecutive, 4) / 4
                d["副露后再手出未通中张"] += q * bool(
                    center and not recent and river.swaps and opened
                )
                d["副露手出后字牌"] += q * bool(opened and river.swaps and h)
                if opened and river.after_call is not None:
                    initial = river.after_call
                    if not h and k // 9 == initial // 9:
                        d["吃后切牌跨筋"] += q * bool(
                            river.last_call == "chi" and abs(k - initial) == 3
                        )
                        d["吃碰后首切邻张"] += q * (abs(k - initial) in (1, 2))
                d["序盘多手出后生张"] += q * bool(
                    river.changes >= 4 and x.turn <= 9 and not seen
                )
            elif river.declaration_draw is not None:
                d["摸切立直下生牌"] += int(river.declaration_draw and not seen)
                d["手切立直后字牌"] += int(h and not river.declaration_draw)
            if not h:
                d["早巡外侧牌"] += ready * int(
                    any(
                        k // 9 == z // 9
                        and (
                            k < z < k + 3
                            if k % 9 < 3
                            else k - 3 < z < k
                            if k % 9 > 5
                            else False
                        )
                        for z in river.first[:4]
                    )
                )
                d["同色少切"] += ready * bool(
                    opened and center and not any(k // 9 == z // 9 for z in river.first)
                )
            if h and opened:
                d["役牌受攻生张"] += ready * (k in yaku and not seen)
        self.routes.add(r, a, b, v, d, regular, seven, two, head)
