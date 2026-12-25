"""A compact, perspective-limited description used for play and for offline drills."""

from types import SimpleNamespace

from riichienv import ActionType as A
from riichienv import Meld, MeldType, calculate_shanten


def position(t, reads, remaining):
    o = t.o
    return SimpleNamespace(
        hand=list(o.hand),
        draw=o.drawn_tile,
        me=t.me,
        dealer=o.oya,
        scores=list(o.scores),
        wind=t.wind,
        round=o.round_wind,
        last=t.late,
        rank=t.rank,
        turn=t.turn,
        kyoku=o.kyoku_index,
        bonus=t.bonus,
        seen=t.seen,
        yaku=t.yaku,
        base_sh=t.base_sh,
        remaining=remaining,
        pressure=t.pressure,
        threat=t.threat,
        rivers=t.rivers,
        melds=[[list(m.tiles) for m in ms] for ms in o.melds],
        opened=[sum(m.opened for m in ms) for ms in o.melds],
        ready=list(o.riichi_declared),
        reads=reads.seats,
    )


def call_options(t, a):
    """Enumerate legal follow-up discards. Remove kuikae and duplicate physical copies."""
    from strategy import RED

    chi = a.action_type == A.CHI
    called = a.tile // 4
    group = [a.tile] + a.consume_tiles
    kind = MeldType.Chi if chi else MeldType.Pon
    melds = t.melds + [Meld(kind, group, True)]
    left = list(t.o.hand)
    for u in a.consume_tiles:
        left.remove(u)
    banned = {called}
    if chi:
        # Switching 123 to 234 and vice versa counts as kuikae.
        if all(x // 4 > called for x in a.consume_tiles) and called % 9 < 6:
            banned.add(called + 3)
        if all(x // 4 < called for x in a.consume_tiles) and called % 9 >= 3:
            banned.add(called - 3)
    used = set()
    offers = []
    counts = [z // 4 for z in t.o.hand]
    # A four/five-pair hand may trade one step of chiitoitsu for a callable
    # yakuhai / toitoi hand. Do not use this exception for a random chi.
    pair_switch = (
        not chi
        and not t.melds
        and t.base_sh > 0
        and sum(counts.count(z) >= 2 for z in set(counts)) >= 4
    )
    for x in left:
        key = x // 4, x in RED
        if x // 4 in banned or key in used:
            continue
        used.add(key)
        hand = left.copy()
        hand.remove(x)
        if calculate_shanten(hand) > t.base_sh + pair_switch:
            continue
        row = t.evaluate(hand, melds, x)
        offers.append(
            {
                k: row[k]
                for k in (
                    "id",
                    "sh",
                    "live",
                    "furiten",
                    "count",
                    "value",
                    "loss",
                    "bonus",
                    "waits",
                )
            }
        )
    return offers
