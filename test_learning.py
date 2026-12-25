"""Regression tests for strategy observations and counterfactual explanations."""

from collections import Counter
from random import Random
from types import SimpleNamespace

import pytest
from riichienv import Action, calculate_shanten
from riichienv import ActionType as A

from judgement import hand_plan
from position import position
from river import Reading
from scoring import READ_KEYS
from strategy import Rules, Table, mjkind
from structure import Structure
from test_bot import hand, observation


def opening(text):
    o = observation(text)
    assert len(o.hand) == 14
    o.oya = o.player_id
    o.round_wind = o.kyoku_index = 0
    o.dora_indicators = hand("7p")
    ordinary = o.legal_actions()
    o.legal_actions = lambda: ordinary + [Action(A.KYUSHU_KYUHAI, actor=o.player_id)]
    return o


def test_ten_orphans_and_pair_usually_abort():
    # The combined shanten is two for kokushi, but the normal hand is far away.
    o = opening("119456m19p19s1234z")
    assert calculate_shanten(o.hand) == 2
    a, d = Rules().choose(o)
    assert a.action_type == A.KYUSHU_KYUHAI
    assert "10种幺九" in d["reason"] and "国士无双2向听" in d["reason"]
    assert Rules(calibrated=False).choose(o)[0].action_type == A.DISCARD
    o.legal_actions = lambda: [Action(A.DISCARD, t, actor=o.player_id) for t in o.hand]
    assert Rules().choose(o)[0].action_type == A.DISCARD


def test_nine_can_keep_real_seven_pairs_and_eleven_can_keep_kokushi():
    o = opening("1199m1199p19s1123z")
    a, d = Rules(temperature=0).choose(o)
    assert a.action_type == A.DISCARD and "七对子1向听" in d["reason"]
    assert d["rows"][0]["phase"] == "five"
    o = opening("14569m19p19s12345z")
    a, d = Rules(temperature=0).choose(o)
    assert a.action_type == A.DISCARD and a.tile // 4 in (3, 4, 5)
    assert d["rows"][0]["phase"] == "orphan"
    assert "11种幺九" in d["reason"]


def test_missing_orphan_exhausted_and_kan_are_not_pursued():
    o = opening("14569m19p19s12345z")
    o.discards[0] = hand("6666z")
    t = Table(o, [set() for _ in range(4)])
    x = position(t, Reading(), 70)
    assert hand_plan(x)["kokushi"] > 10
    assert Rules().choose(o)[0].action_type == A.KYUSHU_KYUHAI
    x.melds[x.me] = [hand("4444p")]
    assert hand_plan(x)["seven"] > 6 and hand_plan(x)["kokushi"] > 10


def test_hand_changes_and_calls_end_a_recent_pass_window():
    rd = Reading()

    def cut(p, k, flag):
        rd.feed({"type": "dahai", "actor": p, "pai": k, "tsumogiri": flag})

    rd.feed({"type": "pon", "actor": 1})
    cut(1, "W", False)
    cut(0, "5mr", False)
    cut(1, "1p", True)
    cut(1, "F", True)
    r = rd.seats[1]
    assert r.after_call == mjkind("W") and r.consecutive == 2 and 4 in r.recent
    cut(1, "7m", False)
    assert not r.recent and r.swaps == 1 and r.last_change == 6
    cut(2, "9s", False)
    rd.feed({"type": "chi", "actor": 1})
    assert not r.recent and r.after_call is None and r.swaps == 0
    rd.feed({"type": "reach", "actor": 2})
    cut(2, "5sr", True)
    assert rd.seats[2].declaration_draw is True and rd.seats[2].declaration_cut == 22
    cut(0, "3p", True)
    rd.feed({"type": "dahai", "actor": 1, "pai": "5p"})
    assert r.last_change is None and not r.recent and not r.consecutive
    rd.feed({"type": "start_kyoku"})
    assert not any(v.cuts or v.declared for v in rd.seats)


def test_same_observation_tedashi_and_tsumogiri():
    def evaluate(change):
        o = observation("13499m24678p78s15z")
        o.discards[0] = hand("7m9p")
        o.discards[1] = [hand("11m")[1]]
        o.events = [
            {"type": "dahai", "actor": 0, "pai": "7m", "tsumogiri": False},
            {"type": "dahai", "actor": 1, "pai": "1m", "tsumogiri": False},
            {"type": "tsumo", "actor": 0, "pai": "?"},
            {"type": "dahai", "actor": 0, "pai": "9p", "tsumogiri": not change},
        ]
        _, d = Rules(temperature=0).choose(o)
        return next(row for row in d["rows"] if row["tile"] == "1万")

    retained, changed = evaluate(False), evaluate(True)
    assert retained["plain_score"] == changed["plain_score"]
    assert retained["score"] != changed["score"]
    assert retained["read_terms"]["未再手出前通过"] > 0
    # Seat 3 has not changed its hand in either case. Seat 0 alone resets.
    assert (
        0
        < changed["read_terms"]["未再手出前通过"]
        < retained["read_terms"]["未再手出前通过"]
    )


def test_same_suit_two_taatsu_share_an_out_without_borrowing_the_same_tile():
    def witness(text):
        z = hand(text)
        return Structure(Counter(t // 4 for t in z), 0).overlap(27)

    assert witness("1245m123p456s1123z") == (0, (0, 1), (3, 4), (2,))
    assert not witness("1256m123p456s1123z")
    assert not witness("123m123p456s11234z")


def test_normal_partition_matches_engine_when_specials_do_not_dominate():
    rng = Random(451)
    for _ in range(700):
        cards = rng.sample(range(136), 13)
        c = Counter(z // 4 for z in cards)
        m = Structure(c, 0).after(None)[0]
        p = hand_plan(
            SimpleNamespace(
                hand=cards,
                melds=[[]],
                me=0,
                seen=c,
                yaku=[27, 31, 32, 33],
                bonus=Counter(),
            )
        )
        assert min(m, p["seven"], p["kokushi"]) == calculate_shanten(cards)


@pytest.mark.parametrize(
    "text", ["13499m24678p78s15z", "77999p3788s2255z3m", "1245789m4p9s11233z"]
)
def test_named_terms_and_trace_reconcile(text):
    o = observation(text)
    _, d = Rules(temperature=0).choose(o)
    assert d["reason"] and d["rows"][0]["calibrated"]
    for row in d["rows"]:
        assert row["score"] == pytest.approx(sum(row["parts"]))
        for group, part in zip(row["contributions"], row["parts"], strict=True):
            assert sum(v for k, v in group) == pytest.approx(part)
        assert set(row.get("read_terms", {})) <= READ_KEYS
        assert row["score"] - row["plain_score"] == pytest.approx(
            sum(row.get("read_terms", {}).values()), abs=0.011
        )
