"""Repeatable local hanchans, with an optional independent Miai review."""

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
from pathlib import Path

from riichienv import GameRule, GameType, RiichiEnv

from strategy import WINDS, Rules, tile


def save(path, game):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(game, ensure_ascii=False, separators=(",", ":")), encoding="utf8"
    )
    tmp.replace(path)


def snapshot(o, d):
    hand = sorted(o.hand)
    if o.drawn_tile is not None:
        hand.remove(o.drawn_tile)
        hand.append(o.drawn_tile)
    return dict(
        d,
        hand=list(map(tile, hand)),
        draw=o.drawn_tile is not None,
        rivers=[list(map(tile, r)) for r in o.discards],
        melds=[[list(map(tile, m.tiles)) for m in ms] for ms in o.melds],
        ready=o.riichi_declared,
        scores=o.scores,
        dealer=o.oya,
        dora=list(map(tile, o.dora_indicators)),
        sticks=o.riichi_sticks,
        round=WINDS[o.round_wind] + str(o.kyoku_index % 4 + 1) + "局",
        honba=o.honba,
    )


def review_game(game, stream):
    from miai import Miai

    with Miai(game["seat"], review=True) as coach:
        for step, events in zip(game["steps"], stream, strict=True):
            result = coach.feed(events)
            if not result or not result["top_k"]:
                continue
            step["review"] = [
                {"move": r["mjai"], "prob": r["prob"]} for r in result["top_k"][:4]
            ]


def play(
    seed,
    seat,
    opponent,
    folder,
    temperature=None,
    review=True,
    control=True,
    *,
    live=True,
    composite=True,
    revised=False,
    tactics=False,
):
    start = time.monotonic()
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{seed}.json"
    env = RiichiEnv(
        game_mode=GameType.YON_HANCHAN,
        seed=seed,
        rule=GameRule.default_mjsoul(),
        validate_actions=True,
    )
    obs = env.reset(oya=0)
    game = {
        "seed": seed,
        "seat": seat,
        "opponent": opponent,
        "control": control,
        "calibrated": True,
        "revised": revised,
        "placement": True,
        "tactics": tactics,
        "composite": composite,
        "temperature": temperature,
        "steps": [],
        "done": False,
    }
    stream = []
    with ExitStack() as stack:
        players = []
        for p in range(4):
            if p == seat or opponent == "rules":
                players.append(
                    Rules(
                        seed * 4 + p,
                        temperature if p == seat else 0,
                        control=control if p == seat else True,
                        composite=composite,
                        revised=revised,
                        placement=True,
                        tactics=tactics,
                    )
                )
            elif opponent == "mortal":
                from mortal import Mortal

                players.append(Mortal(p))
            else:
                from miai import Miai

                players.append(stack.enter_context(Miai(p)))
        while not env.is_done:
            actions = {}
            for p, o in sorted(obs.items()):
                if p == seat:
                    a, d = players[p].choose(o)
                    actions[p] = a
                    step = snapshot(o, d)
                    step["move"] = json.loads(a.to_mjai())
                    step["index"] = len(env.mjai_log)
                    if review and opponent == "miai":
                        stream.append(o.events)
                    game["steps"].append(step)
                    if live and len(game["steps"]) % 4 == 1:
                        game["events"] = env.mjai_log
                        save(path, game)
                elif opponent == "rules":
                    actions[p] = players[p].choose(o)[0]
                else:
                    actions[p] = players[p].choose(o)
            obs = env.step(actions)
    game.update(events=env.mjai_log, done=True, scores=env.scores(), ranks=env.ranks())
    save(path, game)
    print(
        f"{seed} · seat {seat} · #{env.ranks()[seat]} · {env.scores()} · {time.monotonic() - start:.1f}s",
        flush=True,
    )
    if review and opponent != "rules":
        if opponent == "mortal":
            from mortal_review import review_local

            review_local(game)
            print(seed, game["rating"], flush=True)
        else:
            review_game(game, stream)
        game["reviewed"] = True
        save(path, game)
    return game["ranks"][seat]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=1001)
    parser.add_argument("--games", type=int, default=5)
    parser.add_argument(
        "--opponent", choices=["rules", "miai", "mortal"], default="miai"
    )
    parser.add_argument("--out", default="runs/new")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--temperature", type=float, default=None)
    parser.add_argument("--no-review", action="store_true")
    policy = parser.add_mutually_exclusive_group()
    policy.add_argument(
        "--tactics",
        action="store_true",
        help="Test two-shanten improvements and exposed hand value (off by default)",
    )
    policy.add_argument(
        "--review-offsets",
        action="store_true",
        help="Use the experimental V8 discard offsets (off by default)",
    )
    parser.add_argument(
        "--no-control",
        action="store_true",
        help="Disable opponent call prevention for the tested seat only",
    )
    args = parser.parse_args()
    if (
        args.games < 1
        or args.jobs < 1
        or (args.temperature is not None and args.temperature < 0)
    ):
        parser.error("games and jobs must be positive, temperature must be nonnegative")
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        futures = [
            pool.submit(
                play,
                args.seed + i,
                i % 4,
                args.opponent,
                args.out,
                args.temperature,
                not args.no_review,
                not args.no_control,
                revised=args.review_offsets,
                tactics=args.tactics,
            )
            for i in range(args.games)
        ]
        ranks = [f.result() for f in futures]
    print("ranks", ranks, "mean", sum(ranks) / len(ranks))
    if args.games == 5 and args.opponent == "miai":
        print("goal", ranks.count(1) >= 2 or ranks.count(2) >= 3)


if __name__ == "__main__":
    main()
