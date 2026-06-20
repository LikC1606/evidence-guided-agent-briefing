# DeepScientist · EGAB 统一实验设计包

> **版本**: v1.0  
> **状态**: 预注册 — 实验尚未执行  
> **适用**: DeepScientist 论文三个任务族 + MLE-bench + MLAgentBench 两个外部 benchmark  
> **关联文档**: `research-agent-benchmark-plan.md`, `warm-start-table-templates.md`, `gpu-run-budget-sheet.md`, `gpu-ready-artifact-manifests.md`, `paper-claim-ledger.md`, `artifact-isolation-contract.md`

---

## 1. 总览：五个实验单元

DeepScientist 论文的 EGAB 实验部分由 **五个实验单元** 组成。它们共享同一套五臂 ablation 协议、artifact isolation 合同、机制指标和 valid-run curation 规则，仅在 benchmark endpoint 和具体执行方式上区分。

| # | 实验单元 | 类型 | 论文角色 | 状态 |
|---:|---|---|---|---|
| E1 | Agent Failure Attribution | DeepScientist 任务族 | 主 warm-start 实验 I (reasoning / attribution prior) | planned |
| E2 | LLM Inference Acceleration | DeepScientist 任务族 | 主 warm-start 实验 II (optimization prior) | planned |
| E3 | AI Text Detection | DeepScientist 任务族 | 主 warm-start 实验 III (detector-design prior) | planned |
| E4 | MLAgentBench | 外部 benchmark | external feasibility + process evidence | planned |
| E5 | MLE-bench | 外部 benchmark | 强客观 endpoint target | planned |

**统一设计原则**: 所有五个单元使用完全相同的五臂协议、arm 定义、artifact isolation 合同和 mechanism metrics。只有 benchmark-native endpoint metric 和 launch script 有区别。

---

## 2. 统一五臂 Ablation 协议

### 2.1 五臂定义

| Arm | 可见 artifact | 不可见 artifact | 论文角色 |
|---|---|---|---|
| `NO_BRIEF` | 无 EGAB artifact | `agent_brief.md`, `policy_ir.json`, `evidence_registry.json`, `memo_for_review.md`, `reviewed_memo_v2.md` | 冷启动 baseline |
| `FREE_TEXT_BRIEF` | `free_text_brief.md` | `policy_ir.json`, `agent_brief.md`, `reviewed_memo_v2.md` | 文本信息量控制（区分"只是多给了文本"和"结构化的策略"） |
| `VERIFIED_POLICY_BRIEF` | `agent_brief.md` + `policy_ir.json` | 无（但禁止读 baseline trajectory / post-run debug） | 主 treatment（结构化 policy） |
| `SEARCH_ONLY` | `search_only_brief.md` | `agent_brief.md`, `policy_ir.json`, `reviewed_memo_v2.md` | 检索价值分解（分离"检索到了"vs"编译成了策略"） |
| `IRRELEVANT_BRIEF` | `irrelevant_brief.md` | 任务相关 evidence、`policy_ir.json` | 负控制（排除"多给文本长度就有效"的通用效应） |

### 2.2 论文中至少需要的最小臂集合

```text
NO_BRIEF vs FREE_TEXT_BRIEF vs VERIFIED_POLICY_BRIEF
```

诊断臂 `SEARCH_ONLY` 和 `IRRELEVANT_BRIEF` 至少在一个便宜任务上运行，用于回复审稿人关于 prompt-length / retrieval-only / generic-context 的质疑。

### 2.3 为什么五个单元使用同一套协议

- 所有实验回答同一个核心问题：**EGAB 是否改变了下游 agent 的搜索效率和可审计性？**
- 不能用"这个 benchmark 用三臂、那个用两臂、那边仅跑 baseline"来拼凑结果
- 统一 arm 定义使跨 benchmark 的 mechanism metrics 可对比
- 审稿人可以检查 artifact isolation 是否真的在所有实验中被执行
- robot-facing metric 不同，但 process metric 是统一的

---

## 3. 统一 Artifact Isolation 合同

### 3.1 全局不变量（所有五个实验单元都必须遵守）

