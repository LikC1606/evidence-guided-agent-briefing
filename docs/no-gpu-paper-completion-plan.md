# 无 GPU 阶段论文完善工作包

## 目标

无 GPU 阶段的目标不是证明 EGAB 的最终实验效果，而是把论文推进到 **GPU-ready paper package**：

- 论文主张、方法定义、实验协议、表格模板和审稿防守全部固定；
- DeepScientist 三个真实任务族的 direct/proxy/unavailable 边界写清楚；
- 所有 EGAB artifacts、run manifest、valid-run curation 和分析脚本接口准备好；
- GPU 一到即可批量跑 matched warm-start 实验，不再临时改设计。

本文件现在是 **工作包/checklist**，不是实际消耗七个自然日的日程。人工团队可以按一周推进，agent 协助时可以压缩完成；完成状态应按交付物判断，而不是按日期判断。

本计划不使用旧实验结果判断新任务好坏，也不把 proxy track 冒充 direct DeepScientist result。

## 无 GPU 阶段的核心产出

| 产出 | 文件或位置 | 完成标准 |
|---|---|---|
| Paper claim lock | `docs/paper-draft.md` | 主张收敛为 warm-start efficiency 和 auditability，不写 universal endpoint superiority |
| Experiment protocol lock | `docs/experiment-redesign-protocol.md` | arms、metrics、valid-run rules、claim boundary 自洽 |
| DeepScientist task identity lock | `docs/deepscientist-aisb-preflight.md` / `docs/deepscientist-aisb-run-matrix.md` | 三个真实任务族均有 direct/proxy/unavailable 标签 |
| No-GPU artifact package | 每个任务的 task context / evidence / brief / policy | `NO_BRIEF`、`FREE_TEXT_BRIEF`、`VERIFIED_POLICY_BRIEF` 的 artifact 暴露边界可审计 |
| Paper table skeletons | `docs/paper-assets-catalog.md` 和论文草稿 | 所有结果表有列名、指标方向、caption 规则，等待填数 |
| Reviewer defense memo | [reviewer-defense-and-gpu-handoff.md](reviewer-defense-and-gpu-handoff.md) | 能回答 prompt length、retrieval-only、proxy substitution、contamination、mixed endpoint 等质疑，并给出 GPU handoff 清单 |
| Paper story lock | [paper-story-lock.md](paper-story-lock.md) | 1 页故事线、3-4 条 contribution、supported/unsupported claims 固定 |
| Artifact isolation contract | [artifact-isolation-contract.md](artifact-isolation-contract.md) | arm mount matrix、pre-run checks、post-run audit、exclusion rules 固定 |
| DeepScientist task mapping | [deepscientist-task-family-mapping.md](deepscientist-task-family-mapping.md) | direct/proxy/unavailable、proxy caption、table-label rules 固定 |
| Warm-start table templates | [warm-start-table-templates.md](warm-start-table-templates.md) | target lock、main table、mechanism table、paired delta、valid-run curation 固定 |
| Target-lock pre-registration | [target-lock-pre-registration.md](target-lock-pre-registration.md) | frozen target、metric direction、censoring rule 和 `target-metrics` 命令固定 |
| GPU-ready artifact manifests | [gpu-ready-artifact-manifests.md](gpu-ready-artifact-manifests.md) | task context、evidence、brief、policy、arm artifacts、hashes、handoff criteria 固定 |
| No-GPU analysis dry run | [no-gpu-analysis-dry-run.md](no-gpu-analysis-dry-run.md) | mock 输入、curation、endpoint metrics、matched comparison、report 输出接口固定 |
| Reviewer defense and GPU handoff | [reviewer-defense-and-gpu-handoff.md](reviewer-defense-and-gpu-handoff.md) | 审稿质疑矩阵、direct/proxy go/no-go、matched run 顺序和表格填充顺序固定 |
| Paper claim ledger | [paper-claim-ledger.md](paper-claim-ledger.md) | supported、planned、proxy-only、unsupported claim 边界固定 |
| No-GPU substantive progress package | [no-gpu-substantive-progress-package.md](no-gpu-substantive-progress-package.md) | 组会可展示的 tangible progress、proxy smoke、quality rubric 和 blocker 表固定 |
| DeepScientist asset smoke plan | [deepscientist-asset-status-and-smoke-plan.md](deepscientist-asset-status-and-smoke-plan.md) | 当前 local direct/proxy/unavailable 状态、smoke 顺序、预算填表动作固定 |
| GPU run budget sheet | [gpu-run-budget-sheet.md](gpu-run-budget-sheet.md) | minimal/preferred/fallback 运行预算、任务优先级、stop rules 和待填预算表固定 |
| Failure-result writing templates | [failure-result-writing-templates.md](failure-result-writing-templates.md) | verified-policy 输给 free-text、target 未达成、proxy-only、contamination 等坏结果写法预先固定 |

