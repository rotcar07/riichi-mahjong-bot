"""Matched hanchans, identical seat and wall seed in the two arms."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from arena import play


def run_one(folder, seed, seat, control, opponent, composite):
    d = folder / ("on" if control else "off")
    path = d / f"{seed}.json"
    if path.exists():
        g = json.loads(path.read_text(encoding="utf8"))
        if (
            g["done"]
            and g["seed"] == seed
            and g["seat"] == seat
            and g["opponent"] == opponent
            and g["control"] == control
            and g["temperature"] is None
            and g.get("composite", False) == composite
        ):
            if opponent == "mortal" and not g.get("reviewed"):
                from arena import save
                from mortal_review import review_local

                review_local(g)
                save(path, g)
            return
        raise ValueError(f"Unexpected game in {path}")
    play(
        seed,
        seat,
        opponent,
        d,
        review=opponent == "mortal",
        control=control,
        live=False,
        composite=composite,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--games", type=int, default=100)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--opponent", choices=["mortal", "miai"], default="mortal")
    parser.add_argument(
        "--no-composite", action="store_true", help="Replay the pre-134/679 policy"
    )
    args = parser.parse_args()
    if args.games < 1 or args.jobs < 1:
        parser.error("Expected positive game and worker counts")
    args.out.mkdir(parents=True, exist_ok=True)
    plan = args.out / "plan.json"
    spec = {
        "seed": args.seed,
        "games": args.games,
        "opponent": args.opponent,
        "primary": "rank_on_minus_off",
        "temperature": None,
    }
    if not args.no_composite:
        spec["composite"] = True
    if plan.exists() and json.loads(plan.read_text()) != spec:
        parser.error("This folder holds a different experiment")
    plan.write_text(json.dumps(spec))
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        futures = {
            pool.submit(
                run_one,
                args.out,
                args.seed + i,
                i % 4,
                control,
                args.opponent,
                not args.no_composite,
            ): (args.seed + i, control)
            for i in range(args.games)
            for control in [False, True]
        }
        errors = []
        for f in as_completed(futures):
            if f.exception():
                errors.append(futures[f])
                print("FAILED", futures[f], repr(f.exception()), flush=True)
        if errors:
            raise RuntimeError(errors)
