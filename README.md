# 雀理 · 四人南规则 BOT

在本机运行四人半庄、看逐打理由、做何切练习。牌桌使用 [RiichiEnv 0.4.12](https://github.com/smly/RiichiEnv) 的 `YON_HANCHAN` 和 `GameRule.default_mjsoul()`，启用动作合法性检查。采用引擎的雀魂预设，未逐项验证所有极端局面与线上客户端一致。参见[雀魂对局规则](https://mahjongsoul.com/news/46/)与[役种及常见问题](https://mahjongsoul.com/faq/)。

[致谢与第三方来源](ACKNOWLEDGEMENTS.md) · [完整实验记录](RESULTS.md) · [核心决策代码](strategy.py)

## 先看一手

东一局一本场第四巡，打 2 索和打东都是二向听、19 枚进张。本家是庄家，东还剩两枚未见。留下东，摸成对子后可以碰出双东两番，其他搭子也能继续吃碰。回放可以逐张查看这种取舍和实际分数。

![种子 1031 的规则自对局，展示牌河、打 2 索的理由和候选对比](docs/replay.png)

## 不下载模型就能开局

在仓库根目录使用 Python 3.13。下列命令适用于 Windows PowerShell。

```powershell
uv venv --python 3.13
uv pip install -r requirements.txt
.venv\Scripts\python.exe watch.py --opponent rules --seed 1031
```

浏览器会打开本机牌桌。按空格播放，点候选行查看有效牌、安全度和得分分解。牌局结束后打开 `runs/live/rules/1031/replay.html`，在地址末尾加 `#1-19` 可直达截图中的决策。截图记录的是初次发布时的策略，后续规则变动可能影响同一牌山的进程。

| 想做什么 | 入口 |
| --- | --- |
| 与三家 Miai C 对战 | 安装 Miai 后双击 [watch.cmd](watch.cmd) |
| 与三家本地 Mortal-S42 对战 | 安装本地运行时后双击 [watch-mortal.cmd](watch-mortal.cmd) |
| 演练 301 道何切 | 运行 `benchmark.py` 后打开 `runs/bench/current.html` |
| 对比官方和本地评分 | 见下方 Mortal 复盘说明和 [实验记录](RESULTS.md) |

## 可选对手 Miai

已在 Windows x64 验证。完成上面的环境配置后再下载对手。

```powershell
.venv\Scripts\python.exe miai.py
.venv\Scripts\python.exe watch.py
```

`miai.py` 按发布方摘要校验 Windows 引擎、标准四人权重、模型许可。Miai Mahjong by nanomena，参见 [Mikiri 2613](https://github.com/nanomena/mikiri/releases/tag/v2613) 和 [Miai Model License 1.0](https://github.com/nanomena/mikiri/releases/download/v2613/MODEL-LICENSE.txt)。纯规则自对局不需要下载 Miai。

```powershell
.venv\Scripts\python.exe arena.py --opponent rules --games 1 --out runs/self-new
.venv\Scripts\python.exe arena.py --seed 1031 --games 5 --jobs 3 --out runs/new
.venv\Scripts\python.exe viewer.py runs/new --html runs/new/replay.html
.venv\Scripts\python.exe audit.py runs/new --verify
.venv\Scripts\python.exe benchmark.py
uv pip install pytest
.venv\Scripts\python.exe -m pytest -q
```

同目录同种子会重写该种子的记录。多组实验用不同目录。并行只影响完成顺序，按种子升序统计，规则 BOT 从起家东、南、西、北依次轮换。默认只在前几名非常接近时小概率探索。加 `--temperature 0` 固定首选，复现 1021–1030 需使用此参数。显式加 `--temperature 0.8` 按加权总分的 softmax 抽样。和牌、杠、鸣牌使用独立规则。原始 JSON 含整桌完整牌谱，导出 HTML 删去他家配牌和摸牌。浏览进行中的目录可运行 `viewer.py 目录`，访问打印的本地地址。

## Mortal 本地对战与复盘

使用 [Equim-chan/Mortal 固定版本](https://github.com/Equim-chan/Mortal/tree/0cff2b52982be5b1163aa9a62fb01f03ce91e0d2) 的 libriichi 编码和动作处理、[独立训练的 haor/Mortal-S42](https://huggingface.co/haor/Mortal-S42) 及[对应 ONNX 导出](https://huggingface.co/xzhe121/Mortal-S42-onnx)。权重 Apache-2.0，运行时 AGPL-3.0-or-later，许可与模型文件保存在本地 .mortal 目录。S42 与官网 4.1b 是不同权重。对手和复盘共用 CPU 推理会话，每座独立记录局面，隐藏他家手牌和摸牌。规则 BOT 不导入推理引擎，模型意见只在结束后写入回放。

安装需要前述 Python 环境、WSL Git、Windows Rust MSVC 和 Visual Studio C++ Build Tools。首次安装运行下面的第一条命令。其余命令都在本机运行，使用新目录避免覆盖记录。

```powershell
.\setup-mortal.ps1
.\watch-mortal.cmd
.venv\Scripts\python.exe mortal_review.py runs/sampled/1031.json --out runs/local-review
.venv\Scripts\python.exe paired.py --seed 31001 --games 100 --jobs 6 --no-composite --out runs/replication
.venv\Scripts\python.exe paired_report.py runs/replication
```

paired.py 以半庄为单位配对，两个版本只有本家扣牌开关不同。同一组设置可续跑。复现实验使用 --no-composite，新实验去掉该参数并换一段新种子。arena.py 单独跑一版时可用 --opponent mortal 和 --no-control。Miai 仍可独立用作对手。

本地默认显示 Rating。参考 [mjai-reviewer 评分逻辑](https://github.com/Equim-chan/mjai-reviewer/blob/master/src/review/mortal.rs)，对有多项合法选择的时点，命中首选计 1，其余按实际动作 Q 在当步最小值、最大值之间的位置计分，求均值后平方。动作概率以温度 0.1 从 Q 计算。立直与宣言牌分开评分。相邻两栏分别显示 Rating 和首选吻合次数。多种杠并存或动作映射不完整时本地略过并计入 skipped。模拟器能记录被其他人抢先鸣牌时的选择，官方牌谱未必保留同一时点。Rating 不能代表胜率或跨模型实力。

需要官方校对时运行 `tenhou_log.py runs/sampled/1031.json`，仅在本地生成匿名天凤 JSON。到 [Mortal 官网](https://mjai.ekyu.moe/) 使用 Custom log、对应起始座位、4.1b 和 Advanced options 里的 Rating。保存报告 JSON 后可用 `mortal_review.py runs/sampled/1031.json --report runs/sampled/mortal1031.report --out runs/official` 对齐。导出文件含整桌模拟牌谱，去掉了决策理由、账号和本地标识。程序不会自行上传。

## 可选实验 · 二向听改良与副露押引

用 `arena.py --tactics` 开启两条附加规则。一次 32 对半庄的实战没有显示优势，默认保持原版。下方命令的两个目录使用相同的牌山和座位，不能与 V8 的 `--review-offsets` 合用。

```powershell
.venv\Scripts\python.exe arena.py --opponent mortal --seed 62001 --games 32 --jobs 4 --out runs/check-base
.venv\Scripts\python.exe arena.py --opponent mortal --seed 62001 --games 32 --jobs 4 --tactics --out runs/check-trial
.venv\Scripts\python.exe benchmark.py --tactics
.venv\Scripts\python.exe viewer.py runs/check-trial --html runs/check-trial/replay.html
```

- [二向听改良](improvement.py)只在早中巡、威胁较小、候选接近时触发。假设下一巡摸到一张不直接进张的牌，枚举再切一张后仍为二向听的最大受入。剔除耗尽的牌，按未见枚数加权，与原首选比较，牌形最多加 7.5 分。回放会给出具体摸切例，枚数只代表牌形改良的机会。
- [副露押引](open_pressure.py)在自己尚未听牌、无人立直时，结合对方明示役牌、宝牌、亲子、手出后的通牌与本家打点调整防守。双风刻子计两番，宝牌不能单独确立役。跟打只减轻这一项的风险，换牌后重算。

何切实验页默认输出到 `runs/bench/tactical.html`。已有同名官网 4.1b 评级报告的对局可用 `official_compare.py --current --out 对比.json 场次1.json 场次2.json` 做同局面比较。实战与固定局面的差别见[实验记录](RESULTS.md)。

## 默认选择概率

实战只运行显式规则、向听和牌形枚举、加权求和及最后一步抽样。[rule_weights.py](rule_weights.py) 中的数值有一部分是利用存档中本地 S42 的选择离线拟合的，采用带正则的条件逻辑回归，没有隐藏层。对局不读取复盘答案，也不把他家的暗牌、摸到的牌或牌山送入评分。候选详情分别列出每条规则对牌效、牌形、打点、防守的实际贡献。负分表示在该局面下各项贡献之和为负，选牌看候选间的差值，分数不能直接当成概率。

默认沿用 V7 舍牌，单独打开 [placement.py](placement.py) 的末局避四例外。用 `arena.py --review-offsets` 可以复现实验版 V8，牌谱分别存储 revised 和 placement，旧牌谱按创建时的开关重放。命令 `official_compare.py --out 对比.json 场次1.json 场次2.json` 读取本地带同名 .report 的模拟对局，遮蔽他家信息后按两版首选比较，绝不上传。保留本机实验存档时可用 `official_series.py` 重建本次报告。

按分数降序排列。若次选与首选相差 d 分，d ≤ 4 时给次选 5% × exp(−d/2)。第三选在 d ≤ 1 时给 1% × exp(−d)。其余概率全部归首选，首选至少 94%。温度参数未传时使用这个方案。显式传正温度是另一种实验模式，没有前三限制。

不抽样退向听、新增振听、把有役听牌打成没有荣和张、放弃首选对立直家的现物、弃和时提高估计失点的选项。立直后锁定、和牌、直接鸣牌或过牌等不走这次抽样。抽到立直时宣言牌沿用同一个结果。何切 benchmark 始终按最高分评估，避免随机波动。普通对局随机种子由牌桌种子和座位确定。分数低于零仍可为首选，详见实验记录。

## 每打怎么算

1. [strategy.py](strategy.py) 只接收本家视角。用物理牌编号去重，已被鸣走的牌不重复扣。向听兼顾一般形、七对子和国士无双。有效牌为能降低向听的牌，未见张可能在别家手里或王牌中。
2. [shape.py](shape.py) 分开算赤五和普通五。二向听比较每种进张后的一向听宽度。一向听枚举进张、再舍牌、最终和牌张，对每种和牌试算符番点数。先按宽度和打点评价后续舍牌，再按未见枚数加权。振听分支只按自摸，并折算宽度。没有模拟整座牌山或其他家的后续行动。
3. 综合牌效、牌形、打点与防守。对立直家识别现物及立直后通过的牌，筋和壁只降风险。巡目、对手副露、亲家、当前顺位、听牌质量影响攻守。无役副露、食替、役牌后付、形式听牌、九种九牌、立直和默听各有判断。早巡打点、失点和危险系数都是启发式估计，未用实战样本校准。
4. [arena.py](arena.py) 分离模型进程与规则策略。先完成对局并写入成绩，再从同一席位的私有事件流调用 Miai 复盘。显示的 Miai 概率是其动作分布，不能解释成和牌概率。当前不自动根据 Miai 重训或改写权重。
5. [mjai.py](mjai.py) 接受逐行 MJAI 事件，标准输出每行一个动作。用 `--seat 0 --explain` 把解释输出到标准错误。可用于本地或已授权牌桌。未接入雀魂账号、未自动参加真人匹配。

## 牌理资料与实现取舍

- [手出与摸切](https://note.com/mahjong_math/n/n387095259fcb)、[对副露的押引](https://note.com/mahjong_math/n/n75bb4d021397)对应 [river.py](river.py)。区分碰吃后打出的牌、立直宣言是手出还是摸切，以及某张牌通过之后对方是否换过牌。后续手出会削弱先前的安全线索，不能凭几次连续摸切断言已经听牌。
- [四对子](https://www.ma-jan.or.jp/class_2/50414.html)、[五对子](https://note.com/mahjong_math/n/n9ae76f816401)、[染手](https://www.ma-jan.or.jp/class_2/23625.html)和[九种九牌](https://note.com/mahjong_math/n/n79ddbfd80bf9)用于检查转型的机会成本。练习页的强制路线只供比较。
- [见逃的局面判断](https://note.com/inubousaki715/n/nd4069bb3115a)和 [Mortal 复盘 FAQ](https://github.com/Equim-chan/mjai-reviewer/blob/master/faq.md)用于检查南四和牌后确定末位的情形。按可见条件估计点数上界，考虑里宝、立直棒、本场、同点和西入。亲家、条件不确定、杠或余牌太少时保留和牌。
- [NAGA 1.1 更新说明](https://naga.dmv.nico/htmls/naga_ananta_ouroboros_v1_1_update.html)及 [LuckyJ 公开牌谱的第三方整理](https://github.com/honvl/LuckyJ/blob/main/analysis/model-patterns-2026-06-30.md)用作设计场景的参考。本次没有获得这两家对新牌谱的评分。

- [五搭子与六搭子](https://ywslz.top/articles/chapter_09.html)、[两雀头](https://ywslz.top/articles/chapter_13.html)、[一向听顶峰](https://ywslz.top/articles/chapter_23.html)、[复合形](https://ywslz.top/articles/chapter_33.html) 指向同一个检查点，即下一次有效摸牌后是否还保有足够宽度。程序枚举后继牌形，未把所有六搭形一律判坏。
- [ネマタ的何切例题](https://mj-news.net/column/nemata-quiz/20201010150998) 和 [koba 的递归估值分析](https://blog.kobalab.net/entry/2019/06/09/130640) 提示了愚形、高低目和点数差。程序将推演限制在有限步数，实际迭代仍少算不降向听的改良和主动退向听。
- [Riichi Book 1 立直判断](https://github.com/dainachiba/RiichiBooks/blob/master/RiichiBook1-ch7-riichi.tex) 和[防守章节](https://github.com/dainachiba/RiichiBooks/blob/master/RiichiBook1-ch8-defense.tex) 用于默听、立直后现物和押引。[渋川難波《麻雀 魔神の読み》公开读书笔记](https://suehara.blog.fc2.com/blog-entry-139.html) 只作为顺位与风险判断的二手参考，未取得全书。
- [役牌鸣牌判断](https://mj-news.net/column/method/2016011331594) 与[杠的判断](https://mj-news.net/column/method/2016021634875) 用于比较门前价值、确认役种和加速收益。
- [孤立字牌](https://note.com/mahjong_math/n/nbe732997c317)、[役牌一鸣](https://note.com/mahjong_math/n/n73ec635fb74c)和[片和](https://mj-news.net/column/method/2016011431663)对应 honors.py 的重叠机会与 strategy.py 的碰牌、后付、荣和役检查。双风刻计两番。孤张先估未来数次摸牌重叠的可能，再按向听、未见张、已有役及威胁折减。对子模拟碰后向听，区分有无替代雀头。并未把摸成对的概率当作碰成概率。
- [鱼谷侑未的五块形与六块形](https://www.ma-jan.or.jp/class_2/50352.html)与[ネマタ的例外分析](https://mj-news.net/column/nemata-review/20180706103959)用于对照后续受入。theory.py 给出与实际向听一致的一种拆法。块数本身不额外加分。对独立 134、679 复合形，切幺九牌后两端仍能进张才考虑回补连接扣分，受攻或该牌为宝牌时不回补。
- [絞り的局限](https://mahjong.ara.black/lecture/shibori.htm)、[染手副露和牌河](https://note.com/mahjong_math/n/n899292f03420)、[役牌持有率与舍牌](https://note.com/mahjong_math/n/ndc2e895ffecd)对应 control.py。只估下家吃、三家碰，结合明示打点、疑似染手、役满关键牌和南三起的自摸与横移顺位推演。普通扣牌不主动牺牲原首选向听、进张、现物。大三元、大四喜的关键牌例外仍优先守现物。高打点副露有时促使本家吃碰抢和。所有系数是工程假设。
