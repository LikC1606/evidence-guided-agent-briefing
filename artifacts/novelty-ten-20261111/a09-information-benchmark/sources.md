# A09 原始来源与阅读边界

日期：2026-11-11。四篇论文均实际阅读方法相关正文；未把搜索 snippet 当方法证明。
S1–S3 使用同轮 A01 已保存的成功正文快照，未重复联网下载。

## S1 — Autonomous Agents for Collaborative Task under Information Asymmetry

- Wei Liu et al.；iAgents，NeurIPS 2024。
- URL：https://arxiv.org/html/2406.14928v2
- 版本：v2，2024-10-17；v1 2024-06-21。
- 阅读：§3.1–3.4、§6.1–6.4、§7；附录 benchmark 构造相关段落。
- 本地正文：`../a01-natural-failures/iagents-fulltext.txt`，尤其 112–185、235–335、828–957 行。
- 重叠原句，§3.3：“Before each utterance, the agent reviews its plan to identify which unknown rationale to inquire about and then updates the plan based on the responses received.”
- 范围原句，§1：“Human information is dynamic so it can not be easily memorized during pre-training”。
- §6.2 已比较 InfoNav、递归通信、Mixed Memory；§7 承认检索与通信输入成本。
- 支持：分散信息、主动提问与信息更新不是本项目新的概念。
- 不支持：不能从本次所读范围宣称该文完全没有工具依赖；只能说未由这些实验回答跨界绑定交互。

## S2 — LLM Agents for Deliberative Collaboration: A Study on Joint Decision Making Under Partial Observability

- Chenxu Wang et al.；v1，2026-07-07。
- URL：https://arxiv.org/abs/2607.06157v1
- 正文快照：`../a01-natural-failures/.deep-research/sources/REF-BC5AF6E48E3AF0CB/c21dfb141b7bcc4ba4fc8f629dc05abefe6214ef4b79a375140fed97c1e174a8.txt`。
- 阅读：§2.1–2.2、§3、§4.1–4.4、Limitations；约 185–350、470–550、705–985、1075–1100 行。
- 原句，§2.1：“the environment state is fixed, so the underlying task is a single-stage joint decision problem with a terminal reward.”
- 原句，§4.1：“a centralized agent receives all perfectly merged observations and makes a single-round decision.”
- 决定性重叠，§4.3：“an oracle baseline that combines the deliberation process with perfectly merged full observations.”
- 原句，§4.3：“the deliberation process provides a chance for reflection and error correction.”
- 支持：合并信息与额外反思的组合对照已经存在，不能把它重新命名为贡献。
- 剩余范围：固定初始观察不同于在线工具结果互为输入；范围差别尚不是性能新颖性。

## S3 — Emergence: Overcoming Privileged Information Bias in Asymmetric Embodied Agents via Active Querying

- Shaun Baek、Sam Liu、Joseph Ukpong；v1，2025-12-13。
- URL：https://arxiv.org/abs/2512.15776v1
- 正文快照：`../a01-natural-failures/.deep-research/sources/REF-08A4104E602F48E2/ae729aff8cb58ce0989150f9abce4c0762b86f6fc7be19c82d90b15f34811364.txt`。
- 阅读：§3.1–3.5、§4.1、§5.4；约 214–380、750–840 行。
- 原句，§3：“a centralized Large Language Model (LLM) to simulate two distinct cognitive processes”。
- 原句，§3.2：“a single Gemini 2.5 Flash kernel”。
- §3.3.2：局部未 grounding 的 landmark 触发 Pull query，再让 Leader re-ground。
- 支持：执行中主动澄清、全局／局部信息不对称已有直接方法。
- 边界：其 prompt 限制的共享 context 双 persona，不证明多个工具持有者的参数依赖交互。
- 未使用该文“query 更多与成功相关”的分析当作独立因果结论。

## S4 — InfoMosaic-Bench: Evaluating Multi-Source Information Seeking in Tool-Augmented Agents

- Yaxin Du et al.；所读 v2 为 2025-10-04，v1 搜索元数据为 2025-10-02。
- 成功读取 URL：https://arxiv.org/html/2510.02271v2
- 实际回退 PDF：https://arxiv.org/pdf/2510.02271v2
- 本路成功正文：`.deep-research/sources/REF-D8CE6B672E4F57EC/848fd019162e60cb864d7145c65d8103430836e432982603751bdd2ccb7da986.txt`。
- 阅读：§3.1–3.2（pp.5–7）、§4（p.7）、§5.3（pp.8–10）、§6、App. A.3–A.4、A.8。
- 原句，§3.1.2：“no single condition is sufficient to determine the answer”。
- 原句，§4：“Each problem is paired with condition-level gold labels and traces of tool calls”。
- 原句，§5.3.1：“selecting and chaining tools raises planning complexity and error propagation.”
- §5.3.2 将更多调用与性能、冗余联系起来；这些分析本身不是跨代理边界干预。
- Figure 1（pp.1–2）：皮肤病试验与 Chicago 地点相对 Interstate 90 的条件；未取得其原生调用链。
- App. A.8 示例中部分条件 gold 显示 null；不能把每个条件当作已公开完整标签。
- 支持：真实工具证据的多来源合成、去捷径和串联错误均已有；本候选须超过这些解释。
- 边界：这些是工具结果 grounding 的合成题，不能自动等同于自然用户需求。

## D1 — 官方公开数据的实际读取

- tree：https://huggingface.co/api/datasets/Dorothydu/InfoMosaic_Bench/tree/main?recursive=true
- rows：https://datasets-server.huggingface.co/rows?dataset=Dorothydu%2FInfoMosaic_Bench&config=default&split=test&offset=0&length=3
- 使用 `/usr/bin/python3 -I` 标准库 GET，实际成功读响应；未下载 parquet、未调用模型。
- tree 返回一个 `data/test-00000-of-00001.parquet`，大小 209105 bytes，以及 README／.gitattributes。
- rows 返回 621 总行、partial=false，features＝query/string、domain/string、id/int64、label/string。
- features 的结论适用于这个表的公开结构；只实际看了 0–2 三行的值。
- id=2 是跨视频／转录本／股票价格的合成题，不能凭题面认证工具依赖。
- 此公开表未列出独立 gold、condition gold、actions 或 results 字段；没有证明其他渠道不存在这些资料。

## 失败读取与停止

- 首三条逻辑查询：InfoMosaic 目标检索、Deliberative 目标检索、equal-compute private-information 检索。
- 多个 AnySearch／DuckDuckGo／Bing／arXiv 请求超时；Deliberative 返回原文线索，其余不用于正文论证。
- 后续按原句 pivot 到 InfoMosaic 正文和官方 dataset API；未扩大泛搜。
- https://api.github.com/repos/DorothyDUUU/Info-Mosaic/git/trees/main?recursive=1 返回 HTTP 403 rate limit。
- https://raw.githubusercontent.com/DorothyDUUU/Info-Mosaic/main/README.md 超时，未读。
- https://huggingface.co/datasets/Dorothydu/InfoMosaic_Bench/raw/main/README.md 超时，未读。
- 替代入口无新证据后停止；“未取得 trace”不能改写成“作者没有 trace”。

## L1 — 本地证据引用

- A01 现有审计：`../a01-natural-failures/raw-result.json`、`report.md`；本路未重跑。
- 数据库边界：`/home/lzh/workspace/projects/agents/research/egab/docs/database-experience-benchmark.md:380`，迁移／经验范围至约 403 行。
- 这些材料支持当前资源边界，未支持本候选已经有准确性增益或语义绑定效应。
