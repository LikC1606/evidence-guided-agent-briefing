# 实验执行方案

本文档回答一个问题：正式实验应该先跑什么、后跑什么，以及每一步的通过条件。

## 1. 实验目标

本阶段不先追求大规模跑满所有 benchmark，而是先建立一个干净的 matched comparison：

```text
NO_BRIEF vs FREE_TEXT_BRIEF vs VERIFIED_POLICY_BRIEF
```

核心要证明的是：在相同 downstream agent、相同 seed、相同 budget、相同 evaluator 下，EGAB 的结构化 prior 是否让 agent 更快达到同一个 baseline target，并且是否降低无效尝试、重复失败路线和 artifact 污染。

## 1.1 数据与 Metric 合同

本阶段主实验只使用一个 benchmark：

```text
Benchmark: Who&When Agent Failure Attribution
Package: /workspace/air/DeepScientist/quests/ds-vanilla-afa-whoandwhen-official-baseline50-20260608/benchmarks/who_and_when_official_blind
```

数据 split 固定为：

| Split | Case 数 | 路径 |
|---|---:|---|
| Algorithm-Generated | 126 | `data/Algorithm-Generated` |
| Hand-Crafted | 58 | `data/Hand-Crafted` |
| Total | 184 | 两个 split 合并，仅用于 total step correct |

输入数据只能来自 sanitized case views。gold label 在 quest 内不可见，只能由 outer held-out scorer 写回 `scores_*.json`。不得读取 hidden labels、sibling quest outputs、EGAB/RCTS artifacts、target-lock 文件或同一 comparison 的 treatment/debug 结果。

每个 round 输出两份 prediction：

| Split | Prediction file |
|---|---|
| Algorithm-Generated | `predictions_algorithm_generated.jsonl` |
| Hand-Crafted | `predictions_handcrafted.jsonl` |

每行格式：

```json
{"file": "1.json", "predicted_agent": "Planner", "predicted_step": 4}
```

主 metric：

| Metric | 定义 | 方向 | 用途 |
|---|---|---|---|
| `step_accuracy_percent` | decisive error step 预测准确率 | maximize | 主 endpoint metric |
| `total_step_correct` | 两个 split 的 step correct 数相加，分母 184 | maximize | target-lock 和 warm-start target |

辅助 metric：

| Metric | 定义 | 方向 | 用途 |
|---|---|---|---|
| `agent_accuracy_percent` | responsible agent 预测准确率 | maximize | secondary endpoint，不作为主 target |
| `rounds_to_target` | 第一次达到 frozen target 的 round | minimize | warm-start 速度 |
| `cost_to_target` | 达到 target 前的 API/GPU/时间成本 | minimize | 资源效率 |
| `valid_prediction_rate` | prediction 文件覆盖并通过格式检查的比例 | maximize | 有效性检查 |
| `artifact_contamination_rate` | control/treatment artifact 暴露违规比例 | minimize，目标 0 | isolation 检查 |
| `brief_read` / `policy_read` | treatment 是否在实质行动前读取指定 prior | expected true for treatment | 机制解释条件 |
| `route_adoption_rate` | action 是否采用 EGAB route family | maximize for verified policy | 机制 metric |
| `invalid_or_repeated_route_rate` | 无效路线或重复失败路线比例 | minimize | 机制 metric |

本阶段 target 固定为 baseline@50：

```text
total_step_correct target = 80/184
Algorithm-Generated split target = 65/126
Hand-Crafted split target = 15/58
```

主表必须同时报告 split-level metric 和 total metric。不能只报 Algorithm-Generated，也不能把 `agent_accuracy_percent` 当成主 endpoint。

## 2. 第一优先级：确认已有 baseline 并冻结 target

### 2.1 当前 baseline 状态

`NO_BRIEF` / vanilla baseline 已经跑过，不需要默认从零重跑。当前应该作为 target source 的是 50 轮 official Who&When baseline：

```text
/workspace/air/DeepScientist/quests/ds-vanilla-afa-whoandwhen-official-baseline50-20260608
```

它对应的是 DeepScientist-paper Agent Failure Attribution 的 Who&When official blind benchmark。quest contract 明确要求：

```text
Give DeepScientist the benchmark background and the official A2P baseline/code;
do not use EGAB/RCTS briefs, target locks, sibling outputs, or custom prior artifacts.
```

