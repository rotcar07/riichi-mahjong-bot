import json
from pathlib import Path

import pytest

from arena import play
from mortal import ROOT, masked
from mortal_review import label, review_local
from tenhou_log import convert


def test_mortal_action_space():
    assert label({"type": "dahai", "pai": "5sr"}) == 36
    assert label({"type": "dahai", "pai": "5s"}) == 22
    assert label({"type": "chi", "pai": "4p", "consumed": ["5pr", "3p"]}) == 39
    assert label({"type": "none"}) == 45
    assert label({"type": "reach"}) == 37


def test_mask_each_seat():
    event = {"type": "start_kyoku", "tehais": [["1m"] * 13] * 4}
    assert masked(event, 1)["tehais"] == [
        ["?"] * 13,
        ["1m"] * 13,
        ["?"] * 13,
        ["?"] * 13,
    ]
    assert masked({"type": "tsumo", "pai": "5mr", "actor": 1}, 0)["pai"] == "?"
    assert event["tehais"][0][0] == "1m"


@pytest.mark.skipif(
    not (ROOT / "libriichi.pyd").is_file(), reason="optional Mortal runtime"
)
def test_mortal_local_review(tmp_path: Path):
    play(9031, 2, "rules", tmp_path)
    g = json.loads((tmp_path / "9031.json").read_text(encoding="utf8"))
    export = convert(g)
    assert set(export) == {"log", "name", "rule"} and export["name"] == list("ABCD")
    assert all(len(row) == 17 for row in export["log"])
    review_local(g)
    assert g["reviewer"] == "Mortal-S42" and 0 <= g["rating"]["value"] <= 1
    assert g["rating"]["total"] == sum(bool(s.get("review")) for s in g["steps"])
    for s in g["steps"]:
        if s.get("review"):
            assert sum(x["prob"] for x in s["review"]) == pytest.approx(1)
            assert label(s["move"]) in {label(x["move"]) for x in s["review"]}
