import pytest

from paired_report import first_change, interval
from strategy import Rules
from test_bot import hand
from test_honors import dealer
from theory import retained_ryanmen


def test_seat_stratified_pairs():
    data = [
        {"seat": i % 4, "off": {"rank": i % 4 + 1}, "on": {"rank": 4 - i % 4}}
        for i in range(20)
    ]
    assert interval(data, n=400) == [0, 0]
    assert interval(data[:4], n=400) is None


def test_first_change_counts_settlements_not_declaration_discards():
    s = {
        "action": "过",
        "index": 1,
        "hand": [],
        "turn": 2,
        "round": "东1局",
        "honba": 0,
    }
    g = {
        "steps": [s, dict(s, declared=True), dict(s, index=3)],
        "events": [{"type": "end_kyoku"}],
    }
    other = dict(
        g,
        steps=[s, dict(s, declared=True), dict(s, index=3, action="碰东（用东、东）")],
    )
    assert first_change(g, other) == (3, "东1局 0本 2巡", "过", "碰东")


def test_composite_score_is_a_refund():
    o = dealer("13499m24678p78s15z")
    _, a = Rules(temperature=0).choose(o)
    _, b = Rules(temperature=0, composite=False).choose(o)
    row = a["rows"][0]
    assert (
        row["tile"] == "1万"
        and "34万两面" in a["reason"]
        and "99万作雀头" in row["blocks"]
    )
    assert row["trace"][0]["points"] == 0.8
    assert row["parts"][1] - b["rows"][0]["parts"][1] == pytest.approx(0.8)
    assert row["waits"] == a["rows"][1]["waits"] == a["rows"][2]["waits"]
    o.riichi_declared[0] = True
    assert not any(r["ryanmen"] for r in Rules().choose(o)[1]["rows"])


def test_composite_only_when_ends_live_and_shape_separate():
    assert retained_ryanmen(hand("67s"), 26, {22: 4, 25: 4})
    assert not retained_ryanmen(hand("67s"), 26, {22: 4})
    assert not retained_ryanmen(hand("567s"), 26, {22: 3, 25: 4})
    assert not retained_ryanmen(hand("34p"), 0, {1: 4, 4: 4})
