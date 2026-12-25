# Extracted MajsoulHandler.parse and MsgType from sdk.py and liqi.py
# https://github.com/747929791/majsoul_wrapper/tree/d1667d527c3f8c44b37654deec8de46dad9d7f1f
# MIT License
#
# Copyright (c) 2020 Yue Qin
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
from enum import Enum
from typing import ClassVar


class MsgType(Enum):
    Notify = 1
    Req = 2
    Res = 3


class MajsoulHandler:
    no_effect_method: ClassVar = {
        ".lq.NotifyPlayerLoadGameReady",  # 通知游戏开始
        ".lq.FastTest.checkNetworkDelay",  # 心跳包
        ".lq.FastTest.enterGame",  # 成功进入游戏
        ".lq.FastTest.fetchGamePlayerState",  # 检测所有玩家准备就绪
        ".lq.FastTest.inputOperation",  # 发送出牌操作
        ".lq.FastTest.inputChiPengGang",  # 发送吃碰杠操作
        ".lq.FastTest.confirmNewRound",  # 确认下一轮
        ".lq.PlayerLeaving",  # 用户离线
        ".lq.FastTest.clearLeaving",  # 用户离线后上线
        #'.lq.NotifyGameEndResult',
        ".lq.NotifyGameFinishReward",
        ".lq.NotifyActivityReward",
        ".lq.NotifyLeaderboardPoint",
        ".lq.FastTest.broadcastInGame",  # 表情
        ".lq.NotifyGameBroadcast",  # 表情
        ".lq.NotifyPlayerConnectionState",
    }

    no_effect_action: ClassVar = {
        "ActionMJStart",  # 通知麻将开始
    }

    isMajsoulReady = False  # Majsoul是否处于对局中
    isEnd = False  # Majsoul刚刚结束一场对局
    finalScore = None

    def beginGame(self):
        self.isMajsoulReady = True

    def parse(self, liqi_dict):
        method = liqi_dict["method"]
        if method == ".lq.FastTest.authGame":
            if liqi_dict["type"].value == MsgType.Req.value:
                # 初次进入游戏，请求对局信息
                self.accountId = liqi_dict["data"]["accountId"]
                self.beginGame()
                return
            if liqi_dict["type"].value == MsgType.Res.value:
                # 初次进入游戏，对局信息回复
                self.seatList = liqi_dict["data"]["seatList"]
                self.mySeat = self.seatList.index(self.accountId)
                self.doras = []
                return self.authGame(self.accountId, self.seatList)
        elif method == ".lq.NotifyGameEndResult":
            self.finalScore = [
                i["partPoint1"] for i in liqi_dict["data"]["result"]["players"]
            ]
            self.endGame()
            return
        elif method == ".lq.ActionPrototype":
            if "name" in liqi_dict["data"]:
                action_name = liqi_dict["data"]["name"]
                data = liqi_dict["data"].get("data", {})
                if action_name in (
                    "ActionDiscardTile",
                    "ActionDealTile",
                    "ActionAnGangAddGang",
                ):
                    # 单独判断数据里是否有新的明宝牌
                    doras = list(data.get("doras", []))
                    if len(doras) > len(self.doras):
                        # 新增明宝牌
                        for dora_tile in self.doras:
                            doras.remove(dora_tile)
                        assert len(doras) == 1
                        new_dora = doras[0]
                        self.doras.append(new_dora)
                        self.newDora(new_dora)
                if action_name in self.no_effect_action:
                    return
                elif action_name == "ActionNewRound":
                    # 初始手牌
                    chang = data.get("chang", 0)
                    ju = data.get("ju", 0)
                    ben = data.get("ben", 0)
                    liqibang = data.get("liqibang", 0)
                    tiles = data["tiles"]
                    scores = data["scores"]
                    leftTileCount = data.get("leftTileCount", 0)
                    assert len(data["doras"]) == 1
                    self.doras = doras = list(data["doras"])
                    return self.newRound(
                        chang, ju, ben, liqibang, tiles, scores, leftTileCount, doras
                    )
                elif action_name == "ActionDiscardTile":
                    # 他家出牌
                    seat = data.get("seat", 0)
                    tile = data["tile"]
                    isLiqi = data.get("isLiqi", False)
                    moqie = data.get("moqie", False)
                    operation = data.get("operation", None)
                    return self.discardTile(seat, tile, moqie, isLiqi, operation)
                elif action_name == "ActionDealTile":
                    seat = data.get("seat", 0)
                    liqi = data.get("liqi", None)
                    leftTileCount = data.get("leftTileCount", 0)
                    if "tile" in data:
                        # 自家摸牌
                        tile = data["tile"]
                        operation = data["operation"]
                        return self.iDealTile(
                            seat, tile, leftTileCount, liqi, operation
                        )
                    else:
                        # 他家摸牌
                        return self.dealTile(seat, leftTileCount, liqi)
                elif action_name == "ActionChiPengGang":
                    # 吃碰杠
                    type_ = data.get("type", 0)
                    seat = data.get("seat", 0)
                    tiles = data["tiles"]
                    froms = data["froms"]
                    tileStates = data["tileStates"]
                    return self.chiPengGang(type_, seat, tiles, froms, tileStates)
                elif action_name == "ActionHule":
                    # 胡了
                    info = data["hules"]
                    if len(info) > 1:
                        # 虽然双胡，但是我不画蛇添足搞事情
                        pass
                    info = info[0]
                    hand = info["hand"]
                    huTile = info["huTile"]
                    seat = info.get("seat", 0)
                    zimo = info.get("zimo", False)
                    liqi = info.get("liqi", False)
                    doras = info["doras"]
                    liDoras = info.get("liDoras", [])
                    fan = info["count"]
                    fu = info["fu"]
                    oldScores = data["oldScores"]
                    deltaScores = data["deltaScores"]
                    newScores = data["scores"]
                    return self.hule(
                        hand,
                        huTile,
                        seat,
                        zimo,
                        liqi,
                        doras,
                        liDoras,
                        fan,
                        fu,
                        oldScores,
                        deltaScores,
                        newScores,
                    )
                elif action_name == "ActionNoTile":
                    # 无牌流局
                    players = data["players"]
                    assert len(players) == 4
                    tingpai = [players[i].get("tingpai", False) for i in range(4)]
                    hands = [players[i]["hand"] if tingpai[i] else [] for i in range(4)]
                    scores = data["scores"]
                    assert len(scores) == 1
                    scores = scores[0]
                    oldScores = scores["oldScores"]
                    deltaScores = scores.get("deltaScores", [0, 0, 0, 0])
                    return self.liuju(tingpai, hands, oldScores, deltaScores)
                elif action_name == "ActionAnGangAddGang":
                    # 暗杠加杠
                    type_ = data["type"]
                    seat = data.get("seat", 0)
                    tiles = data["tiles"]
                    return self.anGangAddGang(type_, seat, tiles)
                elif action_name == "ActionLiuJu":
                    # 开局流局
                    return self.specialLiuju()
                else:
                    raise NotImplementedError
        elif method in self.no_effect_method:
            return
        # mismatch
        raise ValueError("Unknown replay method")
