# EGAB + DeepScientist GPU-Ready 工作包计划

## 目标

本周目标是把 EGAB 与 DeepScientist 的实验主线改成真实任务名称和 warm-start 评价口径。

DeepScientist 论文主线不再写成 `B4/B6/B8`。论文叙事中使用三个真实任务族：

| DeepScientist 任务族 | 代表任务/评价面 | EGAB 评价重点 |
|---|---|---|
| Agent Failure Attribution | Who&When-style failure attribution | reasoning / attribution warm-start |
| LLM Inference Acceleration | MBPP-style throughput and latency-performance | optimization warm-start |
| AI Text Detection | RAID-style AI-text detection | detector-design warm-start |

如果本地只能运行 AISB/NLPCC public-main tracks 或 catalog IDs，必须把它们标成 proxy / asset IDs，不能冒充 DeepScientist 论文任务。

如果暂时没有 GPU，本周按 [no-gpu-paper-completion-plan.md](no-gpu-paper-completion-plan.md) 推进论文、artifact、protocol、table skeleton 和 reviewer defense，等 GPU 可用后再执行本计划中的 matched runs。

本文件保留原来的“一周”粒度作为人工执行估算，但 paper-facing 语义应理解为 **GPU-ready work packages**，不是已经或必须按七个自然日执行的时间线。

DeepScientist direct/proxy/unavailable 状态和 caption 文案以 [deepscientist-task-family-mapping.md](deepscientist-task-family-mapping.md) 为准。

Warm-start target、主结果表、机制表和 valid-run curation 表以 [warm-start-table-templates.md](warm-start-table-templates.md) 为准。

GPU-ready task context、evidence registry、brief、policy IR、arm artifacts 和 artifact bundle manifest 以 [gpu-ready-artifact-manifests.md](gpu-ready-artifact-manifests.md) 为准。

No-GPU mock analysis、curation、endpoint metrics 和 matched comparison 接口以 [no-gpu-analysis-dry-run.md](no-gpu-analysis-dry-run.md) 为准。

Reviewer defense、direct/proxy go/no-go、GPU launch order 和 post-run table filling 以 [reviewer-defense-and-gpu-handoff.md](reviewer-defense-and-gpu-handoff.md) 为准。

Frozen target 预注册以 [target-lock-pre-registration.md](target-lock-pre-registration.md) 为准；paper claim 能否写进正文以 [paper-claim-ledger.md](paper-claim-ledger.md) 为准。

当前本地资产状态和 smoke-run 填表动作以 [deepscientist-asset-status-and-smoke-plan.md](deepscientist-asset-status-and-smoke-plan.md) 为准。

GPU 运行规模、优先级、stop rules 以 [gpu-run-budget-sheet.md](gpu-run-budget-sheet.md) 为准；坏结果、mixed endpoint、proxy-only、contamination 等写法以 [failure-result-writing-templates.md](failure-result-writing-templates.md) 为准。

## 实验协议

本周不使用旧实验结果判断任务好坏。所有主结果按新的 warm-start 协议重跑。

每个任务先跑 `NO_BRIEF` cold-start calibration，用预先固定的 `baseline@K` 或 benchmark-defined threshold 定义目标质量。EGAB treatment 不能读取 baseline trajectory、debug log 或事后结果；它只能读取预执行阶段生成的 `agent_brief.md` 和对应策略 artifact。主比较是达到同一目标所需的 round、wall-clock time 和 cost，而不是只比较最终 endpoint。

主臂为：

| Arm | 含义 | 用途 |
|---|---|---|
| `NO_BRIEF` | 原版 DeepScientist-style cold start | 设定 baseline@K 和 matched control |
| `FREE_TEXT_BRIEF` | 只给自然语言 brief | 区分 EGAB 是否只是多给文本 |
| `VERIFIED_POLICY_BRIEF` | 给 `agent_brief.md` 和 `policy_ir.json` | 主 treatment |

至少一个便宜任务增加 `SEARCH_ONLY` 和 `IRRELEVANT_BRIEF`，用于回应审稿人关于检索量、提示长度和污染的质疑。

## 总体优先级

| 优先级 | 任务 | 原因 | 最小完成标准 |
|---:|---|---|---|
| P0 | 确认三个 DeepScientist 真实任务族的可运行资产或 proxy 路径 | 决定论文能否写 direct DeepScientist-style evidence | 明确 direct / proxy / unavailable 标签 |
| P0 | Agent Failure Attribution warm-start | 真实 DeepScientist 任务族之一，测试 reasoning / attribution prior | 3 arms x 至少 3 repeats；记录 rounds-to-target |
| P0 | LLM Inference Acceleration warm-start | 真实 DeepScientist 任务族之一，测试 optimization prior | 3 arms x 至少 3 repeats；记录 cost-to-target |
| P0 | AI Text Detection warm-start | 真实 DeepScientist 任务族之一，测试 detector-route prior | 3 arms x 至少 3 repeats；记录 AUC-over-budget |
| P1 | Decomposition arms | 防止审稿人说只是多文本或检索本身 | 至少一个便宜任务跑 `SEARCH_ONLY` 和 `IRRELEVANT_BRIEF` |
| P1 | Trace / artifact audit | 支撑 EGAB 不是普通 prompt | brief-read、policy-read、valid-submission、contamination |
| P2 | 论文实验章节更新 | 把实验、指标和 claim 对齐 | Method、Experiments、Claim Boundary 自洽 |

## GPU-Ready 工作包队列

