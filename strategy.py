"""Explainable four-player policy. Inputs are a single seat's observation only."""

from collections import Counter
from math import exp, log2
from random import Random

from riichienv import ActionType as A
from riichienv import (
    Conditions,
    HandEvaluator,
    Meld,
    MeldType,
    calculate_shanten,
    check_riichi_candidates,
)

from calling import decide as decide_call
from control import Control
from honors import profile
from judgement import nine_terminals
from placement import consider_pass
from river import Reading
from scoring import calibrate, explain_choice
from shape import Continuations
from theory import blocks, retained_ryanmen, trace

RED = {16, 52, 88}
WINDS = "东南西北"
HONORS = "东南西北白发中"
KINDS = [str(i % 9 + 1) + "万筒索"[i // 9] for i in range(27)] + list(HONORS)
ORPHANS = {0, 8, 9, 17, 18, 26, *range(27, 34)}
NAMES = {
    "dahai": "打",
    "chi": "吃",
    "pon": "碰",
    "daiminkan": "大明杠",
    "ankan": "暗杠",
    "kakan": "加杠",
    "reach": "立直",
    "none": "过",
    "hora": "和牌",
    "ryukyoku": "九种九牌",
}


def tile(t):
    return ("赤" if t in RED else "") + KINDS[t // 4]


def dora(k):
    if k < 27:
        return k // 9 * 9 + (k + 1) % 9
    return 27 + (k - 26) % 4 if k < 31 else 31 + (k - 30) % 3


def mjkind(pai):
    return (
        27 + "ESWNPFC".index(pai)
        if len(pai) == 1
        else "mps".index(pai[1]) * 9 + int(pai[0]) - 1
    )


def efficiency(hand, seen):
    sh = calculate_shanten(hand)
    waits = {}
    for k in range(34):
        if seen[k] < 4 and calculate_shanten(hand + [k * 4]) < sh:
            waits[k] = 4 - seen[k]
    return sh, waits


def danger(kind, safe, seen):
    """Risk factors relative to a single ready hand, not calibrated probabilities."""
    if kind in safe:
        return 0, "现物"
    if kind >= 27:
        return [0.62, 0.52, 0.24, 0.075, 0.025][seen[kind]], f"字牌已见{seen[kind]}枚"
    r = kind % 9
    # Each direction corresponds to a possible two-sided wait.
    directions = [1] if r <= 2 else [-1] if r >= 6 else [-1, 1]
    suji = sum(kind + s * 3 in safe for s in directions)
    walls = sum(any(seen[kind + s * i] == 4 for i in (1, 2)) for s in directions)
    base = [0.58, 0.74, 0.85, 1, 1, 1, 0.85, 0.74, 0.58][r]
    tags = []
    if suji:
        tags.append("筋" if suji == len(directions) else "片筋")
        base *= 0.42 if suji == len(directions) else 0.76
    if walls:
        tags.append("壁")
        base *= 0.48 if walls == len(directions) else 0.8
    return base, "、".join(tags) or "无筋"


def distribution(scores, temperature):
    if temperature == 0:
        return [float(i == scores.index(max(scores))) for i in range(len(scores))]
    if temperature < 0:
        raise ValueError("Negative temperature")
    weights = [exp((s - max(scores)) / temperature) for s in scores]
    return [v / sum(weights) for v in weights]


def close_choices(rows, mode, locked=False):
    """Small bounded probabilities for the two nearest alternatives, never the tail."""
    probs = [1.0] + [0.0] * (len(rows) - 1)
    if locked:
        return probs
    best = rows[0]
    for i, row in enumerate(rows[1:3], 1):
        gap = round(best["score"] - row["score"], 2)
        if gap > (4 if i == 1 else 1):
            continue
        if row["sh"] > best["sh"] or (row["furiten"] and not best["furiten"]):
            continue
        if row["sh"] == 0 and best["live"] and not row["live"]:
            continue
        if mode == "弃和" and row["loss"] > best["loss"]:
            continue
        risk = row.get("control")
        if risk and (
            risk["critical"]
            or risk["cost"] >= 1 + (best.get("control") or {}).get("cost", 0)
        ):
            continue
        honor = row.get("honor")
        if (
            honor
            and (honor["han"] == 2 or honor["held"] == 2)
            and row["count"] <= best["count"]
            and honor["penalty"] > (best.get("honor") or {}).get("penalty", 0)
        ):
            continue
        if any(
            "立直" in a and "现物" in a and "现物" not in b
            for a, b in zip(best["safety"], row["safety"])
        ):
            continue
        probs[i] = round(0.05 * exp(-gap / 2) if i == 1 else 0.01 * exp(-gap), 6)
    probs[0] = round(1 - sum(probs[1:]), 6)
    return probs


class Table:
    def __init__(self, o, passed, remaining=70, *, composite=True):
        self.composite = composite
        self.o, self.me = o, o.player_id
        self.wind = (self.me - o.oya) % 4
        self.yaku = [27 + self.wind, 27 + o.round_wind, 31, 32, 33]
        self.bonus = Counter(dora(t // 4) for t in o.dora_indicators)
        self.melds = o.melds[self.me]
        self.rivers = [{x // 4 for x in river} for river in o.discards]
        self.turn = getattr(o, "problem_turn", len(o.discards[self.me]) + 1)
        # Physical ids prevent double-counting a called tile in both river and meld.
        self.visible = set(o.hand + o.dora_indicators)
        for river, calls in zip(o.discards, o.melds):
            self.visible.update(river)
            for m in calls:
                self.visible.update(m.tiles)
        if hasattr(o, "visible_ids"):
            self.visible = o.visible_ids
        self.seen = Counter(t // 4 for t in self.visible)
        self.future = Continuations(self)
        self.base_sh = calculate_shanten(o.hand)
        self.rank = sorted(range(4), key=lambda p: (-o.scores[p], p)).index(self.me) + 1
        self.late = o.round_wind > 1 or (o.round_wind == 1 and o.kyoku_index % 4 >= 2)
        self.pressure = []
        for i in range(4):
            if i == self.me:
                continue
            riichi = o.riichi_declared[i]
            opened = sum(m.opened for m in o.melds[i])
            ready = (
                1
                if riichi
                else min(
                    0.88,
                    0.011 * self.turn
                    + 0.17 * opened
                    + 0.037 * max(0, self.turn - 8)
                    + 0.022 * opened * max(0, self.turn - 6),
                )
            )
            cost = (
                (8000 if i == o.oya else 5400)
                if riichi
                else (5300 if i == o.oya else 3600)
            )
            cost += 1100 * sum(
                self.bonus[t // 4] + (t in RED) for m in o.melds[i] for t in m.tiles
            )
            self.pressure.append((i, ready, cost, self.rivers[i] | passed[i]))
        if hasattr(o, "problem_turn"):
            self.pressure = []
        self.threat = max((p[1] for p in self.pressure), default=0)
        self.control = Control(self, remaining)
        self.honors = profile(self) if len(o.hand) % 3 == 2 else {}
        self.context = f"{self.turn}巡 · 第{self.rank}位"
        if self.threat == 1:
            self.context += " · 他家立直"

    def risk(self, t):
        loss, notes = 0, []
        for i, ready, cost, safe in self.pressure:
            factor, tag = danger(t // 4, safe, self.seen)
            loss += (
                ready
                * factor
                * 0.13
                * (cost + 1100 * (self.bonus[t // 4] + (t in RED)))
            )
            notes.append(
                f"{WINDS[(i - self.o.oya) % 4]}家{tag}"
                + ("（立直）" if ready == 1 else "")
            )
        return round(loss), notes

    def value(self, hand, melds):
        tiles = hand + [t for m in melds for t in m.tiles]
        counts = Counter(t // 4 for t in tiles)
        closed = not any(m.opened for m in melds)
        yakuhai = sum(counts[k] >= 3 for k in self.yaku)
        simples = sum(counts[k] for k in ORPHANS)
        bonus = sum(self.bonus[t // 4] + (t in RED) for t in tiles)
        # An isolated honor dora still needs a pair. Discount it further when dead.
        stranded = sum(
            self.bonus[k] * (0.8 if self.seen[k] < 3 else 1)
            for k, n in counts.items()
            if k >= 27 and n == 1
        )
        han = (1.25 if closed else 0) + yakuhai + bonus - stranded
        han += sum(0.2 * (4 - self.seen[k]) for k in self.yaku if counts[k] == 2)
        han += max(0, 0.9 - 0.32 * simples)
        suits = Counter(t // 36 for t in tiles if t < 108)
        if len(suits) == 1:
            han += 2 + closed
        return (
            round(min(8000, 1000 * 2 ** (han - 1)) * (1.5 if self.wind == 0 else 1)),
            bonus,
            stranded,
        )

    def tenpai(self, hand, melds, waits, reach, discard):
        evaluator = HandEvaluator(hand, melds)
        furiten = bool(
            set(evaluator.get_waits()) & (self.rivers[self.me] | {discard // 4})
        )
        points = live = 0
        for k in waits:
            # Average over unseen copies including the red five if applicable.
            for t in range(k * 4, k * 4 + 4):
                if t in self.visible:
                    continue
                c = Conditions(
                    riichi=reach, player_wind=self.wind, round_wind=self.o.round_wind
                )
                r = evaluator.calc(t, self.o.dora_indicators, c)
                if r.is_win:
                    points += r.ron_agari
                    live += 1
        return round(points / max(1, live)), live, furiten

    def evaluate(self, hand, melds, t, reach=False):
        sh, waits = efficiency(hand, self.seen)
        count = sum(waits.values())
        loss, safety = self.risk(t)
        value, bonus, stranded = self.value(hand, melds)
        live, furiten = count, False
        if sh == 0:
            value, live, furiten = self.tenpai(hand, melds, waits, reach, t)
        # Good connectors are more expensive to throw away at equivalent speed.
        k = t // 4
        shape = 0
        if k < 27:
            shape = [0, 1.3, 2.6, 3, 3, 3, 2.6, 1.3, 0][k % 9]
            shape += sum(
                2.6 if abs(u // 4 - k) == 1 else 1
                for u in hand
                if u // 36 == t // 36 and abs(u // 4 - k) <= 2
            )
        honor = self.honors.get(k) if sh > 0 else None
        two_sided = None
        if (
            self.composite
            and sh in (1, 2)
            and sh == self.base_sh
            and not self.bonus[k]
            and self.threat < 0.35
            and melds is self.melds
        ):
            two_sided = retained_ryanmen(hand, k, waits)
        width = after = good = None
        routes = []
        future_loss = 0
        if sh in (1, 2) and sh <= self.base_sh and melds is self.melds:
            average, good, routes, future_loss, projected = self.future.project(
                hand, waits, t, sh, melds
            )
            if sh == 1:
                width = average
                value = projected
            else:
                after = average
        raw = count * (3.4 if sh == 0 else 1.32 if sh == 1 else 0.63)
        speed = -sh * 38 + min(26, raw) + 0.22 * max(0, raw - 26)
        if width is not None:
            shape = 0.12 * shape - 2.8 * width - 0.13 * good
        if after is not None:
            shape = 0.8 * shape - 1.18 * after
        relief = (0.12 if sh == 1 else 0.8) if two_sided else 0
        shape -= relief
        if honor:
            shape += honor["penalty"]
        if sh == 0:
            speed -= (
                (count - live) * 2.5 + (18 if furiten else 0) + (50 if not count else 0)
            )
        elif not count:
            speed -= 28
        payoff = (
            6.0 * log2(1 + value / 1000) + 2.8 * (bonus - stranded) - 6 * future_loss
        )
        if width is not None:
            payoff = 14 * log2(1 + value / 1000)
            speed = -38 + 22 * log2(1 + count / 14)
            if not count:
                speed -= 28
        if reach:
            payoff += 6 if count >= 4 else 2
            if self.late and self.rank == 1:
                payoff -= 10
            if furiten or not count:
                payoff -= 20
        return {
            "tile": tile(t),
            "id": t,
            "reach": reach,
            "sh": sh,
            "count": count,
            "width": width,
            "after": after,
            "good": good,
            "routes": routes,
            "waits": {KINDS[k]: v for k, v in waits.items()},
            "value": value,
            "live": live,
            "furiten": furiten,
            "bonus": bonus,
            "loss": loss,
            "safety": safety,
            "honor": honor,
            "ryanmen": two_sided,
            "relief": relief,
            "components": [speed, -shape, payoff, -loss / 100],
        }

    def rank_rows(self, rows):
        best = min(rows, key=lambda x: (x["sh"], -x["count"]))
        sh = best["sh"]
        push = (
            sh == 0
            and not best["furiten"]
            and (best["count"] >= 5 or best["value"] >= 5200)
        )
        protect = self.late and self.rank <= 2
        chase = self.late and self.rank == 4
        defense = 1.1 if push else 2.8 if sh == 0 else 5.4 if sh == 1 else 9.5
        if sh == 1 and best["value"] >= 5200 and best["count"] >= 12:
            defense *= 0.55
        if self.threat < 0.5:
            defense *= 0.12 + 0.6 * self.threat
        if self.threat == 1 and sh == 0 and best["count"] <= 3 and best["value"] < 3900:
            defense *= 2.1
        defense *= 1.6 if protect else 0.55 if chase else 1
        folding = (
            self.threat >= 0.74
            and not chase
            and (
                sh >= 2
                or (sh == 1 and (best["value"] < 3600 or self.turn >= 12))
                or (protect and sh > 0)
            )
        )
        weights = [
            0.19 if folding else 1,
            0.25 if folding else 1,
            0.22 if folding else 1.2 if chase else 1,
            round(defense, 2),
        ]
        # A wide, stable one-shanten can discard a future dangerous tile early.
        # Require identical live outs, wait quality and value before sacrificing flexibility.
        for row in rows:
            row["early"] = False
            if row["width"] and row["width"] >= 6 and self.threat < 0.35:
                equivalents = [
                    r
                    for r in rows
                    if r is not row
                    and all(r[f] == row[f] for f in ("waits", "value", "width", "good"))
                ]
                k = row["id"] // 4
                if (
                    equivalents
                    and k < 27
                    and 2 <= k % 9 <= 6
                    and any(
                        (r["id"] // 4 >= 27 or r["id"] // 4 % 9 in (0, 1, 7, 8))
                        for r in equivalents
                    )
                ):
                    row["components"][1] += 1.3
                    row["early"] = True
        for row in rows:
            if row["reach"]:
                dama = next(
                    (x for x in rows if not x["reach"] and x["id"] == row["id"]), None
                )
                if dama and dama["live"] == dama["count"] and dama["live"]:
                    # Leave the option to retreat, especially with an already valuable hand.
                    threshold = 7700 if self.wind == 0 else 5200
                    if dama["value"] >= threshold and not chase:
                        row["components"][2] -= 11
                    if self.turn >= 15 or self.threat == 1:
                        row["components"][2] -= 8
                    if protect and not row["furiten"]:
                        row["components"][2] -= 7
            if folding and any("立直" in s and "现物" not in s for s in row["safety"]):
                row["components"][3] -= 1.5
            row["parts"] = [
                round(v * w, 2) for v, w in zip(row.pop("components"), weights)
            ]
            row["score"] = round(sum(row["parts"]), 2)
        self.control.apply(rows, folding)
        rows.sort(key=lambda r: -r["score"])
        return (
            weights,
            "弃和"
            if folding
            else "押听"
            if push and self.threat >= 0.5
            else "攻守兼顾"
            if self.threat >= 0.5
            else "进攻",
        )


def sh_label(sh):
    return "听牌" if sh == 0 else f"{sh}向听"


def label(row):
    return ("立直打" if row["reach"] else "打") + row["tile"]


def explain(row, rows, mode, locked):
    if locked:
        return "已经立直，这巡不能换听，只能摸切" + row["tile"] + "。"
    detail = f"{label(row)}后{sh_label(row['sh'])}，{len(row['waits'])}种有效牌，共{row['count']}枚未见。"
    if row["furiten"]:
        detail += "舍牌振听，只能自摸。"
    if row["sh"] == 0 and not row["live"] and row["count"]:
        detail += "未见的和牌张暂时都没有荣和役。"
    elif row["sh"] == 0 and row["live"] < row["count"]:
        detail += f"片和，只有{row['live']}枚满足荣和役条件。"
    if row.get("ryanmen"):
        detail += row["ryanmen"]
    if row.get("calibrated"):
        return detail + explain_choice(row, rows, mode)
    if row["reach"]:
        detail += "立直增加一番，代价是交出一千点并锁定手牌。"
    other = next((x for x in rows if x is not row), None)
    if not other:
        return detail + "这是唯一可选的舍牌。"
    deltas = [a - b for a, b in zip(row["parts"], other["parts"])]
    i = max(range(4), key=lambda i: deltas[i])
    if row is not rows[0]:
        detail += (
            f"这次抽到第{rows.index(row) + 1}选，概率 {row['prob']:.2%}。"
            f"首选{label(other)}，分差 {other['score'] - row['score']:.2f}。"
        )
    elif max(deltas) <= 0.001:
        detail += "与" + label(other) + "同分，按固定顺序排名。"
    else:
        why = [
            f"另一方案是{sh_label(other['sh'])}、{other['count']}枚进张",
            "能保留更多相邻牌或有用的孤张",
            f"保留{row['bonus']}枚宝牌加成，估计打点{row['value']}，另一方案{other['value']}",
            f"单打估计失点从{other['loss']}降至{row['loss']}",
        ]
        if other.get("control", {}).get("cost", 0) > row.get("control", {}).get(
            "cost", 0
        ):
            why[3] = "减少对手利用舍牌提速或加番的机会"
        elif row["loss"] >= other["loss"]:
            why[3] = "优先处理对立直家安全的牌"
        if row["early"]:
            why[1] = "进张、听牌宽度和估计打点相同，趁场上压力小先处理将来较难打的中张"
        if other.get("honor") and not row.get("honor"):
            why[1] = "保留" + other["honor"]["name"] + "的碰牌机会"
        if row["after"] and other["after"] and row["after"] > other["after"]:
            why[1] = (
                f"进张后的一向听平均还有{row['after']}枚进张，另一方案约{other['after']}枚"
            )
        if row["width"] and other["width"] and row["width"] > other["width"]:
            why[1] = f"进张后平均可听{row['width']}枚，另一方案约{other['width']}枚"
        detail += f"和{label(other)}相比，主要优势在{['牌效', '牌形', '打点', '防守'][i]}，{why[i]}。"
    if row["routes"] and other and row["sh"] == other["sh"] and other["routes"]:
        alt = {(r["draw"], r["drawRed"]): r for r in other["routes"]}
        common = [r for r in row["routes"] if (r["draw"], r["drawRed"]) in alt]
        if common:
            route = max(
                common, key=lambda r: r["outs"] - alt[r["draw"], r["drawRed"]]["outs"]
            )
            second = alt[route["draw"], route["drawRed"]]
            if route["outs"] > second["outs"] + 1 and not route["furiten"]:
                result = "可听" if row["sh"] == 1 else "还有进张"
                cut = ("赤" if route["red"] else "") + KINDS[route["cut"]]
                draw = ("赤" if route["drawRed"] else "") + KINDS[route["draw"]]
                detail += f"例如摸{draw}再打{cut}，{result}{route['outs']}枚，另一方案是{second['outs']}枚。"
            elif row["sh"] == 1 and row["value"] > other["value"]:
                route = max(
                    common,
                    key=lambda r: r["points"] - alt[r["draw"], r["drawRed"]]["points"],
                )
                second = alt[route["draw"], route["drawRed"]]
                if route["points"] > second["points"] + 800 and not (
                    route["furiten"] or second["furiten"]
                ):
                    draw = ("赤" if route["drawRed"] else "") + KINDS[route["draw"]]
                    cut = ("赤" if route["red"] else "") + KINDS[route["cut"]]
                    roles = "、".join(route["roles"])
                    detail += (
                        f"例如摸{draw}打{cut}，"
                        + (f"有{roles}，" if roles else "")
                        + f"听{route['outs']}枚，均值{route['points']}点，另一方案{second['points']}点。"
                    )
    feed = row.get("control") or {}
    alt_feed = other.get("control") or {}
    for r in rows:
        if (
            r.get("control", {}).get("critical")
            and r["tile"] not in (row["tile"], other["tile"])
            and not r["reach"]
        ):
            detail += f"扣住{r['tile']}。" + r["control"]["note"]
    if alt_feed.get("cost", 0) > feed.get("cost", 0) and (
        i == 3 or alt_feed["cost"] >= 0.3
    ):
        detail += f"若{label(other)}，" + alt_feed["note"]
    elif feed and (feed["critical"] or feed["cost"] >= 0.5):
        detail += "这张也有助攻风险。" + feed["note"]
    if row.get("honor"):
        h = row["honor"]
        detail += f"放弃{h['name']}的{h['han']}番潜力，牌形已扣{h['penalty']:g}分。"
        if row["sh"] == 1 and h["held"] == 1:
            detail += "这张还是孤张，要先摸成对才有机会碰，当前已一向听。"
    elif mode != "弃和":
        kept = max(
            (
                r["honor"]
                for r in rows
                if r.get("honor")
                and r["sh"] == row["sh"]
                and not r.get("control", {}).get("critical")
            ),
            key=lambda h: h["penalty"],
            default=None,
        )
        if kept:
            detail += "保留鸣牌权。" + kept["note"]
    if mode == "弃和":
        dangers = "、".join(s for s in row["safety"] if "立直" in s)
        detail += (
            dangers or "他家副露或巡目偏晚"
        ) + "，当前手牌不宜追，优先降低放铳风险。"
    if not row["reach"] and any(r["reach"] and r["id"] == row["id"] for r in rows):
        detail += "选择默听，保留下巡换牌或撤退的机会。"
    return detail


class Rules:
    def __init__(
        self,
        seed=0,
        temperature=None,
        *,
        control=True,
        composite=True,
        calibrated=True,
        revised=None,
        placement=None,
        tactics=False,
    ):
        self.composite = composite
        self.calibrated = calibrated
        # Explicit True/False also support reproducing the original V8/V7 games.
        self.revised = calibrated and bool(revised)
        self.tactics = calibrated and tactics
        self.placement = calibrated and (
            revised is not False if placement is None else placement
        )
        self.rng, self.temperature = Random(seed), temperature
        self.control_enabled = control
        self.pending = None
        self.reset()

    def reset(self):
        self.reading = Reading()
        self.reach_turn = None
        self.passed = [set() for _ in range(4)]
        self.locked = set()
        self.pending = None
        self.remaining = 70

    def choose(self, o):
        for e in o.events:
            if e["type"] == "start_kyoku":
                self.reset()
            elif e["type"] == "tsumo":
                self.remaining -= 1
            elif e["type"] == "reach" and e["actor"] == o.player_id:
                self.reach_turn = self.reading.seats[o.player_id].cuts + 1
            elif e["type"] == "reach_accepted":
                self.locked.add(e["actor"])
            elif e["type"] == "dahai":
                for i in self.locked:
                    self.passed[i].add(mjkind(e["pai"]))
            self.reading.feed(e)
        table = Table(
            o,
            self.passed,
            self.remaining if self.control_enabled else 0,
            composite=self.composite,
        )
        options = o.legal_actions()
        data = {
            "context": table.context,
            "turn": table.turn,
            "rank": table.rank,
            "remaining": self.remaining,
        }
        for a in options:
            if a.action_type in (A.TSUMO, A.RON):
                if self.placement:
                    refused = consider_pass(
                        table, options, self.remaining, self.reach_turn
                    )
                    if refused:
                        action, reason, ceiling = refused
                        record = dict(
                            data,
                            reason=reason,
                            action="过",
                            ceiling=ceiling,
                            mode="避四",
                        )
                        if action.action_type == A.DISCARD:
                            rest = list(o.hand)
                            rest.remove(action.tile)
                            locked = o.riichi_declared[o.player_id]
                            row = table.evaluate(rest, table.melds, action.tile, locked)
                            weights, _ = table.rank_rows([row])
                            row["prob"] = 1
                            record.update(
                                action="摸切" + tile(action.tile),
                                rows=[row],
                                chosen=0,
                                locked=locked,
                                weights=weights,
                            )
                        return action, record
                name = "自摸" if a.action_type == A.TSUMO else "荣和"
                return a, dict(
                    data,
                    action=name,
                    reason="已满足" + name + "条件，按和牌优先规则收下本局点数。",
                )
        if self.pending:
            t, record = self.pending
            self.pending = None
            action = next(
                a for a in options if a.action_type == A.DISCARD and a.tile == t
            )
            return action, dict(record, declared=True)
        if any(a.action_type == A.PASS for a in options):
            if self.calibrated:
                return decide_call(table, options, data, self.reading, self.remaining)
            return self.calls(table, options, data)
        opening = ""
        abort = next((a for a in options if a.action_type == A.KYUSHU_KYUHAI), None)
        if abort is not None:
            if self.calibrated:
                stop, opening = nine_terminals(table)
                if stop:
                    return abort, dict(data, action="九种九牌", reason=opening)
            elif len({t // 4 for t in o.hand} & ORPHANS) < 11 and table.base_sh >= 3:
                return abort, dict(
                    data,
                    action="九种九牌",
                    reason="至少三向听，幺九种类还不足十一种，选择途中流局。",
                )
        for a in options:
            if (
                a.action_type in (A.ANKAN, A.KAKAN)
                and table.threat < 0.5
                and o.player_id not in self.locked
            ):
                left = [x for x in o.hand if x // 4 != a.tile // 4]
                if calculate_shanten(left) <= min(1, calculate_shanten(o.hand)):
                    if calculate_shanten(left) == 1:
                        _, kan_waits = efficiency(left, table.seen)
                        if any(
                            sum(
                                efficiency(o.hand[:i] + o.hand[i + 1 :], table.seen)[
                                    1
                                ].values()
                            )
                            > sum(kan_waits.values())
                            for i in range(len(o.hand))
                            if calculate_shanten(o.hand[:i] + o.hand[i + 1 :]) == 1
                        ):
                            continue
                    return a, dict(
                        data,
                        action=("暗杠" if a.action_type == A.ANKAN else "加杠")
                        + tile(a.tile),
                        reason=opening
                        + "杠后不退向听，已接近听牌，场上没有明显威胁，争取岭上牌与新宝牌。",
                    )
        locked = o.player_id in self.locked
        reach = next((a for a in options if a.action_type == A.RIICHI), None)
        legal_reach = set(check_riichi_candidates(o.hand)) if reach else set()
        choices = {}
        for a in options:
            if a.action_type == A.DISCARD and (
                tile(a.tile) not in choices or a.tile == o.drawn_tile
            ):
                choices[tile(a.tile)] = a
        rows = []
        for a in choices.values():
            hand = list(o.hand)
            hand.remove(a.tile)
            rows.append(table.evaluate(hand, table.melds, a.tile, locked))
            if a.tile in legal_reach:
                rows.append(table.evaluate(hand, table.melds, a.tile, True))
        weights, mode = table.rank_rows(rows)
        if self.calibrated and not locked and not o.riichi_declared[o.player_id]:
            weights = calibrate(
                table,
                self.reading,
                self.remaining,
                rows,
                weights,
                mode,
                revised=self.revised,
                tactics=self.tactics,
            )
        probs = (
            close_choices(rows, mode, locked)
            if self.temperature is None
            else distribution([r["score"] for r in rows], self.temperature)
        )
        for r, p in zip(rows, probs):
            r["prob"] = round(p, 6)
            if not locked:
                r["trace"] = trace(r, weights)
        row = self.rng.choices(rows, weights=probs)[0] if probs[0] < 1 else rows[0]
        if not locked:
            for i, r in enumerate(rows):
                if i >= 2 and r is not row:
                    continue
                rest = list(o.hand)
                rest.remove(r["id"])
                r["blocks"] = blocks(rest, len(table.melds), r["sh"])
        name = "摸切" + row["tile"] if locked else label(row)
        record = dict(
            data,
            action=name,
            reason=opening + explain(row, rows, mode, locked),
            weights=weights,
            mode=mode,
            rows=rows,
            chosen=rows.index(row),
            locked=locked,
        )
        if row["reach"] and not locked:
            self.pending = (row["id"], record)
            return reach, dict(record, declaration=True)
        return choices[row["tile"]], record

    def calls(self, table, options, data):
        o = table.o
        best = next(a for a in options if a.action_type == A.PASS)
        before = calculate_shanten(o.hand)
        best_score = 0
        notes = []
        name = "过"
        for a in options:
            if a.action_type not in (A.CHI, A.PON, A.DAIMINKAN):
                continue
            if a.action_type == A.DAIMINKAN:
                notes.append("大明杠会给全场增加宝牌，保留手牌弹性。")
                continue
            chi = a.action_type == A.CHI
            called = a.tile // 4
            group = [a.tile] + a.consume_tiles
            melds = table.melds + [
                Meld(MeldType.Chi if chi else MeldType.Pon, group, True)
            ]
            left = list(o.hand)
            for used in a.consume_tiles:
                left.remove(used)
            desc = (
                ("吃" if chi else "碰")
                + tile(a.tile)
                + "（用"
                + "、".join(map(tile, a.consume_tiles))
                + "）"
            )
            if desc in notes:
                continue
            banned = {called}
            if chi:
                k = sorted(t // 4 for t in group)
                if called == k[0] and called % 9 < 6:
                    banned.add(called + 3)
                if called == k[2] and called % 9 >= 3:
                    banned.add(called - 3)
            pon_han = 0 if chi else table.yaku.count(called)
            for t in left:
                if t // 4 in banned:
                    continue
                hand = left.copy()
                hand.remove(t)
                sh = calculate_shanten(hand)
                value_pon = pon_han > 0
                if sh > before or sh > (4 if value_pon else 2):
                    continue
                exposed = [x // 4 for m in melds for x in m.tiles]
                allk = exposed + [x // 4 for x in hand]
                roles = []
                if any(allk.count(y) >= 3 for y in table.yaku):
                    roles.append("役牌")
                if not ORPHANS.intersection(allk):
                    roles.append("断幺")
                if len({k // 9 for k in allk if k < 27}) == 1:
                    roles.append("染手")
                if (
                    not roles
                    and sh <= 2
                    and any(
                        allk.count(y) == 2 and table.seen[y] < 4 for y in table.yaku
                    )
                ):
                    roles.append("役牌后付")
                if not roles and sh == 0:
                    roles.append("有役听牌")
                if not roles:
                    continue
                row = table.evaluate(hand, melds, t)
                keiten = sh == 0 and self.remaining <= 5 and before > 0
                if sh == 0 and (not row["live"] or row["furiten"]) and not keiten:
                    continue
                if keiten and not row["live"]:
                    roles = ["形式听牌"]
                if sh == before:
                    same_value = (
                        value_pon
                        and sh >= 1
                        and (
                            pon_han == 2
                            or table.turn >= 4
                            or row["bonus"]
                            or table.seen[called] == 4
                        )
                    )
                    upgrade = (
                        sh == 1
                        and row["bonus"] >= 2
                        and row["count"]
                        >= sum(efficiency(o.hand, table.seen)[1].values()) + 3
                    )
                    if table.threat >= 0.55 or not (same_value or upgrade):
                        continue
                if (
                    sh >= 3
                    and pon_han < 2
                    and not row["bonus"]
                    and table.turn < 4
                    and table.seen[called] < 4
                ):
                    continue
                if (
                    table.threat >= 0.8
                    and (sh or row["loss"] > 600)
                    and not (keiten and row["loss"] < 250)
                ):
                    continue
                score = (
                    22 * (before - sh)
                    + min(row["count"], 16)
                    + row["value"] / 1100
                    - row["loss"] / 75
                )
                risk = table.control.penalty(t, sh)
                if risk:
                    if risk["critical"]:
                        continue
                    score -= risk["cost"]
                quick = False
                if (
                    not table.melds
                    and sh
                    and table.turn < 7
                    and row["value"] < 3000
                    and "役牌" not in roles
                ):
                    quick = table.control.quick(row, before, roles)
                    score -= 24 if quick else 50
                if sh == before:
                    score -= 8
                access = ""
                if value_pon:
                    name_pon = ("双" if pon_han == 2 else "") + KINDS[called]
                    access = f"{name_pon}确保{pon_han}番，之后可以继续吃碰。"
                    if table.seen[called] == 4:
                        access += "这是最后一枚。"
                    score += 3 * pon_han
                elif "役牌后付" in roles:
                    pairs = [
                        k
                        for k in set(table.yaku)
                        if allk.count(k) == 2 and table.seen[k] < 4
                    ]
                    supply = sum(4 - table.seen[k] for k in pairs)
                    access = f"还要靠{'、'.join(KINDS[k] for k in sorted(pairs))}成刻，合计{supply}枚未见，尚未确保有役。"
                    if sh and supply == 1:
                        score -= 35
                    elif (
                        sh
                        and any(table.yaku.count(k) == 2 for k in pairs)
                        and sh < before
                    ):
                        score += 8
                if score > best_score:
                    best_score, best, name = score, a, desc
                    progress = (
                        f"从{sh_label(before)}推进到{sh_label(sh)}"
                        if sh < before
                        else f"维持{sh_label(sh)}，保留{row['bonus']}枚宝牌加成"
                    )
                    rationale = (
                        f"{desc}，可打{tile(t)}{progress}，保留{'、'.join(roles)}路线，{row['count']}枚进张。"
                        + access
                        + (
                            table.control.race
                            + "，本手有役且进张较宽，争取小和截断对手。"
                            if quick
                            else ""
                        )
                    )
            notes.append(desc)
        if not best_score:
            rationale = (
                "考虑了"
                + "、".join(notes)
                + "。没有同时满足提速、役种和风险条件的副露，选择过。"
            )
        return best, dict(data, action=name, reason=rationale, alternatives=notes)