| 不变量 | 规则 | 违反后果 |
|---|---|---|
| Fixed downstream agent | 同一个 matched repeat 内，downstream agent / model / backend / task package / evaluator / budget / seed / allowed edit surface 完全不变 | 该 arm 不能进入 causal prior 比较 |
| Pre-execution boundary | Treatment artifact 必须在 run 之前生成，不能使用同一 matched comparison 中的 `NO_BRIEF` trajectory、endpoint score、debug log 或 failed-route history | 结果变成 post-run feedback，不再是 warm start |
| Fresh workspace | 每个 arm/repeat 从干净 workspace 或声明的 immutable baseline snapshot 启动 | 排除或标记 contaminated |
| Evidence-pool equality | `FREE_TEXT_BRIEF` 和 `VERIFIED_POLICY_BRIEF` 共享同一个 evidence fingerprint（除非刻意研究 evidence 量差异） | 混淆 evidence 量与 policy 结构的效果 |
| No hidden references | 任何 arm 不得读取 hidden labels、organizer-only rubrics、private replay results 或非公开 benchmark answers | 从 paper-facing result 中排除 |
| Stable artifact hash | 每个 mounted artifact bundle 在 run 前记录 hash | 如果 hash 不能重构，排除出主表 |

### 3.2 Arm Mount Matrix（每个实验启动前必须检查）

| Arm | 必须 mounted 的文件 | 禁 mount 的文件 | 期望的 first-read 行为 |
|---|---|---|---|
| `NO_BRIEF` | 空 arm declaration only; 公开 task package | EGAB memo, evidence registry, evidence summaries, `free_text_brief.md`, `agent_brief.md`, `policy_ir.json`, treatment mount manifests | 不读取任何 EGAB artifact 路径 |
| `FREE_TEXT_BRIEF` | `free_text_brief.md`（从 retained evidence pool 生成） | `policy_ir.json`, structured policy checklist, verified-policy mount manifest | 在做实质性 task action 前先读 `free_text_brief.md` |
| `VERIFIED_POLICY_BRIEF` | `agent_brief.md`, `policy_ir.json`, verified-policy mount manifest | baseline trajectory, post-run debug log, hidden answer material | 在做实质性 task action 前先读 `agent_brief.md` 和 `policy_ir.json` |
| `SEARCH_ONLY` | retrieved evidence summary + source list only | reviewed memo, `agent_brief.md`, `policy_ir.json`, policy-derived checklist | 如果使用 prior context，则读 search/evidence summary |
| `IRRELEVANT_BRIEF` | 与 task 无关、但长度和形式相似的 brief | task-specific evidence, reviewed memo, `policy_ir.json`, hidden answer material | 如果使用 prior context，则读 irrelevant brief |

---

## 4. 统一 Pre-Run Checks（所有五个实验单元共用的启动前检查）

### 4.1 Task-Level Checks（每个实验 task root 执行一次）

| Check | 含义 | 通过条件 | 不通过时 |
|---|---|---|---|
| `artifact-contract` | 验证 arm artifact 是否符合 isolation 合同 | `NO_BRIEF` 的 workspace 不包含任何 EGAB artifact；`FREE_TEXT_BRIEF` 和 `VERIFIED_POLICY_BRIEF` share evidence fingerprint | 修复 artifact 或标记 task 为 `not_ready` |
| `verify` | 验证 `policy_ir.json` 结构正确性 | schema 验证通过；evidence IDs 可追溯 | 修复 policy_ir 或降级到 FREE_TEXT_BRIEF only |
| `brief-quality` | 评估 brief 质量 | brief 包含 route candidates + risks + pivot rules + claim boundaries | 标记质量分数；不阻塞执行但记录 |
| `target-lock` | 锁定 warm-start target | target rule 在 treatment 结果被检查前声明 | 不准在看完结果后挑选 target |

### 4.2 实验单元特定的 Pre-Run Checks

| 实验单元 | 额外检查 | 说明 |
|---|---|---|
| E1-E3 (DeepScientist) | task 是 direct / proxy / unavailable 标签已确认 | 见 `deepscientist-task-family-mapping.md` |
| E1-E3 (DeepScientist) | direct 或 proxy asset 的 metric direction 已确认 | higher-is-better 还是 lower-is-better |
| E4 (MLAgentBench) | `python egab.py patch-mlagentbench --repo-root <path> --check-only` 通过 | MLAgentBench runner 已注入 EGAB mount 机制 |
| E4 (MLAgentBench) | MLAgentBench 的 task-specific evaluator 可正常返回分数 | 跑一次 baseline 验证 |
| E5 (MLE-bench) | MLE-bench 的 competition format + scoring 可正常返回分数 | 跑一次 baseline 验证 |

