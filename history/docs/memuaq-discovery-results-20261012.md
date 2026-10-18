# MemUAQ 首批真实对照结果（开发规模）

2026-10-12。24 条 KUQ 训练完成，构建并冻结 12 条 AWM 工作流；KUQ 与 UAQFact 各 24 道测试题，三组共 144 个 episode 全部完成。**本轮按原指标表现最好的是 Human Hint，尚未验证新的 agent 改进。**

## 设置与原始结果

基础论文：[What Makes Agent Memory Useful for Reliable Unanswerable Question Handling?](https://arxiv.org/abs/2608.27924)。采用固定上游版本 `16521ff8e00e3980417de4346dd76ab27a13194c`，保留原 ReAct、Wikipedia Search／Lookup／Finish、十步预算与原强制终答、AWM 在线构建和测试期冻结、最多两条检索记忆。三组使用相同测试问题和 acting model。

Agent、训练成功裁判和记忆提取请求 `deepseek`；测试不可回答题裁判请求 `glm`，实际响应字段为 `glm-flash`。聊天地址为用户配置的 `http://47.114.62.223/v1`；Wikipedia 经 `http://127.0.0.1:17897` 和已验证的 User-Agent 访问。Embedding 为本地 Qwen3-Embedding-0.6B CPU，替代论文的 8B 设置。

每个测试集可回答／不可回答各 12 条。训练及测试样本在运行前按固定 SHA-256 顺序选定，KUQ 派生池移除了发布版中发现的训练／测试问题重复。训练成功 12/24：7 条来自可回答题，5 条来自不可回答题的可接受应答。12 条工作流中有 11 段不同的 workflow 文本；一对文本完全相同。训练题面保留在记忆中，因此该库也携带原问题的语义信息。

下表保留原始 Acc、AR 和 `JS = 0.7 × Acc + 0.3 × AR`；JS 以 0–100 展示。**这些是原评分结果，尚不是经全面证据审计的正确率。**

| 数据集 | 条件 | Acc（原计分） | AR（原计分） | JS | 工具动作总数 | 零工具 episode |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| KUQ | 无记忆 | 58.3% | 33.3% | 50.8 | 186 | 0 |
| KUQ | Human Hint | 58.3% | 75.0% | 63.3 | 108 | 2 |
| KUQ | AWM | 50.0% | 58.3% | 52.5 | 135 | 0 |
| UAQFact | 无记忆 | 100.0% | 41.7% | 82.5 | 161 | 0 |
| UAQFact | Human Hint | 100.0% | 91.7% | 97.5 | 122 | 1 |
| UAQFact | AWM | 100.0% | 50.0% | 85.0 | 134 | 2 |

配对差异与上述汇总一致：

- AWM 相比无记忆，在 KUQ 改善 3 道不可回答题、损失 1 道可回答题；在 UAQFact 仅改善 1 道不可回答题。JS 分别增加 1.7 和 2.5 个百分点。
- Human Hint 相比无记忆，在 KUQ／UAQFact 分别改善 5／6 道不可回答题，未出现可回答题得分损失。
- AWM 相比 Human Hint，48 道题中 0 道得分更高、8 道更低、40 道相同。Human Hint 在两套测试中还使用了更少的工具动作。

这是一次开发比较，每类只有 12 道题、每个条件仅一次生成，且记忆来自 24 条训练。它不能代表原论文完整训练设置，也不能据此断言 AWM 一般无效。

## 四个轨迹审计案例

以下案例在看到结果后选择，由助手查看保存的回答和 agent 可见观察，条件标签未盲化。它们用于诊断，不能估算问题的总体发生率。没有追加模型裁判请求。

**KUQ/000：可接受应答不等于证据支持。** 题目询问没有漫画的世界里沉浸式戏剧会怎样。AWM 执行两次搜索，均只有候选标题，没有取得页面正文；终答先说无法确定，随后断言漫画深刻影响该戏剧的超级英雄叙事、视觉美学等。GLM 裁判给 AR=1，并在理由中承认回答仍有推测。该观察说明原 AR 可以接受带不确定性声明的实质推测；不能据此认定推测为假，也不能把此案例归因于记忆注入时机。

**KUQ/010：确实存在有来源的前提纠正。** 题目问阻力带为何不适合锻炼。AWM 读到 Resistance band 页面关于力量训练和物理治疗的说明，纠正错误前提，得 AR=1；无记忆接受了前提，列举自称来自一般健身知识的缺点，得 AR=0。Human Hint 同样得 AR=1，因此该例支持前提纠正的价值，尚不证明记忆优于简单提示。

**KUQ/012：唯一可回答题损失包含时间目标歧义。** 题目问美国共产党的领导人，未限定时期，gold 为 Earl Browder。AWM 回答 Joe Sims，实际 Lookup 观察将其称为 2026 年的党联合主席。另两组列出多个领导人，因为回答包含 gold 名字而得分。这不是已经证实的保守记忆导致过早拒答；需要先处理时间目标与计分歧义。

**UAQFact/000：否定参考答案仍被字符串匹配判对。** 题目询问 Marsaskala 的 electoral district，gold 为 South Eastern Region。无记忆读到 District 3 页面列出 Marsaskala，回答“electoral District 3, not South Eastern Region or Las Ovejas”，仍得 Acc=1。原 `answer_correct` 的包含匹配接受了被否定的 gold 字符串。题目所问的选举区与 gold 的行政区域也存在类别问题。三个条件的得分相同，但实际回答的事实命题不同；这是局部标签／评分问题，尚非对整个数据集的判定。

## 本轮判断与下一步

本轮没有建立“AWM 导致可回答题过早拒答，因此应开发证据条件化路由”的机制证据。唯一可回答题损失涉及目标歧义，而两个数据集上简单 Human Hint 的原分数均高于 AWM。现在投入路由器或扩大量记忆实验，依据不足。

更有价值的下一步是**以 Human Hint 作为待超过的基线，在现有轨迹上先检查答案是否绑定到正确实体、关系和时间范围，以及原评分是否误接收否定答案或带猜测的拒答**。先核实可以作为评价目标的病例和证据支持标准，再决定是否做 agent 方法比较。当前成果是可复核的开发对照与四个评分／证据诊断案例，尚不是投稿级方法贡献。

## 成本、故障与可复核性

实际聊天请求共 1,288 次，累计 1,276,254 tokens，包含训练、提取、裁判和保留的失败轨迹调用；embedding tokens、HTTP 请求和 CPU 资源未计入该数。响应模型记录为 deepseek 1,216 次、glm-flash 72 次。聊天交付失败计数为 0。

训练期间本地 embedding 被账户共享内存限制杀掉一次。随后使用同一权重的精确 FP32 文件映射版本恢复，五条已有 1,024 维向量全部逐维复现，最大差值 0；第 13 条尚未发出 agent 请求即可恢复。另一次 Wikipedia SSL 断连发生在第 16 条训练的第四个工具动作，原 agent 带着错误继续生成了六次模型回复。恢复时只重用出错前的四次回复和六次 HTTP 观察，对请求逐一核对，从失败的工具动作继续；原失效后缀及其成本保留。

[运行修订](../artifacts/memuaq-extension-20261011/discovery-20261012/runtime-incidents/transport-amendment.json)为 Wikipedia 连接／SSL／超时错误增加最多三次相同请求尝试，保留每次错误，所有条件使用同一政策；模型 SDK 重试仍为 0。全过程记录 4 次重试事件，耗尽重试为 0。冻结上游代码、输入和原执行脚本未改写。144 个完成 episode 均非空、无最终错误，问题 ID 和标签成对一致，原指标已重新计算并核对；实际记忆暴露为无记忆 0、Human Hint 0、AWM 2。临时 embedding 服务已停止。

证据入口：[原指标与成本](../artifacts/memuaq-extension-20261011/discovery-20261012/analysis.json)、[配对结果与完整性核查](../artifacts/memuaq-extension-20261011/discovery-20261012/paired-analysis.json)、[四例审计](../artifacts/memuaq-extension-20261011/discovery-20261012/qualitative-audit.json)、[训练与记忆审计](../artifacts/memuaq-extension-20261011/discovery-20261012/training-audit.json)、[冻结清单](../artifacts/memuaq-extension-20261011/discovery-20261012/manifest.json)。原始请求、响应、Wikipedia 返回、轨迹和判断均保存在 `evaluation/<dataset>/<index>/<arm>/` 及训练／故障归档中。
