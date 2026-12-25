"""Export anonymous, completed simulation logs for the official Mortal reviewer."""

import argparse
import json
from pathlib import Path

from strategy import mjkind


def code(pai):
    k = mjkind(pai)
    if pai.endswith("r"):
        return 51 + k // 9
    return (k // 9 + 1) * 10 + k % 9 + 1


def convert(game):
    if not game["done"] or game["events"][-1]["type"] != "end_game":
        raise ValueError("Expected a completed game")
    log = []
    for e in game["events"]:
        kind = e["type"]
        if kind == "start_kyoku":
            number = "ESWN".index(e["bakaze"]) * 4 + e["kyoku"] - 1
            if number % 4 != e["oya"]:
                raise ValueError("Expected first dealer in seat 0")
            row = [
                [number, e["honba"], e["kyotaku"]],
                e["scores"],
                [code(e["dora_marker"])],
                [],
            ]
            for hand in e["tehais"]:
                row.extend([[code(t) for t in hand], [], []])
            result = []
            pon = {}
            reach = None
        elif kind == "dora":
            row[2].append(code(e["dora_marker"]))
        elif kind == "reach":
            reach = e["actor"]
        elif kind == "hora":
            if not result:
                result.append("和了")
            if e.get("ura_markers"):
                row[3] = list(map(code, e["ura_markers"]))
            result.extend([e["deltas"], [e["actor"], e["target"], e["actor"]]])
        elif kind == "ryukyoku":
            result = ["流局", e["deltas"]]
        elif kind == "end_kyoku":
            if not result:
                raise ValueError("Missing hand settlement")
            log.append([*row, result])
        elif kind in ("start_game", "end_game", "reach_accepted"):
            continue
        else:
            p = e["actor"]
            takes, discards = row[5 + 3 * p : 7 + 3 * p]
            if kind == "tsumo":
                takes.append(code(e["pai"]))
            elif kind == "dahai":
                t = 60 if e["tsumogiri"] else code(e["pai"])
                discards.append(f"r{t}" if reach == p else t)
                reach = None
            elif kind in ("chi", "pon", "daiminkan"):
                tiles = list(map(code, e["consumed"]))
                pos = (p - e["target"]) % 4 - 1
                if kind == "pon":
                    pon[p, mjkind(e["pai"])] = pos
                if kind == "daiminkan":
                    if pos == 2:
                        pos = 3
                    discards.append(0)
                marker = {"chi": "c", "pon": "p", "daiminkan": "m"}[kind]
                tiles.insert(pos, marker + str(code(e["pai"])))
                takes.append("".join(map(str, tiles)))
            elif kind == "ankan":
                tiles = list(map(str, map(code, e["consumed"])))
                discards.append("".join(tiles[:3]) + "a" + tiles[3])
            elif kind == "kakan":
                tiles = list(map(str, map(code, e["consumed"])))
                tiles.insert(pon[p, mjkind(e["pai"])], "k" + str(code(e["pai"])))
                discards.append("".join(tiles))
            else:
                raise ValueError(kind)
    return {"name": list("ABCD"), "rule": {"disp": "四南喰赤", "aka": 1}, "log": log}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("game", type=Path)
    args = parser.parse_args()
    g = json.loads(args.game.read_text(encoding="utf8"))
    out = args.game.with_suffix(".tenhou.json")
    out.write_text(json.dumps(convert(g), separators=(",", ":")), encoding="utf8")
    print(out, "target seat", g["seat"])