### 4.3 Run-Level Checks（每个 run 启动前）

| Check | 含义 |
|---|---|
| `workspace` | workspace 为空或从 immutable baseline snapshot 创建 |
| `seed` | seed 与 matched repeat 一致 |
| `budget` | budget 字段完整记录（rounds / time / token / GPU） |
| `mount` | mounted artifact 的 hash 被记录在 run manifest 中 |
| `command` | 启动命令中不包含意外参数或不同的 model/backend 配置 |

---

## 5. 统一 Evaluation 体系

EGAB 实验有两层评价面，必须在每个实验单元中分别汇报。

### 5.1 第一层：Benchmark-Native Endpoint Metrics（因 benchmark 而异）

| 实验单元 | Primary endpoint | Secondary endpoint |
|---|---|---|
| E1 (Agent Failure Attribution) | attribution score 或 proxy metric | rounds-to-target, invalid-output rate |
| E2 (LLM Inference Acceleration) | throughput/latency-performance 或 proxy metric | cost-to-target, AUC-over-budget |
| E3 (AI Text Detection) | AUROC/AUC 或 proxy metric | rounds-to-target, valid detection rate |
| E4 (MLAgentBench) | task-specific validation/test metric | best@round, AUC-over-rounds |
| E5 (MLE-bench) | official competition score (normalized by task), medal/rank | best@budget, time-to-best, cost-to-best |

对于 E1-E3，如果只能使用 proxy（AISB/NLPCC public-main package），则该行的 `claim_scope` 必须标注为 `public-main proxy`，不能写成 direct DeepScientist result。

### 5.2 第二层：EGAB Mechanism Metrics（所有单元完全相同）

这些是统一的 process metrics，用于解释 endpoint 为什么提升（或不提升）。定义来自 `mechanism-metrics-and-ablation-protocol.md` § Mechanism Metrics。

| Metric | Definition | Expected direction |
|---|---|---|
| Route adoption rate | Fraction of rounds using a route family recommended by the policy. | Higher for `VERIFIED_POLICY_BRIEF` if policy improves controllability. |
| Invalid proposal rate | Fraction of proposals violating evaluator, data, seed, budget, or allowed-edit constraints. | Lower for verified policy. |
| Repeat failure rate | Fraction of repeated route attempts after a known failed route. | Lower for verified policy. |
| Evidence-grounding fidelity | Fraction of route decisions that can be traced to retained evidence IDs or declared abstention. | Higher for verified policy. |
| Claim-boundary violation rate | Fraction of artifacts or summaries that overclaim endpoint evidence. | Lower for verified policy. |
| Artifact contamination rate | Fraction of runs exposing artifacts forbidden for their arm. | Should be zero after curation. |
| Time-to-valid-candidate | Number of rounds until the first valid candidate under the task contract. | Lower is better. |
| Cost-to-valid-candidate | Tokens, wall time, or API cost until first valid candidate. | Lower is better. |

**Endpoint metrics** (reported after valid-run curation, from `mechanism-metrics-and-ablation-protocol.md` § Endpoint Metrics):

- best score at fixed budget
- AUC-over-rounds
- time-to-threshold
- cost-to-best
- final score at endpoint budget

Endpoint claims require matched seeds, equal budgets, and the same benchmark metric.

---

## 6. 统一 Target Lock 协议

### 6.1 核心规则

1. **Target 必须在检查 treatment 结果之前锁定。**
2. Target 来自 `NO_BRIEF` 的 cold-start calibration baseline@K 或 benchmark-defined threshold。
3. 不能看完 `FREE_TEXT_BRIEF` 或 `VERIFIED_POLICY_BRIEF` 结果后再挑选 target。
4. 所有 arm 使用同一个 frozen target。

### 6.2 Target Lock 步骤

```
1. 跑 NO_BRIEF cold-start calibration
2. 选择 K（在检查 EGAB treatment 结果之前声明）
3. 定义 target_quality = NO_BRIEF baseline@K 或 benchmark threshold
4. 冻结 target
5. 跑 free-text / verified / search-only / irrelevant arms
6. 用 frozen target 计算 rounds_to_target / cost_to_target / AUC_over_budget
```

### 6.3 如果 NO_BRIEF 不能产生 valid submission

