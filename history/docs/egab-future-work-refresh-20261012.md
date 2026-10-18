# 回到 EGAB 初衷的论文与 future work 筛选

本轮状态：已核读 7 篇主候选论文及 STALE 近邻，选择 ScienceAgentBench 的专家知识利用与语义自检方向。官方 verified 评测资产下载问题已解决，已完成 4 题 × 2 条件的原生 self-debug 可行性实验：无知识／原知识的官方通过数均为 0/4，执行成功为 3/4 与 4/4。评分与任务约定存在问题，尚未获得方法提升结果；详见 [实验与审计报告](sab-verified-pilot-20261013.md)。固定环境适配不等于仅替换模型的论文复现。

研究目标以项目启动报告为准：把研究者洞见、文献和任务背景转为实验开始前的可审计先验，改善自主科研 agent 在有限预算下的搜索与实验决策。最终答案引用核查可以作为辅助检查，但不是这一目标的替代品。旧实验与原始证据保留，本轮不扩大 MemUAQ 提示诊断。

## 本轮必答问题与证据标准

1. 哪些论文直接研究外部知识、研究经验或文献如何影响 agent 的后续工具行动？必须读方法和任务正文，不能只凭标题包含 memory、evidence 或 agent。
2. 作者究竟留下什么 future work？保存版本、章节、原句和来源；区分作者明说的未完成工作与我们的延伸。再查后续近邻，future work 不是新颖性证明。
3. 哪个方向能在当前资源中做有意义的最小验证？读取作者代码、数据、评分和许可证，优先可复算端点、小预算、无需新增训练；报告模型替换和任务迁移边界。
4. 选择后怎样立即执行？先准备固定 baseline、数据与可失败的 pilot 合同，再运行必要检查。不得把设计稿、离线检查或基础设施成功写成研究收益。

执行约束：现有 DeepSeek/GLM 服务；保留既有 baseline 与付费调用；不调用用户输入工具；不启动昂贵 campaign；不以作者 future work 原句替代实验贡献。

证据标记：E＝已成功读取一手正文；I＝由列明前提推出的方案；?＝未核验。网页检索结果只算线索。

原始检索、全文、作者代码、输入分析与 API 响应：`artifacts/egab-future-work-refresh-20261012/`。

## 选择：让科学先验约束可检查的研究行动

建议问题：**在科学代码 agent 中，来源明确的先验能否通过数据前提与方法语义检查，减少“程序运行成功、科学任务实际失败”的误停？什么知识值得转为这种检查？**

采用 ScienceAgentBench 原生 self-debug 作 baseline。它把代码执行和输出文件存在作为停止信号，但最终任务评分还检查科学结果。这恰好提供了可观察的差距：程序无异常，不代表数据、算法或科学操作正确。EGAB 可以研究文献／专家知识怎样帮助 agent 检查这一差距，而不是另建问答或引用判断任务。

这是一项待验证方案（I），不是已经发现的新算法或普遍收益。有效的执行前提、数据单位、矩阵方向、训练数据归一化规则、方法必要步骤，是优先候选；宽泛定义和领域介绍留作对照。程序检查必须来自真实可见的知识或文档，不能读取 gold 输出或隐藏 scorer。

## 论文、作者原话与取舍

