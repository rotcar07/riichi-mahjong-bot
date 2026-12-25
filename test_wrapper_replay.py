from wrapper_replay import ReplayCallbacks
from wrapper_replay import mj_tile as tile


def test_dealer_draw_and_reason():
    handler = ReplayCallbacks()
    handler.authGame(1, [1, 0, 0, 0])
    hand = [
        "1m",
        "3m",
        "4m",
        "2p",
        "3p",
        "4p",
        "0p",
        "2s",
        "3s",
        "7s",
        "7s",
        "1z",
        "5z",
        "9m",
    ]
    move, detail = handler.newRound(0, 0, 0, 0, hand, [25000] * 4, 69, ["4s"])
    assert move["type"] == "dahai" and detail["reason"]
    assert tile("0p") == "5pr"
    assert [tile(f"{i}z") for i in range(1, 8)] == list("ESWNPFC")


def test_non_dealer():
    h = ReplayCallbacks()
    h.authGame(7, [0, 7, 0, 0])
    hand = [
        "1m",
        "3m",
        "4m",
        "2p",
        "3p",
        "4p",
        "0p",
        "2s",
        "3s",
        "7s",
        "7s",
        "1z",
        "5z",
    ]
    h.newRound(0, 0, 0, 0, hand, [25000] * 4, 69, ["4s"])
    h.discardTile(0, "9p", False, False, None)
    move, detail = h.iDealTile(1, "9m", 68, None, {})
    assert move["actor"] == 1 and detail["reason"]


def test_red_pon_and_kan():
    h = ReplayCallbacks()
    h.pons = {}
    h.declaration = None
    h.emit = lambda kind, **fields: dict(type=kind, **fields)
    pon = h.chiPengGang(1, 2, ["0s", "5s", "5s"], [1, 2, 2], [])
    assert pon["target"] == 1 and pon["pai"] == "5sr"
    kan = h.anGangAddGang(2, 2, "5s")
    assert kan["pai"] == "5s" and "5sr" in kan["consumed"]


def test_sdk_action_replay():
    import pytest

    from wrapper_replay import replay

    start = {
        "name": "ActionNewRound",
        "step": 0,
        "data": {
            "scores": [25000] * 4,
            "doras": ["4s"],
            "tiles": [
                "1m",
                "3m",
                "4m",
                "2p",
                "3p",
                "4p",
                "0p",
                "2s",
                "3s",
                "7s",
                "7s",
                "1z",
                "5z",
                "9m",
            ],
        },
    }
    end = {"name": "ActionLiuJu", "step": 1}
    decisions = list(replay([start, end], 0))
    assert decisions[0]["detail"]["reason"]
    assert decisions[0]["move"]["type"] == "dahai"
    with pytest.raises(ValueError, match="duplicate"):
        list(replay([start, end, end], 0))


def synthetic_actions(events, seat):
    """Exercise SDK dispatch on local arena logs. Only round boundaries are synthesized at settlement."""

    def tile_code(p):
        if p in "ESWNPFC":
            return str(1 + "ESWNPFC".index(p)) + "z"
        return "0" + p[1] if p.endswith("r") else p

    reached = False
    for e in events:
        kind = e["type"]
        actor = e.get("actor")
        if kind == "start_kyoku":
            doras = [tile_code(e["dora_marker"])]
            name = "NewRound"
            data = {
                "chang": "ESWN".index(e["bakaze"]),
                "ju": e["oya"],
                "ben": e["honba"],
                "liqibang": e["kyotaku"],
                "tiles": list(map(tile_code, e["tehais"][seat])),
                "scores": e["scores"],
                "doras": doras.copy(),
            }
        elif kind == "tsumo":
            name = "DealTile"
            data = {"seat": actor, "doras": doras.copy()}
            if actor == seat:
                data.update(tile=tile_code(e["pai"]), operation={})
        elif kind == "dahai":
            name = "DiscardTile"
            data = {
                "seat": actor,
                "tile": tile_code(e["pai"]),
                "moqie": e["tsumogiri"],
                "isLiqi": reached,
                "doras": doras.copy(),
            }
            reached = False
        elif kind in ("chi", "pon", "daiminkan"):
            name = "ChiPengGang"
            data = {
                "seat": actor,
                "type": ("chi", "pon", "daiminkan").index(kind),
                "tiles": list(map(tile_code, e["consumed"] + [e["pai"]])),
                "froms": [actor] * len(e["consumed"]) + [e["target"]],
                "tileStates": [],
            }
        elif kind in ("ankan", "kakan"):
            name = "AnGangAddGang"
            data = {
                "seat": actor,
                "type": 3 if kind == "ankan" else 2,
                "tiles": tile_code(e["pai"]),
            }
        elif kind == "end_kyoku":
            name, data = "LiuJu", {}
        else:
            if kind == "reach":
                reached = True
            if kind == "dora":
                doras.append(tile_code(e["dora_marker"]))
            continue
        yield {"name": "Action" + name, "data": data}


def compare_arena(path):
    import json

    from mjai import Player
    from wrapper_replay import replay

    with open(path, encoding="utf8") as f:
        game = json.load(f)
    seat = game["seat"]
    player = Player(seat)
    actions = synthetic_actions(game["events"], seat)
    actual = [
        (d["event"], d["move"], d["detail"]["reason"]) for d in replay(actions, seat)
    ]
    expected = []
    for event in game["events"]:
        move, detail = player.feed(event)
        if detail:
            expected.append((event["type"], move, detail["reason"]))
    assert len(actual) == len(expected), (len(actual), len(expected))
    return (
        len(actual),
        sum(a[1] != b[1] for a, b in zip(actual, expected)),
        sum(a[2] != b[2] for a, b in zip(actual, expected)),
    )


if __name__ == "__main__":
    import sys

    for path in sys.argv[1:]:
        print(path, compare_arena(path))


def test_reach_discard_is_not_lost():
    from wrapper_replay import replay

    start = {
        "name": "ActionNewRound",
        "data": {
            "scores": [25000] * 4,
            "doras": ["4s"],
            "tiles": [
                "1m",
                "2m",
                "3m",
                "2p",
                "3p",
                "4p",
                "0p",
                "6p",
                "7p",
                "7s",
                "7s",
                "2s",
                "3s",
                "9m",
            ],
        },
    }
    discard = {
        "name": "ActionDiscardTile",
        "data": {"tile": "9m", "moqie": True, "isLiqi": True},
    }
    decisions = list(replay([start, discard], 0))
    assert decisions[-1]["event"] == "reach"
    assert decisions[-1]["move"]["type"] == "dahai"
