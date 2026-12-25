"""Offline official review index. Never submits a game or contacts the website."""

import csv
from collections import Counter
from pathlib import Path
from statistics import mean, median
from zipfile import ZIP_DEFLATED, ZipFile

from mortal_review import import_report
from review_gap import aggregate, gap
from scorebook import result
from series_report import read, replay, save_json
from study_pages import write


def one_game(root, seed):
    name = str(seed)
    source = root / (name + ".json")
    web = read(source)
    raw = read(root / ("test" if seed >= 51001 else "../v7/miai") / (name + ".json"))
    report = read(root / (name + ".report"))
    assert report["show_rating"] and report["review"]["model_tag"] == "4.1b"
    assert report["split_logs"] and web["events"] == raw["events"]
    assert raw["seat"] == web["seat"] == (seed - 1) % 4
    assert web["done"] and web["seed"] == seed
    assert raw["temperature"] is None
    assert bool(web.get("revised")) == (seed >= 51001)
    assert read(root / (name + ".tenhou.json"))["log"] == [
        r["log"][0] for r in report["split_logs"]
    ]
    import_report(web, report)
    rows, book = gap(raw, web)
    metadata = result(web)
    assert book["web"] == metadata["rating"]["total"]
    file = root / ("game-" + name + ".html")
    if not file.is_file() or file.stat().st_mtime < max(
        Path("viewer.html").stat().st_mtime, source.stat().st_mtime
    ):
        replay(file, [source])
    steps = {s["index"]: s for s in web["steps"]}
    for r in rows:
        step = steps[r["index"]]
        r["reason"] = step["reason"]
        r["hand"] = step["hand"]
        r["when"] = r["when"].replace(" · ", " ")
        r["url"] = file.name + "#1-" + str(r["step"])
        for m in (r["s42"], r["web"]):
            m.pop("mask", None)
    game = {
        "seed": seed,
        "group": "主验收"
        if 51001 <= seed <= 51008
        else "追加"
        if seed > 51008
        else "开发",
        "url": file.name,
        "link": web["officialUrl"],
        "log": name + ".tenhou.json",
        "seat": web["seat"],
        "web": web["rating"],
        "s42": raw["rating"],
        "rank": metadata["rank"],
        "score": metadata["score"],
        "hands": metadata["counts"]["hands"],
        "observations": book,
    }
    return game, rows


def summary(items):
    if not items:
        return None
    values = [x["web"]["value"] for x in items]
    return {
        "num": len(items),
        "mean": mean(values),
        "median": median(values),
        "pass": sum(x >= 0.93 for x in values),
        "min": min(values),
        "max": max(values),
        "total": sum(a["web"]["total"] for a in items),
        "hits": sum(a["web"]["matches"] for a in items),
        "rank": mean(a["rank"] for a in items),
        "local": mean(a["s42"]["value"] for a in items),
        "places": [sum(a["rank"] == i for a in items) for i in (1, 2, 3, 4)],
        "hands": sum(a["hands"] for a in items),
    }


def study(root):
    changes = read(root / "devcompare.json")
    changed = [i for i in changes if i["old"] != i["new"]]
    f = Counter()
    for x in changes:
        f[x["seed"]] += x["delta"]
    return {
        "n": len(changes),
        "walls": len(f),
        "positive": sum(v > 0 for v in f.values()),
        "gain": sum(v for v in f.values()),
        "flips": len(changed),
        "up": sum(x["delta"] > 0 for x in changed),
        "down": sum(x["delta"] < 0 for x in changed),
        "same": sum(x["delta"] == 0 for x in changed),
        "old": sum(x["old"] == x["b"] for x in changes),
        "new": sum(x["new"] == x["b"] for x in changes),
        "cases": [q for q in changed if q["source"].startswith("470")],
    }


def build(root):
    from hashlib import sha256
    from shutil import copyfile

    from study_pages import drills

    for name, digest in read(root / "v8/manifest.json")["policy"].items():
        assert sha256((root / "v8/src" / name).read_bytes()).hexdigest() == digest, name
    main, rows = [], []
    for i in range(51001, 51009):
        game, r = one_game(root, i)
        main.append(game)
        rows.extend(r)
    dev = [one_game(root, i)[0] for i in range(47001, 47005)]
    games = main + dev
    with ZipFile(root / "logs.zip", "w", ZIP_DEFLATED) as z:
        for g in games:
            log = read(root / g["log"])
            assert set(log) == {"log", "rule", "name"} and log["name"] == list("ABCD")
            z.write(root / g["log"], f"{g['seed']}-seat{g['seat']}.json")
    with (root / "games.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(
            (
                "分组",
                "种子",
                "座位",
                "顺位",
                "点数",
                "官方4.1b",
                "本地S42",
                "官网命中",
                "官网决策",
                "官网报告",
            )
        )
        for g in games:
            w.writerow(
                [g[k] for k in ("group", "seed", "seat", "rank", "score")]
                + [
                    g["web"]["value"],
                    g["s42"]["value"],
                    g["web"]["matches"],
                    g["web"]["total"],
                    g["link"],
                ]
            )
    test = read(root / "testcompare.json")
    pairs = {(a["seed"], a["index"]): a for a in test}
    assert len(pairs) == sum(a["web"]["total"] for a in main)
    for r in rows:
        c = pairs[r["seed"], r["index"]]
        assert (
            c["hand"] == r["hand"]
            and c["step"] == r["step"]
            and c["b"] == r["web"]["id"]
        )
        if c["old"] != c["new"]:
            r["change"] = {k: c[k] for k in ("old", "new", "delta", "reason", "was")}
    data = {
        "games": games,
        "summary": summary(main),
        "groups": aggregate(rows),
        "dev": study(root),
        "test": {
            "old": sum(q["b"] == q["old"] for q in test),
            "new": sum(q["b"] == q["new"] for q in test),
            "gain": sum(q["delta"] for q in test),
            "up": sum(q["delta"] > 0 for q in test),
            "down": sum(q["delta"] < 0 for q in test),
        },
    }
    data["dev"].pop("cases")
    data["secondary"] = {
        k: v
        for k, v in read(root / "secondary.json").items()
        if k not in ("before", "after")
    }
    folder = root / "drills"
    folder.mkdir(exist_ok=True)
    for new, old in (("final", "release"), ("independent", "independent")):
        copyfile(root.parent / "drills" / (old + ".json"), folder / (new + ".json"))
    data["drill"] = drills(folder)
    page = folder / "index.html"
    page.write_text(
        page.read_text(encoding="utf8").replace(
            "../../bench/evolve7.html", "../../../bench/release.html"
        ),
        encoding="utf8",
    )
    if (root / "default-summary.json").is_file():
        data["release"] = read(root / "default-summary.json")
        data["live"] = [
            {k: g[k] for k in ("rank", "score", "seed", "url", "log", "seat")}
            for g in read(root / "default-games.json")
        ]
    print(data["summary"], data["groups"], data["test"])
    save_json(root / "summary.json", data)
    save_json(root / "detail.json", rows)
    data["rows"] = rows
    write("official_series.html", root / "index.html", data)


if __name__ == "__main__":
    build(Path("runs/evolve/web"))
