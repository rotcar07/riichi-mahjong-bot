"""Summarize complete preselected pairs. Sampling unit is the wall seed."""

import argparse
import json
from collections import Counter, defaultdict
from html import escape
from pathlib import Path
from random import Random
from statistics import mean

from control_audit import outcomes
from viewer import TEMPLATE, packed_games

ARMS = ("off", "on")


def interval(records, n=20000):
    """Percentile bootstrap, resampling entire pairs within their seat strata."""
    groups = defaultdict(list)
    for record in records:
        groups[record["seat"]].append(record["on"]["rank"] - record["off"]["rank"])
    if len(records) < 2 or min(map(len, groups.values())) < 2:
        return None
    rng = Random(20261225)
    draws = sorted(
        sum(sum(rng.choices(g, k=len(g))) for g in groups.values()) / len(records)
        for _ in range(n)
    )
    return [draws[int(0.025 * n)], draws[int(0.975 * n) - 1]]


def first_change(a, b):
    # Show only a matched prefix. After actions diverge, later hands may differ.
    i = 0
    for left, right in zip(a["steps"], b["steps"]):
        if left["index"] != right["index"] or left["hand"] != right["hand"]:
            raise ValueError("Game streams diverged before the first changed choice")
        if not left.get("declared"):
            i += 1
        if left["action"] != right["action"]:
            i += sum(e["type"] == "end_kyoku" for e in a["events"][: left["index"]])
            return (
                i,
                f"{left['round']} {left['honba']}本 {left['turn']}巡",
                left["action"].split("（")[0],
                right["action"].split("（")[0],
            )
    if a["scores"] != b["scores"] or len(a["steps"]) != len(b["steps"]):
        raise ValueError("Unmatched outcome without changed choice")
    return (1, "全场动作一致", "", "")


def read_pair(root, plan, i):
    seed = plan["seed"] + i
    record = {"seed": seed, "seat": i % 4}
    games = []
    for arm in ARMS:
        game = json.loads((root / arm / f"{seed}.json").read_text(encoding="utf8"))
        if (
            not game["done"]
            or game["seed"] != seed
            or game["seat"] != i % 4
            or game["opponent"] != plan["opponent"]
            or game["control"] != (arm == "on")
            or game["temperature"] != plan["temperature"]
            or game.get("composite", False) != plan.get("composite", False)
        ):
            raise ValueError(f"Different settings for {seed} {arm}")
        games.append(game)
        record[arm] = dict(outcomes(game), score=game["scores"][i % 4])
        if game.get("rating"):
            record[arm]["rating"] = game["rating"]["value"]
    record["change"] = first_change(*games)
    return record


def summarize(records):
    n = len(records)
    delta = [r["on"]["rank"] - r["off"]["rank"] for r in records]
    result = {
        "pairs": n,
        "delta": mean(delta),
        "ci": interval(records),
        "better": sum(d < 0 for d in delta),
        "worse": sum(d > 0 for d in delta),
        "same": delta.count(0),
        "changed": sum(bool(r["change"][2]) for r in records),
    }
    for arm in ARMS:
        c = Counter()
        for r in records:
            c.update(r[arm])
        result[arm] = {
            "rank": c["rank"] / n,
            "score": c["score"] / n,
            "hands": c["hands"],
            "ranks": [sum(r[arm]["rank"] == j for r in records) for j in range(1, 5)],
            "fed_rate": c["fed"] / max(1, c["cuts"]),
            "fed": c["fed"],
            "cuts": c["cuts"],
            "rating": c["rating"] / n
            if all("rating" in r[arm] for r in records)
            else None,
            **{
                k: c[k]
                for k in (
                    "wins",
                    "deal_in",
                    "tsumo",
                    "other_ron",
                    "large",
                    "paid_by_table",
                )
            },
        }
    return result


def replay_files(root, records):
    target = root / "pages"
    target.mkdir(exist_ok=True)
    for i in range(0, len(records), 5):
        for arm in ARMS:
            paths = [root / arm / f"{r['seed']}.json" for r in records[i : i + 5]]
            page = target / f"{arm}-{i // 5}.html"
            if page.exists() and page.stat().st_mtime >= max(
                p.stat().st_mtime for p in [*paths, TEMPLATE]
            ):
                continue
            page.write_text(
                TEMPLATE.read_text(encoding="utf8").replace(
                    "/*GAMES*/null", packed_games(paths)
                ),
                encoding="utf8",
            )


