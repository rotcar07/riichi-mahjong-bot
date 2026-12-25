# 致谢与第三方来源

雀理能从自对局走到逐打复盘，离不开牌桌引擎、牌图作者、协议维护者、何切题作者，以及愿意公开研究与评测工具的日麻社区。以下按实际用途记录来源和改动。项目独立开发，未获这些项目或雀魂官方背书。

## 仓库内的第三方内容

| 来源与作者 | 在雀理中的用途 | 署名与许可 |
| --- | --- | --- |
| [FluffyStuff · riichi-mahjong-tiles](https://github.com/FluffyStuff/riichi-mahjong-tiles/tree/26e127ba2117f45cdce5ea0225748cc0cfad3169) | [viewer.html](viewer.html) 嵌入 Regular 系列 37 个 SVG 牌面，移除编辑器元数据、隔离图形 ID。练习页及 README 截图复用这些牌面。 | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| [Yue Qin · majsoul_wrapper](https://github.com/747929791/majsoul_wrapper/tree/d1667d527c3f8c44b37654deec8de46dad9d7f1f) | 从 sdk.py、liqi.py 提取事件解析与消息类型，接入离线回放。无登录信息、代理或在线匹配功能。 | Copyright © 2020 Yue Qin，MIT 原许可全文保留在 [wrapper_parser.py](wrapper_parser.py) 开头。 |

## 本地依赖、对战与评测

- [smly 与 RiichiEnv 贡献者](https://github.com/smly/RiichiEnv) 提供四人半庄环境、雀魂规则预设、向听计算、和牌计分和合法动作。依赖固定为 riichienv 0.4.12，Apache-2.0。
- [Miai Mahjong by nanomena](https://riichi.miai.moe/) 提供可在本机对局的 [Mikiri 2613 与四人麻将模型](https://github.com/nanomena/mikiri/releases/tag/v2613)。感谢其对手与分析接口。引擎和权重由用户单独下载，权重附 [Miai Model License 1.0](https://github.com/nanomena/mikiri/releases/download/v2613/MODEL-LICENSE.txt)。本项目没有用 Miai 的动作建议作训练标签。
- [Equim 和 Mortal 贡献者](https://github.com/Equim-chan/Mortal/tree/0cff2b52982be5b1163aa9a62fb01f03ce91e0d2) 提供 libriichi 与 MJAI 接口。可选的本地构建固定该提交，代码许可 [AGPL-3.0-or-later](https://github.com/Equim-chan/Mortal/blob/0cff2b52982be5b1163aa9a62fb01f03ce91e0d2/LICENSE)。
- [haor · Mortal-S42](https://huggingface.co/haor/Mortal-S42) 提供独立训练的本地权重，[xzhe121 · ONNX 导出](https://huggingface.co/xzhe121/Mortal-S42-onnx/tree/2f7ad48bc29dadd9805b1897f3c5b97b76c0d41a) 让 CPU 对战成为可能。权重采用 Apache-2.0。本地安装脚本同时校验并保存模型、NOTICE 与许可。感谢 [ONNX Runtime](https://github.com/microsoft/onnxruntime)。
- 感谢 [mjai-reviewer](https://github.com/Equim-chan/mjai-reviewer)、[Mahjong AI Utilities](https://mjai.ekyu.moe/zh-cn.html) 和 KillerDucky 复盘界面。评分对照参考 [Mortal 评分实现](https://github.com/Equim-chan/mjai-reviewer/blob/master/src/review/mortal.rs)。网站 4.1b 与本地 S42 分开统计，代码不会自动上传牌谱。
- 感谢 [MJAI 协议](https://github.com/gimite/mjai)与[天凤牌谱格式](https://tenhou.net/6/)提供互操作基础。

[rule_weights.py](rule_weights.py) 保存的是可读规则的加权系数。部分系数用 S42 对模拟局面的判断离线校准，方法为带正则项的条件逻辑回归。另有针对官网复盘的手动调整，实验及取舍见 [RESULTS.md](RESULTS.md)。规则玩家运行时只访问本家可见信息。仓库不分发上述对手的模型、运行时二进制或复盘数据集。

## 何切题和牌理

副露押引实验参考麻雀数理研究会关于[打点推断](https://note.com/mahjong_math/n/n6263fa3581a5)、[面对副露的押引](https://note.com/mahjong_math/n/n75bb4d021397)与[手出信息](https://note.com/mahjong_math/n/n387095259fcb)的公开讨论。程序中的启用条件、系数和跟打折扣均为本项目试验值。

- 感谢 G・ウザク著、福地誠编、三才ブックス出版的[《麻雀 定石「何切る」301選》](https://www.sansaibooks.co.jp/item/book/2411/)，以及 [kobalab 的可复现实验](https://github.com/kobalab/majiang-ai/blob/e75a9720a12b84c03e6c61c3960c1844b8982eb4/dev/select_dapai.js)。[benchmark.py](benchmark.py) 按需读取固定版本的测试数据并校验摘要。书籍正文、题库缓存和生成的题页均未随仓库分发。
- 感谢 Daina Chiba 的 [Riichi Book 1](https://github.com/dainachiba/RiichiBooks)、[日本プロ麻雀連盟](https://www.ma-jan.or.jp/)的公开讲座、[ネマタ](https://mj-news.net/column/nemata-quiz/20201010150998)的何切分析和[麻雀数理研究会](https://note.com/mahjong_math)的统计研究。相关例子用于检验搭子选择、鸣牌权、押引与见逃。渋川難波的读牌方法通过公开读书笔记参考。逐项来源和实现限制见 [README 牌理资料](README.md#牌理资料与实现取舍)。
- 感谢 [NAGA 团队公开的更新说明](https://naga.dmv.nico/htmls/naga_ananta_ouroboros_v1_1_update.html)和 [honvl 对 LuckyJ 等公开对局的第三方研究](https://github.com/honvl/LuckyJ/blob/main/analysis/model-patterns-2026-06-30.md)。两者用于提出待检验的假设，未将其写作本项目实际对手或评测成绩。
