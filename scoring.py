"""Add calibrated, auditable terms to the four original axes. No inference engine."""

from extensions import phase
from finish import conditions
from improvement import apply_improvements, upgrade_reason
from judgement import YAO, hand_plan, signals
from open_pressure import PASS_CREDIT, apply_pressure
from position import position
from rule_weights import POINTS

BASE = ("原牌效", "原牌形", "原打点", "原防守")
SCALE = (25, 10, 15, 20)
AXES = ("牌效", "牌形", "打点", "防守")
READ_KEYS = frozenset(
    {
        "未再手出前通过",
        "副露后连续摸切",
        "副露末次手出邻张",
        "吃后手出邻张",
        "手切立直牌邻张",
        "副露后未换牌",
        "通牌后连续摸切",
        "副露后换牌",
        "连摸切后未通过中张",
        "对手手出后通牌",
        "手出后未动牌",
        "副露后再手出未通中张",
        "副露手出后字牌",
        "序盘多手出后生张",
        "摸切立直下生牌",
        "手切立直后字牌",
        PASS_CREDIT,
    }
)


# For 2+ shanten or a concrete attack. Do not disturb the detailed shape
# enumeration of unpressured one-shanten hands. Fixed in rule-score units
# before multiplying by 4.8. The fitted table is left intact for reproducible V7 replays.
# The weights below were chosen as groups, without fitting by seat, suit or seed.
REVIEW_OFFSETS = {
    # Don't give up efficiency on a narrow hand cheaply.
    "相对受入缺口": -0.325,
    "有效种类": 0.275,
    "中途受入缺口": -0.06,
    # A fresh draw deserves the same shape check as the concealed tiles.
    "摸切同效": -0.375,
    "本巡摸切": -0.225,
    "可补两面邻张": -0.45,
    "孤张二八": -0.225,
    # Multiple opponents and hand-change evidence are soft signals only.
    "现物为字牌": 1.0,
    "副露后连续摸切": -0.65,
    "序盘多手出后生张": -0.55,
    "中盘已切字牌": 0.5,
    "多家副露下中张": -0.45,
    "现物保留": 0.375,
    "连摸切后未通过中张": -0.4,
    "中张无筋": -0.325,
    # Compare the incremental risk among candidates maintaining shanten.
    "推进行牌的额外风险": -0.6,
    "较大失点": -0.2,
}


def revised_points(weights):
    return {**weights, **{k: weights.get(k, 0) + v for k, v in REVIEW_OFFSETS.items()}}


REVISED = {
    k: revised_points(values)
    for k, values in POINTS.items()
    if k in ("middle", "far", "open", "riichi", "color")
}


def plan_name(x, p):
    if orphan_route(x, p):
        return f"国士无双{p['kokushi']}向听，所缺的种类都还有未见牌，先保住幺九种类和雀头。"
    if 0 < p["seven"] <= 2 and p["seven"] <= x.base_sh:
        return f"已有{p['pairs']}种对子，七对子{p['seven']}向听，比较纵向重叠和面子手的受入。"
    if p["flush"] and 0 < p["off"] <= 3:
        return (
            "有染"
            + "万筒索"[p["main"]]
            + "的可能，异色数牌还有"
            + str(p["off"])
            + "枚，暂不锁定染手。"
        )
    return ""


def orphan_route(x, p):
    """An exception for unusually advanced hands, never a general bonus."""
    if p["kokushi"] > 2 or p["kokushi"] != x.base_sh or x.threat >= 0.5:
        return False
    if len(p["counts"].keys() & YAO) < 11 or p["seven"] <= x.base_sh:
        return False
    from structure import Structure

    return Structure(p["counts"], 0).after(None)[0] > x.base_sh


def orphan_terms(x, r):
    """At eleven or more kinds, spending a unique terminal loses a full step."""
    k = r["id"] // 4
    center = k < 27 and 2 <= k % 9 <= 6
    inside = k < 27 and 3 <= k % 9 <= 5
    return [
        {"国士退向听": -38 * (r["sh"] - x.base_sh)},
        {
            "国士保留幺九": -5 * int(k in YAO),
            "先处理难留中张": 1.2 * center + 1.5 * inside,
        },
        {},
        {"原防守": r["parts"][3]},
    ]


