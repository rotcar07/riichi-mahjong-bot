"""Run offline S42 on a saved game or import a matching official Mortal report."""

import argparse
import json
from pathlib import Path

from riichienv import GameRule, GameType, RiichiEnv

from mortal import Mortal, masked
from strategy import distribution, mjkind


def label(m):
    kind = m["type"]
    if kind == "dahai":
        return (
            34 + "mps".index(m["pai"][1])
            if m["pai"].endswith("r")
            else mjkind(m["pai"])
        )
    if kind == "chi":
        return 38 + sum(mjkind(p) < mjkind(m["pai"]) for p in m["consumed"])
    return {
        "reach": 37,
        "pon": 41,
        "daiminkan": 42,
        "kakan": 42,
        "ankan": 42,
        "hora": 43,
        "ryukyoku": 44,
        "none": 45,
    }[kind]


def link_declarations(game):
    for s in game["steps"]:
        s.pop("followup", None)
    for a, b in zip(game["steps"], game["steps"][1:]):
        if a.get("declaration") and b.get("declared") and b.get("review"):
            a["followup"] = b["review"][0]


def review_local(game):
    if not game["done"]:
        raise ValueError("Expected a complete game")
    seat = game["seat"]
    coach = Mortal(seat)
    env = RiichiEnv(game_mode=GameType.YON_HANCHAN, rule=GameRule.default_mjsoul())
    steps = {s["index"]: s for s in game["steps"]}
    points = []
    matches = skipped = 0
    for i, e in enumerate(game["events"], 1):
        obs = env.observe_event(masked(e, seat), seat)
        s = steps.get(i)
        raw = coach.bot.react(json.dumps(masked(e, seat)), can_act=s is not None)
        if not s:
            continue
        s.pop("review", None)
        s.pop("review_expected", None)
        s.pop("review_equal", None)
        result = json.loads(raw) if raw else {}
        meta = result.pop("meta", {})
        if not meta or obs is None:
            skipped += 1
            continue
        bits = meta["mask_bits"]
        ids = [j for j in range(46) if bits >> j & 1]
        if len(ids) < 2:
            continue
        q = dict(zip(ids, meta["q_values"], strict=True))
        moves = {}
        for a in obs.legal_actions():
            m = json.loads(a.to_mjai())
            k = label(m)
            if k not in moves or any(t.endswith("r") for t in m.get("consumed", ())):
                moves[k] = m
        moves[label(result)] = result
        actual = label(s["move"])
        # A single possible kan is uniquely represented by action 42.
        # For multiple kan choices the second-stage scores need a separate mask.
        if (
            actual not in q
            or not set(q) <= moves.keys()
            or meta.get("kan_select", {}).get("mask_bits", 0).bit_count() > 1
        ):
            skipped += 1
            continue
        probs = distribution(list(q.values()), 0.1)
        details = [{"move": moves[k], "prob": p, "q": q[k]} for k, p in zip(ids, probs)]
        s["review"] = sorted(details, key=lambda d: -d["q"])
        best = max(q, key=q.get)
        matches += actual == best
        floor = min(q.values())
        points.append(
            1 if actual == best else (q[actual] - floor) / max(1e-6, q[best] - floor)
        )
    if not points:
        raise ValueError("No scoreable choices")
    link_declarations(game)
    game["rating"] = {
        "value": (sum(points) / len(points)) ** 2,
        "matches": matches,
        "total": len(points),
        "skipped": skipped,
    }
    game.update(reviewer="Mortal-S42", reviewed=True)


def import_report(game, report):
    if (
        report["engine"] != "Mortal"
        or report["player_id"] != game["seat"]
        or report["game_length"] != "Hanchan"
    ):
        raise ValueError("Wrong reviewer, seat or game format")
    from tenhou_log import convert

    review = report["review"]
    logs = convert(game)["log"]
    if len(logs) != len(review["kyokus"]):
        raise ValueError("Different game length")
    # Custom reports include the full original Tenhou rounds. Check every
    # action and settlement, even after the final reviewed choice.
    if "split_logs" in report and [r["log"] for r in report["split_logs"]] != [
        [log] for log in logs
    ]:
        raise ValueError("Different source game in official report")
    starts = [i for i, e in enumerate(game["events"]) if e["type"] == "start_kyoku"]
    attached = {}
    actual_picks = {}
    for idx, k in enumerate(review["kyokus"]):
        if logs[idx][0][:2] != [k["kyoku"], k["honba"]]:
            raise ValueError("Different round")
        end = starts[idx + 1] if idx + 1 < len(starts) else len(game["events"])
        candidates = iter(s for s in game["steps"] if starts[idx] < s["index"] <= end)
        for entry in k["entries"]:
            for s in candidates:
                if s["remaining"] != entry["tiles_left"] or label(s["move"]) != label(
                    entry["actual"]
                ):
                    continue
                if sorted(s["hand"]) != sorted(
                    display(t) for t in entry["state"]["tehai"]
                ):
                    continue
                # The engine can reject a last-place win even when hora has
                # the highest raw Q. Keep the final verdict and raw table separate.
                if "expected" in entry and "is_equal" in entry:
                    actual_picks[s["index"]] = (entry["expected"], entry["is_equal"])
                attached[s["index"]] = [
                    {"move": d["action"], "q": d["q_value"], "prob": d["prob"]}
                    for d in entry["details"]
                ]
                break
            else:
                raise ValueError(
                    ("No matching action", idx, entry["junme"], entry["actual"])
                )
    if len(attached) != review["total_reviewed"]:
        raise ValueError("Review count mismatch")
    # Failed imports must leave existing local scores and choices untouched.
    for s in game["steps"]:
        s.pop("review", None)
        s.pop("review_expected", None)
        s.pop("review_equal", None)
        if s["index"] in actual_picks:
            s["review_expected"], s["review_equal"] = actual_picks[s["index"]]
        if s["index"] in attached:
            s["review"] = attached[s["index"]]
    link_declarations(game)
    game.update(
        reviewer="Mortal " + review["model_tag"],
        reviewed=True,
        rating={
            "value": review["rating"],
            "matches": review["total_matches"],
            "total": len(attached),
        },
    )


def display(t):
    from strategy import KINDS

    return ("赤" if t.endswith("r") else "") + KINDS[mjkind(t)]


if __name__ == "__main__":
    from arena import save
    from viewer import export

    parser = argparse.ArgumentParser()
    parser.add_argument("game", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    dest = args.out / args.game.name
    if dest.resolve() == args.game.resolve():
        parser.error("Choose a separate output directory to preserve the source game")
    g = json.loads(args.game.read_text(encoding="utf8"))
    if args.report:
        import_report(g, json.loads(args.report.read_text(encoding="utf8")))
    else:
        review_local(g)
    args.out.mkdir(exist_ok=True, parents=True)
    save(dest, g)
    export(args.out, args.out / "replay.html")
    print(g["reviewer"], g["rating"])