def render(root, records, result, plan):
    ci = result["ci"]
    ci_label = f"{ci[0]:+.2f} 至 {ci[1]:+.2f}" if ci else "样本不足"
    verdict = (
        "区间包含 0，尚不能确定扣牌对均顺的影响。"
        if ci and ci[0] <= 0 <= ci[1]
        else "区间只反映本次对手和座位设计下的抽样波动。"
    )
    pairs = ""
    for i, r in enumerate(records):
        step, where, a, b = r["change"]
        diff = r["on"]["rank"] - r["off"]["rank"]
        style = "gain" if diff < 0 else "loss" if diff > 0 else ""
        links = ""
        for arm, choice in zip(ARMS, [a, b]):
            links += f'<td><a href="pages/{arm}-{i // 5}.html#{i % 5 + 1}-{step}">{r[arm]["rank"]} 位 · {escape(choice or "回放")} ↗</a></td>'
        pairs += f'<tr class="{style}"><td>{r["seed"]} · {"东南西北"[r["seat"]]}</td><td>{escape(where)}</td>{links}<td>{diff:+d}</td></tr>'
    old, new = [result[k] for k in ARMS]
    measures = [
        ("均顺", lambda x: f"{x['rank']:.2f}"),
        ("一 / 二 / 三 / 四位", lambda x: " / ".join(map(str, x["ranks"]))),
        ("平均终局点", lambda x: f"{x['score']:,.0f}"),
        ("被鸣 / 舍牌", lambda x: f"{x['fed']} / {x['cuts']}  ({x['fed_rate']:.2%})"),
        ("局数", lambda x: str(x["hands"])),
    ]
    for name, key in [
        ("本家和牌", "wins"),
        ("本家放铳", "deal_in"),
        ("他家自摸", "tsumo"),
        ("他家之间荣和", "other_ron"),
        ("他家大牌，不含本家放铳", "large"),
    ]:
        measures.append((name, lambda x, k=key: f"{x[k]}  ({x[k] / x['hands']:.2%})"))
    if old["rating"] is not None and new["rating"] is not None:
        measures.append(("平均 Rating", lambda x: f"{x['rating']:.2%}"))
    if len(records) % 5 == 0:
        for key, arm in zip((old, new), ARMS):
            ranks = [r[arm]["rank"] for r in records]
            groups = [ranks[i : i + 5] for i in range(0, len(ranks), 5)]
            means = list(map(mean, groups))
            key["range5"] = f"{min(means):.1f} 至 {max(means):.1f}"
            key["goal5"] = (
                f"{sum(g.count(1) >= 2 or g.count(2) >= 3 for g in groups)} / {len(groups)}"
            )
        measures.append(("每五战均顺范围", lambda x: x["range5"]))
        measures.append(("五战达标组数", lambda x: x["goal5"]))
    metrics = "".join(
        f"<tr><td>{name}</td><td>{fmt(old)}</td><td>{fmt(new)}</td></tr>"
        for name, fmt in measures
    )
    label = "Mortal-S42" if plan["opponent"] == "mortal" else "Miai C"
    template = Path(__file__).with_name("paired_report.html").read_text(encoding="utf8")
    for key, value in {
        "opponent": label,
        "count": len(records),
        "delta": f"{result['delta']:+.2f}",
        "interval": ci_label,
        "verdict": verdict,
        "metrics": metrics,
        "pairs": pairs,
        **{k: result[k] for k in ["better", "same", "worse", "changed"]},
    }.items():
        template = template.replace("{{" + key + "}}", str(value))
    (root / "index.html").write_text(template, encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    plan = json.loads((args.folder / "plan.json").read_text())
    records = [read_pair(args.folder, plan, i) for i in range(plan["games"])]
    result = summarize(records)
    print(result, flush=True)
    (args.folder / "summary.json").write_text(
        json.dumps({"summary": result, "pairs": records}, ensure_ascii=False, indent=2),
        encoding="utf8",
    )
    replay_files(args.folder, records)
    render(args.folder, records, result, plan)