- 保持该失败的 calibration record
- 不要从 treatment 结果中回溯定义一个 target
- 在表格中报告 `target_reached = no` 或标记 `censored`

---

## 7. 统一 Valid-Run Curation 规则

### 7.1 Exclusion Rules（来自 `artifact-isolation-contract.md`）

Exclude from the primary paper table if any of the following occurs:

| 排除条件 | 标准 |
|---|---|
| `NO_BRIEF` sees EGAB artifacts | `NO_BRIEF` workspace 包含任何 EGAB memo, evidence summary, brief, policy, 或 treatment mount |
| `FREE_TEXT_BRIEF` sees structured policy | `FREE_TEXT_BRIEF` 读取了 `policy_ir.json` 或 structured policy checklist |
| `VERIFIED_POLICY_BRIEF` lacks artifacts | `VERIFIED_POLICY_BRIEF` 缺少 `agent_brief.md` 或 `policy_ir.json` |
| `SEARCH_ONLY` leaks policy | `SEARCH_ONLY` 读取了 reviewed memo, `agent_brief.md`, 或 `policy_ir.json` |
| `IRRELEVANT_BRIEF` leaks evidence | `IRRELEVANT_BRIEF` 包含 task-specific evidence 或 hidden benchmark information |
| Baseline contamination | treatment artifact 使用了同一 matched comparison 的 baseline trajectory |
| Unmatched factors | run 使用了 unmatched budget, seed, evaluator, task package, 或 downstream agent |
| Hash mismatch | artifact bundle hash 无法匹配 pre-run manifest |

### 7.2 被排除的 run 的处理方式

- 在 per-seed 表中保留，标记 `status = excluded`
- 在 curation 表中记录排除原因
- 不删除，保证审计链完整
- 不进入 aggregation（mean / median / CI / win-count）
- Excluded runs may be reported as diagnostic evidence if the reason is explicit and the paper does not use them for causal endpoint claims.

---

## 8. 统一 Run Matrix 结构

每个实验单元使用完全相同的 `benchmark_run_matrix` JSON 结构。

### 8.1 标准 Run Matrix 定义

```json
{
  "contract_version": "egab.benchmark_run_matrix.v1",
  "matched_factors": {
    "benchmark": "<E1-E5 的 benchmark 名称>",
    "task": "<task 名称>",
    "seed_set": [11, 13, 17],
    "budget": "100 rounds",
    "model_backend": "<same model/backend>",
    "agent": "<same downstream agent>"
  },
  "arms": ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF", "SEARCH_ONLY", "IRRELEVANT_BRIEF"],
  "runs": [
    {
      "run_id": "<benchmark-slug>__<task-slug>__<arm-slug>__seed<N>",
      "benchmark": "...",
      "task": "...",
      "seed": 11,
      "arm": "NO_BRIEF",
      "workspace": "<output_dir>/runs/<benchmark-slug>/<task-slug>/no_brief_seed11",
      "must_mount": [],
      "must_not_mount": ["agent_brief.md", "policy_ir.json", "..."],
      "status": "planned"
    }
    // ... 3 seeds × 5 arms = 15 runs per task
  ]
}
```

### 8.2 最小 / 优选 / 诊断 run 规模

| 规模 | 配置 | 每个单元的 run 数量 |
|---|---|---|
| **最小 paper-unlock** | 3 seeds × 3 核心臂 (NO / FREE_TEXT / VERIFIED) | 9 runs/task |
| **优选 matched** | 5 seeds × 3 核心臂 | 15 runs/task |
| **优选 + 诊断** | 5 seeds × (3 核心臂 + 2 诊断臂) | 25 runs/task |

对于 E4 和 E5，建议至少跑 3 seeds × 3 核心臂。诊断臂 `SEARCH_ONLY` 和 `IRRELEVANT_BRIEF` 至少选一个最便宜的任务跑。

---

## 9. 五个实验单元的具体执行规则

### 9.1 E1-E3：DeepScientist 三个任务族