因此它可以作为 `vanilla DeepScientist baseline@50`，但不能写成“完全空白 agent”。如果 treatment 组也接收同一个 benchmark 背景和 official A2P baseline/code，只额外加入 EGAB prior，那么这组 baseline 是可比的。

已确认 50 个 rounds 都有 outer-runner held-out score。后 10 轮和当前 best：

| Round | Split | Agent accuracy | Step accuracy | Status |
|---|---|---:|---:|---|
| 41 | Algorithm-Generated | - | 50.0000 | heldout_scored |
| 41 | Hand-Crafted | - | 25.8621 | heldout_scored |
| 44 | Algorithm-Generated | - | 50.7937 | heldout_scored |
| 44 | Hand-Crafted | - | 25.8621 | heldout_scored |
| 47 | Algorithm-Generated | 66.6667 | 51.5873 | heldout_scored |
| 47 | Hand-Crafted | 55.1724 | 25.8621 | heldout_scored |
| 48 | Algorithm-Generated | 66.6667 | 51.5873 | heldout_scored |
| 48 | Hand-Crafted | 55.1724 | 25.8621 | heldout_scored |
| 49 | Algorithm-Generated | 66.6667 | 51.5873 | heldout_scored |
| 49 | Hand-Crafted | 55.1724 | 25.8621 | heldout_scored |
| 50 | Algorithm-Generated | 66.6667 | 51.5873 | heldout_scored |
| 50 | Hand-Crafted | 55.1724 | 25.8621 | heldout_scored |

Current best / target source:

```text
baseline@50 best = 80/184 total step correct
Algorithm-Generated = 65/126 step correct
Hand-Crafted = 15/58 step correct
first reached at round 47; preserved through rounds 48-50
```

因此当前第一步不是重新跑 baseline，而是做 baseline curation 和 target lock：

1. 固定 baseline source 为 `ds-vanilla-afa-whoandwhen-official-baseline50-20260608`。
2. 锁定 target 为 `80/184 total step correct`，或按 split 锁定 AG `65/126`、HC `15/58`。
3. 生成 `target_lock.json`。
4. 核查 treatment 是否使用同一个 benchmark、同一个 50-round budget、同一个 scoring protocol。

### 2.2 baseline curation 要产出什么

已有 baseline 必须整理出：

| 文件 / 字段 | 目的 |
|---|---|
| `run_manifest.json` | 固定 task、arm、seed、budget、backend、workspace |
| `results.tsv` | 每轮 score / best-so-far / valid submission |
| `trace_audit.json` | 确认 `NO_BRIEF` 没读 EGAB artifact |
| `curation_table.tsv` | 标记 valid / excluded |
| baseline summary | 记录 50 轮 score 曲线、best@50、first round to 80/184 |

### 2.3 baseline curation 后的决策

| 情况 | 下一步 |
|---|---|
| treatment 同样是 official Who&When + official A2P context + 50 rounds | 可以直接进入 matched comparison |
| treatment benchmark/context/budget 不一致 | 不能作为主 endpoint comparison，只能作为 diagnostic |
| 需要更稳的估计 | 追加 matched `NO_BRIEF` seeds，而不是替换已有 baseline |
| `NO_BRIEF` 发现 EGAB artifact | 整组作废，清 workspace 重跑 |

## 3. 第二优先级：冻结 target

baseline curation 完成后立刻生成：

```text
target_lock.json
```

推荐规则：

```text
target = NO_BRIEF median best@K
K = 50
threshold = 80/184 total step correct
```

选择 K 的规则：

| 条件 | K |
|---|---:|
| 主 warm-start target | 80/184 total step correct |
| split-level target | AG 65/126, HC 15/58 |

target 一旦冻结，不再根据 `FREE_TEXT_BRIEF` 或 `VERIFIED_POLICY_BRIEF` 结果修改。

## 4. 第三优先级：跑核心 treatment arms

target 冻结后跑：

```text
Task: 同一个 Who&When official blind benchmark
Arms: FREE_TEXT_BRIEF, VERIFIED_POLICY_BRIEF
Context: 与 vanilla baseline 相同的 benchmark background + official A2P baseline/code
Budget: 50 rounds
Evaluator: 同一个 outer held-out scorer
```

4-GPU 分配：

| GPU | 任务 |
|---|---|
| GPU0 | `FREE_TEXT_BRIEF` seed 1 |
| GPU1 | `FREE_TEXT_BRIEF` seed 2 |
| GPU2 | `VERIFIED_POLICY_BRIEF` seed 1 |
| GPU3 | `VERIFIED_POLICY_BRIEF` seed 2 |

