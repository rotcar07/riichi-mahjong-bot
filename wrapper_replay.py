"""Offline majsoul_wrapper.sdk callback adapter. No browser, credentials or proxy."""

import argparse
import json

from mjai import Player
from wrapper_parser import MajsoulHandler


def mj_tile(value):
    if len(value) != 2:
        raise ValueError(value)
    n, suit = value
    if suit == "z" and n in "1234567":
        return "ESWNPFC"[int(n) - 1]
    if suit in "mps" and n in "0123456789":
        return "5" + suit + "r" if n == "0" else value
    raise ValueError(value)


class ReplayCallbacks(MajsoulHandler):
    """Return Player.feed's (recommendation, explanation) for recorded events."""

    def authGame(self, accountId, seatList):
        if len(seatList) != 4 or seatList.count(accountId) != 1:
            raise ValueError("Expected one local seat in a four-player replay")
        self.mySeat = seatList.index(accountId)
        self.player = Player(self.mySeat)
        return self.emit("start_game", id=self.mySeat)

    def emit(self, kind, **fields):
        return self.player.feed(dict(type=kind, **fields))

    def newRound(self, chang, ju, ben, liqibang, tiles, scores, leftTileCount, doras):
        if len(scores) != 4 or not (
            len(tiles) == 13 or (ju == self.mySeat and len(tiles) == 14)
        ):
            raise ValueError("Invalid initial hand or scores")
        hands = [["?"] * 13 for _ in range(4)]
        hands[self.mySeat] = list(map(mj_tile, tiles[:13]))
        self.pons = {}
        self.declaration = None
        result = self.emit(
            "start_kyoku",
            bakaze="ESWN"[chang],
            kyoku=ju + 1,
            oya=ju,
            honba=ben,
            kyotaku=liqibang,
            scores=scores,
            dora_marker=mj_tile(doras[0]),
            tehais=hands,
        )
        if len(tiles) == 14:
            return self.emit("tsumo", actor=ju, pai=mj_tile(tiles[-1]))
        return result

    def newDora(self, dora):
        return self.emit("dora", dora_marker=mj_tile(dora))

    def discardTile(self, seat, tile, moqie, isLiqi, operation):
        if isLiqi:
            self.emit("reach", actor=seat)
            self.declaration = seat
        return self.emit("dahai", actor=seat, pai=mj_tile(tile), tsumogiri=moqie)

    def accepted(self):
        if self.declaration is not None:
            self.emit("reach_accepted", actor=self.declaration)
            self.declaration = None

    def dealTile(self, seat, leftTileCount, liqi):
        if seat == self.mySeat:
            raise ValueError("Missing local draw")
        self.accepted()
        return self.emit("tsumo", actor=seat, pai="?")

    def iDealTile(self, seat, tile, leftTileCount, liqi, operation):
        if seat != self.mySeat:
            raise ValueError("Unexpected visible draw")
        self.accepted()
        return self.emit("tsumo", actor=seat, pai=mj_tile(tile))

    def chiPengGang(self, type_, seat, tiles, froms, tileStates):
        if (
            type_ not in (0, 1, 2)
            or len(tiles) != len(froms)
            or len(tiles) != 3 + (type_ == 2)
        ):
            raise ValueError("Invalid meld")
        (called,) = [i for i, source in enumerate(froms) if source != seat]
        hand = [mj_tile(p) for i, p in enumerate(tiles) if i != called]
        pai = mj_tile(tiles[called])
        self.accepted()
        if type_ == 1:
            self.pons[seat, pai.removesuffix("r")] = hand + [pai]
        return self.emit(
            ("chi", "pon", "daiminkan")[type_],
            actor=seat,
            target=froms[called],
            pai=pai,
            consumed=hand,
        )

    def anGangAddGang(self, type_, seat, tiles):
        base = mj_tile(tiles).removesuffix("r")
        four = [base] * 4
        if base in ("5m", "5p", "5s"):
            four[0] += "r"
        if type_ == 3:
            return self.emit("ankan", actor=seat, consumed=four)
        if type_ != 2:
            raise ValueError("Unknown kan")
        three = self.pons.pop((seat, base))
        for p in three:
            four.remove(p)
        return self.emit("kakan", actor=seat, pai=four[0], consumed=three)

    def hule(self, *args):
        return self.emit("end_kyoku")

    liuju = specialLiuju = hule

    def endGame(self):
        return self.emit("end_game")


def replay_handler():
    return ReplayCallbacks()


def replay(actions, seat):
    """Replay decoded ActionPrototype payloads from one seat, in order."""
    if seat not in range(4):
        raise ValueError("Invalid seat")
    decisions = []

    class Recorder(ReplayCallbacks):
        # One discard can emit both reach and dahai. Preserve the decision
        # made after declaring reach even when the discard has no response.
        def emit(self, kind, **fields):
            move, detail = super().emit(kind, **fields)
            if detail:
                decisions.append((kind, move, detail))
            return move, detail

    handler = Recorder()
    seats = [0] * 4
    seats[seat] = 1
    handler.authGame(1, seats)
    step = None
    for i, action in enumerate(actions, 1):
        if action["name"] == "ActionNewRound":
            step = None
        if "step" in action:
            if step is not None and action["step"] != step + 1:
                raise ValueError(f"Replay gap or duplicate at record {i}")
            step = action["step"]
        handler.parse({"method": ".lq.ActionPrototype", "data": action})
        for kind, move, detail in decisions:
            yield {"record": i, "event": kind, "move": move, "detail": detail}
        decisions.clear()
    handler.endGame()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Replay decoded majsoul_wrapper action JSONL"
    )
    parser.add_argument("file")
    parser.add_argument("--seat", required=True, type=int, choices=range(4))
    args = parser.parse_args()
    with open(args.file, encoding="utf-8-sig") as f:
        for decision in replay(
            (json.loads(line) for line in f if line.strip()), args.seat
        ):
            print(json.dumps(decision, ensure_ascii=False))
