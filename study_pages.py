"""Build the offline review desk and the first-turn drill workbook."""

import json
from collections import Counter
from pathlib import Path

from review_gap import aggregate, gap
from series_report import dump_csv, examples, grouped, read, replay, save_json

BASE = Path(__file__).resolve().parent
OFFICIAL = {
    "final-45101": "2a48279d3c86e0d4",
    "final-45200": "37f711b64f4acb06",
    "v2-36001": "e5a9e92552874e7f",
}


def write(template, path, data, extra=None):
    text = (BASE / template).read_text(encoding="utf8")
    text = text.replace("/*STYLE*/", (BASE / "study.css").read_text(encoding="utf8"))
    for k, v in (extra or {}).items():
        text = text.replace(k, v)
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    )
    path.write_text(text.replace("/*DATA*/null", payload), encoding="utf8")
    print(path, path.stat().st_size)


def drills(folder):
    d = read(folder / "final.json")
    base = read(folder / "independent.json")
    assert base["seed"] == d["seed"]
    for row, old in zip(d["rows"], base["rows"], strict=True):
        assert all(row[k] == old[k] for k in ("hand", "marker", "preferred", "group"))
        row["old"] = old["choice"]
    d["base"] = base["groups"]
    source = (BASE / "viewer.html").read_text(encoding="utf8")
    art = source[source.index("<svg xmlns") : source.index("</svg>") + 6]
    draw = source[source.index("function tile(") : source.index("const backs=")]
    assert art.count("<symbol") == 37
    write(
        "drill_practice.html",
        folder / "index.html",
        d,
        {"<!--ART-->": art, "/*TILE*/": draw},
    )
    return {k: d[k] for k in ("groups", "base", "seed", "n")}


def official(root):
    results = []
    files = []
    aligned = []
    for tag, code in OFFICIAL.items():
        path = root / "official" / (tag + ".json")
        g = read(path)
        r = read(path.with_suffix(".report"))
        assert r["show_rating"] and r["review"]["model_tag"] == "4.1b"
        assert g["rating"]["value"] == r["review"]["rating"]
        v = "v2/dev" if tag.startswith("v2") else "v7/test"
        raw = read(root / v / (str(g["seed"]) + ".json"))
        assert raw["events"] == g["events"] and g["seat"] == r["player_id"]
        files.append(path)
        if tag.startswith("final"):
            rows, _counts = gap(raw, g)
            assert len(rows) == g["rating"]["total"]
            for row in rows:
                row["url"] = (
                    "official/replay.html#" + str(len(files)) + "-" + str(row["step"])
                )
                i = g["seed"] - 45101
                row["local"] = f"replays/v7-{1 + i // 4:02}.html#{1 + i % 4}-" + str(
                    row["step"]
                )
            aligned.extend(rows)
        results.append(
            {
                "tag": tag,
                "seat": g["seat"],
                "web": g["rating"],
                "local": raw["rating"],
                "link": "https://mjai.ekyu.moe/killerducky/?data=/report/"
                + code
                + ".json",
                "url": "official/replay.html#" + str(len(files)),
                "log": "official/" + tag + ".tenhou.json",
            }
        )
    replay(root / "official/replay.html", files)
    save_json(root / "official/verification.json", results)
    comparison = {
        "summary": aggregate(aligned),
        "rows": sorted(aligned, key=lambda r: -abs(r["delta"])),
    }
    save_json(root / "official/aligned.json", comparison)
    return results


def verified(root, name, n):
    d = read(root / ("verify-" + name + ".json"))
    assert not d["errors"] and len(d["files"]) == n
    c = Counter()
    for item in d["files"].values():
        c.update(item["c"])
    return dict(c)


def render(root, part="page"):
    d = drills(root / "drills")
    if part == "drill":
        return
    tags = ["v0", "v7"]
    checks = {"primary": verified(root, "primary", 200)}
    if (root / "miai-games.json").exists():
        tags.append("miai")
        checks["miai"] = verified(root, "miai", 40)
    samples = {k: read(root / (k + "-games.json")) for k in tags}
    stats = {k: read(root / (k + "-summary.json")) for k in tags}
    for records in samples.values():
        assert all(
            (root / g["log"]).exists() and (root / g["url"].split("#")[0]).exists()
            for g in records
        )
    dump_csv(root / "games.csv", samples)
    compact = {
        k: [
            {a: g[a] for a in ("seed", "rank", "score", "url", "log", "seat", "rating")}
            for g in v
        ]
        for k, v in samples.items()
    }
    ex = examples(samples)
    save_json(root / "examples.json", ex)
    data = {
        "games": compact,
        "stats": stats,
        "paired": read(root / "paired-stats.json"),
        "checks": checks,
        "drill": d,
        "official": official(root),
        "groups": grouped(samples.get("miai", [])),
    }
    data["gap"] = read(root / "official/aligned.json")
    save_json(root / "summary.json", data)
    data["cases"] = ex
    write("study_report.html", root / "index.html", data)
