"""Audit saved games and compare policies on the same observed states."""

import argparse
import json
from collections import Counter
from pathlib import Path

from mjai import Player
from strategy import KINDS, Rules, mjkind


def agrees(decision, move, best):
    if decision.get("declaration"):
        if best["type"] == "reach":
            return True
        return best["type"] == "reach_dahai" and decision["rows"][decision["chosen"]][
            "tile"
        ] == (("赤" if best["pai"].endswith("r") else "") + KINDS[mjkind(best["pai"])])
    if best["type"] != move["type"]:
        return False
    if best["type"] == "dahai":
        return best["pai"] == move["pai"]
    if best["type"] in ("chi", "pon"):
        return sorted(best["consumed"]) == sorted(move["consumed"])
    return True


def replay(game, policy=None, verify=False):
    player = Player(game["seat"])
    player.bot = (
        policy()
        if policy
        else Rules(
            game["seed"] * 4 + game["seat"],
            game.get("temperature", 0),
            control=game.get("control", True),
            composite=game.get("composite", False),
            calibrated=game.get("calibrated", False),
            revised=game.get("revised", False),
            placement=game.get("placement", game.get("revised", False)),
            tactics=game.get("tactics", False),
        )
    )
    decisions = {s["index"]: s for s in game["steps"]}
    for i, e in enumerate(game["events"], 1):
        move, decision = player.feed(e)
        if verify:
            assert bool(decision) == (i in decisions), (game["seed"], i)
        if not decision or i not in decisions:
            continue
        saved = decisions[i]
        if verify:
            assert decision["action"] == saved["action"], (
                game["seed"],
                i,
                decision["action"],
                saved["action"],
            )
        yield saved, move, decision


def audit(game, policy=None, verify=False):
    seat = game["seat"]
    counts = Counter()
    by_index = {s["index"]: s for s in game["steps"]}
    for i, e in enumerate(game["events"]):
        if e["type"] == "start_kyoku":
            counts["hands"] += 1
        if e["type"] == "hora":
            if e["actor"] == seat:
                counts["wins"] += 1
            elif e["target"] == seat:
                counts["deals"] += 1
        if e["type"] == "dahai" and e["actor"] == seat:
            counts["discards"] += 1
            # A delayed kan indicator can appear after the rinshan decision
            # and before the recorded discard. Keep the original decision time.
            j = i
            while j not in by_index and j and game["events"][j - 1]["type"] == "dora":
                j -= 1
            step = by_index[j]
            assert step["reason"] and step["move"]["pai"] == e["pai"]
            row = step["rows"][step["chosen"]]
            assert row["count"] == sum(row["waits"].values())
            assert abs(sum(row["parts"]) - row["score"]) < 0.01
    for s, m, d in replay(game, policy, verify):
        counts["decisions"] += 1
        if not s.get("review") or s.get("locked") or s.get("declared"):
            continue
        best = s["review"][0]["move"]
        key = "discard" if s["move"]["type"] in ("dahai", "reach") else "call"
        if s["move"]["type"] == "hora":
            continue
        counts[key] += 1
        counts[key + "_original"] += agrees(s, s["move"], best)
        counts[key + "_replay"] += agrees(d, m, best)
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    total = Counter()
    ranks = []
    for path in sorted(args.folder.glob("*.json")):
        if not path.stem.isdigit():
            continue
        game = json.loads(path.read_text(encoding="utf8"))
        assert game["done"], path
        ranks.append(game["ranks"][game["seat"]])
        total.update(audit(game, verify=args.verify))
    print(ranks, dict(total))
