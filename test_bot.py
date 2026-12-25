import json
from collections import Counter
from types import SimpleNamespace

import pytest
from riichienv import Action, ActionType, GameRule, parse_hand

from arena import play
from audit import audit
from mjai import Player
from strategy import Rules, danger, distribution, dora, efficiency
from viewer import payload


def hand(s):
    return parse_hand(s)[0]


@pytest.mark.parametrize(
    "text,kinds",
    [
        ("123456789m1234s", {18, 21}),
        ("1199m1199p1199s1z", {27}),
        ("19m19p19s1234567z", {0, 8, 9, 17, 18, 26, *range(27, 34)}),
        ("123m123p123s1z", {27}),
    ],
)
def test_waits(text, kinds):
    tiles = hand(text)
    sh, waits = efficiency(tiles, Counter(t // 4 for t in tiles))
    assert sh == 0 and set(waits) == kinds


def test_visible_and_risk():
    seen = Counter({0: 4, 1: 4, 3: 1})
    assert danger(3, {3}, seen)[0] == 0
    assert 0 < danger(0, {3}, seen)[0] < danger(0, set(), seen)[0]
    assert danger(0, set(), seen)[0] < danger(0, set(), Counter())[0]
    assert 18 not in efficiency(hand("123456789m1234s"), Counter({18: 4}))[1]
    assert [dora(k) for k in [8, 17, 26, 30, 33]] == [0, 9, 18, 27, 31]
    assert not GameRule.default_mjsoul().sanchaho_is_draw


def test_output_probabilities():
    assert distribution([1, 2, 3], 0) == [0, 0, 1]
    p = distribution([1001, 1002, 1003], 0.8)
    assert sum(p) == pytest.approx(1) and 0 < p[0] < p[1] < p[2]


def observation(text):
    tiles = hand(text)
    return SimpleNamespace(
        hand=tiles,
        events=[],
        player_id=2,
        oya=1,
        round_wind=1,
        kyoku_index=1,
        dora_indicators=hand("5m"),
        melds=[[], [], [], []],
        discards=[[], [], [], []],
        riichi_declared=[False] * 4,
        drawn_tile=None,
        scores=[25000] * 4,
        legal_actions=lambda: [Action(ActionType.DISCARD, t, actor=2) for t in tiles],
    )


def test_hidden_yakuhai_triplet():
    # 1008, South 2. A concealed triplet gives a yaku after opening.
    o = observation("23m440p24440s222z")
    consumed = [t for t in o.hand if t // 4 in (12, 13)][1:]
    o.discards[1] = hand("6p")
    o.legal_actions = lambda: [
        Action(ActionType.CHI, hand("6p")[0], consumed, actor=2),
        Action(ActionType.PASS),
    ]
    a, d = Rules().choose(o)
    assert a.action_type == ActionType.CHI and "役牌" in d["reason"]


def test_weighted_branches_and_no_fifth_copy():
    o = observation("236888m3456778p5m")
    _, d = Rules().choose(o)
    rows = {r["tile"]: r for r in d["rows"]}
    assert rows["7筒"]["sh"] == 1
    assert rows["7筒"]["count"] > rows["2万"]["count"]
    for r in d["rows"]:
        if r["routes"]:
            assert sum(b["copies"] for b in r["routes"]) == r["count"]


def test_masked_input_is_invariant():
    games = []
    for hidden in ["?", "9p"]:
        player = Player(0)
        player.feed({"type": "start_game", "id": 0})
        player.feed(
            {
                "type": "start_kyoku",
                "bakaze": "E",
                "kyoku": 1,
                "honba": 0,
                "kyotaku": 0,
                "oya": 0,
                "scores": [25000] * 4,
                "dora_marker": "1s",
                "tehais": [
                    [
                        "1m",
                        "2m",
                        "3m",
                        "4m",
                        "5m",
                        "6m",
                        "7p",
                        "8p",
                        "9p",
                        "2s",
                        "3s",
                        "E",
                        "E",
                    ]
                ]
                + [[hidden] * 13] * 3,
            }
        )
        games.append(player.feed({"type": "tsumo", "actor": 0, "pai": "N"}))
    assert games[0] == games[1]
    assert games[0][1]["rows"][0]["waits"] == {"1索": 3, "4索": 4}


def test_full_replay(tmp_path):
    play(9031, 2, "rules", tmp_path)
    g = json.loads((tmp_path / "9031.json").read_text(encoding="utf8"))
    assert sum(g["scores"]) == 100000
    assert sorted(g["ranks"]) == [1, 2, 3, 4]
    counts = audit(g, verify=True)
    assert counts["discards"] > 0
    assert counts["decisions"] == len(g["steps"])
    public = json.loads(payload(tmp_path))[0]
    for e in public["events"]:
        assert "tehais" not in e
        if e["type"] == "tsumo" and e["actor"] != 2:
            assert "pai" not in e


def test_red_draw_split_and_scoring():
    # A red five and three ordinary copies must share the same four-tile budget.
    o = observation("123456m3467p2299s")
    _, decision = Rules().choose(o)
    rows = [r for r in decision["rows"] if r["width"] and "5筒" in r["waits"]]
    assert rows
    for row in rows:
        fives = [b for b in row["routes"] if b["draw"] == 13]
        assert sorted(b["copies"] for b in fives) == [1, 3]
        assert any(b["drawRed"] for b in fives)
        assert all(b["points"] > 0 for b in fives)


def test_benchmark_does_not_read_answer():
    from benchmark import evaluate

    case = ["test", "m123456p34s23455z1", 0, 2, 4, "p7"]
    a = evaluate([*case, "z1"])
    b = evaluate([*case, "m2"])
    assert a["pick"] == b["pick"] == "东"
    assert a["hit"] and not b["hit"]
    assert a["rows"][0]["waits"] == {"2筒": 4, "5筒": 4}


def test_miai_not_required_for_policy():
    import subprocess
    import sys

    subprocess.run(
        [
            sys.executable,
            "-c",
            "import strategy, sys; assert 'miai' not in sys.modules",
        ],
        check=True,
    )


def test_one_discard_makes_entire_wait_furiten():
    o = observation("123456m34p23455s1z")
    o.discards[2] = hand("2p")
    _, d = Rules().choose(o)
    r = next(r for r in d["rows"] if r["tile"] == "东")
    assert r["waits"] == {"2筒": 3, "5筒": 4} and r["furiten"]


def test_bounded_probabilities_and_risk_gates():
    from strategy import close_choices

    best = {
        "score": -10,
        "sh": 1,
        "furiten": False,
        "live": 8,
        "loss": 50,
        "safety": ["北家现物（立直）"],
    }
    rows = [best.copy() for _ in range(5)]
    assert close_choices(rows, "进攻") == [0.94, 0.05, 0.01, 0, 0]
    assert close_choices(rows, "进攻", locked=True) == [1, 0, 0, 0, 0]
    rows[2]["score"] = -11.01
    assert close_choices(rows, "进攻") == [0.95, 0.05, 0, 0, 0]
    rows[1]["loss"] = 51
    assert close_choices(rows, "弃和")[0] == 1
    for changes in [
        {"sh": 2},
        {"furiten": True},
        {"safety": ["北家无筋（立直）"]},
        {"score": -14.01},
    ]:
        assert close_choices([best, dict(best, **changes)], "进攻") == [1, 0]
    assert close_choices([dict(best, sh=0), dict(best, sh=0, live=0)], "进攻") == [1, 0]
    assert 0 < close_choices([best, dict(best, score=-12)], "进攻")[1] < 0.05


def test_fixed_seed_replays_sample():
    o = observation("123789m2378p1245s")
    from strategy import Rules

    a, b = Rules(17), Rules(17)
    for _ in range(4):
        assert a.choose(o)[1] == b.choose(o)[1]