## 论文主张边界

无 GPU 阶段先固定以下主张：

> EGAB operationalizes human/literature insight as an auditable pre-run prior for autonomous research agents. The main empirical question is whether this prior helps a fixed downstream DeepScientist-style system reach the same cold-start target quality in fewer rounds, time, or cost.

可以主张：

- EGAB 是 pre-execution warm-start prior，不是完整 AI scientist；
- EGAB 不修改 downstream agent、evaluator、budget 或 task package；
- EGAB 支持 artifact-isolated prior ablations；
- 主指标是 `rounds_to_target`、`cost_to_target`、`time_to_valid_submission`、`AUC_over_budget`；
- final endpoint 可以作为 secondary metric，但不是唯一主张。

不能主张：

- EGAB 普遍提升所有任务最终分数；
- proxy track 就是 DeepScientist paper task；
- public-dev score 就是 official hidden leaderboard score；
- `VERIFIED_POLICY_BRIEF` 一定优于 `FREE_TEXT_BRIEF`；
- 没有 independent review 时声称 independent human validation。

## 无 GPU 工作包队列

| 工作包 | 重点 | 具体任务 | 交付物 |
|---|---|---|---|
| WP1 | 论文故事线锁定 | 重写 abstract/introduction/contribution 的 claim 边界；统一 warm-start 叙事 | [paper-story-lock.md](paper-story-lock.md)；3-4 条 contribution；unsupported claims 清单 |
| WP2 | Method 完善 | 固定 EGAB 输入输出、artifact contract、三臂暴露规则、contamination 防线 | [artifact-isolation-contract.md](artifact-isolation-contract.md)；Method 小节草稿；artifact isolation 表 |
| WP3 | DeepScientist 任务映射 | 逐项确认 Agent Failure Attribution、LLM Inference Acceleration、AI Text Detection 的 direct/proxy 状态 | [deepscientist-task-family-mapping.md](deepscientist-task-family-mapping.md)；proxy caption 文案 |
| WP4 | 实验协议和表格模板 | 固定 `NO_BRIEF` calibration、baseline@K、三臂 matched comparison 和 valid-run curation | [warm-start-table-templates.md](warm-start-table-templates.md)；experiment setup 小节；main result table skeleton |
| WP5 | EGAB artifact 预生成 | 为每个任务准备 task context、evidence cards、agent brief、policy IR 或 placeholder checklist | [gpu-ready-artifact-manifests.md](gpu-ready-artifact-manifests.md)；每个任务一套 GPU-ready artifact manifest |
| WP6 | 分析脚本接口和 no-GPU dry run | 用 mock run manifest 测试指标计算、caption、plot/table 输出接口 | [no-gpu-analysis-dry-run.md](no-gpu-analysis-dry-run.md)；`rounds_to_target` / `AUC_over_budget` 计算接口说明 |
| WP7 | 审稿防守和 GPU handoff | 写 limitations、threats to validity、reviewer Q&A、GPU 执行清单 | [reviewer-defense-and-gpu-handoff.md](reviewer-defense-and-gpu-handoff.md)；GPU run checklist |

## 高价值无 GPU 补强 TODO

这些 TODO 不产生实验结论，但能显著降低 GPU 上机后的临场决策和审稿风险。

| TODO | 文件 | 为什么有价值 | 完成标准 |
|---|---|---|---|
| DeepScientist 资产状态和 smoke 计划 | [deepscientist-asset-status-and-smoke-plan.md](deepscientist-asset-status-and-smoke-plan.md) | 先确认哪些任务能 direct 跑、哪些只能 proxy、哪些必须留空，避免临时改名 | 三个真实任务族和 T3 proxy 都有 local status、smoke surface、launch status |
| GPU 运行预算表 | [gpu-run-budget-sheet.md](gpu-run-budget-sheet.md) | 明确 minimal / preferred / fallback 运行规模，避免看见早期结果后再挑 repeats 或任务 | 三个真实任务族都有 run block、优先级、stop rules 和待填预算列 |
| 失败结果写作模板 | [failure-result-writing-templates.md](failure-result-writing-templates.md) | 预先规定坏结果也怎么写，避免被审稿人认为事后改口径 | mixed endpoint、target censored、proxy-only、artifact contamination、search-only 胜出等情形都有 safe wording |
| Claim ledger 对照 | [paper-claim-ledger.md](paper-claim-ledger.md) | 每个结果句都能落到 supported / planned / proxy-only / unsupported | GPU 前不升级 planned claim |
| Reviewer handoff 对照 | [reviewer-defense-and-gpu-handoff.md](reviewer-defense-and-gpu-handoff.md) | 将预算、坏结果和 valid-run curation 连起来 | GPU operator 不需要现场决定 claim scope |