def evidence(x, k):
    """Show facts behind weak opposing reads without assigning a wait to anyone."""
    from strategy import KINDS

    facts = []
    for p, _, _, safe in x.pressure:
        if k in safe:
            continue
        r = x.reads[p]
        name = "自下对上"[(p - x.me) % 4] + "家"
        if x.ready[p] and r.declaration_draw is not None:
            name += (
                ("摸切" if r.declaration_draw else "手切")
                + KINDS[r.declaration_cut]
                + "立直"
            )
            facts.append(name)
        elif x.opened[p] and r.last_call:
            name += str(x.opened[p]) + "副露"
            if r.after_call is not None and r.last_call in ("chi", "pon"):
                name += ("，吃后打" if r.last_call == "chi" else "，碰后打") + KINDS[
                    r.after_call
                ]
            if r.last_change is not None and r.last_change != r.after_call:
                name += "，之后手出" + KINDS[r.last_change]
            if r.consecutive == 1:
                name += "，最近一次摸切"
            elif r.consecutive:
                name += f"，最近连续摸切{r.consecutive}次"
            if k in r.recent:
                name += "，期间已有其他人打过" + KINDS[k]
            facts.append(name)
        elif k in r.recent and r.last_change is not None:
            facts.append(
                name
                + "手出"
                + KINDS[r.last_change]
                + "后，已有他家打过"
                + KINDS[k]
                + "，尚未再见手出"
            )
    if facts:
        return "。".join(facts) + "。手出与摸切只作读牌线索，不能确定听牌或等待。"
    return ""


