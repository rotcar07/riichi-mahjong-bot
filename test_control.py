from itertools import combinations

import pytest
from riichienv import Action, ActionType, Meld, MeldType

from control import both_chance, pair_chance, placement
from control_audit import outcomes
from strategy import Rules, Table
from test_bot import hand, observation


def table(o, remaining=70):
    return Table(o, [set() for _ in range(4)], remaining)


def pon(s):
    return Meld(MeldType.Pon, hand(s), True)


def test_priors_match_small_urn():
    samples = list(combinations(range(10), 4))
    assert pair_chance(10, 4, 3) == pytest.approx(
        sum(sum(i < 3 for i in h) >= 2 for h in samples) / len(samples)
    )
    assert both_chance(10, 4, 2, 3) == pytest.approx(
        sum(min(h) < 2 and max(h) >= 7 for h in samples) / len(samples)
    )
    assert both_chance(10, 4, 0, 2) == pair_chance(10, 4, 1) == 0


@pytest.mark.parametrize(
    "groups,last,role",
    [
        (["555z", "666z"], "7z", "大三元"),
        (["111z", "222z", "333z"], "4z", "大四喜"),
    ],
)
def test_yakuman_key(groups, last, role):
    o = observation("1479m1358p25789s" + last)
    o.melds[0] = list(map(pon, groups))
    _, d = Rules().choose(o)
    key = next(r for r in d["rows"] if r["id"] == hand(last)[0])
    assert key["control"]["critical"] and not key["prob"]
    assert role in d["reason"]
    o.discards[3] = [hand(last)[0] + 1, hand(last)[0] + 2]
    assert not table(o).control.assess(hand(last)[0])


def test_only_next_can_chi_and_color_requires_evidence():
    o = observation("111m34578p235679s")
    t = hand("1m")[0]
    for p in (0, 1, 3):
        o.melds = [[] for _ in range(4)]
        o.melds[p] = [Meld(MeldType.Chi, hand("456m"), True), pon("555z")]
        o.discards[p] = hand("199p1s")
        risk = table(o).control.assess(t)
        if p == 3:
            assert "疑似染万" in risk["note"] and "吃" in risk["note"]
            assert not table(o).control.assess(hand("8p")[0])
        else:
            assert not risk
    o.discards[0] = hand("2222m")
    assert not table(o).control.assess(t)


def test_skip_locked_last_tile_and_quiz():
    o = observation("1479m1358p2579s17z")
    t = hand("7z")[0]
    o.riichi_declared = [True, True, False, True]
    assert not table(o).control.assess(t)
    o.riichi_declared = [False] * 4
    assert not table(o).control.assess(t)
    o.melds[3] = [pon("555z")]
    assert table(o).control.assess(t)
    assert not table(o, 0).control.assess(t)
    o.problem_turn = 5
    assert not table(o).control.assess(t)


def test_placement_includes_tsumo_sticks_and_close_rivals():
    o = observation("1479m1358p2579s17z")
    o.kyoku_index = 7
    o.scores = [12000, 29000, 30400, 28600]
    assert placement(table(o), 0, 1)[0] < 1
    assert placement(table(o), 3, 1)[0] == 1
    o.riichi_sticks = 1
    assert placement(table(o), 3, 1)[0] > 1
    o.riichi_sticks = 0
    o.scores = [12000, 29000, 30100, 28900]
    assert placement(table(o), 3, 1)[0] > 1
    o.round_wind = 0
    assert placement(table(o), 3, 1)[0] == 1


def test_quick_tanyao_only_against_exposed_threat():
    o = observation("34m2345678p2234s")
    o.oya = 2
    o.dora_indicators = hand("8m")
    o.discards[0] = hand("199p129s")
    o.discards[1] = hand("2m")
    o.hand = [8, 12, 49, 94, 86, 31, 63, 95, 81, 102, 26, 21, 97]
    o.legal_actions = lambda: [
        Action(ActionType.CHI, hand("2m")[0], o.hand[:2], actor=2),
        Action(ActionType.PASS),
    ]
    assert Rules().choose(o)[0].action_type == ActionType.PASS
    o.melds[0] = [Meld(MeldType.Chi, hand("123m"), True), pon("666z")]
    a, d = Rules().choose(o)
    assert a.action_type == ActionType.CHI and "截断" in d["reason"]
    o.kyoku_index = 7
    o.scores = [30000, 30000, 10000, 30000]
    assert Rules().choose(o)[0].action_type == ActionType.PASS


def test_close_choices_respect_safety_and_speed():
    o = observation("1479m1358p2579s17z")
    o.melds[3] = [pon("555z")]
    control = table(o).control

    def choice(t, count=10, safe="东家现物（立直）"):
        return {
            "id": hand(t)[0],
            "count": count,
            "live": count,
            "loss": 0,
            "score": 1,
            "sh": 2,
            "safety": [safe],
            "parts": [1, 0, 0, 0],
            "furiten": False,
        }

    original = choice("7z")
    equivalent = choice("1m")
    slower = choice("9m", 9)
    unsafe = choice("8p", safe="东家无筋（立直）")
    rows = [original, equivalent, slower, unsafe]
    control.apply(rows, False)
    assert equivalent["score"] > original["score"] == slower["score"] == unsafe["score"]
    assert all(sum(r["parts"]) == pytest.approx(r["score"]) for r in rows)


def test_single_honor_does_not_trigger_early_without_signal_except_double_or_dora():
    o = observation("1479m1358p2579s17z")
    o.round_wind = 0
    assert not table(o).control.assess(hand("7z")[0])
    risk = table(o).control.assess(hand("1z")[0])
    assert "亲家" in risk["note"] and "2番" in risk["note"]
    o.dora_indicators = hand("6z")
    assert "宝牌" in table(o).control.assess(hand("7z")[0])["note"]


def test_audit_separates_transfers_and_excludes_sticks():
    c = outcomes(
        {
            "seat": 0,
            "ranks": [1, 2, 3, 4],
            "events": [
                {
                    "type": "hora",
                    "actor": 1,
                    "target": 2,
                    "deltas": [0, 8700, -7700, 0],
                },
                {
                    "type": "hora",
                    "actor": 2,
                    "target": 2,
                    "deltas": [-4000, -2000, 8000, -2000],
                },
                {
                    "type": "hora",
                    "actor": 1,
                    "target": 0,
                    "deltas": [-8000, 8000, 0, 0],
                },
            ],
        }
    )
    assert c["large"] == c["other_ron"] == c["deal_in"] == c["tsumo"] == 1
    assert c["paid_by_table"] == 15700
