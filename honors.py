"""Visible yakuhai opportunities. Points below are policy units, never han or odds."""

from collections import Counter
from math import comb

from riichienv import calculate_shanten

NAMES = "东南西北白发中"


def profile(table):
    """Cost of giving up a live value honor. Each kind is evaluated only once."""
    hand = table.o.hand
    counts = Counter(t // 4 for t in hand)
    fixed = counts + Counter(t // 4 for m in table.melds for t in m.tiles)
    already = any(fixed[k] >= 3 for k in table.yaku)
    result = {}
    pool = 136 - len(table.visible)
    for k, han in Counter(table.yaku).items():
        n = counts[k]
        unseen = 4 - table.seen[k]
        if n not in (1, 2) or unseen < 3 - n:
            continue
        name = ("双" if han == 2 else "") + NAMES[k - 27]
        # A three-to-seven draw horizon is a shape heuristic. The probability
        # conditions only on visible tiles; opponents may discard the honor first.
        horizon = min(pool, 7, max(0, 18 - table.turn), max(2, 2 * table.base_sh + 1))
        if horizon <= 0 or table.base_sh <= 0 or table.threat >= 0.74:
            continue
        chance = 1 - comb(pool - unseen, horizon) / comb(pool, horizon)
        urgency = max(0.15, 1 - table.threat)
        if n == 1:
            # Need both a matching draw and a different copy available to call.
            # A ready or nearly complete hand has less to gain from that detour.
            availability = 1 if unseen == 3 else 0.58
            readiness = 0.14 if table.base_sh == 1 else 1
            cost = (12 if han == 1 else 34) * chance * availability * readiness
            cost *= 0.46 if already else 1
            note = (
                f"{name}还有{unseen}枚未见，先摸成对再碰可得{han}番，之后也能吃碰其他面子。"
                f"仅按未见牌估算，未来{horizon}次摸牌至少摸到一枚的概率约{chance:.0%}，不含碰出的概率。"
            )
        else:
            # Remove the pair as a fixed pon. Determine whether another head
            # can be made without losing a step, including seven-pairs hands.
            rest = [t for t in hand if t // 4 != k]
            # Current hand is before a discard. Remove one tile before the
            # hypothetical pon and one after. Neither can be a called honor.
            if len(rest) < 3:
                continue
            after = min(
                (
                    calculate_shanten(rest[:i] + rest[i + 1 : j] + rest[j + 1 :])
                    for i in range(len(rest))
                    for j in range(i + 1, len(rest))
                ),
                default=99,
            )
            improves = after < table.base_sh
            cost = 7 if improves else 3.5 if after == table.base_sh else 0.6
            cost *= han * (1 if unseen == 2 else 0.72) * (0.65 if already else 1)
            note = (
                f"{name}已成对，另有{unseen}枚未见，三家打出都能碰。"
                f"碰成后有{han}番，"
                + ("有机会降低向听。" if improves else "但还要考虑雀头和门前价值。")
            )
        if cost > 0:
            result[k] = {
                "name": name,
                "han": han,
                "held": n,
                "unseen": unseen,
                "penalty": round(cost * urgency, 2),
                "note": note,
            }
    return result
