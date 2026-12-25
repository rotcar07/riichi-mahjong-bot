import pytest
from riichienv import Action, ActionType

from strategy import Rules
from test_bot import hand, observation


def dealer(text):
    o = observation(text)
    o.oya = o.player_id
    o.kyoku_index = o.round_wind = 0
    o.dora_indicators = hand("3p")
    return o


def test_double_east_is_not_a_random_substitute():
    o = dealer("13499m24678p78s15z")
    _, d = Rules().choose(o)
    rows = d["rows"]
    assert [r["tile"] for r in rows[:3]] == ["1万", "白", "东"]
    assert rows[1]["prob"] > 0 and rows[2]["prob"] == 0
    assert rows[2]["honor"]["han"] == 2 and "双东" in d["reason"]
    assert rows[2]["honor"]["penalty"] > rows[1]["honor"]["penalty"]


def test_advanced_hand_can_release_singleton_double_wind():
    o = dealer("2266789m56p7889s1z")
    o.dora_indicators = hand("1p")
    _, d = Rules(temperature=0).choose(o)
    assert d["action"] == "打东"
    assert d["rows"][0]["sh"] == 1 and d["rows"][0]["count"] == 12


@pytest.mark.parametrize("visible", [0, 1, 2])
def test_unseen_counts_limit_yaku(visible):
    o = dealer("13499m24678p78s15z")
    o.discards[1] = hand("111z")[1 : 1 + visible]
    _, d = Rules().choose(o)
    honor = next(r for r in d["rows"] if r["tile"] == "东")["honor"]
    if visible == 2:
        assert not honor
    else:
        assert honor["unseen"] == 3 - visible


def test_double_wind_first_pon_and_pressure():
    o = dealer("139m248p137s1156z")
    t = hand("111z")[-1]
    o.discards[1] = [t]
    o.legal_actions = lambda: [
        Action(ActionType.PON, t, hand("11z"), actor=2),
        Action(ActionType.PASS),
    ]
    a, d = Rules().choose(o)
    assert a.action_type == ActionType.PON and "双东确保2番" in d["reason"]
    o.riichi_declared[1] = True
    assert Rules().choose(o)[0].action_type == ActionType.PASS