## WP1：论文故事线

需要把论文压成一个稳定问题：

> 如果 autonomous research agent 是预算受限的顺序搜索，那么 pre-run insight prior 能否作为受控变量被构造、审计和消融？

当日要完成：

| 模块 | 要写清楚 |
|---|---|
| Problem | 当前 AI scientist 系统通常把 human/literature insight 藏在 prompt、memory 或系统设计里，没有作为独立变量评测 |
| Method | EGAB 把 insight prior 编译成 `agent_brief.md` 和 `policy_ir.json` |
| Evaluation | 比较 fixed downstream agent 在相同任务和预算下达到 cold-start target 的速度 |
| Claim | 证明 warm-start efficiency 和 auditability，而不是证明 universal final-score dominance |

## WP2：Method 和 Artifact Contract

无 GPU 时最重要的是把 artifact contract 写硬：

| Arm | 可见 artifact | 不可见 artifact | 审稿意义 |
|---|---|---|---|
| `NO_BRIEF` | task package、默认 instructions | EGAB memo、evidence summary、`agent_brief.md`、`policy_ir.json` | cold-start control |
| `FREE_TEXT_BRIEF` | natural-language brief | structured `policy_ir.json` | 判断是否只是多给文本 |
| `VERIFIED_POLICY_BRIEF` | `agent_brief.md`、`policy_ir.json`、manifest | baseline trajectory、事后 debug log | 主 treatment |
| `SEARCH_ONLY` | retrieved evidence summary | reviewed memo、structured policy | 判断 retrieval-only 效应 |
| `IRRELEVANT_BRIEF` | 长度相近但任务无关 brief | task-specific evidence | 判断 prompt-length/context confound |

Method 里必须说明：EGAB treatment 不能读取 `NO_BRIEF` 的运行轨迹，否则就不是 warm start，而是 post-run feedback。

## WP3：DeepScientist Task Mapping

论文正文使用真实任务族名称：

| Paper-facing task family | 无 GPU 阶段要确认 | 写作规则 |
|---|---|---|
| Agent Failure Attribution | 是否有 direct package；若无，哪些 reasoning/engineering proxy 可用 | proxy 只能写成 partial proxy |
| LLM Inference Acceleration | 是否有 direct package 或等价 acceleration proxy | 没有资产就留空，不用本地 ID 硬替 |
| AI Text Detection | 是否有 direct package 或 detector-design proxy | 不能把无关 public track 改名 |

`B4`、`B6`、`B8`、`T1`、`T3` 只能写成 internal asset ID、catalog ID 或 public-main proxy。论文表头不能用这些名字代替 DeepScientist 任务族。

## WP4：实验协议和结果表模板

先写好 GPU 后要填的主表。

### Main warm-start table

| Task family | Asset label | Arm | Repeats | Target rule | rounds_to_target | cost_to_target | time_to_valid_submission | AUC_over_budget | Valid-run rate |
|---|---|---|---:|---|---:|---:|---:|---:|---:|
| Agent Failure Attribution | direct/proxy | `NO_BRIEF` | | baseline@K | | | | | |
| Agent Failure Attribution | direct/proxy | `FREE_TEXT_BRIEF` | | same target | | | | | |
| Agent Failure Attribution | direct/proxy | `VERIFIED_POLICY_BRIEF` | | same target | | | | | |
| LLM Inference Acceleration | direct/proxy | `NO_BRIEF` | | baseline@K | | | | | |
| AI Text Detection | direct/proxy | `NO_BRIEF` | | baseline@K | | | | | |

### Mechanism table

| Task family | Arm | brief_read_rate | evidence_use_rate | route_adoption_rate | invalid_proposal_rate | evaluator_pass_rate | contamination_check |
|---|---|---:|---:|---:|---:|---:|---|
| | | | | | | | |

### Valid-run curation table

| Run ID | Task | Arm | Repeat | Included? | Exclusion reason | Artifact hash | Notes |
|---|---|---|---:|---|---|---|---|
| | | | | | | | |

