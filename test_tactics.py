"""Checks for the opt-in two-shanten and exposed-value rules."""

from collections import Counter
from types import SimpleNamespace

import pytest

from improvement import apply_improvements, upgrades
from open_pressure import PASS_CREDIT, apply_pressure, exposed_value, threats
from strategy import KINDS, Rules, efficiency
from test_bot import hand, observation


def test_default_stays_on_the_release():
    o = observation("47m499p13377s2225z")
    _, classic = Rules(temperature=0).choose(o)
    _, trial = Rules(temperature=0, tactics=True).choose(o)
    assert not any("upgrade" in r for r in classic["rows"])
    assert trial["rows"][0]["upgrade"]["example"]
    assert not Rules(revised=True).tactics
    assert not Rules(calibrated=False, tactics=True).tactics


def test_improvement_matches_draw_then_discard_enumeration():
    # Recompute independently, drawing actual unseen copies before discarding.
    tiles = hand("347m33568p234457s")
    seen = Counter(u // 4 for u in tiles)
    seen[8] = 4
    seen[11] = 3
    cut = next(t for t in tiles if t // 4 == 16)
    left = [t for t in tiles if t != cut]
    sh, outs = efficiency(left, seen)
    assert sh == 2
    count = sum(outs.values())
    row = {"id": cut, "count": count, "waits": {KINDS[i]: n for i, n in outs.items()}}
    mean, copies, example = next(
        upgrades(SimpleNamespace(hand=tiles, seen=seen), [row])
    )
    gain = size = 0
    for v in range(34):
        n = 4 - seen[v]
        if not n or v in outs:
            continue
        seen_after = seen.copy()
        seen_after[v] += 1
        best = count
        for i in range(len(left)):
            s, waits = efficiency(left[:i] + left[i + 1 :] + [4 * v], seen_after)
            if s == 2:
                best = max(best, sum(waits.values()))
        gain += n * (best - count)
        if best > count:
            size += n
    assert size == copies > 0
    assert mean == pytest.approx(gain / (136 - sum(seen.values())))
    assert "受入" in example


def test_do_not_trade_a_double_wind_or_dora_for_a_change(monkeypatch):
    def forbidden(*_):
        pytest.fail("a guarded discard slipped through")

    monkeypatch.setattr("improvement.upgrades", forbidden)
    x = SimpleNamespace(turn=3, threat=0.1, base_sh=2)
    first = {"sh": 2, "count": 13, "bonus": 1, "loss": 100, "tile": "西"}
    for key, value in (
        ("sh", 3),
        ("count", 11),
        ("bonus", 0),
        ("loss", 231),
        ("honor", {"han": 2}),
        ("control", {"critical": True}),
    ):
        other = {**first, key: value}
        apply_improvements(
            x, [first, other], [[{"a": 2}, {}, {}, {}], [{"a": 1}, {}, {}, {}]]
        )


def open_table():
    return SimpleNamespace(
        base_sh=2,
        ready=[False] * 4,
        dealer=1,
        me=0,
        round=0,
        melds=[[], [[108, 109, 110]], [], []],
        opened=[0, 1, 0, 0],
        bonus=Counter(),
        pressure=[(1, 0.7, 0, {0})],
        hand=[12, 13],
        seen=Counter({3: 2, 27: 4}),
        reads=[SimpleNamespace(recent=set()) for _ in range(4)],
        mode="弃和",
        last=False,
        rank=2,
        remaining=30,
    )


def test_double_east_and_red_kan():
    x = open_table()
    assert exposed_value(x, 1) == (2, 0)
    x.melds[1].append([16, 17, 18, 19])
    x.bonus[4] = 1
    assert exposed_value(x, 1) == (2, 5)
    x.melds[1].pop(0)
    assert exposed_value(x, 1) == (0, 5)
    assert next(threats(x)).yakuhai == 0
    x.melds[1] = [[124, 125, 126]]
    assert not list(threats(x))


@pytest.mark.parametrize("block", ["riichi", "tenpai", "closed"])
def test_pressure_does_not_override_existing_cases(block):
    x = open_table()
    if block == "riichi":
        x.ready[2] = True
    elif block == "tenpai":
        x.base_sh = 0
    else:
        x.opened[1] = 0
    assert not list(threats(x))


def test_pass_is_temporary_and_cannot_make_unseen_tile_safe():
    x = open_table()

    def charge(k):
        r = {"id": k * 4, "sh": 2, "value": 2000}
        axes = [{}, {}, {}, {}]
        assert apply_pressure(x, [r], [axes])
        return r, axes[3]

    for k in (0, 27):
        r, d = charge(k)
        assert not d and "pressure_notes" not in r
    r, before = charge(3)
    assert "弃和连切余地" in before
    assert "役牌2番" in r["pressure_notes"][0]
    x.reads[1].recent.add(3)
    r, after = charge(3)
    assert PASS_CREDIT in after and sum(before.values()) < sum(after.values()) < 0
    assert "未断定听牌" in r["pressure_notes"][0]
    x.reads[1].recent.clear()
    assert charge(3)[1] == before
