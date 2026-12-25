"""Offline audit only. Full-table results never enter the playing policy."""

import argparse
import json
from collections import Counter
from pathlib import Path


def outcomes(game):
    me = game["seat"]
    result = Counter(games=1, rank=game["ranks"][me])
    for e in game["events"]:
        kind = e["type"]
        if kind == "start_kyoku":
            result["hands"] += 1
        elif kind == "dahai" and e["actor"] == me:
            result["cuts"] += 1
        elif kind in ("chi", "pon", "daiminkan") and e["target"] == me:
            result["fed"] += 1
        elif kind == "ryukyoku":
            result["draws"] += 1
        elif kind == "hora":
            p = e["actor"]
            if p == me:
                result["wins"] += 1
                continue
            key = (
                "deal_in"
                if e["target"] == me
                else "tsumo"
                if p == e["target"]
                else "other_ron"
            )
            result[key] += 1
            if key != "deal_in":
                paid = -sum(min(0, v) for v in e["deltas"])
                result["paid_by_table"] += paid
                result["large"] += paid >= 8000
    return result


def series(folder):
    games = {}
    for path in folder.glob("*.json"):
        if not path.stem.isdigit():
            continue
        game = json.loads(path.read_text(encoding="utf8"))
        if not game["done"]:
            raise ValueError(f"Game still running: {path}")
        key = (game["seed"], game["seat"], game["opponent"], game.get("temperature"))
        games[key] = outcomes(game)
    if not games:
        raise ValueError(f"No games: {folder}")
    return games


def check_signals(game):
    """Predict on the masked decision, then inspect the next event for scoring."""
    from audit import replay
    from strategy import Rules

    buckets = {}
    for step, _, decision in replay(game, lambda: Rules(temperature=0)):
        if (
            step["move"]["type"] != "dahai"
            or decision.get("locked")
            or decision.get("declared")
            or "rows" not in decision
        ):
            continue
        actual = step["rows"][step["chosen"]]["tile"]
        row = next(
            (r for r in decision["rows"] if r["tile"] == actual and not r["reach"]),
            None,
        )
        if not row:
            continue
        risk = row.get("control")
        key = "flagged" if risk else "other"
        c = buckets.setdefault(key, Counter())
        c["cuts"] += 1
        i = step["index"]
        events = game["events"]
        while events[i]["type"] == "dora":
            i += 1
        assert events[i]["type"] == "dahai" and events[i]["actor"] == game["seat"]
        i += 1
        while events[i]["type"] in ("dora", "reach_accepted"):
            i += 1
        event = events[i]
        if (
            event["type"] in ("chi", "pon", "daiminkan")
            and event["target"] == game["seat"]
        ):
            c["fed"] += 1
            if risk and event["actor"] == risk["seat"]:
                c["predicted_seat"] += 1
    return buckets


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument(
        "--signals",
        action="store_true",
        help="Audit historical discards under the current rules",
    )
    args = parser.parse_args()
    if args.signals:
        total = {}
        seen = set()
        for folder in args.folders:
            for path in sorted(folder.glob("*.json")):
                if not path.stem.isdigit():
                    continue
                game = json.loads(path.read_text(encoding="utf8"))
                if not game["done"] or game["seed"] in seen:
                    parser.error(f"Incomplete or repeated seed: {path}")
                seen.add(game["seed"])
                for k, c in check_signals(game).items():
                    total.setdefault(k, Counter()).update(c)
        if not seen:
            parser.error("No games")
        print(len(seen), total)
        raise SystemExit
    if len(args.folders) != 2:
        parser.error("Provide before and after directories")
    old, new = map(series, args.folders)
    if old.keys() != new.keys():
        parser.error("Different seeds, seats, opponents or sampling settings")
    for key in sorted(old):
        print(key[0], old[key]["rank"], new[key]["rank"])
    for name, games in (("before", old), ("after", new)):
        c = sum(games.values(), Counter())
        print(
            name,
            dict(c),
            f"fed/cut {c['fed'] / max(1, c['cuts']):.2%} mean {c['rank'] / c['games']:.2f}",
        )
