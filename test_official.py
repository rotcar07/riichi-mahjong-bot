"""Regression checks for public-information endgame decisions and review data."""

import copy
from random import Random

import pytest
from riichienv import Action
from riichienv import ActionType as A

from mortal_review import import_report
from review_gap import grade
from scorebook import paired_ci
from series_report import grouped
from strategy import Rules
from test_bot import hand, observation


def final_turn():
    # At best, one ura indicator can give three han on 444p.
    o = observation("33567m444p34678s2s")
    o.player_id = 1
    o.oya = 3
    o.scores = [23400, 5600, 31900, 38100]
    o.dora_indicators = hand("7z")
    o.discards[1] = hand("12789m36789p9s")
    o.kyoku_index = 3
    o.honba = 0
    o.riichi_sticks = 1
    o.riichi_declared[1] = True
    o.drawn_tile = hand("2s")[0]
    o.legal_actions = lambda: [
        Action(A.TSUMO, o.drawn_tile, actor=1),
        Action(A.DISCARD, o.drawn_tile, actor=1),
    ]
    bot = Rules()
    bot.reach_turn = 10
    bot.locked = {1}
    bot.remaining = 26
    return o, bot


def test_last_place_even_with_max_ura():
    o, bot = final_turn()
    a, d = bot.choose(o)
    assert a.action_type == A.DISCARD and a.tile == o.drawn_tile
    assert d["ceiling"] == [20400, 18600, 28900, 32100]
    assert "见逃" in d["reason"] and "振听" in d["reason"]
    assert d["rows"][0]["furiten"] and d["rows"][0]["prob"] == 1
    assert Rules(revised=False).choose(o)[0].action_type == A.TSUMO


def test_default_keeps_endgame_but_not_experimental_offsets():
    assert Rules().placement and not Rules().revised
    assert Rules(revised=True).placement and Rules(revised=True).revised
    assert not Rules(revised=False).placement
    assert Rules(revised=False, placement=True).placement
    assert not Rules(calibrated=False).placement


@pytest.mark.parametrize(
    "change",
    [
        "third",
        "tie",
        "earlier",
        "dealer",
        "ura_unknown",
        "west",
        "last_draw",
        "kan",
        "unsupported",
    ],
)
def test_agari_kept_when_not_certain(change):
    o, bot = final_turn()
    if change == "third":
        o.scores = [19600, 9400, 31900, 38100]
    elif change == "tie":
        o.scores = [31900, 6500, 22500, 38100]
    elif change == "earlier":
        o.kyoku_index = 2
    elif change == "dealer":
        o.oya = 1
    elif change == "ura_unknown":
        bot.reach_turn = None
    elif change == "west":
        o.scores = [29800, 8800, 29900, 30500]
    elif change == "last_draw":
        bot.remaining = 3
    elif change == "kan":
        o.dora_indicators += hand("6z")
    else:
        o.legal_actions = lambda: [Action(A.TSUMO, o.drawn_tile, actor=1)]
    assert bot.choose(o)[0].action_type == A.TSUMO


def test_endgame_ron_and_honba():
    o, bot = final_turn()
    win = o.drawn_tile
    o.hand.remove(win)
    o.drawn_tile = None
    o.riichi_declared[1] = False
    o.honba = 2
    o.events = [{"type": "dahai", "actor": 3, "pai": "2s", "tsumogiri": True}]
    o.discards[3] = [win]
    o.legal_actions = lambda: [Action(A.RON, win, actor=1), Action(A.PASS, actor=1)]
    bot.locked.clear()
    a, d = bot.choose(o)
    assert a.action_type == A.PASS and "同巡振听" in d["reason"]
    assert sum(d["ceiling"]) == 100000
    assert d["ceiling"][1] == o.scores[1] + o.scores[3] - d["ceiling"][3] + 1000
    o.scores = [20100, 18500, 30000, 30400]
    assert bot.choose(o)[0].action_type == A.RON


def test_website_final_verdict_and_raw_table_are_distinct(monkeypatch):
    g = {
        "seat": 1,
        "events": [{"type": "start_kyoku"}],
        "steps": [
            {"index": 1, "remaining": 26, "hand": ["2索"], "move": {"type": "hora"}}
        ],
    }
    monkeypatch.setattr("tenhou_log.convert", lambda g: {"log": [[[7, 0, 1]]]})
    expected = {"type": "dahai", "pai": "2s"}
    entry = {
        "actual": {"type": "hora"},
        "expected": expected,
        "is_equal": False,
        "state": {"tehai": ["2s"]},
        "tiles_left": 26,
        "junme": 12,
        "details": [
            {"action": {"type": "hora"}, "prob": 0.93, "q_value": -0.03},
            {"action": expected, "prob": 0.07, "q_value": -0.29},
        ],
    }
    report = {
        "engine": "Mortal",
        "player_id": 1,
        "game_length": "Hanchan",
        "review": {
            "kyokus": [{"honba": 0, "kyoku": 7, "entries": [entry]}],
            "model_tag": "4.1b",
            "total_reviewed": 1,
            "total_matches": 0,
            "rating": 1,
        },
    }
    import_report(g, report)
    x = grade(g["steps"][0])
    assert not x["hit"] and x["loss"] == 0 and x["name"] == "打2索"
    frozen = copy.deepcopy(g)
    report["split_logs"] = [{"log": [[[7, 1, 1]]]}]
    with pytest.raises(ValueError):
        import_report(g, report)
    assert g == frozen


def test_pairing_is_by_game_and_seat():
    rng = Random(9)
    data = [
        {
            "seed": k,
            "seat": k % 4,
            "rank": 1 + k % 4,
            "counts": {"hands": 9, "wins": 1},
            "score": 18000,
            "rating": {"value": rng.random()},
        }
        for k in range(20)
    ]
    ci = paired_ci(data, data, 100)
    assert all(ci[k] == [0, 0] for k in ("rating", "place", "points", "win", "deal"))
    with pytest.raises(AssertionError):
        paired_ci(data, data[::-1], 100)
    blocks = grouped(data)
    assert len(blocks) == 4 and blocks[0]["goal"] and not blocks[1]["goal"]
    assert blocks[1]["start"] == 5