| 论文与已读版本 | 与 EGAB 的连接 | 作者实际 future work / limitation（E） | 本轮判断 |
|---|---|---|---|
| [ScienceAgentBench](https://arxiv.org/abs/2410.05080)，v1 与 ICLR 2025 v3 | 真实科学任务、专家知识、代码执行和官方评分；无需先训练模型 | v3 Appendix A p.23：“stronger capabilities to process scientific data or to utilize expert-provided knowledge”；Appendix E.2 错误分析：“These executable but functionally incorrect programs need to be better captured and fixed by improving the agents’ reasoning and self-verification in future research.” | **首选**。在作者的任务、知识材料和 self-debug 上做知识到语义检查的扩展；不是“加专家知识”的重复实验。 |
| [AgentRxiv](https://arxiv.org/abs/2503.18102v1)，v1 | 阅读既有研究报告，改变后续科研方案，贴近预实验先验 | §4.2 p.14：“Future work would benefit from allowing plan adjustments to occur during the experimentation phase, as more is learned.” §4.1 要求处理实验结果幻觉，减少人工审核 | 高度一致，但完整 Agent Laboratory 与论文生成成本较大。把“反馈后调整计划”作为 EGAB 设计要求；通用重规划本身不构成贡献。 |
| [ACE](https://doi.org/10.48550/arxiv.2510.04618)，v1，已另取 PDF 全文 | 可复用领域经验、上下文更新和错误知识处理 | §5 p.10：“ACE enables selective unlearning … when outdated or incorrect information is identified by domain experts. These are promising directions for future work …”；§4.4 指出无可靠反馈时可能污染上下文 | 与失效先验相符，但不能简单宣称删除错误规则新颖。作为强近邻与方法对照，暂不启动 AppWorld campaign。 |
| [Agent KB](https://arxiv.org/abs/2507.06229)，实际读到 v5 | 工作流经验在计划与反馈阶段进入 agent | §5：“future work aimed at richer modalities and longer-horizon reasoning” | 已有两阶段检索、诊断修复和 disagreement gate。不能将“计划先验＋失败后检索／门控”直接包装成 EGAB 新方法。 |
| [Paper2Agent](https://www.nature.com/articles/s41586-026-11044-y)，当前 Nature 正文 | 科学论文变成可执行方法、原论文工具和 agent | Discussion：“Evaluating the range of defensible answers will be important for assessing AI systems on open-ended scientific tasks”；承认持续维护、代码不完整和依赖配置问题 | 论文已验证工具，已做跨论文方法／数据整合。不能以“论文变工具”“跨论文组合”作为新颖点。其开放科学评价方向更大，当前不先做。 |
| DiscoveryWorld，NeurIPS 2024，已读会议 PDF | 真正的假设—实验—分析—行动循环，有自动过程评分 | §7：模拟世界保真度有限；完整任务成本高、经常需要 1000+ 步。这里是作者 limitation，**不是作者明确提出的知识先验 future work** | 可作后续过程验证；虚构游戏环境与文献知识的连接需要额外设计，本轮不优先。 |
| DiscoveryBench，v1，已读 PDF；此前已调研 | 真实论文衍生的数据驱动假设发现 | Appendix B：未覆盖巨大数据、多模态复杂流水线；大规模发现的稳健性和 p-hacking 未解决 | 原作者扩展大多重数据／重评价。HMS 不能单独评定科学流程正确性，当前不重启这一支线。 |

版本核验改变了判断：ScienceAgentBench 的 future-work 原句在 v1 结论里，而 v3 将其移到 Appendix A；本轮使用 v3 的实际章节定位。其报告的 32.4%→34.3% 是历史模型、三次尝试取最佳的 benchmark 结果，不能直接当作当前 DeepSeek 的预期收益。

## 近邻检查与贡献边界

已读 [STALE v1](https://arxiv.org/html/2605.06527v1)。它已评测隐式冲突、过时前提抵抗、更新后的行为与级联失效，并提出 CUPMEM。因而“识别过时记忆并改变行动”不是未被研究的空白。Agent KB 又已经包含知识干扰门控；Paper2Agent 已做执行验证与工具封装。

本轮可保留的切口是**科学任务中，先验所描述的数据／方法前提怎样变成可执行、无 gold 泄漏的过程检查，以及它是否修复原 self-debug 的语义误停**。差异来自任务端点、可证伪的前提和信息等价实验，不来自命名或模板。检索未找到直接关闭此问题的论文，但检索结果稀疏，不能据此宣称全球新颖性。

## 已经做完的材料分析

从官方 Hugging Face 获取 `verified` split 的全部 102 个公开任务输入，读取作者 MIT 代码及数据使用要求。代码和数据保存在本地；不重新分发受限制的完整评测包。

- 98 个任务有 `domain_knowledge`；缺失的是 5、9、79、80。知识长度中位数 534.5 字符，范围 86–1753 字符。
- 三组任务共享完全相同的知识段落：49/50；57–62；66/67/68/90/91/92/93。精确重复不能证明知识无效；它提供了同一知识跨不同任务的自然分析对象。
- 选取 10 个输入作人工初读，区分概念背景、API 建议、数据结构、操作决策和执行前提。这是定性试读，未作独立双人标注，不能报告各类型总体频率。
- 第 24 题知识原句是：“R peak refers to the theoretical peak performance of the system.” NeuroKit `ecg_peaks` 官方源码 docstring 则明确写：“R-peaks are detected as local maxima in the QRS complexes.” 这是一个可定位的概念错误；尚未证明它使 agent 出错，也不能估计知识错误率。
- 第 27 题知识直接指定 Tanimoto 近邻的排序方向，第 28 题指定 CHGCAR 网格一致，第 71 题指定基于训练数据归一化。这些提供可测的决策／前提；不是只有领域介绍。

分析结果：`execution/input-audit.json`。每个试读标签都附原文 span 和解释，事实观察与效果推断分开保存。

## 已完成的执行测试

以第 92 题 JNMF 因子指标为执行控制，从原科学论文公开 MIT 仓库 `brand-d/cogsci-jnmf` 取得真实 `.npy` 数组。沿用 ScienceAgentBench direct-generation 的提示、temperature=0.2、top_p=0.95、max_tokens=2000，使用配置好的 `http://47.114.62.223/v1` 的 `deepseek`，无自动重试、额外检索、修复或模型 judge。

| 条件 | 实际 API 调用 | 程序退出 | 六个公式数值核验 | 输入／输出 tokens |
|---|---:|---:|---:|---:|
| 不给专家知识 | 1 | 0 | 6/6 | 997 / 655 |
| 原专家知识 | 1 | 0 | 6/6 | 1094 / 719 |

两份代码得到相同六个指标。这只能确认服务、真实数据、代码生成、执行和数值检查可用。第 92 题说明已给全公式，原知识是概念介绍，**没有显示先验收益**。使用的是原论文数组与本地公式检查，尚未使用 verified 完整包或官方 evaluator；不是官方 SAB 复现成功率，也不是 self-debug 多轮实验。

原始 request、response、代码、stdout/stderr、usage、模型返回名和 fingerprint 保存在 `execution/none/` 与 `execution/expert_original/`。原作者代码保持不改。

## 后续实验合同：先检查科学语义，再扩大运行

已写 `execution/future-work-protocol.json`，在目标实验生成之前冻结如下范围与对照。

**任务范围。** verified 输入中有专家知识、`output_fname` 指向 CSV/NPY/JSON/TXT 的全部任务，共 35 项。按输入字段筛选，不按 baseline 成败筛选。首轮环境／scorer 资格检查取每个领域前两项：11、12、1、2、21、87、29、34。数值输出不保证任务便宜，是否可执行由预检决定，任何后续排除都记录原因。第 24 题错误材料单独作为审计例子，不混入数值任务成功率。

**四个条件。** 原生 self-debug；原专家知识＋self-debug；由真实文档核验的知识 prose；完全相同核验知识＋执行检查。前两者估计原知识效用，后两者隔离“知识变成检查”的效用。不能用更多正确事实赢过旧文本，再将其称为格式／执行收益。

**检查边界。** 前提必须由任务可见数据或文献支持，例如形状、坐标单位、训练／测试处理边界、排序规则。允许 agent 在前提不成立时调整方法或弃用该先验。不得注入 gold 输出、隐藏评分阈值、参考程序，或悄悄缩小合法方法空间。生成检查的调用与运行成本算入预算。

**评价。** 主端点是官方 verified task-native 成功率；辅助端点是“执行成功但官方失败”的比例、来源支持的前提是否遵守、修复次数和总成本。前提检查通过不是科学任务成功的替代指标。以任务为单位成对比较，同一模型、重复次数、温度、推理／工具总预算；pass@1 与三次尝试取最佳分别报告。若学习 compiler，按来源论文／仓库切分，禁止跨任务污染。

**启动与停止条件。** 完整 verified 包可用且 pilot 的原作者参考程序通过官方评分，才启动付费批量实验。若 native 已饱和、没有执行／语义差距、检查必须靠隐藏答案，或成本抵消收益，则停止该方案。此时保留可复算的知识分析结果，不继续做提示变体来制造正结果。

**执行更新。** SharePoint 的 401 已定位为重定向时未保留匿名会话 cookie，现已通过同一 Session 与 Range 请求取得 pilot 所需的 verified 数据、参考程序和 scorer。参考资格检查后完成 8 条 DeepSeek 轨迹，保留未修改的官方评分，未启动 35 题 campaign。当前限制是任务信息充分性、评分正确性和固定环境适配，详见 [实验与审计报告](sab-verified-pilot-20261013.md)。

论文和作者仓库确认了研究入口，当前已得到原始知识对照、可定位的指标语义缺口与评分审计证据，仍不是已验证的方法贡献。
