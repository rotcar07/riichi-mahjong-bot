"""Conservative checks for a last-place finish on a non-dealer win."""

from collections import Counter

from riichienv import ActionType as A
from riichienv import Conditions, HandEvaluator


def win_ceiling(t, win, tsumo, target, remaining, reach_turn):
    """Optimistic payment, including every available ura slot, with no hidden tiles."""
    from strategy import dora

    o = t.o
    me = t.me
    ready = o.riichi_declared[me]
    hand = list(o.hand)
    if tsumo:
        hand.remove(win)
    # Do not turn a missing declaration or special-win context into an underestimate.
    if ready and reach_turn is None:
        return None
    if not o.dora_indicators or len(o.dora_indicators) > 1:
        return None
    if any(len(m.tiles) == 4 for ms in o.melds for m in ms):
        return None
    if t.turn <= 1 or remaining <= 3:
        return None
    counts = Counter(
        z // 4 for z in hand + [win] + [z for m in t.melds for z in m.tiles]
    )
    ura = []
    if ready:
        # Filling an unseen indicator with the best available predecessor is
        # an upper bound, including the possibility that it sits in the wall.
        available = [i for i in range(34) if t.seen[i] < 4]
        if not available:
            return None
        indicator = max(available, key=lambda i: counts[dora(i)])
        ura = [4 * indicator]
    cond = Conditions(
        tsumo=tsumo,
        riichi=ready and reach_turn != 1,
        double_riichi=ready and reach_turn == 1,
        ippatsu=ready and t.turn <= reach_turn + 1,
        player_wind=t.wind,
        round_wind=o.round_wind,
    )
    val = HandEvaluator(hand, t.melds).calc(win, o.dora_indicators, cond, ura)
    if not val.is_win or val.yakuman or val.pao_payer is not None:
        return None
    after = list(o.scores)
    after[me] += 1000 * o.riichi_sticks
    for seat in range(4):
        if seat == me:
            continue
        if tsumo:
            pay = (
                val.tsumo_agari_oya if seat == o.oya else val.tsumo_agari_ko
            ) + 100 * o.honba
        elif seat == target:
            pay = val.ron_agari + 300 * o.honba
        else:
            continue
        after[me] += pay
        after[seat] -= pay
    return after


def consider_pass(t, options, remaining, reach_turn):
    """Only for a provable fourth-place finish. Keep dealer continuations and west entry."""
    o = t.o
    if (
        t.rank != 4
        or t.me == o.oya
        or o.round_wind not in (1, 2)
        or o.kyoku_index % 4 != 3
    ):
        return None
    if max(o.scores) < 30000 or remaining <= 3:
        return None
    tsumo = any(a.action_type == A.TSUMO for a in options)
    target = None
    if tsumo:
        win = o.drawn_tile
        action = next(
            (a for a in options if a.action_type == A.DISCARD and a.tile == win), None
        )
    else:
        if not o.events or o.events[-1]["type"] != "dahai":
            return None
        target = o.events[-1]["actor"]
        win = next((a.tile for a in options if a.action_type == A.RON), None)
        action = next((a for a in options if a.action_type == A.PASS), None)
    if win is None or action is None:
        return None
    after = win_ceiling(t, win, tsumo, target, remaining, reach_turn)
    if after is None or max(after) < 30000:
        return None
    order = sorted(range(4), key=lambda p: (-after[p], p))
    if order[-1] != t.me:
        return None
    ready = o.riichi_declared[t.me]
    op = "自摸" if tsumo else "荣和"
    ending = (
        "立直后见逃将振听到局末，只能自摸。"
        if ready
        else (
            "切回和牌张会振听，须改听或自摸。"
            if tsumo
            else "同巡振听，等下次摸牌解除。"
        )
    )
    bound = "即使里宝牌按可见信息取上限，" if ready else ""
    reason = (
        f"末局子家第四，{op}会以第四名终局。{bound}计入本场和供托后至多{after[t.me]}点，"
        f"第三名仍有{after[order[2]]}点，首位仍达三万。牌山余{remaining}枚，见逃争取避四。"
        + ending
    )
    return action, reason, after
