"""Forward evaluation of one- and two-shanten hands from visible tiles only."""

from collections import Counter

from riichienv import Conditions, HandEvaluator, calculate_shanten

RED = {16, 52, 88}


class Continuations:
    def __init__(self, table):
        self.table = table
        self.unseen = {k: 4 - table.seen[k] for k in range(34) if table.seen[k] < 4}
        self.cache = {}
        self.values = {}
        self.closed = not any(m.opened for m in table.melds)
        self.can_reach = (
            self.closed and table.o.scores[table.me] >= 1000 and table.turn <= 16
        )

    def copies(self, k, drawn=None):
        # Normally one branch per kind. Red and regular fives have different payoffs.
        groups = Counter(
            t in RED
            for t in range(4 * k, 4 * k + 4)
            if t not in self.table.visible and t != drawn
        )
        for red, n in groups.items():
            yield (
                next(
                    t
                    for t in range(4 * k, 4 * k + 4)
                    if t not in self.table.visible and t != drawn and (t in RED) == red
                ),
                n,
            )

    def after(self, rest, sh, drawn):
        key = (tuple(sorted(t // 4 for t in rest)), drawn // 4)
        if key not in self.cache:
            self.cache[key] = {
                k: self.unseen.get(k, 0) - (drawn // 4 == k)
                for k in (self.unseen if sh else range(34))
                if sum(t // 4 == k for t in rest) < 4
                and calculate_shanten(rest + [4 * k]) < sh
            }
        return self.cache[key]

    def price(self, rest, outs, draw, melds, furiten):
        # Conditional on completing the hand. Exposure and turn order are not simulated.
        key = (
            tuple(sorted((t // 4, t in RED) for t in rest)),
            draw // 4,
            draw in RED,
            furiten,
        )
        if key in self.values:
            return self.values[key]
        evaluator = HandEvaluator(rest, melds)
        cond = Conditions(
            riichi=self.can_reach,
            tsumo=furiten,
            player_wind=self.table.wind,
            round_wind=self.table.o.round_wind,
        )
        total = live = 0
        yaku = Counter()
        for k in outs:
            for win, n in self.copies(k, draw):
                r = evaluator.calc(win, self.table.o.dora_indicators, cond)
                if not r.is_win:
                    continue
                points = r.ron_agari
                if furiten:
                    points = (
                        3 * r.tsumo_agari_ko
                        if self.table.wind == 0
                        else 2 * r.tsumo_agari_ko + r.tsumo_agari_oya
                    )
                total += n * points
                live += n
                for role in r.yaku_list():
                    if role.name not in ("立直", "ドラ", "赤ドラ"):
                        yaku[role.name] += n
        names = [name for name, n in yaku.most_common() if n == live]
        result = (live, round(total / max(1, live)), names)
        self.values[key] = result
        return result

    def project(self, hand, waits, discard, sh, melds):
        river = self.table.rivers[self.table.me] | {discard // 4}
        routes = []
        total = good = loss = payoff = 0
        for k in waits:
            for draw, n in self.copies(k):
                future = hand + [draw]
                best = -1
                for cut in sorted({t // 4 for t in future}):
                    rest = future.copy()
                    physical = max(t for t in rest if t // 4 == cut)
                    rest.remove(physical)
                    if calculate_shanten(rest) != sh - 1:
                        continue
                    outs = self.after(rest, sh - 1, draw)
                    furiten = sh == 1 and bool(outs.keys() & (river | {cut}))
                    lost = self.table.bonus[cut] + (physical in RED)
                    if sh == 1:
                        count, points, roles = self.price(
                            rest, outs, draw, melds, furiten
                        )
                        quality = (count * (0.4 if furiten else 1)) ** 0.8 * (
                            points / 1000
                        ) ** 0.62
                    else:
                        count = sum(outs.values())
                        points, roles = 0, []
                        quality = count / (1 + 0.36 * lost)
                    if quality > best:
                        best = quality
                        route = {
                            "draw": k,
                            "copies": n,
                            "cut": cut,
                            "outs": count,
                            "furiten": furiten,
                            "red": physical in RED,
                            "drawRed": draw in RED,
                            "lost": lost,
                            "points": points,
                            "roles": roles,
                        }
                if best < 0:
                    continue
                routes.append(route)
                width = route["outs"] * (0.4 if route["furiten"] else 1)
                total += n * width
                payoff += n * width * route["points"]
                loss += n * route["lost"]
                if sh == 1 and width >= 5 and not route["furiten"]:
                    good += n
        copies = max(1, sum(waits.values()))
        return (
            round(total / copies, 2),
            good,
            routes,
            loss / copies,
            round(payoff / max(1, total)),
        )
