"""Compare two independent reviewers on identical actions, including skipped decisions."""

from collections import Counter, defaultdict

from mortal_review import display, label


def label_text(m):
    title = {
        "dahai": "打",
        "chi": "吃",
        "pon": "碰",
        "reach": "立直",
        "ankan": "暗杠",
        "daiminkan": "大明杠",
        "kakan": "加杠",
        "none": "过",
        "hora": "和牌",
        "ryukyoku": "九种九牌",
    }[m["type"]]
    t = m.get("pai") or m.get("consumed", [None])[0]
    return title + (display(t) if t else "")


def grade(step):
    if not step.get("review"):
        return None
    moves = {label(d["move"]): d for d in step["review"]}
    assert len(moves) == len(step["review"])
    q = {i: m["q"] for i, m in moves.items()}
    a = label(step["move"])
    b = max(q, key=q.get)
    scale = max(q.values()) - min(q.values())
    expected = step.get("review_expected", moves[b]["move"])
    is_hit = step.get("review_equal", a == b)
    value = 1 if is_hit else (q[a] - min(q.values())) / max(scale, 1e-6)
    return {
        "id": label(expected),
        "name": label_text(expected),
        "prob": moves.get(label(expected), {}).get("prob"),
        "hit": is_hit,
        "loss": 1 - value,
        "mask": sorted(q),
    }


def gap(local, official):
    if local["events"] != official["events"] or local["seat"] != official["seat"]:
        raise ValueError("different source games")
    starts = [i for i, e in enumerate(local["events"], 1) if e["type"] == "end_kyoku"]
    cursor = 0
    rows = []
    book = Counter()
    for s, t in zip(local["steps"], official["steps"], strict=True):
        assert (s["index"], s["move"], s["hand"]) == (t["index"], t["move"], t["hand"])
        cursor += int(not s.get("declared"))
        step = cursor + sum(i < s["index"] for i in starts)
        a, b = grade(s), grade(t)
        if not a and not b:
            continue
        for k, e in zip(["s42", "web"], [a, b]):
            if e:
                book[k] += 1
                book[k + "Hits"] += int(e["hit"])
                book[k + "Loss"] += e["loss"]
        if not a or not b or a["mask"] != b["mask"]:
            book["skipped"] += 1
            continue
        ids = b["mask"]
        key = (
            "宣言牌"
            if s.get("declared")
            else "立直判断"
            if 37 in ids
            else "和牌"
            if 43 in ids
            else "副露"
            if 45 in ids
            else "杠"
            if 42 in ids
            else "舍牌"
        )
        rows.append(
            {
                "seed": local["seed"],
                "index": s["index"],
                "step": step,
                "kind": key,
                "when": s["round"]
                + (" " + str(s["honba"]) + "本" if s["honba"] else "")
                + " · "
                + str(s["turn"])
                + "巡",
                "action": s["action"],
                "s42": a,
                "web": b,
                "delta": b["loss"] - a["loss"],
            }
        )
    for k, g in zip(["s42", "web"], [local, official]):
        r = g["rating"]
        assert book[k] == r["total"] and book[k + "Hits"] == r["matches"], (k, book, r)
        assert abs((1 - book[k + "Loss"] / book[k]) ** 2 - r["value"]) < 1e-6
    return rows, dict(book)


def aggregate(rows):
    summary = defaultdict(Counter)
    for row in rows:
        for k in ["全部", row["kind"]]:
            c = summary[k]
            c["n"] += 1
            c["same"] += int(row["s42"]["id"] == row["web"]["id"])
            for mode in ["s42", "web"]:
                c[mode + "Hits"] += int(row[mode]["hit"])
                c[mode + "Loss"] += row[mode]["loss"]
            c["delta"] += row["delta"]
    return {k: dict(v) for k, v in summary.items()}
