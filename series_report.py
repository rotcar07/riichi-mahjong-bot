"""Verify, summarize and export self-contained offline reports for paired hanchans."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from scorebook import collect, paired_ci, summarize
from tenhou_log import convert
from viewer import TEMPLATE, packed_games

GROUP_SIZE = 4


def save_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf8")


def read(path):
    return json.loads(path.read_bytes())


def replay(path, src):
    text = TEMPLATE.read_text(encoding="utf8")
    path.write_text(text.replace("/*GAMES*/null", packed_games(src)), encoding="utf8")


def grouped(entries):
    groups = []
    for start in range(0, len(entries) - 4, 5):
        part = entries[start : start + 5]
        ranks = [v["rank"] for v in part]
        groups.append(
            {
                "start": part[0]["seed"],
                "ranks": ranks,
                "goal": ranks.count(1) >= 2 or ranks.count(2) >= 3,
            }
        )
    return groups


def bundle(out, folder, tag, start, n):
    refs = out / "replays"
    refs.mkdir(parents=True, exist_ok=True)
    logs = out / "logs"
    logs.mkdir(exist_ok=True)
    entries = collect(folder, start, n)
    stats = summarize(entries)
    save_json(out / (tag + "-summary.json"), stats)
    print(tag, stats, flush=True)
    for j, row in enumerate(entries):
        slot = j // GROUP_SIZE
        row["url"] = f"replays/{tag}-{slot + 1:02}.html#{1 + j % GROUP_SIZE}"
        row["log"] = f"logs/{tag}-{row['seed']}.json"
        game = read(folder / f"{row['seed']}.json")
        log = convert(game)
        assert set(log) == {"log", "name", "rule"} and log["name"] == list("ABCD")
        assert len(log["log"]) == row["counts"]["hands"]
        save_json(out / row["log"], log)
    save_json(out / (tag + "-games.json"), entries)
    for j in range(0, n, GROUP_SIZE):
        dst = refs / f"{tag}-{j // GROUP_SIZE + 1:02}.html"
        src = [folder / f"{row['seed']}.json" for row in entries[j : j + GROUP_SIZE]]
        replay(dst, src)
        print("replayed", tag, j + len(src), flush=True)


def primary(out):
    a = read(out / "v0-games.json")
    b = read(out / "v7-games.json")
    stats = paired_ci(a, b)
    stats["higher"] = sum(
        x["rating"]["value"] < y["rating"]["value"] for x, y in zip(a, b, strict=True)
    )
    stats["place_counts"] = [
        Counter(
            (
                "up"
                if y["rank"] < x["rank"]
                else "down"
                if y["rank"] > x["rank"]
                else "same"
            )
            for x, y in zip(a, b)
        ).get(k, 0)
        for k in ("up", "same", "down")
    ]
    print("paired results", stats)
    save_json(out / "paired-stats.json", stats)


def dump_csv(path, samples):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "组别",
                "种子",
                "东一座位",
                "顺位",
                "终局点",
                "S42 Rating",
                "首选吻合",
                "计分决策",
                "略过",
                "局数",
                "和牌",
                "放铳",
                "副露",
                "立直",
                "手摸切改首选",
                "回放",
                "牌谱",
            ]
        )
        for k, rows in samples.items():
            for s in rows:
                r = s["rating"]
                w.writerow(
                    [
                        k,
                        s["seed"],
                        "东南西北"[s["seat"]],
                        s["rank"],
                        s["score"],
                        r["value"],
                        r["matches"],
                        r["total"],
                        r.get("skipped", 0),
                        *[
                            s["counts"].get(c, 0)
                            for c in (
                                "hands",
                                "wins",
                                "deals",
                                "open",
                                "declared",
                                "flip",
                            )
                        ],
                        s["url"],
                        s["log"],
                    ]
                )


def examples(samples):
    rows = defaultdict(list)
    for k in ("v7", "miai"):
        for e in samples.get(k, []):
            for ex in e["examples"]:
                row = dict(ex, url=e["url"] + "-" + str(ex["step"]), series=k)
                rows[ex["kind"]].append(row)
    for v in rows.values():
        v.sort(key=lambda x: (x["series"] != "v7", -x["metric"], x["seed"], x["step"]))
    return dict(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("task", choices=["primary", "miai", "page", "drill"])
    parser.add_argument("--out", type=Path, default=Path("runs/evolve"))
    opt = parser.parse_args()
    root = opt.out
    if opt.task == "primary":
        for tag in ("v0", "v7"):
            bundle(root, root / tag / "test", tag, 45101, 100)
        primary(root)
    elif opt.task == "miai":
        bundle(root, root / "v7" / "miai", "miai", 47001, 40)
    else:
        from study_pages import render

        render(root, opt.task)