## WP5：EGAB Artifact 预生成

每个任务都准备一套 GPU-ready artifact bundle：

| 文件 | 作用 | 检查标准 |
|---|---|---|
| `task_context.md` | 任务目标、metric、allowed edit surface、budget | 不含 hidden answer 或 baseline trajectory |
| `evidence_registry.json` | 文献、文档、repo、任务公开信息的 evidence cards | 每条 evidence 有 source、summary、claim boundary |
| `agent_brief.md` | 给下游 agent 的自然语言 brief | 包含路线、风险、avoid list、pivot rule |
| `policy_ir.json` | 结构化策略和检查项 | 字段可解析，能生成 audit checklist |
| `arm_manifest.json` | 每个 arm 能看到什么 | hash 稳定，控制臂没有 treatment artifact |

无 GPU 阶段可以完成 retrieval、review、brief/policy 编译和 artifact hash。GPU 阶段只负责执行。

## WP6：分析接口和 Dry Run

即使没有真实分数，也要先定义分析输入输出。

最小 run manifest schema：

| 字段 | 含义 |
|---|---|
| `run_id` | 唯一运行 ID |
| `task_family` | 三个真实任务族之一，或明确 proxy |
| `asset_label` | direct / public-main proxy / internal pilot |
| `arm` | `NO_BRIEF` / `FREE_TEXT_BRIEF` / `VERIFIED_POLICY_BRIEF` / diagnostic arm |
| `repeat` | matched repeat ID |
| `budget_rounds` | 最大 round |
| `target_rule` | baseline@K 或 benchmark threshold |
| `artifact_bundle_hash` | arm artifact hash |
| `status` | complete / failed / excluded / smoke |
| `score_by_round` | 每轮 endpoint 或 proxy metric |
| `valid_submission_by_round` | 每轮是否产生 valid submission |

无 GPU dry run 使用 mock `score_by_round`，验证表格、caption 和 metric direction 不会出错。

## WP7：Reviewer Defense 和 GPU Handoff

提前写好审稿人可能问的问题。

| 质疑 | 防守方式 |
|---|---|
| 只是 prompt 更长吗？ | `IRRELEVANT_BRIEF` 和 `FREE_TEXT_BRIEF` 区分长度、文本和结构 |
| 只是 retrieval 有用吗？ | `SEARCH_ONLY` 与 `VERIFIED_POLICY_BRIEF` 分开 |
| EGAB 用了 baseline 结果吗？ | artifact manifest 和 read-order audit 证明 treatment 只用 pre-run artifact |
| proxy 能代表 DeepScientist 吗？ | direct/proxy/unavailable 分开写，proxy 不冒充 official task |
| final endpoint 没提升怎么办？ | 主 claim 是 warm-start efficiency；endpoint mixed 可以作为边界结果 |
| 为什么三个任务不平均？ | 三个 DeepScientist task family 测不同能力，side-by-side 报告 |

GPU handoff 要包含：

- 每个 task 的 artifact bundle 路径；
- 每个 arm 的启动命令模板；
- matched repeat ID 和 seed 规则；
- run manifest 写入位置；
- valid-run inclusion/exclusion 规则；
- 结果表填充脚本或手工填表说明。

## 无 GPU 阶段不做的事

- 不因为没有 GPU 就把旧结果强行包装成新主结果；
- 不把 `T1`、`T3` 或 `B4/B6/B8` 写成 DeepScientist paper task；
- 不根据预期效果提前挑 positive/negative task；
- 不在 paper 里承诺 hidden leaderboard 或 official replay；
- 不把 final endpoint 作为唯一成功标准。

## 完成标准

无 GPU 阶段完成时，论文应达到以下状态：

| 模块 | 标准 |
|---|---|
| Introduction | 问题、gap、contribution 清晰，claim 不过度 |
| Related Work | 能解释 EGAB 和 AI scientist、literature agent、warm-start BO 的区别 |
| Method | artifact contract、policy IR、arm isolation 可复现 |
| Experiments | 三个 DeepScientist task family、三臂、指标、valid-run rules 固定 |
| Results | 表格和图 caption 准备好，等待 GPU 数字 |
| Discussion | mixed result、proxy boundary、task-dependence 都有解释 |
| Appendix | run manifest、artifact audit、valid-run curation 模板齐全 |

这份计划的核心判断是：无 GPU 时先把论文变成一个严格的实验容器。GPU 只负责产生数字，不负责现场决定论文到底要证明什么。