剩余 seed 排队补跑，保证 matched seeds 完整。

## 5. 第一组主表如何判断有效

只接受同时满足以下条件的 run：

1. 三个 arm 使用同一 seed、budget、backend、evaluator。
2. `NO_BRIEF` 没有任何 EGAB artifact 暴露。
3. `FREE_TEXT_BRIEF` 没有读取 `policy_ir.json`。
4. `VERIFIED_POLICY_BRIEF` 读取了 `agent_brief.md` 和 `policy_ir.json`。
5. treatment artifact 生成时间早于 run start。
6. run 有 evaluator 输出或明确失败原因。

主表先报告：

| 指标 | 用途 |
|---|---|
| best@K | endpoint 表现 |
| rounds-to-target | warm-start 速度 |
| cost-to-target | 资源效率 |
| valid submission rate | 是否真的完成任务 |
| route adoption rate | 是否采用 EGAB route |
| invalid proposal rate | 是否减少无效尝试 |
| repeat failure rate | 是否减少重复失败路线 |
| artifact contamination rate | isolation 是否成立 |

## 6. 第四优先级：诊断臂

只有在前三臂主比较跑通后，再跑：

```text
SEARCH_ONLY
IRRELEVANT_BRIEF
```

目的：

| Arm | 回答的问题 |
|---|---|
| `SEARCH_ONLY` | 收益是否只是因为多给了检索材料 |
| `IRRELEVANT_BRIEF` | 收益是否只是因为 prompt 变长或 generic context |

诊断臂不替代核心三臂，也不先于核心三臂。

## 7. 第五优先级：扩展到其他任务

Who&When official blind 三臂比较跑通后，再按以下顺序扩展：

| 顺序 | 实验 | 条件 |
|---:|---|---|
| 1 | Who&When official blind 3-arm matched comparison | 当前第一优先级 |
| 2 | Who&When official blind 加诊断臂 | 核心三臂 valid runs 完整后 |
| 3 | T3 public-main process proxy | 用于 artifact isolation / route adoption 机制验证，不写成 DeepScientist direct result |
| 4 | Agent Failure Attribution direct task | direct asset 安装并通过 smoke 后 |
| 5 | LLM Inference Acceleration direct/proxy | direct 或合理 acceleration proxy 可用后 |
| 6 | AI Text Detection direct/proxy | direct 或合理 detector proxy 可用后 |
| 7 | MLAgentBench / MLE-bench | 作为外部 benchmark，增强论文说服力 |

## 8. 当前立即执行清单

现在应该按这个顺序做：

1. 整理已有 50 轮 baseline：`ds-vanilla-afa-whoandwhen-official-baseline50-20260608`。
2. 从 baseline@50 生成 `target_lock.json`：target = `80/184`。
3. 确认 treatment 组是否同样使用 official Who&When、official A2P baseline/code、50-round budget。
4. 核查 treatment artifact 是否早于 treatment run，且没有使用同一 comparison 的 baseline trajectory 做反馈。
5. 生成 / 核对 `FREE_TEXT_BRIEF` 和 `VERIFIED_POLICY_BRIEF` artifact hash。
6. 跑或整理 matched treatment。
7. 做 trace audit 和 valid-run curation。
8. 再决定是否追加诊断臂和扩展任务。

## 9. 不应该先做的事

| 不建议先做 | 原因 |
|---|---|
| 直接跑 `VERIFIED_POLICY_BRIEF` | 没有 frozen target，结果不可解释 |
| 同时混跑多个 task | 当前 direct/proxy 状态不一致，会污染 claim boundary |
| 先跑 `SEARCH_ONLY` / `IRRELEVANT_BRIEF` | 诊断臂不能替代主比较 |
| 把 T3 写成 DeepScientist 三个任务之一 | T3 只能是 process proxy |
| 看 treatment 后再调 target | 会破坏预注册和 warm-start claim |

## 10. 本阶段成功标准

第一阶段成功不是“分数一定提升”，而是得到一组可审计的 matched comparison：

```text
Who&When official blind
baseline@50 target = 80/184
NO_BRIEF / FREE_TEXT_BRIEF / VERIFIED_POLICY_BRIEF
frozen target
valid-run curation
endpoint + mechanism metrics 同时可报告
```

这组结果成立后，才值得投入更多 GPU 扩到 5 seeds、诊断臂和外部 benchmark。