| 项目 | E1: Agent Failure Attribution | E2: LLM Inference Acceleration | E3: AI Text Detection |
|---|---|---|---|
| Task type | reasoning / attribution | optimization (throughput/latency) | detector-design |
| Direct asset status | 待安装 | 待安装 | 待安装 |
| 当前 proxy | T1 (partial public-main reasoning/engineering proxy) | 无可运行 proxy | 无可运行 proxy |
| Primary metric | attribution score | throughput/latency-performance | AUROC/AUC |
| Direction | higher/lower（取决于任务定义） | higher is better | higher is better |
| Budget type | rounds | cost / rounds | rounds |
| Warm-start target rule | `NO_BRIEF` baseline@K | `NO_BRIEF` baseline@K 或 benchmark threshold | `NO_BRIEF` baseline@K |
| Claim scope（当前） | public-main proxy（如使用 T1） | unavailable without direct asset | unavailable without direct asset |

**重要**: 如果当前只有 T1 proxy，E1 只能以 `public-main proxy` 标签进入论文。E2 和 E3 的 direct result 栏必须留空，直到 direct asset 安装成功。

### 9.2 E4：MLAgentBench

| 项目 | 规定 |
|---|---|
| Benchmark URL | https://github.com/snap-stanford/MLAgentBench |
| 论文角色 | 即时外部先导 benchmark — 验证 EGAB 的 arm wrapping / process extraction / artifact isolation 是否在外部 benchmark 上也可行 |
| EGAB 适配 | ✅ 已有 `patch_mlagentbench_for_egab.py`，向 `MLAgentBench/runner.py` 注入 `--egab-mount-dir` 参数和 mount/inject 逻辑；向 `MLAgentBench/LLM.py` 注入 Codex OpenAI 适配器 |
| 选择的 tasks | 选择 2-3 个可靠完成的任务（如 `cifar10`, `ogbn-arxiv`, `imdb` 等） |
| Primary endpoint | task-specific validation/test metric |
| Secondary endpoint | best@round, AUC-over-rounds, rounds-to-target |
| Launch 方式 | `python scripts/generate_benchmark_run_matrix.py --benchmark MLAgentBench --task <task> --seed ...` → `python scripts/generate_benchmark_launch_plan.py --preset mlagentbench --repo-root ...` → shell script |
| Post-run audit | `python scripts/audit_mlagentbench_traces.py --matrix <launch_plan.json>` 验证 brief-read compliance 和 NO_BRIEF isolation |

### 9.3 E5：MLE-bench

| 项目 | 规定 |
|---|---|
| Benchmark URL | https://github.com/openai/mle-bench |
| 论文角色 | 强客观 endpoint target — Kaggle-style competition metric 难以被 dismiss |
| 风险 | 更重数据/容器/GPU setup；先选择 2-3 个轻量任务（如小型 tabular 或 image classification competition） |
| Primary endpoint | official competition score (normalized by task), medal/rank |
| Secondary endpoint | best@budget, time-to-best, cost-to-best |
| 适配状态 | ⚠️ 待实现 — 需要类似 MLAgentBench 的 EGAB inject 逻辑，在 MLE-bench agent 启动前 mount brief/policy artifact |
| 前置条件 | MLAgentBench 的 smoke run 稳定后才开始 |

---

## 10. 统一报告模板

### 10.1 表格体系（所有五个实验单元共享的表格结构）

论文需要以下五张表（加上每张表的 caption 规则）：

#### Table 1: Per-Seed Result Table（每个 experiment unit 一张）

| Run ID | Task family | Asset label | Proxy track | Arm | Repeat | Seed | Budget | Metric | Direction | Final score | Best score | Reached target? | rounds_to_target | cost_to_target | time_to_valid_submission | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

#### Table 2: Warm-Start Summary Table（汇总版）

| Task family | Asset label | Proxy track | Arm | Repeats | Target rule | Reached target | Median rounds_to_target | Mean cost_to_target | Mean time_to_valid_submission | AUC_over_budget | Valid-run rate | Claim scope |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

#### Table 3: Mechanism Metrics Table

| Task family | Asset label | Arm | Route adoption rate | Invalid proposal rate | Repeat failure rate | Evidence-grounding fidelity | Claim-boundary violation rate | Artifact contamination rate | Time-to-valid-candidate | Cost-to-valid-candidate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|

#### Table 4: Paired Delta Table

| Task family | Comparison | Metric | Direction | Matched repeats | Mean delta | Bootstrap 95% CI | Wins / Ties / Losses | Interpretation |
|---|---|---|---|---|---|---|---|---|---|

#### Table 5: Valid-Run Curation Table

