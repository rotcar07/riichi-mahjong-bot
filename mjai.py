"""One MJAI event per line, one response per line. For local or authorized tables."""

import argparse
import json
import sys
from collections import Counter

from riichienv import GameRule, GameType, RiichiEnv

from strategy import RED, Rules, mjkind


class Observation:
    """RiichiEnv's event reader uses duplicate IDs, unlike its simulation mode."""

    def __init__(self, base, events, exposed):
        self.base = base
        self.events = events
        counts = exposed.copy()
        for t in base.hand + base.dora_indicators:
            counts[t // 4, t in RED] += 1
        self.visible_ids = set()
        for (k, red), n in counts.items():
            copies = [t for t in range(4 * k, 4 * k + 4) if (t in RED) == red]
            if n > len(copies):
                raise ValueError(f"Impossible visible tile count for {k}: {n}")
            self.visible_ids.update(copies[:n])

    def __getattr__(self, name):
        return getattr(self.base, name)

    def legal_actions(self):
        # Simulation appends the new draw last. The event parser sorts it into the hand.
        actions = self.base.legal_actions()
        t = self.base.drawn_tile
        if t is not None and self.base.hand.count(t) == 1:
            actions.sort(key=lambda a: a.tile == t)
        return actions


class Player:
    def __init__(self, seat):
        self.env = RiichiEnv(
            game_mode=GameType.YON_HANCHAN, rule=GameRule.default_mjsoul()
        )
        self.bot = Rules()
        self.seat = seat
        self.pending = []
        self.exposed = Counter()

    def feed(self, event):
        kind = event["type"]
        if kind == "start_game":
            self.seat = event.get("id", self.seat)
        if kind == "start_kyoku":
            self.exposed.clear()
            self.pending.clear()
            event = dict(
                event,
                tehais=[
                    h if i == self.seat else ["?"] * 13
                    for i, h in enumerate(event["tehais"])
                ],
            )
        if kind == "tsumo" and event["actor"] != self.seat:
            event = dict(event, pai="?")
        shown = []
        if kind in ("dahai", "kakan"):
            shown = [event["pai"]]
        elif kind in ("chi", "pon", "daiminkan", "ankan"):
            shown = event["consumed"]
        for p in shown:
            self.exposed[mjkind(p), p.endswith("r")] += 1
        self.pending.append(event)
        obs = self.env.observe_event(event, self.seat)
        if obs is None:
            return {"type": "none"}, None
        o = Observation(obs, self.pending, self.exposed)
        self.pending = []
        if self.bot.pending and kind != "reach":
            self.bot.pending = None
        a, d = self.bot.choose(o)
        move = json.loads(a.to_mjai())
        if move["type"] == "dahai":
            move["tsumogiri"] = o.drawn_tile == a.tile
        if move["type"] in ("pon", "chi", "daiminkan"):
            move["target"] = event["actor"]
        return move, d


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seat", type=int, choices=range(4), default=0)
    parser.add_argument(
        "--explain", action="store_true", help="write reasoning to stderr"
    )
    args = parser.parse_args()
    player = Player(args.seat)
    player.bot = Rules(seed=None)
    for line in sys.stdin:
        move, reason = player.feed(json.loads(line))
        if args.explain and reason:
            print(json.dumps(reason, ensure_ascii=False), file=sys.stderr, flush=True)
        print(json.dumps(move), flush=True)