| 工作包 | 第一阶段 | 第二阶段 | 第三阶段 | 交付物 |
|---|---|---|---|---|
| WP1 | 清点 DeepScientist 真实任务族资产：Agent Failure Attribution、LLM Inference Acceleration、AI Text Detection | 建立 direct/proxy 映射表；把 `B4/B6/B8` 降级为内部 catalog/asset IDs | 冻结 warm-start target 定义：baseline@K、rounds-to-target、AUC-over-budget | 真实任务名映射表；warm-start protocol |
| WP2 | 跑 Agent Failure Attribution 的 `NO_BRIEF` calibration | 跑 `FREE_TEXT_BRIEF` 和 `VERIFIED_POLICY_BRIEF` repeat 1-3；检查 read order 与 artifact isolation | 计算 rounds-to-baseline@K、time-to-target 和 invalid-output rate | attribution warm-start 初表 |
| WP3 | 跑 LLM Inference Acceleration 的 `NO_BRIEF` calibration | 跑 `FREE_TEXT_BRIEF` 和 `VERIFIED_POLICY_BRIEF` repeat 1-3；记录 throughput、latency、valid proposal | 汇总 cost-to-target 和 AUC-over-budget | acceleration warm-start 初表 |
| WP4 | 跑 AI Text Detection 的 `NO_BRIEF` calibration | 跑 `FREE_TEXT_BRIEF` 和 `VERIFIED_POLICY_BRIEF` repeat 1-3；记录 detector validity、AUROC/latency | 汇总 rounds-to-target、valid submission、route adoption | detection warm-start 初表 |
| WP5 | 选择一个最便宜的任务跑 `SEARCH_ONLY` / `IRRELEVANT_BRIEF` | 对比 no/search/free-text/verified/irrelevant | 写 decomposition interpretation | decomposition 表和污染检查表 |
| WP6 | 接一个外部补强 benchmark：MLGym 或 MLAgentBench | 跑 smoke + 1 个小规模三臂 warm-start | 确认是否进入主文或 appendix | external benchmark 可行性表 |
| WP7 | 统一整理 endpoint、warm-start、process、valid-run curation | 更新 `paper-draft.md` 的 Experiments / Results / Limitations | 列出后续补 repeats 和 hidden/direct 资产缺口 | paper-facing experiment narrative |

## 每天固定检查项

| 检查项 | 标准 |
|---|---|
| Task identity | 论文正文必须使用真实任务名；`B4/B6/B8` 只能作为内部 catalog/asset ID |
| Artifact isolation | `NO_BRIEF` 不得读取 EGAB artifact；free-text 不得读取 `policy_ir.json`；verified-policy 必须读取 `agent_brief.md` 和 `policy_ir.json` |
| Warm-start target | target 必须来自预先定义的 `NO_BRIEF` baseline@K 或 benchmark-defined threshold，不能看完 EGAB 结果后挑 |
| Budget matching | 同一 task/repeat 内三臂使用相同预算、模型/backend、evaluator |
| Run manifest | 每个 run 保存 run id、task family、asset ID/proxy label、arm、repeat、budget、artifact hash、status |
| Valid-run curation | debug/smoke/API failure/污染/不完整 run 不能进主表 |
| Claim boundary | direct DeepScientist task、public proxy、AISB/NLPCC track、internal pilot 必须分开写 |

## 论文写作同步任务

| 部分 | 本周要写清楚的内容 |
|---|---|
| Method | EGAB 是 DeepScientist-style 系统的 pre-execution warm-start prior，不修改 downstream agent |
| Experiments | Agent Failure Attribution、LLM Inference Acceleration、AI Text Detection 是 DeepScientist 真实任务族 |
| Results | 按真实任务族分开汇报，不用 `B4/B6/B8` 做正文标题 |
| Discussion | 解释 warm-start gain、mixed final endpoint、proxy 边界和任务适用范围 |
| Limitations | proxy 资产、public-dev、样本数、proxy review 非独立 human validation |

## 本周最小可接受成果

| 类别 | 最小成果 |
|---|---|
| DeepScientist | 三个真实任务族都完成 direct/proxy/unavailable 判定；至少一个任务完成 3 arms x 3 repeats |
| Warm-start 证据 | rounds-to-target、AUC-over-budget、cost-to-target 至少各一份 |
| 诊断证据 | 至少一个任务有 `SEARCH_ONLY` / `IRRELEVANT_BRIEF` 分解 |
| 论文 | `paper-draft.md` 不再把 `B4/B6/B8` 当作 DeepScientist 论文任务名 |
| 风险记录 | 明确写出哪些结果是 direct，哪些是 proxy，哪些只是 process-only |

## 如果时间不够的降级方案

| 情况 | 降级策略 |
|---|---|
| 三个真实任务族资产拿不到 | 只报告 proxy feasibility，不冒充 direct DeepScientist result |
| 只能跑一个任务族 | 优先选最能产生 warm-start curve 的任务族，而不是只看 final endpoint |
| 算力不足 | 保留 3 arms x 3 repeats；诊断臂只跑一个便宜任务 |
| endpoint 无提升 | 保留结果，改成 sample-efficiency / process-control / auditability claim |
| verified-policy 不如 free-text | 不硬 claim endpoint superiority，分析 route availability、policy brittleness 和适用范围 |

具体降级时先查 [gpu-run-budget-sheet.md](gpu-run-budget-sheet.md) 的 minimal/preferred/fallback 运行块，再用 [failure-result-writing-templates.md](failure-result-writing-templates.md) 选择对应论文写法。