| Run ID | Task family | Arm | Repeat | Included? | Exclusion reason | Artifact hash match? | Budget matched? | Evaluator matched? | Hidden-reference access? | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|

### 10.2 图表（所有实验单元共享的图形规范）

#### Figure 1: Endpoint-over-Budget Curves
- x-axis: round / time / token budget
- y-axis: benchmark-native normalized score
- curves: `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF`（至少这三臂）
- shaded region: seed variability

#### Figure 2: Mechanism Dashboard
- Route adoption rate
- Invalid proposal rate
- Repeat failure rate
- Evidence-grounding fidelity
- Claim-boundary violation rate
- Time-to-valid-candidate
- Cost-to-valid-candidate
- Artifact contamination rate (must be zero bar)

### 10.3 Caption 规范

每个实验表格的 caption 必须声明：
- task family + asset label
- direct / proxy / public-dev / internal-pilot 状态
- arms + repeat count + budget
- metric direction
- target rule
- 结果性质（matched / diagnostic / exploratory / process-only）
- 是否使用了 hidden replay 或 official leaderboard scoring

模板：

> `{task_family}` (`{asset_label}`, `{proxy_track}`). The target is frozen from `{target_rule}` before treatment aggregation. Scores are `{public-dev/proxy/direct}` and are not official hidden-replay scores unless stated. Lower/higher values indicate better performance according to `{metric}`. Runs violating the artifact-isolation or valid-run curation contract are excluded from primary aggregation and listed separately.

---

## 11. 统一 Claim 边界

### 11.1 可以写的 claim

- EGAB operationalizes pre-run human/literature insight as auditable artifacts
- EGAB does not modify the downstream agent, evaluator, budget, or allowed edit surface
- Warm-start efficiency is the primary empirical question
- Artifact contract separates no-brief, free-text, verified-policy, search-only, and irrelevant-brief exposure
- Censored and failed runs are retained for audit
- GPU run count, launch order, and stop rules are predeclared before treatment aggregation

### 11.2 不能写的 claim

- EGAB universally improves final endpoint score
- `VERIFIED_POLICY_BRIEF` is always better than `FREE_TEXT_BRIEF`
- Proxy/model-assisted memo review is independent human validation
- Public-dev scores are official hidden leaderboard results
- Direct DeepScientist result exists without direct task package

### 11.3 如果结果不好怎么办

| 情况 | 论文写法 |
|---|---|
| endpoint 无提升 | 保留结果，改成 sample-efficiency / process-control / auditability claim |
| verified-policy 不如 free-text | 不硬 claim endpoint superiority；分析 route availability、policy brittleness 和适用范围 |
| 三个真实任务族都拿不到 direct asset | 只报告 proxy feasibility，不冒充 direct DeepScientist result |
| 只能跑一个任务族 | 优先选最能产生 warm-start curve 的任务族，而不是只看 final endpoint |
| 算力不足 | 保留 3 arms × 3 repeats；诊断臂只跑一个便宜任务 |
| MLAgentBench endpoint saturates | 把机制指标作为主要发现 |

---

## 12. 统一 Stop Rules

| Condition | Action |
|---|---|
| Artifact contract fails before launch | 不跑；修复 artifact 或标记 task 为 not_ready |
| `NO_BRIEF` calibration 不能产生 valid submissions | 保留失败 record；不定义 treatment target |
| Direct asset is unavailable | 留空 direct result 行；仅用 proxy 行（explicit claim scope） |
| Hardware/backend changes mid-block | 分割 block 或 rerun matched repeats；不聚合为 matched |
| Treatment reads baseline trajectory 或 debug log | 从 primary aggregation 中排除并标注 contamination |
| API failures / GPU preemption / 不可恢复中断 | 从失败点修复或排除，记录原因 |
| Diagnostic arms exhaust budget | 保留核心三臂，丢弃诊断臂 |

---

## 13. 统一 Launch Order（所有五个实验单元的推荐执行顺序）

```
1. 确认所有 task 的 direct/proxy/unavailable 状态
2. 为每个 task root 准备 pre-run artifact bundle（task_context, evidence_registry, agent_brief, policy_ir, arm_artifacts）
3. 每个 task root 执行 pre-run checks（artifact-contract, verify, brief-quality）
4. E4 (MLAgentBench) 先跑：最容易适配，用于验证整条 pipeline（arm wrapping → mount → run → trace audit）
5. E1 (Agent Failure Attribution) 用 proxy 跑（如果有 T1）或等待 direct asset
6. E4 的 smoke results 验证成功后，启动 E5 (MLE-bench) 的适配
7. E2-E3 等待 direct asset 或 justified proxy
8. 所有单元：先跑 NO_BRIEF calibration → 锁定 target → 再跑 treatment arms
9. 所有单元：diagnostic arms 放在最后
10. Run completion → trace audit → valid-run curation → 填充五张表
```