def calibrate(
    table, reads, remaining, rows, weights, mode, *, revised=True, tactics=False
):
    if table.base_sh < 0 or len(rows) < 2:
        return weights
    x = position(table, reads, remaining)
    x.mode = mode
    ready = table.base_sh == 0 or any(r["reach"] for r in rows)
    which = "finish" if ready else phase(x)
    plan = hand_plan(x)
    if not ready and x.threat < 0.5:
        if x.base_sh == 1 and plan["seven"] == 1 and plan["pairs"] >= 5:
            which = "five"
        elif x.base_sh >= 2 and plan["flush"] and plan["off"] <= 3:
            which = "color"
    coeff = REVISED[which] if revised and which in REVISED else POINTS[which]
    scale = 4.8
    base = [scale * coeff.get(k, 0) / v for k, v in zip(BASE, SCALE)]
    terms = []
    intent = plan_name(x, plan)
    special = not ready and orphan_route(x, plan)
    if special:
        base = [0, 0, 0, 1]
    evaluations = conditions(x, rows) if ready else signals(x, rows)
    for r, fs in zip(rows, evaluations, strict=True):
        if special:
            r.pop("honor", None)
            r.pop("ryanmen", None)
            r["paths"]["国士无双"] = r["sh"]
            terms.append(orphan_terms(x, r))
            continue
        adjusted = []
        for idx, part in enumerate(fs):
            by_name = {
                name: round(scale * coeff[name] * val, 3)
                for name, val in part.items()
                if val and name in coeff
            }
            if idx == 1 and r.get("relief"):
                r["relief_points"] = r["relief"] * weights[1]
                # Keep the exact 134/679 contribution independently switchable.
                by_name["原牌形"] = (
                    by_name.get("原牌形", 0) + (1 - base[1]) * r["relief"] * weights[1]
                )
            if idx == 1 and r.get("wait_profile", {}).get("bare"):
                # A small tie-breaker for a visible tanki. Full walls are
                # counted using exposed tiles only, never the concealed hand.
                outside = (
                    part.get("端张待牌", 0)
                    + 0.7 * part.get("二八待牌", 0)
                    + 0.7 * part.get("明壁旁听牌", 0)
                    + part.get("听字牌", 0)
                    - 0.5 * part.get("裸单骑中张", 0)
                )
                by_name["裸单骑出和条件"] = round(scale * 0.4 * outside, 3)
            if (
                idx == 1
                and x.turn <= 5
                and x.threat < 0.18
                and r.get("honor")
                and r["sh"] >= 2
                and r["honor"]["held"] == 1
                and r["honor"]["unseen"] == 3
                and any(
                    o["sh"] == r["sh"]
                    and o["waits"] == r["waits"]
                    and o["id"] < 108
                    and o["id"] // 4 % 9 in (0, 8)
                    and not table.bonus[o["id"] // 4]
                    for o in rows
                )
            ):
                by_name["同受入保留生役牌"] = -2.0
            if idx == 3 and (r.get("control") or {}).get("critical"):
                # Do not attenuate responsibility-payment protection.
                by_name["包牌风险"] = -r["control"]["cost"] * (1 - base[3])
            adjusted.append(by_name)
        terms.append(adjusted)
    if tactics and not ready and not special:
        pressure = apply_pressure(x, rows, terms)
        if which == "middle" and not pressure:
            apply_improvements(x, rows, terms)
    for r, term in zip(rows, terms):
        r["parts"] = [round(sum(axis.values()), 2) for axis in term]
        r["score"] = round(sum(r["parts"]), 2)
        r["phase"] = "orphan" if special else which
        observation = {
            key: round(z, 3) for key, z in term[3].items() if key in READ_KEYS and z
        }
        if observation:
            r["read_terms"] = observation
        r["plain_score"] = round(
            sum(r["parts"][:3])
            + round(sum(z for key, z in term[3].items() if key not in READ_KEYS), 2),
            2,
        )
    ranked = sorted(range(len(rows)), key=lambda j: -rows[j]["score"])
    for j, r in enumerate(rows):
        alt = ranked[1] if j == ranked[0] else ranked[0]
        other = rows[alt]
        differences = []
        for axis, group in enumerate(terms[j]):
            oth = terms[alt][axis]
            for name in sorted(set(group) | set(oth)):
                here = group.get(name, 0)
                there = oth.get(name, 0)
                if abs(here - there) > 0.03:
                    differences.append(
                        (round(here - there, 2), axis, name, here, there)
                    )
        differences.sort(key=lambda z: -abs(z[0]))
        r["comparison"] = [
            (name, i, round(h, 2), round(v, 2)) for _, i, name, h, v in differences[:5]
        ]
        r["versus"] = other["tile"]
        r["versus_reach"] = other["reach"]
        r["calibrated"] = True
        r["base_scale"] = base
        # Each list plus its displayed residual reconciles exactly with its axis.
        r["contributions"] = []
        for axis, by_name in enumerate(terms[j]):
            order = sorted(by_name.items(), key=lambda z: -abs(z[1]))
            show = [[k, round(z, 2)] for k, z in order[:3] if abs(z) >= 0.005]
            rest = round(r["parts"][axis] - sum(t[1] for t in show), 2)
            if rest:
                show.append(["其余规则合计", rest])
            r["contributions"].append(show)
        if j in ranked[:3]:
            if intent:
                r["plan"] = intent
            clue = evidence(x, r["id"] // 4) if r.get("read_terms") else ""
            if clue:
                r["read"] = clue
    rows.sort(key=lambda r: -r["score"])
    alternative = max(rows, key=lambda r: r["plain_score"])
    if (
        alternative is not rows[0]
        and alternative["plain_score"] > rows[0]["plain_score"]
    ):
        a, b = rows[0], alternative
        a["read_flip"] = {
            "tile": b["tile"],
            "reach": b["reach"],
            "before": round(a["plain_score"] - b["plain_score"], 2),
            "after": round(a["score"] - b["score"], 2),
            "note": a.get("read") or evidence(x, b["id"] // 4),
        }
    return [round(a * b, 4) for a, b in zip(weights, base)]


def explain_choice(row, rows, mode):
    from strategy import label

    alt = next(o for o in rows if o is not row)
    diff = row["score"] - alt["score"]
    parts = [v - w for v, w in zip(row["parts"], alt["parts"])]
    main = max(range(4), key=lambda i: parts[i])
    text = row.get("plan", "")
    profile = row.get("wait_profile")
    if profile and profile["bare"]:
        text += (
            "四组面子已经亮出，裸单骑等"
            + "、".join(row["waits"])
            + "，同时比较待牌容易打出的程度和本打风险。"
        )
    if profile and profile["walls"]:
        text += "待牌附近有四枚全见的壁。"
    if profile and profile["safe"]:
        text += f"其中{profile['safe']}枚未见牌的牌种是立直家的现物。"
    if row.get("phase") == "five":
        regular = row["paths"]["面子手"]
        pairs = row["paths"]["七对子"]
        text += f"此打之后，七对子{pairs}向听，面子手{regular}向听。"
    if row.get("phase") == "color" and "混一色或清一色" in row.get("paths", {}):
        sh_color = row["paths"]["混一色或清一色"]
        text += f"只算主色和字牌的面子手约{sh_color}向听。"
    if row["reach"]:
        quiet = next((r for r in rows if not r["reach"] and r["id"] == row["id"]), None)
        if quiet and not quiet["live"] and row["live"]:
            text += "同牌默听暂时没有荣和役，立直后有役。"
        elif quiet and quiet["live"]:
            text += f"默听估计荣和{quiet['value']}点，立直后约{row['value']}点。"
        text += "立直要支付一千点，之后锁定手牌。"
    elif not row["sh"] and any(r["reach"] and r["id"] == row["id"] for r in rows):
        text += "默听保留换听和撤退的余地，省下立直棒。"
    sh = "听牌" if not alt["sh"] else str(alt["sh"]) + "向听"
    if row is not rows[0]:
        gap = "两项同分" if abs(diff) < 0.005 else f"分差 {abs(diff):.2f}"
        text += f"这次抽到第{rows.index(row) + 1}选，概率 {row['prob']:.2%}。首选{label(alt)}，{gap}。"
    else:
        text += f"{label(alt)}是{sh}、{alt['count']}枚。"
        if diff > 0.001:
            if row["sh"] < alt["sh"]:
                text += f"少{alt['sh'] - row['sh']}向听，离和牌更近。"
            elif row["sh"] > alt["sh"]:
                text += f"比这一路多{row['sh'] - alt['sh']}向听。"
            elif row["sh"] == alt["sh"] and row["count"] > alt["count"]:
                text += f"同向听多{row['count'] - alt['count']}枚进张。"
            elif row["sh"] == alt["sh"] and row["count"] < alt["count"]:
                text += f"让出{alt['count'] - row['count']}枚进张。"
            if main == 2 and row["bonus"] > alt["bonus"]:
                text += f"多保留{row['bonus'] - alt['bonus']}枚宝牌加成。"
            elif main == 2 and row["value"] > alt["value"] and not row["reach"]:
                text += f"估计打点{row['value']}，另一路约{alt['value']}。"
            if main == 3:
                safe = [s for s in row["safety"] if "立直" in s and "现物" in s]
                if safe:
                    text += "、".join(safe) + "。"
            if alt.get("overlap") and not row.get("overlap") and row["sh"] <= alt["sh"]:
                text += f"{label(alt)}后可能有二度受，" + alt["overlap"]
            if main == 1 and alt.get("honor") and not row.get("honor"):
                text += "保住" + alt["honor"]["name"] + "重叠或碰牌的机会。"
            text += (
                f"比较四项后，{AXES[main]}领先{parts[main]:.2f}分，总分多{diff:.2f}分。"
            )
        else:
            text += "两项同分，按候选顺序取舍。"
        positives = [
            (h - v, n) for n, i, h, v in row["comparison"] if i == main and h > v
        ]
        if positives and diff > 0.001:
            delta, name = max(positives)
            if name not in BASE:
                text += f"其中「{name}」相对多{delta:.2f}分。"
    if row.get("width") and alt.get("width") and row["width"] > alt["width"]:
        text += f"进听后平均可听{row['width']}枚，另一方案约{alt['width']}枚。"
    if row.get("plan", "").startswith("国士无双"):
        return text
    if row.get("honor"):
        h = row["honor"]
        text += f"放弃{h['name']}的{h['han']}番潜力。"
        if row["sh"] == 1 and h["held"] == 1:
            text += "孤张还要先摸成对，目前已是一向听。"
    elif mode != "弃和":
        kept = max(
            (r["honor"] for r in rows if r.get("honor") and r["sh"] == row["sh"]),
            key=lambda h: h["penalty"],
            default=None,
        )
        if kept:
            text += "保留鸣牌权。" + kept["note"]
    if row.get("read_flip"):
        swap = row["read_flip"]
        other = ("立直打" if swap["reach"] else "打") + swap["tile"]
        text += f"去掉手出、摸切相关项，{other}会领先{-swap['before']:.2f}分。"
        text += swap["note"]
    elif row.get("read") and (mode != "进攻" or main == 3):
        text += row["read"]
    if mode == "弃和" or main == 3:
        text += f"单打估计失点{row['loss']}，另一方案{alt['loss']}。"
    if row.get("upgrade", {}).get("points"):
        text += upgrade_reason(row)
    if alt.get("pressure_notes") and row is rows[0]:
        text += f"若打{alt['tile']}，" + alt["pressure_notes"][0]
    risk = alt.get("control")
    if risk and risk["cost"] > (row.get("control") or {}).get("cost", 0):
        text += "若打" + alt["tile"] + "，" + risk["note"]
    for r in rows:
        if r is not row and (r.get("control") or {}).get("critical"):
            text += "扣住" + r["tile"] + "。" + r["control"]["note"]
    return text