---

## 14. 文件输出结构（所有五个实验单元统一）

```text
<workspace>/egab_runs/
  deepscientist_egab_warmstart/
    agent_failure_attribution/
      task_context.json
      evidence_registry.json
      agent_brief.md
      policy_ir.json
      artifact_bundle_manifest.json
      arm_artifacts/
        NO_BRIEF/
        FREE_TEXT_BRIEF/
        VERIFIED_POLICY_BRIEF/
        SEARCH_ONLY/
        IRRELEVANT_BRIEF/
      benchmark_run_matrix.json
      benchmark_launch_plan.json
      results/
        per_seed_results.csv
        warmstart_summary.csv
        mechanism_metrics.csv
        paired_deltas.csv
        valid_run_curation.csv
    llm_inference_acceleration/
      ... (同结构)
    ai_text_detection/
      ... (同结构)
  mlagentbench_external/
    <task_slug>/
      benchmark_run_matrix.json
      benchmark_launch_plan.json
      benchmark_launch_plan.sh
      results/
        ...
  mle_bench_external/
    <task_slug>/
      benchmark_run_matrix.json
      benchmark_launch_plan.json
      benchmark_launch_plan.sh
      results/
        ...
```

---

## 15. 附录 A：与现有文档的映射

本文档是对以下已有文档的统一化和系统化整合，所有规则定义仍然引用这些原始文档：

| 主题 | 原始文档 | 本文档中的作用 |
|---|---|---|
| External benchmark 选择与执行 | `research-agent-benchmark-plan.md` | E4, E5 的具体执行规则 |
| DeepScientist 一周工作计划 | `deepscientist-egab-one-week-task-plan.md` | E1-E3 的任务族定义和工作包 |
| Warm-start table 模板 | `warm-start-table-templates.md` | Section 10 的表格结构 |
| GPU budget sheet | `gpu-run-budget-sheet.md` | Section 8.2 的最小/优选/诊断规模 |
| Artifact manifest 规范 | `gpu-ready-artifact-manifests.md` | Section 3 和 Section 14 的文件结构 |
| Artifact isolation 合同 | `artifact-isolation-contract.md` | Section 3 的 global invariants + arm mount matrix |
| Mechanism metrics 定义 | `mechanism-metrics-and-ablation-protocol.md` | Section 5.2 的统一 process metrics |
| Paper claim ledger | `paper-claim-ledger.md` | Section 11 的 claim 边界 |
| DeepScientist task-family mapping | `deepscientist-task-family-mapping.md` | Section 9.1 的 direct/proxy 状态 |

---

## 16. 附录 B：验收清单（所有五个实验单元完成后必须能回答的问题）

- [ ] 每个实验单元的 `NO_BRIEF` workspace 中是否确实不存在任何 EGAB artifact？
- [ ] `FREE_TEXT_BRIEF` 和 `VERIFIED_POLICY_BRIEF` 是否共享同一个 evidence fingerprint？
- [ ] warm-start target 是否在看 treatment 结果之前被锁定？
- [ ] 每个被排除的 run 是否在 curation 表中记录了排除原因？
- [ ] proxy 行是否被标注了 `public-main proxy` 或 `process proxy`，而不是悄悄地当作 direct result？
- [ ] E4 和 E5 的 endpoint 是否是 benchmark-native（即对外部 benchmark 的可信分数，不是 EGAB 自己计算的）？
- [ ] 机制指标表格是否包含了 8 个核心 mechanism metrics（Route adoption rate / Invalid proposal rate / Repeat failure rate / Evidence-grounding fidelity / Claim-boundary violation rate / Artifact contamination rate / Time-to-valid-candidate / Cost-to-valid-candidate）？
- [ ] 五张表 + 两张图的 captions 是否声明了 direct/proxy/public-dev 状态？
- [ ] claim ledger 中的 planned claim 是否都有对应的 matched run 证据才能 upgrade 为 supported？