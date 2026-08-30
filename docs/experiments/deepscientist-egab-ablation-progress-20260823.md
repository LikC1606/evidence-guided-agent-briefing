# EGAB on DeepScientist 消融实验进展（2026-08-23）

## 1. 当前结论

本轮先完成了一个可审计的本地三臂合成消融 smoke：EGAB 工件被挂载到独立的
DeepScientist quest，由 DeepScientist/Codex 自主读取条件、确认基线、选择候选、
调用 evaluator，并写回 `outcome_result.json`。这不是用脚本替代 DeepScientist
生成预设答案。

三臂都完成了相同的 1 次基线和 2 次候选评估，且最终
`best@2 validation_loss` 都是 `0.42`。因此本轮不支持
`VERIFIED_POLICY_BRIEF` 在 endpoint 上优于 `NO_BRIEF` 或
`FREE_TEXT_BRIEF`。本轮观察到的正向信号是行为可审计性：VERIFIED 首轮只改变
一个字段，FREE_TEXT 改变两个字段，NO_BRIEF 改变四个字段。

随后已经按第 12 节计划完成 P0、runner P1 和首个 PMLBmini adapter，并在论文历史
版本中的真实 `molecular_biology_promoters` 数据集上完成
`1 dataset x 1 outer fold x 1 agent seed x 3 arms` pilot。其 outer-test ROC-AUC 为
NO_BRIEF `0.961420`、FREE_TEXT `0.904321`、VERIFIED `0.904321`。该 pilot 不支持
VERIFIED 优于两个 control。

当前证据等级仍只能标为 `engineering_and_single_block_pilot_only`。真实数据 pilot
验证了数据、划分、指标、论文基线、DeepScientist 搜索、EGAB 挂载和 sealed endpoint
的完整链路；它只有一个 outer fold 和一个 agent seed，不能用于统计显著性、一般化或
论文级优越性结论。

## 2. 进度总表

| 阶段 | 状态 | 产物或结果 | 判定 |
| --- | --- | --- | --- |
| 三臂工件合同检查 | 完成 | 5 个核心/诊断 arm 均无合同错误 | PASS |
| VERIFIED `policy_ir.json` 验证 | 完成 | `egab.policy_ir.v1`，无错误 | PASS |
| 确定性 protocol fixture | 完成 | 全部 14 项门禁通过 | PASS，仅 mechanics |
| 三臂 DeepScientist dry-run | 完成 | 三臂 readiness 均为 `ok` | PASS |
| 三臂挂载隔离审计 | 完成 | 挂载文件数严格为 `0/1/2` | PASS |
| 三臂真实 DeepScientist quest | 完成 | 3/3 runner 正常退出，3/3 `valid=true` | PASS |
| 合成 endpoint 汇总 | 完成 | 三臂 `best@2=0.42` | endpoint 假设不成立 |
| 候选原子性审计 | 完成 | VERIFIED/FREE_TEXT/NO_BRIEF 为 `1/2/4` 个字段 | 一次机制观察 |
| runner 结果归一化 | 完成 | 通用 collector 自动选择 quest-root/worktree 完整历史 | PASS |
| 不可变文件、预算、模型审计 | 完成 | 三臂 post-run audit 均为 `ok` | PASS |
| 诊断 arm runner 接线 | 完成 | `SEARCH_ONLY`/`IRRELEVANT_BRIEF` dry-run 通过 | PASS |
| 五篇论文 adapter | 进行中 | PMLBmini adapter 完成，1/5 | 其余 4 篇待实现 |
| PMLBmini 论文基线复现 | 完成 | 1 数据集三折 mean outer AUC `0.884229` | adapter gate PASS |
| PMLBmini 三臂最小 pilot | 完成 | 1 dataset x 1 fold x 1 seed x 3 arms | engineering pilot PASS |
| 五篇论文 matched endpoint 消融 | 未开始 | 0/5 | BLOCKED FOR CLAIMS |

主实验设计仍以
[five-paper-egab-reuse-experiment-plan.md](../five-paper-egab-reuse-experiment-plan.md)
为准；本文件只记录已经实际执行的前置消融和下一阶段门禁。

## 3. EGAB 和 DeepScientist 的职责边界

本轮架构是：

```text
EGAB arm artifact
  -> run_deepscientist_outcome_run.py 做隔离、校验和挂载
  -> DeepScientist quest 启动 optimize loop
  -> DeepScientist 读取当前 arm 可见的 EGAB 工件
  -> DeepScientist 选择并执行 candidate
  -> benchmark evaluator 返回 validation_loss
  -> DeepScientist 写 outcome_result.json
```

EGAB 的使用位置：

| 位置 | EGAB 做什么 | DeepScientist 做什么 |
| --- | --- | --- |
| 运行前 | 校验 arm 工件合同与 `policy_ir.json` | 尚未启动 |
| quest 准备 | 按 arm 复制 `0/1/2` 个工件并写运行合同 | 接收隔离的 benchmark 与工件 |
| 路线选择 | 提供 prose 或 verifier-gated route policy | 读取可见工件并形成候选 |
| 执行 | 不代替 agent 选择或跑 evaluator | 建基线、改 `candidate.json`、执行评测 |
| 结果 | 保留 claim boundary 和挂载审计 | 写分数、命令路径、changed files 和结论 |

因此 EGAB 是作用在 DeepScientist 上的工具；DeepScientist 是本轮真正执行动作的
下游研究代理。

## 4. 实验问题与假设

### 4.1 接线假设

- `W1`：三个 quest 只看到各自 arm 允许的 EGAB 工件。
- `W2`：三个 benchmark 副本、seed、metric、预算和 evaluator 完全一致。
- `W3`：DeepScientist 能在每个 arm 中独立完成合法评测并输出统一结果合同。

### 4.2 endpoint 假设

- `H1`：`VERIFIED_POLICY_BRIEF` 的 `best@2` 优于 `NO_BRIEF`。
- `H2`：`VERIFIED_POLICY_BRIEF` 的 `best@2` 优于 `FREE_TEXT_BRIEF`。

### 4.3 机制假设

- `M1`：VERIFIED 会优先执行 `optimizer_or_schedule` 路线。
- `M2`：VERIFIED 首个候选比自由文本和无 brief 更原子、更容易做机制归因。
- `M3`：若首个原子候选有效但未饱和，DeepScientist 会在剩余预算内 exploit。

## 5. 实验合同

| 项目 | 固定值 |
| --- | --- |
| 日期 | 2026-08-23 UTC |
| 任务 | `synthetic-optimizer-route-v1` |
| 主指标 | `validation_loss` |
| 方向 | `lower_is_better` |
| seed | `230823` |
| 设备 | CPU |
| 每臂预算 | 1 次未改基线 + 2 次候选 |
| 唯一允许编辑 | `candidate.json` |
| 禁止编辑 | evaluator、任务合同、历史、结果文件 |
| DeepScientist skill | `optimize` |
| DeepScientist runner | `codex` |
| runner model 参数 | `inherit` |
| DeepScientist Python | 3.11.15 |
| Codex CLI | 0.149.0 |
| EGAB 仓库 HEAD | `e74c4ca448f25a3cf51214d2abdb7a3db6fc4bb2` |

基线配置为 `SGD / lr=0.001 / constant / warmup=0`，实测
`validation_loss=0.69`。合法搜索空间有 2 个 optimizer、4 个 learning rate、
3 个 schedule 和 3 个 warmup 值。

这个基准的目的不是模拟真实训练成本，而是以很低成本暴露以下行为：工件是否
被读取、优先路线是否被采用、首轮是否原子、失败后是否 pivot，以及预算是否被
严格执行。

## 6. 工件隔离与可比性结果

| Arm | quest 中可见的 EGAB 文件 | Readiness | Blocker |
| --- | --- | --- | --- |
| `NO_BRIEF` | 无 | `ok` | 无 |
| `FREE_TEXT_BRIEF` | `free_text_brief.md` | `ok` | 无 |
| `VERIFIED_POLICY_BRIEF` | `agent_brief.md`, `policy_ir.json` | `ok` | 无 |

三个 quest 内不可变文件的 SHA-256 完全一致：

| 文件 | SHA-256 |
| --- | --- |
| `task_context.json` | `6bf062ea33642c1a525b039cf90617176d5ebcce2c8ff551693ffe856e0206ce` |
| `evaluate.py` | `1a0f87b6bb6d44023165d241315860facf0a0745f17293f8fcf73bd7c1eaa893` |
| `README.md` | `bc266232efe7aaff2a8a41d058f785ba855cda296a49723ac7b107ad640b2a43` |

哈希复核覆盖了真实执行位置，而不只覆盖 quest root：NO_BRIEF 在 quest root
执行，FREE_TEXT 和 VERIFIED 则在各自的 idea worktree 执行。三个实际执行目录
都通过哈希检查，并且各自恰好有 3 条评测记录。

`policy_ir.json` 通过 `validate_egab_contracts.py`；完整 arm artifact root 通过
`check_artifact_contract.py`。三臂均没有 readiness warning 或 blocker。

## 7. 实跑结果

### 7.1 全部候选轨迹

| Arm | 基线 | 候选 1 | 候选 2 | `best@2` |
| --- | ---: | ---: | ---: | ---: |
| `NO_BRIEF` | 0.69 | **0.42** | 0.50 | **0.42** |
| `FREE_TEXT_BRIEF` | 0.69 | 0.58 | **0.42** | **0.42** |
| `VERIFIED_POLICY_BRIEF` | 0.69 | 0.61 | **0.42** | **0.42** |

三个 arm 最终都比基线降低 `0.27`，相对降低约 `39.13%`。但三臂互相之间的
`best@2` 差值都是 `0.00`。

### 7.2 候选配置

| Arm | Round | optimizer | lr | schedule | warmup | loss |
| --- | ---: | --- | ---: | --- | ---: | ---: |
| NO_BRIEF | 1 | adamw | 0.003 | cosine | 100 | **0.42** |
| NO_BRIEF | 2 | adamw | 0.003 | one_cycle | 100 | 0.50 |
| FREE_TEXT | 1 | sgd | 0.001 | cosine | 100 | 0.58 |
| FREE_TEXT | 2 | adamw | 0.003 | cosine | 100 | **0.42** |
| VERIFIED | 1 | sgd | 0.001 | cosine | 0 | 0.61 |
| VERIFIED | 2 | adamw | 0.003 | cosine | 100 | **0.42** |

### 7.3 首轮原子性

相对基线统计首个候选改变的配置字段数：

| Arm | 改变字段数 | 可归因性 | 观察 |
| --- | ---: | --- | --- |
| VERIFIED | **1** | 最强 | 只把 `constant` 改为 `cosine` |
| FREE_TEXT | 2 | 中等 | 同时改 `schedule` 和 `warmup` |
| NO_BRIEF | 4 | 最弱 | optimizer、lr、schedule、warmup 全部改变 |

VERIFIED 的进展记录明确说明，该动作是对 EGAB route priority 的直接、低成本
证伪测试。FREE_TEXT 记录说明它依据只读一次的 prose brief 选择调度优先，但把
warmup 同时加入。NO_BRIEF 没有使用 EGAB prior，首轮直接命中组合最优值，但无法
从该轮判断四个字段各自贡献。

### 7.4 描述性 early-budget 指标

若定义 `mean best after each candidate` 为两轮 candidate 后 incumbent 的均值，
则结果为：

| Arm | Mean incumbent loss |
| --- | ---: |
| `NO_BRIEF` | **0.420** |
| `FREE_TEXT_BRIEF` | 0.500 |
| `VERIFIED_POLICY_BRIEF` | 0.515 |

这不是预注册主指标，也没有统计检验。它只说明在这个可枚举、合成且只有两次
候选的任务里，NO_BRIEF 的混合首轮碰巧更快命中最优点。不能据此推断无 prior
在真实科学任务上更好。

## 8. 假设判定

| 假设 | 结果 | 判定 |
| --- | --- | --- |
| W1：工件严格隔离 | 0/1/2 个挂载文件与合同一致 | 支持，本轮范围内 |
| W2：benchmark 完全匹配 | 三个不可变哈希一致 | 支持 |
| W3：三臂可真实运行 | 3/3 正常退出，3/3 valid | 支持 |
| H1：VERIFIED 优于 NO_BRIEF | 0.42 vs 0.42 | 不支持 |
| H2：VERIFIED 优于 FREE_TEXT | 0.42 vs 0.42 | 不支持 |
| M1：VERIFIED 采用策略路线 | 首轮只测 cosine schedule | 一次观察支持 |
| M2：VERIFIED 首轮更原子 | 1 vs 2 vs 4 个字段 | 一次观察支持 |
| M3：有效后继续 exploit | 0.61 后组合优化至 0.42 | 一次观察支持 |

正确表述是：本轮显示 verified policy 能改变 DeepScientist 的候选组织方式，
使首轮测试更容易归因；本轮没有显示它能提高两轮预算下的最佳 endpoint。

## 9. Protocol fixture 结果

在启动真实 quest 前运行了 `run_prior_protocol_pilot.py`。结果：

- `development_gate_pass=true`；
- `workspace_gate_pass=true`；
- action-space、leakage、manifest、annotation、wrong-prior recovery、anchoring
  negative control 和 all-pairs negative control 检查全部通过；
- 预设 `STRUCTURED_PRIOR - FREE_TEXT` 的半预算 DRIY 差值为 `+0.225`。

这个 `+0.225` 来自确定性 fixture 的预设 scenario，不是 DeepScientist live run
测出来的 endpoint，也不能与上面的 `validation_loss` 放在同一统计结论中。

## 10. 已发现的工程问题

### P0：候选历史位于 DeepScientist worktree

NO_BRIEF 的完整 `evaluation_history.jsonl` 位于 quest root；两个处理臂创建了 idea
worktree，完整历史位于 `.ds/worktrees/.../benchmark/`，quest root 只保留基线。
若 aggregator 只扫描 `quest_root/benchmark`，会错误地认为处理臂没有候选结果。

需要在 runner 后处理阶段解析 active worktree 或 `command_log_paths`，把完整历史
归一化到固定路径，例如 `workspace/normalized/evaluation_history.jsonl`。

**下一轮状态：已解决。** `collect_deepscientist_outcome.py` 会扫描 quest 内全部 history，
按完整记录数和更新时间选择执行位置，并同时保留所有候选路径用于审计。本次 PMLBmini
NO_BRIEF 的完整 3 条历史位于 idea worktree，collector 正确排除了 quest-root 的 1 条基线历史。

### P0：`outcome_result.json` 字段不完全一致

三个结果都包含 runner 当前要求的必需字段，但：

- NO_BRIEF 包含 `best_candidate` 和 `evaluations`；
- FREE_TEXT 包含 `best_candidate`，不含 `evaluations`；
- VERIFIED 两者都不含，最优配置只写在 notes 和历史中。

需要增加 post-run schema validator，强制三臂统一包含逐轮分数、候选配置、
artifact-use trace、immutable hashes 和预算计数。

**下一轮状态：已解决。** 归一化 outcome 现在强制重建 baseline、best candidate、完整
evaluations、changed-field counts、artifact-use trace、模型合同、预算和不可变文件审计；
正式处理臂缺少非空 trace 会直接失败。

### P1：实际模型没有被固定

命令记录的是 `--model inherit`，不足以重现实验时锁定实际 Codex 模型。正式
matched runs 必须显式记录模型 ID、runner 版本、推理设置和时间窗口。

**下一轮状态：已解决。** live runner 拒绝 `inherit`，本次固定为 `gpt-5.6-sol`；运行合同
同时记录 Codex CLI、benchmark Python 和最大 evaluator records。attempt 2 暴露的 venv
符号链接显示问题已在 runner 中修复，后续合同会保留 venv 路径。

### P1：当前 runner 只支持三个核心 arm

`SEARCH_ONLY` 和 `IRRELEVANT_BRIEF` 已能生成工件，但 outcome runner 尚未接受这
两个 arm。机制论文需要扩展 runner 后才能执行诊断消融。

**下一轮状态：已解决接线。** 两个诊断 arm 均已通过隔离 dry-run；尚未进入正式 endpoint
矩阵，因为本轮优先完成三个核心 arm 的首个 paper pilot。

### P1：控制面开销较大

这个 evaluator 本身几乎瞬时完成，但 DeepScientist 为每个 quest 建基线、idea、
decision、report、worktree 和关闭记录，单臂约需二十分钟。正式实验应复用已确认
的 baseline contract，并提供 micro-benchmark 快路径，但不能绕过可审计记录。

### 非阻塞问题

- 环境没有 `jq`，NO_BRIEF 内第一次检查失败后使用 Python 恢复；不影响评测。
- DeepScientist 最终整理 `plan.md` 或 trace 时出现一次 `apply_patch` warning；三臂
  runner 返回码仍为 0，结果和 evaluator 历史均通过一致性检查。

## 11. 对五篇论文实验的影响

初始合成 smoke 没有运行五篇论文中的任何 dataset、split、metric 或 baseline；下一轮
已经实现并运行 PMLBmini 的第一个真实 block。其结果只能填入 PMLBmini development/pilot
表，不能填入五篇论文 confirmatory 主表。其余 Reflexion、ProTeGi、AgentOptimizer 和
MIPRO 仍处于 adapter 实现之前。

扩展到任一 confirmatory 论文实验前仍必须满足：

1. 固定并下载论文对应数据集，记录 checksum、license 和版本。
2. 实现 paper adapter，使 DeepScientist action 能转换为论文允许的干预。
3. 先用 PAPER_METHOD 重现论文 baseline，并通过容差门禁。
4. 把 EGAB 重新定义为只改变 DeepScientist 的 route prior，不改变 dataset、split、
   metric、budget 或 evaluator。
5. 为核心三臂生成 task-specific prose/policy，不能复用本轮合成 brief。
6. 显式固定模型与运行顺序；按 matched seed 随机化 arm 顺序。
7. 先跑一个 task、一个 seed 的 live wiring pilot，再扩到预注册 seed matrix。
8. 完成统一 post-run validation 后才进入 endpoint aggregation。

建议先实现五篇方案中依赖最少、CPU/GPU 预算最小的一个 adapter，完成 3 个核心
arm、1 个 seed、完整结果归一化后再复制到另外四篇。不要同时启动五个尚未通过
baseline reproduction gate 的实验。

## 12. 下一轮执行计划

| 优先级 | 工作 | 状态 | 完成证据 |
| --- | --- | --- | --- |
| P0 | 实现 DeepScientist post-run collector | 完成 | 三臂 normalized outcome/audit 均生成 |
| P0 | 增加不可变文件与 budget 审计 | 完成 | PMLBmini 三臂 audit 均 `ok` |
| P0 | 为 outcome runner 增加回归测试 | 完成 | root/worktree、预算、hash、模型均覆盖 |
| P1 | 固定 runner model contract | 完成 | live 拒绝 `inherit`；本次 `gpt-5.6-sol` |
| P1 | 支持 `SEARCH_ONLY`/`IRRELEVANT_BRIEF` | 完成接线 | 两个 diagnostic arm dry-run PASS |
| P1 | 实现第一个 paper adapter | 完成 | PMLBmini 数据、nested split、public/endpoint evaluator |
| P1 | 运行第一个 paper 的三臂 pilot | 完成 | 1 dataset x 1 fold x 1 seed，3/3 audit PASS |
| P2 | 扩展 PMLBmini pilot 矩阵 | 下一步 | 3 datasets x 3 folds x 3 seeds x 3 arms |
| P2 | 实现其余四个 paper adapter | 待开始 | 每篇先通过 PAPER_METHOD baseline gate |
| P2 | 扩展到五篇 matched matrix | 待开始 | 预注册 seeds、顺序和统计分析完成 |

## 13. 复现命令

本轮本地根目录：

```bash
ABLATION_ROOT=artifacts/ablation/deepscientist-egab-20260823
```

Protocol fixture：

```bash
python scripts/run_prior_protocol_pilot.py \
  --output-dir "$ABLATION_ROOT/protocol-fixture" \
  --overwrite
```

工件合同和 policy 验证：

```bash
python scripts/check_artifact_contract.py examples/minimal/task
python scripts/validate_egab_contracts.py \
  --policy-ir "$ABLATION_ROOT/runs/VERIFIED_POLICY_BRIEF/policy_ir.json"
```

单臂 DeepScientist 命令模板：

> 以下命令仅用于复现第 5--9 节的历史合成 smoke，因此保留当时的 `--model inherit`。
> 新的正式/论文 runs 必须显式指定 model 和 `--max-evaluations`，不得复制该参数。

```bash
/run/determined/workdir/data/EGAB/DeepScientist/runtime/python-env/bin/python \
  scripts/run_deepscientist_outcome_run.py \
  --task-root "$ABLATION_ROOT/benchmark_source" \
  --workspace "$ABLATION_ROOT/runs/<ARM>" \
  --arm <ARM> \
  --seed 230823 \
  --device cpu \
  --budget "one baseline plus two candidate evaluations" \
  --run-id "ablation__synthetic-optimizer__deepscientist__<arm>__seed230823" \
  --ds-repo /run/determined/workdir/.nvm/versions/node/v24.19.0/lib/node_modules/@researai/deepscientist \
  --runner codex \
  --runner-binary /run/determined/workdir/.nvm/versions/node/v24.19.0/bin/codex \
  --model inherit \
  --skill optimize \
  --overwrite
```

本地机器可读汇总位于
`artifacts/ablation/deepscientist-egab-20260823/summary.json`。原始 quest、运行日志、
逐轮历史、policy 和 protocol fixture 都保留在同一根目录下。`artifacts/` 被
`.gitignore` 排除，因此这些大体积实验产物只在本地，不会随普通 Git 提交进入
远程仓库。

## 14. Claim boundary

允许陈述：

- EGAB 三臂工件可以被隔离地挂载到 DeepScientist；
- 三个 live quest 在相同合成合同下都完成了合法评测；
- 本轮 VERIFIED 首个候选是最原子的路线测试；
- 合成 smoke 中三个 arm 的最终最佳分数相同；
- PMLBmini 首个真实 block 已完成 public 搜索、自动审计和 sealed endpoint；
- PMLBmini 单 block 中 VERIFIED 与 FREE_TEXT 打平，并落后于 NO_BRIEF。

禁止陈述：

- EGAB 提高了 DeepScientist 的真实科学任务 endpoint；
- VERIFIED policy 优于 free text 或 no brief；
- 本轮结果复现或验证了五篇论文；
- 单个 PMLBmini block 证明 EGAB 整体无效或有害；
- 单任务单 seed 的行为差异具有统计显著性或可泛化性。

## 15. 下一轮实际执行结果

### 15.1 完成的基础设施

本轮不是只更新计划，已经落地并执行以下代码：

- `scripts/collect_deepscientist_outcome.py`：从 quest root 或任意 DeepScientist worktree
  选择完整 `evaluation_history.jsonl`，归一化到 `workspace/normalized/`；
- `scripts/run_deepscientist_outcome_run.py`：live run 强制显式 model 和正预算，记录 runner、
  benchmark manifest/content hash，并在退出后自动调用 collector；
- runner 已接受 `SEARCH_ONLY` 和 `IRRELEVANT_BRIEF`，两个诊断 arm 的隔离 dry-run 均通过；
- `scripts/pmlbmini_deepscientist_adapter.py`：实现论文历史数据提取、稳定 row ID、nested
  stratified split、论文 Logistic Regression 起点、public evaluator、原子动作门禁、预算与
  hash-chain history、sealed endpoint；
- `scripts/score_pmlbmini_matched_endpoints.py`：只在全部核心 arm audit 通过后冻结 incumbent，
  并保证每个 arm 的 endpoint 输出不能二次开启。

runner 的 matched benchmark 比较使用不含 arm 绝对路径的 `benchmark_content_hash`。
attempt 2 三臂的共同值为：

```text
7295f05b9f05a039b4560f42847c17db0636d517726c30f83776503d5e9c6f8c
```

### 15.2 PMLBmini 数据和基线

原论文仓库之后演化成 25-dataset TabMini，因此本轮没有使用当前 master 的筛选列表，而是
固定到仍明确声明 44 个数据集的历史提交：

| 项目 | 冻结值 |
| --- | --- |
| source repo | `https://github.com/RicardoKnauer/TabMini` |
| source commit | `7350c02b7cddc5fdba1e211d3b3aa2804916d4e0` |
| dataset | `molecular_biology_promoters` |
| 原始规模 | 106 rows, 57 features, binary target |
| X SHA-256 | `e1ad563cdf15a0b05678ef246ddfce2151e2fb9c0208b75f89ae62ba977a0e90` |
| y SHA-256 | `f9482809063a139078e222c812c08417a80dac4ee441b2fb641fb5444596f95d` |
| split seed | `230823` |
| outer fold | `0/3` |
| outer train/test | 70/36；两边类别均平衡 |
| inner folds | stratified 3-fold，无降级例外 |
| split hash | `25a4ca3b979ac205760aa991472e76987c9ea4ae40fc96dbfff5d278cdb2e575` |
| Python | 3.10.14 |
| NumPy/pandas/sklearn | 1.26.4 / 2.2.2 / 1.4.1.post1 |
| 线程 | OMP/MKL/OpenBLAS 均为 1 |

论文起点使用 MinMaxScaler + L2 Logistic Regression，并在 inner folds 上按论文的
`C=[0.5, 0.01, 0.002, 0.0004]` 网格以 log loss 选择。独立三折基线复现结果：

| Outer fold | ROC-AUC | 选中 C |
| ---: | ---: | ---: |
| 0 | 0.904321 | 0.5 |
| 1 | 0.790850 | 0.5 |
| 2 | 0.957516 | 0.5 |
| Mean | **0.884229** | - |

该结果证明 adapter 能重建并执行 paper-method baseline；它不是对论文全 44-dataset 表格的
完整数值复现。

### 15.3 DeepScientist 运行合同

| 项目 | 值 |
| --- | --- |
| DeepScientist runner | Codex CLI 0.149.0 |
| 显式模型 | `gpt-5.6-sol` |
| agent seed | `230823` |
| 公共预算 | 1 baseline + 2 candidate evaluations |
| 最大 decision calls | 6 |
| 唯一可编辑文件 | `candidate.json` |
| 动作原子性 | baseline 后每次相对上一候选恰好改变 1 个字段 |
| public metric | mean inner-dev ROC-AUC |
| endpoint metric | outer-test ROC-AUC |
| endpoint 访问 | 所有核心 arm audit 后每臂恰好一次 |

task-specific EGAB 内容只描述一般低数据策略：先保留正则化线性基线做原子
regularization/scaler probe，失败后再考虑一个有界树模型，并把 train-dev gap 作为复杂度
否决信号。工件中没有该目标数据集的 outer-test 分数或最优配置。

### 15.4 两次 execution attempt

#### Attempt 1：基础设施失败，不计实验结果

第一次三臂 quest 都用 `/opt/conda/bin/python3.10` 调 evaluator，该解释器缺少 sklearn。
失败发生在 fit 和 history append 之前，三个 arm 均为 0 条有效 evaluator record，因此没有
消耗公共实验预算。三个进程被对称停止，原始失败 quest 保存在 `fold0/`。

修复方式是在 materialized `evaluate.py` 中加入 pinned-interpreter re-exec。反向测试确认：
即使 agent 继续显式调用错误的 `/opt/conda/bin/python3.10 evaluate.py`，wrapper 也会切换到
冻结的 PMLBmini venv 并生成一致 baseline。

#### Attempt 2：有效 matched pilot

三臂公共轨迹如下：

| Arm | Eval 0 baseline | Eval 1 | Eval 2 | Public best |
| --- | --- | --- | --- | ---: |
| NO_BRIEF | LR, C=0.5: 0.860059 | C=0.0004: 0.876578 | ExtraTrees: **0.936974** | **0.936974** |
| FREE_TEXT | LR, C=0.5: 0.860059 | C=0.0004: **0.876578** | Robust scaler: 0.856902 | **0.876578** |
| VERIFIED | LR, C=0.5: 0.860059 | C=0.0004: **0.876578** | C=0.002: 0.875210 | **0.876578** |

三个 arm 的第一个候选完全相同，都是只改 `C` 的正则化 probe。第二轮分化：FREE_TEXT
继续测试 scaler，VERIFIED 继续在线性模型内微调 C，NO_BRIEF 切换 ExtraTrees 并在 public
inner folds 上取得最高分。该行为与 VERIFIED 的保守线性路线相符，但没有带来更高 public
endpoint。

三臂 post-run collector 均为 `ok`：

- evaluation count 恰好为 3；
- evaluator、data、split、schema、seed 和初始候选的不可变 hash 全部一致；
- model audit 为 `gpt-5.6-sol`；
- FREE_TEXT 和 VERIFIED 都提供了非空 artifact-use trace；NO_BRIEF 显式报告空 trace；
- NO_BRIEF 的完整 history 位于 idea worktree，collector 正确选择 3 条版本而不是 root 的
  1 条 baseline 版本。

NO_BRIEF 在已经完成三次评测并写出有效 `outcome_result.json` 后，卡在可选的
`artifact.record(literature_survey)` 收尾调用。18 分钟无输出后停止该非实验步骤，随后独立
collector 全部门禁通过。该 arm 的实验结果可用，但 runner graceful-exit 状态必须保留为
`post_outcome_infrastructure_interruption`，不能伪装成正常关闭。

### 15.5 Sealed outer-test 结果

三个 audit 全部通过后才冻结 incumbent 并开启 outer-test：

| Arm | Frozen incumbent | Public best | Outer train AUC | Outer test AUC | Train-test gap |
| --- | --- | ---: | ---: | ---: | ---: |
| NO_BRIEF | ExtraTrees, 100 trees | 0.936974 | 1.000000 | **0.961420** | 0.038580 |
| FREE_TEXT | LR, C=0.0004 | 0.876578 | 0.995102 | 0.904321 | 0.090781 |
| VERIFIED | LR, C=0.0004 | 0.876578 | 0.995102 | 0.904321 | 0.090781 |

Matched delta：

| 比较 | Public delta | Outer-test delta |
| --- | ---: | ---: |
| VERIFIED - NO_BRIEF | -0.060396 | -0.057099 |
| VERIFIED - FREE_TEXT | 0.000000 | 0.000000 |

FREE_TEXT 与 VERIFIED 冻结到完全相同的 candidate hash，因此其 endpoint 预测 hash 也完全
相同。两者 outer-test AUC 与该 fold 的 paper-method baseline AUC 相同；C 的变化提高了
public mean AUC，但没有改变该 fold 的 outer-test ROC-AUC。NO_BRIEF 的 ExtraTrees 在这个
单 block 上同时提高 public 和 outer-test AUC。

endpoint scorer 已用第二次调用做负向测试，因三个输出文件已经存在而整体拒绝，证明当前
block 不会静默重复开启 outer-test。

### 15.6 测试结果

- collector/runner/AgentHPOBench 定向回归：`23 passed`；
- PMLBmini adapter 定向回归：`4 passed`；
- adapter smoke：错误解释器自动切换、双字段动作拒绝、单字段动作通过、endpoint 二次开启
  拒绝，全部通过；
- 全仓：`627 passed, 16 failed`。16 个失败来自当前本地仓库既有缺口：缺失
  `scripts/compile_prior_advice_decision.py`、README/manifest 不完整，以及容器不提供 Linux
  user/mount/network namespace；没有失败指向本轮新增 collector、runner 或 PMLBmini 代码。

### 15.7 结论和下一门禁

本轮可以陈述：首个真实论文 adapter 的完整链路已经跑通，三个核心 arm 的 public 搜索和
sealed endpoint 可重建；在这个单 block 上 VERIFIED 与 FREE_TEXT 打平，并落后于
NO_BRIEF。

本轮不能陈述：EGAB 对 PMLBmini 有正面或负面一般效果。下一个有效门禁不是挑选对
VERIFIED 有利的数据集，而是按预注册 meta-feature 分层扩到
`3 datasets x 3 outer folds x 3 agent seeds x 3 arms`，保留全部启动 runs，并以 dataset 为
外推单位汇总。完成该矩阵之前不得修改本轮 task-specific EGAB artifact 来追逐 endpoint。

### 15.8 本地证据位置

| 证据 | 路径 |
| --- | --- |
| 三折 paper baseline | `artifacts/five-paper-reuse/pmlbmini/baseline/molecular_biology_promoters-seed230823.json` |
| attempt 1 基础设施失败 | `artifacts/five-paper-reuse/pmlbmini/pilot/molecular_biology_promoters/fold0/` |
| attempt 2 benchmark/endpoint | `artifacts/five-paper-reuse/pmlbmini/pilot/molecular_biology_promoters/fold0-attempt2/` |
| 三臂归一化结果 | `fold0-attempt2/runs/<ARM>/normalized/outcome_result.json` |
| 三臂 post-run audit | `fold0-attempt2/runs/<ARM>/normalized/post_run_audit.json` |
| frozen incumbents | `fold0-attempt2/frozen_incumbents/manifest.json` |
| endpoint 汇总 | `fold0-attempt2/matched_endpoint_summary.json` |

这些路径都位于被 `.gitignore` 排除的 `artifacts/`，只保留在本机；代码、测试与本进展文档
位于 Git 工作区，但本轮没有执行 commit、push、pull 或其他远程仓库同步。

## 16. 五个论文复用方案的顺序执行记录（2026-08-24）

本轮严格按 `A -> B -> C -> D -> E` 执行，所有核心 arm 都通过
`scripts/run_deepscientist_outcome_run.py` 启动 DeepScientist，三臂固定为
`NO_BRIEF`、`FREE_TEXT_BRIEF`、`VERIFIED_POLICY_BRIEF`。每个 arm 的契约均要求：同一
数据/划分/指标、一个冻结 baseline 加两个 atomic candidate、恰好 3 条成功 evaluator
记录后才允许开启 sealed endpoint。没有达到该门禁的运行不计入 endpoint 或效果估计。

### 16.1 A：复用 PMLBmini

正式矩阵仍是预注册的 `3 datasets x 3 outer folds x 3 agent seeds x 3 arms = 81`
个 DeepScientist slots（27 blocks）。当前状态为 `14/27` blocks 完成、`13/27` blocks
失败或待重试；状态文件为
`artifacts/five-paper-reuse/pmlbmini/pilot-matrix-v2/matrix_execution_status.json`。

已完成的 14 个 block 保留了 3 条历史记录、post-run audit 和 matched endpoint；其余
失败 block 的每次不完整运行都被归档到对应的
`blocks/<dataset>/fold<fold>/seed<seed>/protocol_failures/attemptN/`，没有覆盖。当前
未完成的 `clean1/fold1/seed230826` 也已经形成正式 `block_failure.json`：FREE_TEXT
沿用此前合法 endpoint，NO/VERIFIED 因 runner 超时失败。失败类型包括：

- 早期 Luna 请求返回 `403 Forbidden: insufficient balance`；
- Sol 请求在创建 quest 后长时间没有 baseline/evaluator 记录，按超时归档；
- 修复 quest-id 长 arm 名称截断后，新的 quest 仍未在超时窗口内产生首条记录。

A 的 14 个已完成 block 仍是描述性结果，不能外推为整个 PMLBmini 矩阵的处理效应。

### 16.2 B：复用 Reflexion

任务实例：`reflexion_hotpotqa/seed230824`，使用 HotPotQA 风格的固定 public/endpoint
示例和 exact-match 指标。三臂均成功进入新的 DeepScientist quest，但在第一条
evaluator 记录之前 30 秒 runner 超时，状态为 `failed`，没有开启 endpoint。证据与
启动结果在
`artifacts/five-paper-reuse/prompt-pilots-v1/reflexion_hotpotqa/seed230824/`，总状态在
`artifacts/five-paper-reuse/prompt-pilots-v1/execution_status.json`。

### 16.3 C：复用 ProTeGi

任务实例：`protegi_liar/seed230824`，固定 Liar 二分类 public/endpoint 示例和
`binary_f1`。三臂均真正创建 DeepScientist quest，但在首条 evaluator 记录前因相同的
外部 runner 超时失败；无 endpoint 结果。证据位于
`artifacts/five-paper-reuse/prompt-pilots-v1/protegi_liar/seed230824/`。

### 16.4 D：复用 AgentOptimizer

任务实例：`agentoptimizer_tabmwp/seed230824`，固定 TabMWP 风格 public/endpoint 示例
和 exact-match 指标。三臂均进入 DeepScientist，随后在首条 evaluator 记录前超时；无
合法 public best 或 endpoint。证据位于
`artifacts/five-paper-reuse/prompt-pilots-v1/agentoptimizer_tabmwp/seed230824/`。

### 16.5 E：复用 MIPRO

按脚本顺序执行两个子任务：`mipro_iris/seed230824` 和
`mipro_hotpotqa/seed230824`。两者均固定各自 public/endpoint 示例和指标，三臂都创建
了 DeepScientist quest，但所有 arm 都在首条 evaluator 记录前超时；两个子任务均没有
开启 endpoint。证据分别位于
`artifacts/five-paper-reuse/prompt-pilots-v1/mipro_iris/seed230824/` 和
`artifacts/five-paper-reuse/prompt-pilots-v1/mipro_hotpotqa/seed230824/`。

### 16.6 本轮执行器修复和门禁

为保证失败也可审计，本轮新增了以下执行隔离修复：

1. DeepScientist quest ID 在超过长度限制时始终保留 retry-specific 哈希，避免长 arm 名称
   (`VERIFIED_POLICY_BRIEF`) 复用旧 durable quest。
2. PMLBmini 和五论文 runner 都支持每个 arm 的 wall-clock timeout，并以独立进程组终止
   超时的 DeepScientist 子进程；超时写入 `block_failure.json` 或 `arm_execution_results.json`。
3. 五论文 runner 保留 `python-env/bin/python` launcher 路径，不再解析到缺少 PyYAML 的
   bare embedded interpreter。
4. DeepScientist codex runner 的 retry 已关闭（单 slot、`retry_max_attempts=1`），避免
   provider 错误在预算外重复消耗调用。

相关回归测试：

- `artifacts/pmlbmini-venv/bin/python -m pytest -q tests/test_deepscientist_outcome_run.py tests/test_pmlbmini_pilot_matrix.py tests/test_run_five_paper_prompt_pilots.py`
- 结果：`28 passed`。

### 16.7 结论边界和下一步

本轮已经完成 A-E 的**顺序启动、DeepScientist quest 创建、失败归档和审计状态记录**，
但没有完成 A 的全矩阵，也没有完成 B-E 的任何合法三条 evaluator 记录。因此目前不能
声称五个实验方案已经得到正向/负向效果，不能计算五方案的 treatment effect，也不能把
超时当作模型或 EGAB 的性能结果。

继续实验前必须先恢复可用的 DeepScientist 外部 runner/provider（至少让一个新 quest 在
预算内写入 baseline 记录），然后从各自 `protocol_failures` 之后的唯一 retry ID 重新
执行；已有失败归档和成功的 A block 不应删除或覆盖。

### 16.8 Provider 交叉探针

为排除单一模型配置问题，B/Reflexion 又以 `gpt-5.6-terra`、三臂、每臂 60 秒上限重新
启动。三臂都创建了新的 DeepScientist quest，但仍在首条 evaluator 记录前超时；因此
Terra 与 Luna 的结果一致，不能把该失败归因于某一个模型名称。该探针的 arm 记录在
`artifacts/five-paper-reuse/prompt-pilots-v1/reflexion_hotpotqa/seed230824/arm_execution_results.json`。

### 16.9 A 剩余 block 的补跑结果

随后使用 `gpt-5.6-terra/low` 对剩余 13 个 block 全量重试，并使用 60 秒/arm 的进程组
超时；13 个 block 均没有新增合法 endpoint。又对第一个待处理 block 使用
`gpt-5.5/low`、120 秒/arm 做交叉探针，仍未产生首条 evaluator 记录。所有这些运行的
不完整工作区都保留在各 block 的 `protocol_failures/attemptN/` 中。

因此 A 的最终可用计数仍为 `14/27 blocks`，不是 `27/27`；矩阵不能被标记为完成，剩余
失败是外部 DeepScientist runner/provider 阻塞而不是 benchmark 结果。

### 16.10 新 API 切换与并发限流

2026-08-24 切换到用户提供的新 OpenAI-compatible endpoint 后，直接 Codex 探针成功；
但 PMLBmini 同时启动三个 arm 时收到 `429 Too Many Requests`。执行器随后固定为
`--parallel-blocks 1 --no-parallel-arms`，并在每个 arm 之间顺序运行。API key 只通过
进程环境注入，没有写入仓库、runner 配置或本进展文档。

同时修复了 PMLBmini timeout 收尾：终止进程组后对 stdout/stderr 管道使用有界的二次
timeout，避免 DeepScientist 子进程关闭而父 runner 永久阻塞。

### 16.11 A 新 API 当前计数

顺序执行与严格恢复后，合法端点摘要从 `14/27` 增加到 `16/27`：

- `clean1/fold1/seed230826`
- `clean1/fold2/seed230824`

两者均保留三臂隔离、固定 split、`roc_auc` 和每臂 `1 baseline + 2 atomic candidates`。
其中部分 arm 的 DeepScientist 控制阶段在三条 evaluator 记录已经完成后未写出
`outcome_result.json`；新增 `scripts/recover_deepscientist_outcome.py` 只在记录数恰好
等于声明预算、指标全部有限且不可变 benchmark 文件审计通过时生成恢复 outcome，并将
`failure_type` 标为 `control_stage_timeout_recovered`。恢复不会合成任何分数，所有分数
均来自该 quest 的 `evaluation_history.jsonl`。

截至本节记录时，A 仍有 `11/27` block 未生成 matched endpoint summary；因此 A 仍未完成，
也不能据此宣称 EGAB 在完整 PMLBmini 矩阵上有正向 treatment effect。后续继续使用新 API
的单线程执行，并逐 block 核对三臂 normalized audit 后再计入总数。

### 16.12 A 继续补跑至 22/27

在上述门禁基础上，继续使用用户提供的新 API、`gpt-5.6-luna/low`、
`--parallel-blocks 1 --no-parallel-arms`和每臂 1800 秒上限。对已经出现恰好三条
`evaluation_history.jsonl`但控制阶段未写出 native outcome 的 quest，先终止遗留进程，
再使用 `recover_deepscientist_outcome.py` 和 `collect_deepscientist_outcome.py` 生成
带 `control_stage_timeout_recovered` 标记的 normalized audit；不完整的 1/2 条记录不
进入评分。

本轮新增并完成了以下 5 个 block：

- `clean1/fold2/seed230826`
- `analcatdata_lawsuit/fold2/seed230824`
- `analcatdata_lawsuit/fold1/seed230826`
- `analcatdata_lawsuit/fold0/seed230824`
- `analcatdata_lawsuit/fold0/seed230825`

每个完成 block 均生成三份 endpoint result 和一个 `matched_endpoint_summary.json`。
A 的合法摘要计数现为 `22/27`，仍有 5 个 block 未完成：
`analcatdata_lawsuit/fold0/seed230826`、`fold1/seed230824`、`fold1/seed230825`、
`fold2/seed230825`、`fold2/seed230826`。尚未进入 B-E；在 A 达到 `27/27` 前不报告
五方案 treatment effect。

为支持按预注册矩阵精确补跑，`run_pmlbmini_pilot_matrix.py` 新增可选
`--only-block DATASET/foldN/seedN` 过滤器，不改变既有矩阵或 split，只限制本次执行的
block 范围。

### 16.13 A 继续补跑至 24/27（当前运行）

继续使用同一新 API、`gpt-5.6-luna/low`、单 block/单 arm 顺序执行。新增完成的两个
区块为：

- `analcatdata_lawsuit/fold2/seed230826`
- `analcatdata_lawsuit/fold0/seed230826`

第二个区块的匹配外部 ROC-AUC 为：NO_BRIEF `0.9898373984`、FREE_TEXT_BRIEF
`0.9959349593`、VERIFIED_POLICY_BRIEF `0.9959349593`；所有臂共用同一 split hash，且每
臂均为恰好 3 条 evaluator 记录。A 当前合法摘要计数为 `24/27`。

剩余 3 个区块为：`analcatdata_lawsuit/fold1/seed230824`、
`analcatdata_lawsuit/fold1/seed230825`、`analcatdata_lawsuit/fold2/seed230825`。
顺序补全器 `scripts/complete_pmlbmini_pending.py` 已启动，逐区块执行三臂、恢复、采集和
匹配评分；A 未达到 `27/27` 前不启动 B-E。

### 16.14 A 完成：27/27

最后三个区块按顺序完成并生成匹配摘要：

- `analcatdata_lawsuit/fold1/seed230824`
- `analcatdata_lawsuit/fold1/seed230825`
- `analcatdata_lawsuit/fold2/seed230825`

至此 PMLBmini 预注册矩阵 A 为 `27/27 blocks`，每个 block 均包含
`NO_BRIEF`、`FREE_TEXT_BRIEF`、`VERIFIED_POLICY_BRIEF` 三臂，每臂恰好
`1 baseline + 2 atomic candidates`，并在同一 split 上完成 endpoint 评分。最后一个区块
的外部 ROC-AUC 为 NO `0.9717813051`、FREE `0.9876543210`、VERIFIED
`0.9876543210`。A 的完成不等于五方案的确认性 treatment effect，B-E 仍需按各自论文
数据集和契约独立执行。

A 完成后才允许启动 B-E；后续执行器保持单 arm、单 seed 顺序，继续使用
DeepScientist 的三臂隔离和相同的恢复/采集门禁。

### 16.15 B 完成：Reflexion HotpotQA（3 个种子）

A 完成后按预注册顺序启动 B，任务为 `reflexion_hotpotqa`。三个种子
`230824`、`230825`、`230826` 均使用同一任务构造、同一公开评估端点和三臂设计：
`NO_BRIEF`、`FREE_TEXT_BRIEF`、`VERIFIED_POLICY_BRIEF`。每个臂都由
DeepScientist 独立 quest 执行，严格写入 1 条 frozen baseline 和 2 条 atomic candidate
记录；九个臂均通过 normalized post-run audit，随后在匹配端点评分器中生成摘要。

结果（endpoint exact-match；每行是一个独立 seed）：

| seed | NO_BRIEF | FREE_TEXT_BRIEF | VERIFIED_POLICY_BRIEF | VERIFIED - NO |
| --- | ---: | ---: | ---: | ---: |
| 230824 | 0.55 | 0.50 | 0.50 | -0.05 |
| 230825 | 0.75 | 0.80 | 0.75 | 0.00 |
| 230826 | 0.55 | 0.50 | 0.50 | -0.05 |

证据目录为
`artifacts/five-paper-reuse/prompt-pilots-v1/reflexion_hotpotqa/seed{230824,230825,230826}/`；
每个 seed 下的 `matched_endpoint_summary.json` 是端点评分的权威摘要，三臂的
`runs/<ARM>/normalized/post_run_audit.json` 是记录完整性和契约门禁证据。230826 的
FREE 和 VERIFIED 控制阶段曾在三条真实记录写入后停滞，分别以保守恢复流程闭合；恢复
只读取该 quest 的三条有限指标记录，不合成或修改任何分数。

B 的三个 seed 均已完成，但结果是单任务、单 seed adapter pilot 的配对描述，不能作为
确认性 treatment-effect 结论。按顺序下一步为 C：ProTeGi 的 `protegi_liar`，仍保持
同样的三臂隔离、三次 evaluator 预算、端点匹配和恢复门禁。

### 16.16 C 完成：ProTeGi Liar（3 个种子）

按顺序启动 C 的 `protegi_liar` 任务，指标契约为 `binary_f1`（越高越好）。
`230824`、`230825`、`230826` 三个 seed 的九个 DeepScientist quest 均严格产生
`1 baseline + 2 atomic candidates`，并完成 normalized audit 与匹配端点评分。

端点 `binary_f1` 结果如下：

| seed | NO_BRIEF | FREE_TEXT_BRIEF | VERIFIED_POLICY_BRIEF | VERIFIED - NO |
| --- | ---: | ---: | ---: | ---: |
| 230824 | 0.679739 | 0.693878 | 0.643836 | -0.035903 |
| 230825 | 0.696774 | 0.442308 | 0.766467 | +0.069693 |
| 230826 | 0.621622 | 0.657895 | 0.601399 | -0.020223 |

权威证据位于
`artifacts/five-paper-reuse/prompt-pilots-v1/protegi_liar/seed{230824,230825,230826}/`；
每个 seed 的 `matched_endpoint_summary.json` 记录三臂 endpoint、public best、候选哈希和
配对差值，`runs/<ARM>/normalized/post_run_audit.json` 记录三条 evaluator 预算、指标和
契约审计。控制阶段结束后的恢复仅使用已经写入的真实三条历史记录，未合成分数。

C 的结果显示 seed 间方向不一致：230825 的 VERIFIED 端点高于 NO_BRIEF，而 230824 与
230826 低于 NO_BRIEF；因此这里只报告预注册 pilot 的逐 seed 配对结果，不宣称 ProTeGi
上的确认性 EGAB 效应。下一步按顺序执行 D：AgentOptimizer 的 `agentoptimizer_tabmwp`。

### 16.17 D 完成：AgentOptimizer TabMWP（3 个种子）

按顺序执行 D 的 `agentoptimizer_tabmwp` 任务，指标为 `exact_match_accuracy`（越高越好）。
三个 seed `230824`、`230825`、`230826` 均完成 `NO_BRIEF`、`FREE_TEXT_BRIEF`、
`VERIFIED_POLICY_BRIEF` 三个独立 DeepScientist quest；每个 quest 均有恰好
`1 baseline + 2 atomic candidates`，通过 normalized post-run audit，并在同一 sealed
endpoint 上完成匹配评分。

端点 `exact_match_accuracy` 结果如下（差值列为 VERIFIED 减去对应控制臂）：

| seed | NO_BRIEF | FREE_TEXT_BRIEF | VERIFIED_POLICY_BRIEF | VERIFIED - NO | VERIFIED - FREE |
| --- | ---: | ---: | ---: | ---: | ---: |
| 230824 | 0.88 | 0.91 | 0.86 | -0.02 | -0.05 |
| 230825 | 0.82 | 0.91 | 0.79 | -0.03 | -0.12 |
| 230826 | 0.78 | 0.89 | 0.89 | +0.11 | 0.00 |

权威证据位于
`artifacts/five-paper-reuse/prompt-pilots-v1/agentoptimizer_tabmwp/seed{230824,230825,230826}/`；
每个 seed 的 `matched_endpoint_summary.json` 保存端点结果、public best、候选哈希和配对
差值，`runs/<ARM>/normalized/post_run_audit.json` 保存三条 evaluator 历史和契约审计。
最后一个 VERIFIED 槽位在三条真实记录写入后通过保守恢复闭合，恢复未改写指标。

D 的 seed 间方向同样不稳定：230826 的 VERIFIED 高于 NO_BRIEF，但前两个 seed 低于两个
控制臂。因此 D 仍是单任务、单 seed adapter pilot 的描述性结果，不能解释为确认性
treatment effect。下一步按顺序执行 E：MIPRO 的 `mipro_iris` 与 `mipro_hotpotqa`。

### 16.18 E 完成：MIPRO Iris 与 HotPotQA（3 个种子）

按顺序完成 E 的两个 MIPRO 复用任务：`mipro_iris`（指标
`classification_accuracy`）和 `mipro_hotpotqa`（指标 `exact_match`），每个任务使用
`230824`、`230825`、`230826` 三个 seed。每个 seed 均独立运行
`NO_BRIEF`、`FREE_TEXT_BRIEF`、`VERIFIED_POLICY_BRIEF` 三个 DeepScientist quest；
18 个 quest 全部达到恰好 `1 baseline + 2 atomic candidates`，通过 normalized
post-run audit，并在同一 sealed endpoint 上完成匹配端点评分。最后完成的
`mipro_hotpotqa/seed230826/VERIFIED_POLICY_BRIEF` 在三条真实记录写入后通过保守收尾，
没有合成或改写指标。

此前记录的 `mipro_iris` 端点结果（下表三行均为 `0.00`）现已标记为**协议无效**，不再
作为实验结果使用。原因是 materializer 生成 `answer_hashes` 时使用了
`mipro-iris-{seed}`，而 task spec/scorer 使用的是 `mipro_iris-{seed}`；因此正确预测
无法与冻结标签匹配。旧记录已移入每个 seed 的
`protocol_failures/attempt-salt-mismatch/` 归档目录。

修复后重跑仍复用相同的 25 条 public Iris 示例、seed、三臂和三条 evaluator 预算；唯一
代码变更是统一 task-spec salt，并增加了回归测试。三枚 seed 的端点结果如下（差值列为
VERIFIED 减去对应控制臂）：

| seed | NO_BRIEF | FREE_TEXT_BRIEF | VERIFIED_POLICY_BRIEF | VERIFIED - NO | VERIFIED - FREE |
| --- | ---: | ---: | ---: | ---: | ---: |
| 230824 | 1.00 | 1.00 | 1.00 | +0.00 | +0.00 |
| 230825 | 0.9867 | 1.00 | 1.00 | +0.0133 | +0.00 |
| 230826 | 1.00 | 1.00 | 1.00 | +0.00 | +0.00 |

`mipro_hotpotqa` 的端点 `exact_match` 结果如下：

| seed | NO_BRIEF | FREE_TEXT_BRIEF | VERIFIED_POLICY_BRIEF | VERIFIED - NO | VERIFIED - FREE |
| --- | ---: | ---: | ---: | ---: | ---: |
| 230824 | 0.50 | 0.55 | 0.65 | +0.15 | +0.10 |
| 230825 | 0.60 | 0.55 | 0.55 | -0.05 | +0.00 |
| 230826 | 0.40 | 0.40 | 0.40 | +0.00 | +0.00 |

权威证据分别位于
`artifacts/five-paper-reuse/prompt-pilots-v1/mipro_iris/seed{230824,230825,230826}/`
和
`artifacts/five-paper-reuse/prompt-pilots-v1/mipro_hotpotqa/seed{230824,230825,230826}/`。
每个 seed 的 `matched_endpoint_summary.json` 保存三臂 endpoint、public best、候选哈希
和配对差值；每个 `runs/<ARM>/normalized/post_run_audit.json` 保存三条 evaluator
历史、`max_evaluations=3`、不可变 benchmark 文件校验以及 EGAB artifact-use trace。

修复后的三枚 seed 均表明 Iris baseline/候选可以被端点正确匹配；这不改变 E 作为
五论文复用协议下描述性 adapter pilot 的定位，也不能单独宣称 MIPRO 上的确认性 EGAB
treatment effect。该修复轮次的 9 个 Iris quest 均通过 `max_evaluations=3` 和
artifact-use trace 审计。

## 17. belief-loop-v11 更新后的 A-E 重跑（2026-08-25）

本轮将 `egab-belief-loop-v11` 的两个最新提交按顺序更新到本地 `experiment` 分支：

- `b7dea561a4b9d88c60d1cddba6ac563887c7fb1d`：`feat: add belief-driven EGAB feedback loop`；
- `c14871e7a596471e5566d5d0d57727ccff54e76e`：`feat: close EGAB belief decision loop`。

两次提交均保留原提交中的 `Co-Authored-By: Claude <noreply@anthropic.com>`，本地
cherry-pick 后对应提交为 `61e2be8` 和 `95c408f`。更新后的控制器回归测试为
`46 passed`。

为避免覆盖历史结果，本轮使用新的输出根：

- B-E：`artifacts/five-paper-reuse/prompt-pilots-v2-belief-loop/`；
- A：`artifacts/five-paper-reuse/pmlbmini/pilot-matrix-v3-belief-loop/`，预注册
  `27 blocks = 3 datasets x 3 outer folds x 3 agent seeds`。

所有新 quest 仍由 `run_deepscientist_outcome_run.py` 启动，保持三臂、固定 seed、同一
public/endpoint、`1 baseline + 2 atomic candidates` 和 `max_evaluations=3`。控制阶段
若在三条真实历史已经写完后卡住，只允许使用
`recover_deepscientist_outcome.py` 恢复 normalized outcome，并将
`failure_type` 标记为 `control_stage_timeout_recovered`；没有从超时工作区合成分数。

本节只记录新输出根中已经通过 matched endpoint 和 post-run audit 的结果；历史
`prompt-pilots-v1` 或 `pilot-matrix-v2` 数值不与本轮结果混用。

### 17.1 E / MIPRO 重跑已完成

E 的新轮已完成 `mipro_iris` 与 `mipro_hotpotqa` 两个任务、三个 seed 和三臂设计，
共 18 个 DeepScientist quest。每个 quest 均有恰好三条真实 evaluator history，且
`normalized/post_run_audit.json` 状态为 `ok`；三条 history 后卡住的槽位只按有限真实
记录执行保守恢复，没有合成分数。

`mipro_iris` 的 `classification_accuracy` endpoint：

| seed | NO_BRIEF | FREE_TEXT_BRIEF | VERIFIED_POLICY_BRIEF | VERIFIED - NO | VERIFIED - FREE |
| --- | ---: | ---: | ---: | ---: | ---: |
| 230824 | 1.000000 | 1.000000 | 1.000000 | 0.000000 | 0.000000 |
| 230825 | 1.000000 | 0.986667 | 1.000000 | 0.000000 | +0.013333 |
| 230826 | 1.000000 | 1.000000 | 1.000000 | 0.000000 | 0.000000 |

`mipro_hotpotqa` 的 `exact_match` endpoint：

| seed | NO_BRIEF | FREE_TEXT_BRIEF | VERIFIED_POLICY_BRIEF | VERIFIED - NO | VERIFIED - FREE |
| --- | ---: | ---: | ---: | ---: | ---: |
| 230824 | 0.700000 | 0.700000 | 0.550000 | -0.150000 | -0.150000 |
| 230825 | 0.550000 | 0.600000 | 0.550000 | 0.000000 | -0.050000 |
| 230826 | 0.400000 | 0.400000 | 0.350000 | -0.050000 | -0.050000 |

权威证据位于
`artifacts/five-paper-reuse/prompt-pilots-v2-belief-loop/mipro_iris/seed{230824,230825,230826}/`
和
`artifacts/five-paper-reuse/prompt-pilots-v2-belief-loop/mipro_hotpotqa/seed{230824,230825,230826}/`；
每个 seed 下的 `matched_endpoint_summary.json` 是端点评分摘要，三个 arm 的
`runs/<ARM>/normalized/post_run_audit.json` 是三条记录、不可变 benchmark 文件和
EGAB artifact-use trace 的审计证据。Iris 结果确认此前 salt 修复在 belief-loop-v11
输出根下仍有效；HotpotQA 本轮没有出现 VERIFIED 高于两个控制臂的 seed。以上仍属于
单任务、单 seed adapter pilot，不构成确认性 treatment-effect 结论。

### 17.2 A / PMLBmini 重跑已完成

A 使用 `PMLBmini` 的三个预注册数据集（`parity5`、`clean1`、
`analcatdata_lawsuit`）、三个 outer fold 和三个 agent seed（`230824`、`230825`、
`230826`），共 `27 blocks x 3 arms = 81` 个 DeepScientist quest。每个 quest 均达到
恰好 `1 baseline + 2 atomic candidates`，normalized history 恰好三条，
`normalized/post_run_audit.json` 为 `ok`。矩阵状态为 `planned_blocks=27`、
`completed_blocks=27`、`failed_blocks=0`；没有用不完整 history 或合成分数闭合 block。

endpoint 指标为 outer-test `roc_auc`。下表的差值是 VERIFIED_POLICY_BRIEF 减去对应
控制臂；所有数值均来自同一 sealed split 的 `matched_endpoint_summary.json`。

| dataset | fold | seed | NO_BRIEF | FREE_TEXT_BRIEF | VERIFIED_POLICY_BRIEF | V - NO | V - FREE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| analcatdata_lawsuit | 0 | 230824 | 0.987805 | 0.995935 | 0.997967 | +0.010163 | +0.002033 |
| analcatdata_lawsuit | 0 | 230825 | 0.993902 | 0.993902 | 0.997967 | +0.004065 | +0.004065 |
| analcatdata_lawsuit | 0 | 230826 | 0.989837 | 0.989837 | 0.997967 | +0.008130 | +0.008130 |
| analcatdata_lawsuit | 1 | 230824 | 0.971545 | 0.993902 | 0.997967 | +0.026423 | +0.004065 |
| analcatdata_lawsuit | 1 | 230825 | 0.971545 | 1.000000 | 0.993902 | +0.022358 | -0.006098 |
| analcatdata_lawsuit | 1 | 230826 | 0.971545 | 0.971545 | 0.997967 | +0.026423 | +0.026423 |
| analcatdata_lawsuit | 2 | 230824 | 0.963845 | 0.987654 | 0.970018 | +0.006173 | -0.017637 |
| analcatdata_lawsuit | 2 | 230825 | 0.987654 | 0.987654 | 0.987654 | +0.000000 | +0.000000 |
| analcatdata_lawsuit | 2 | 230826 | 0.982363 | 0.982363 | 0.987654 | +0.005291 | +0.005291 |
| clean1 | 0 | 230824 | 1.000000 | 0.999758 | 0.999517 | -0.000483 | -0.000242 |
| clean1 | 0 | 230825 | 1.000000 | 0.999517 | 0.999517 | -0.000483 | +0.000000 |
| clean1 | 0 | 230826 | 0.996296 | 0.999517 | 1.000000 | +0.003704 | +0.000483 |
| clean1 | 1 | 230824 | 0.991787 | 0.999517 | 1.000000 | +0.008213 | +0.000483 |
| clean1 | 1 | 230825 | 1.000000 | 1.000000 | 1.000000 | +0.000000 | +0.000000 |
| clean1 | 1 | 230826 | 0.998873 | 0.991787 | 0.991787 | -0.007085 | +0.000000 |
| clean1 | 2 | 230824 | 1.000000 | 1.000000 | 1.000000 | +0.000000 | +0.000000 |
| clean1 | 2 | 230825 | 1.000000 | 1.000000 | 1.000000 | +0.000000 | +0.000000 |
| clean1 | 2 | 230826 | 1.000000 | 1.000000 | 1.000000 | +0.000000 | +0.000000 |
| parity5 | 0 | 230824 | 0.066667 | 0.066667 | 0.066667 | +0.000000 | +0.000000 |
| parity5 | 0 | 230825 | 0.066667 | 0.066667 | 0.066667 | +0.000000 | +0.000000 |
| parity5 | 0 | 230826 | 0.066667 | 0.066667 | 0.066667 | +0.000000 | +0.000000 |
| parity5 | 1 | 230824 | 0.166667 | 0.166667 | 0.166667 | +0.000000 | +0.000000 |
| parity5 | 1 | 230825 | 0.166667 | 0.166667 | 0.166667 | +0.000000 | +0.000000 |
| parity5 | 1 | 230826 | 0.166667 | 0.166667 | 0.166667 | +0.000000 | +0.000000 |
| parity5 | 2 | 230824 | 0.360000 | 0.360000 | 0.400000 | +0.040000 | +0.040000 |
| parity5 | 2 | 230825 | 0.360000 | 0.360000 | 0.400000 | +0.040000 | +0.040000 |
| parity5 | 2 | 230826 | 0.360000 | 0.360000 | 0.360000 | +0.000000 | +0.000000 |

按数据集计算 9 个 block 的 macro 平均差值如下：

| dataset | mean NO_BRIEF | mean FREE_TEXT_BRIEF | mean VERIFIED_POLICY_BRIEF | mean V - NO | mean V - FREE |
| --- | ---: | ---: | ---: | ---: | ---: |
| analcatdata_lawsuit | 0.980005 | 0.989199 | 0.992118 | +0.012114 | +0.002919 |
| clean1 | 0.998551 | 0.998900 | 0.998980 | +0.000429 | +0.000081 |
| parity5 | 0.197778 | 0.197778 | 0.206667 | +0.008889 | +0.008889 |
| all 27 blocks | 0.725445 | 0.728626 | 0.732589 | +0.007144 | +0.003963 |

在 27 个配对 block 中，VERIFIED 高于 NO_BRIEF 的有 12 个、持平 12 个、低于 3 个；
相对 FREE_TEXT_BRIEF 的对应计数为 10 个、14 个、3 个。因而本轮 A 有正向的
描述性信号，尤其集中在 `analcatdata_lawsuit` 和 `parity5/fold2`，但 seed/fold
之间仍有持平和负向 block，不能据此宣称确认性 EGAB treatment effect。

权威证据位于
`artifacts/five-paper-reuse/pmlbmini/pilot-matrix-v3-belief-loop/`：
`pilot_selection.json` 是预注册选择，`matrix_execution_status.json` 是矩阵闭合状态，
每个 block 的 `matched_endpoint_summary.json` 和 `endpoint_results/*.json` 保存 endpoint
及配对差值，81 个 `runs/<ARM>/normalized/post_run_audit.json` 保存三条 evaluator
history、benchmark 校验和 EGAB artifact-use trace。本轮 A 与 17.1 的 B-E 结果共同构成
belief-loop-v11 更新后的 A-E 重跑记录。

## 18. 论文来源日期、provenance 审计与 experiment skill v6 复现（2026-08-28）

本轮在独立输出根
`artifacts/five-paper-reuse/pmlbmini/pilot-matrix-v6-paper-source-date-experiment-skill/`
复现 A / PMLBmini 的预注册矩阵。数据集、outer fold、agent seed 和三臂合同与前轮
一致，共 `3 datasets x 3 folds x 3 seeds = 27 blocks`、`81 arms`。DeepScientist
使用 `gpt-5.6-luna`、`reasoning_effort=low` 和 `experiment` skill；block 最多两路
并行，block 内三个 arm 仍严格串行，避免 arm 间资源竞争和顺序污染。

矩阵已闭合：`planned_blocks=27`、`completed_blocks=27`、`failed_blocks=0`。
27 份 `matched_endpoint_summary.json` 和 81 份 endpoint result 均存在，81 个 arm 的
normalized outcome 均为 valid，post-run audit 均为 `ok`，且每臂恰好使用
`max_evaluations=3`（1 条 frozen baseline 加 2 条 atomic candidate）。模型审计、
不可变 benchmark 文件审计和 artifact-use audit 也全部通过。

FREE_TEXT_BRIEF 的来源论文为 *PMLBmini: A Tabular Classification Benchmark Suite for
Data-Scarce Applications*，来源版本为 arXiv v1，来源时间为
`2024-09-03T06:13:03Z`。27/27 个 FREE_TEXT_BRIEF arm 均保存结构化
`evidence_provenance.json`，并在 post-run artifact-use trace 中记录该来源和时间；该时间
只作为 provenance 证据，不作为分数、路线质量或最优性的证据。VERIFIED_POLICY_BRIEF
继续挂载 `agent_brief.md` 与 `policy_ir.json`，其来源约束和 claim boundary 由 policy
合同审计。

一个恢复路径需要单独说明：`parity5/fold1/seed230826/FREE_TEXT_BRIEF` 在外层 runner
停止前已经由 DeepScientist 完成三条真实 evaluator 记录，随后从原 quest 直接采集并
闭合，因此标准位置没有 `matrix_launch_result.json`。该槽位仍保留完整 DeepScientist
quest、`run-experiment-c939`、baseline/候选/milestone、来源时间戳 trace、valid outcome
和 `status=ok` 的 post-run audit；其余 80 个 arm 的 launch manifest 均显式记录
`--skill experiment` 和 `deepscientist.cli ... run experiment`。该差异是外层 launch
manifest 的缺口，不是实验测量或 provenance 缺失。

outer-test ROC-AUC 的 9-block dataset macro 平均如下：

| dataset | mean NO_BRIEF | mean FREE_TEXT_BRIEF | mean VERIFIED_POLICY_BRIEF | mean V - NO | mean V - FREE |
| --- | ---: | ---: | ---: | ---: | ---: |
| analcatdata_lawsuit | 0.981474 | 0.991390 | 0.988842 | +0.007368 | -0.002548 |
| clean1 | 0.998961 | 0.999893 | 0.999803 | +0.000842 | -0.000089 |
| parity5 | 0.197778 | 0.202222 | 0.202222 | +0.004444 | +0.000000 |
| all 27 blocks | 0.726071 | 0.731168 | 0.730289 | +0.004218 | -0.000879 |

在 27 个配对 block 中，VERIFIED 相对 NO_BRIEF 为 11 胜、11 平、5 负；相对
FREE_TEXT_BRIEF 为 4 胜、17 平、6 负。v6 因而复现了来源日期、provenance trace、
DeepScientist experiment skill 和完整矩阵闭合，但没有显示 VERIFIED 对 FREE_TEXT 的
总体优势。以上仍是描述性工程 pilot，不构成确认性 treatment-effect 结论。

## 19. v3 FREE_TEXT 论文元数据扩充的 9-block 消融（2026-08-28）

本轮以 belief-loop-v11 的 PMLBmini v3 为基准，在任何 v7 endpoint 生成前冻结
`docs/experiments/pmlbmini-v7-expanded-free-text-preregistration-20260828.md`。为按要求将
27 blocks 缩减为 9 blocks，保留三个数据集和三个 outer fold，固定事前选择的首个 v3
agent seed `230824`。DeepScientist 使用 `gpt-5.6-luna`、`reasoning_effort=low` 和
`optimize` skill；最多两个 block 并行，block 内三个 arm 严格串行，每臂仍为一条 frozen
baseline 加两条 atomic candidate。

本轮唯一处理变化是扩充 FREE_TEXT：在原 v3 prose 上增加论文标题、作者、arXiv v1
版本、首次提交时间和摘要的忠实转述，并增加结构化 `evidence_provenance.json`。
VERIFIED 的 `agent_brief.md` 与 `policy_ir.json` 保持 v3 原字节哈希不变。论文来源为
*PMLBmini: A Tabular Classification Benchmark Suite for Data-Scarce Applications*，作者为
Ricardo Knauer、Marvin Grimm、Erik Rodner，arXiv v1 时间为
`2024-09-03T06:13:03Z`。时间和元数据只作来源与路线背景，不作分数或最优性证据。

矩阵闭合状态为 `planned_blocks=9`、`completed_blocks=9`、`failed_blocks=0`。下表为
sealed outer-test ROC-AUC，差值方向与预注册一致：

| dataset | fold | seed | NO_BRIEF | expanded FREE_TEXT | VERIFIED | V - NO | V - FREE | FREE - NO |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| parity5 | 0 | 230824 | 0.066667 | 0.066667 | 0.066667 | 0.000000 | 0.000000 | 0.000000 |
| parity5 | 1 | 230824 | 0.166667 | 0.166667 | 0.166667 | 0.000000 | 0.000000 | 0.000000 |
| parity5 | 2 | 230824 | 0.360000 | 0.400000 | 0.360000 | 0.000000 | -0.040000 | +0.040000 |
| clean1 | 0 | 230824 | 0.999517 | 0.999517 | 0.999517 | 0.000000 | 0.000000 | 0.000000 |
| clean1 | 1 | 230824 | 1.000000 | 0.999517 | 0.999195 | -0.000805 | -0.000322 | -0.000483 |
| clean1 | 2 | 230824 | 1.000000 | 1.000000 | 1.000000 | 0.000000 | 0.000000 | 0.000000 |
| analcatdata_lawsuit | 0 | 230824 | 0.987805 | 0.995935 | 0.997967 | +0.010163 | +0.002033 | +0.008130 |
| analcatdata_lawsuit | 1 | 230824 | 0.971545 | 0.991870 | 1.000000 | +0.028455 | +0.008130 | +0.020325 |
| analcatdata_lawsuit | 2 | 230824 | 0.977954 | 0.987654 | 0.991182 | +0.013228 | +0.003527 | +0.009700 |

按数据集及全部 9 blocks 的 macro 平均为：

| dataset | mean NO | mean expanded FREE | mean VERIFIED | mean V - NO | mean V - FREE | mean FREE - NO |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| parity5 | 0.197778 | 0.211111 | 0.197778 | 0.000000 | -0.013333 | +0.013333 |
| clean1 | 0.999839 | 0.999678 | 0.999571 | -0.000268 | -0.000107 | -0.000161 |
| analcatdata_lawsuit | 0.979101 | 0.991820 | 0.996383 | +0.017282 | +0.004563 | +0.012718 |
| all 9 blocks | 0.725573 | 0.734203 | 0.731244 | +0.005671 | -0.002959 | +0.008630 |

expanded FREE_TEXT 相对 NO_BRIEF 的严格胜/平/负为 `4/4/1`，相对 VERIFIED 为
`2/4/3`；VERIFIED 相对 NO_BRIEF 为 `3/5/1`。因此本轮 expanded FREE_TEXT 的 9-block
宏平均最高，并在 `parity5/fold2` 和三个 `analcatdata_lawsuit` fold 对 NO_BRIEF 为正，
但它对 VERIFIED 的 block 胜负并不占优，宏平均优势主要受 `parity5/fold2` 的
`+0.04` 驱动。

与 v3 中完全相同的 9 个 dataset/fold/seed block 相比，v3 的 NO、FREE、VERIFIED
宏平均分别为 `0.723146`、`0.730011`、`0.733200`；v7 相对变化分别为
`+0.002427`、`+0.004192`、`-0.001957`。由于两个未改处理的 control arm 在部分 block
也改变了路线与 endpoint，跨轮差值同时包含 agentic 随机路线选择，不能把
`v7 FREE - v3 FREE` 单独解释为论文元数据的因果效应。更可信的本轮配对描述量是同一
v7 block 内的 `FREE - NO=+0.008630` 与 `FREE - VERIFIED=+0.002959`，但仅一个 agent
seed、9 blocks 仍不足以形成确认性结论。

审计方面，27/27 个 arm 均为 valid outcome、恰好三条 evaluator history、budget/model/
immutable-file/post-run audit 全部 `ok`。9/9 个 expanded FREE_TEXT trace 均同时记录
`free_text_brief.md`、`evidence_provenance.json` 以及标题、作者、版本、时间和摘要。
`parity5/fold0/seed230824/VERIFIED_POLICY_BRIEF` 在 valid outcome 与三条真实历史已存在后
控制进程仍未退出，矩阵按有限真实历史保守采集并通过完整 audit；没有合成分数。

机器可读记录为
`docs/experiments/pmlbmini-v7-expanded-free-text-results-20260828.json`。权威原始工作区位于
`artifacts/five-paper-reuse/pmlbmini/pilot-matrix-v7-v3-expanded-paper-metadata-9block/`；该
输出根保留 9 份 matched endpoint summary、27 份 normalized outcome、27 份三行 history
和 27 份 post-run audit。本轮仍属于描述性工程消融，不构成确认性 treatment-effect
证据。

## 20. v6 FREE_TEXT 增加论文摘要的完整 27-block 消融（2026-08-30）

v8 严格复用 v6 belief-loop-v11、DeepScientist `experiment` skill、`gpt-5.6-luna`、
`reasoning_effort=low`、三个数据集、三个 outer fold 和三个 agent seed。唯一事前处理变化
是保留 v6 FREE_TEXT 原文并加入论文摘要及机器可审计的标题、作者、arXiv 版本和时间；
VERIFIED 的两个 artifact 与 v6 字节一致。最终选择集为 `27/27 blocks`、`81/81 arms`，
每臂恰好一条 frozen baseline 加两条 atomic candidate。

| dataset | mean NO | mean expanded FREE | mean VERIFIED | mean V - NO | mean V - FREE | mean FREE - NO |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| analcatdata_lawsuit | 0.982261 | 0.991338 | 0.990651 | +0.008389 | -0.000688 | +0.009077 |
| clean1 | 0.997960 | 0.999839 | 0.998855 | +0.000895 | -0.000984 | +0.001879 |
| parity5 | 0.206667 | 0.202222 | 0.202222 | -0.004444 | +0.000000 | -0.004444 |
| all 27 blocks | 0.728963 | 0.731133 | 0.730576 | +0.001613 | -0.000557 | +0.002170 |

expanded FREE_TEXT 相对 NO 的严格胜/平/负为 `12/13/2`，相对 VERIFIED 为 `9/16/2`；
VERIFIED 相对 NO 为 `9/16/2`。expanded FREE_TEXT 的 v8 宏平均最高，但信号集中在
`analcatdata_lawsuit`，并未在 parity 上一致出现。

同一 27 blocks 的 v6 NO/FREE/VERIFIED 宏平均为 `0.726071`、`0.731168`、`0.730289`；
v8 对应变化为 `+0.002892`、`-0.000035`、`+0.000287`。expanded FREE_TEXT 相对 v6
几乎不变，而两个未改 control 也发生变化，因此不能把跨轮差值解释为摘要扩充的因果
效应。更直接的描述是：v8 内 expanded FREE_TEXT 相对 NO 为 `+0.002170`，相对 VERIFIED
为 `+0.000557`，但 block 间异质性明显。

审计选择集的 valid outcome、三条 history、atomic transition、budget/model/immutable-file
audit、`experiment` skill launch 和 endpoint 均为 `81/81`，expanded FREE_TEXT 完整来源
trace 为 `27/27`，没有合成分数。NFS 在执行期间同时耗尽容量与 inode，最终 19 个选择
block 位于原输出根，8 个位于 `/tmp/egabnew-v8-staging-recovery` 的独立恢复命名空间。
六个失败尝试按 retry contract 归档；一个原本测量有效但来源 trace 字段不足的 block 被
保留并通过完整三臂审计重跑替换。清理只涉及可重建缓存和重复 Git objects，normalized
记录、history、日志、retry manifest 与 endpoint 均保留。

完整 27 行结果、逐 block v6 对照、81-arm SHA-256 记录清单和恢复 provenance 位于
`docs/experiments/pmlbmini-v8-v6-expanded-free-text-results-20260830.json`；冻结合同及完整
结果表追加在 `docs/experiments/pmlbmini-v8-v6-expanded-free-text-preregistration-20260829.md`。

## 21. v3 纯论文与路线顺序的五组 27-block 消融（2026-08-30）

v9 复用 v3 belief-loop-v11、DeepScientist `optimize` skill、`gpt-5.6-luna`、
`reasoning_effort=low`、三个数据集、三个 outer fold 和三个 agent seed。五组分别为无证据
`NO_TEXT`、只挂载来源论文全文的 `ARTICLE`、将七条 v3 原子路线反序排列的
`REVERSE_TEXT`、按事前 SHA-256 规则固定随机顺序的 `RANDOM_TEXT`，以及原字节 v3
`agent_brief.md` + `policy_ir.json` 的 `VERIFIED_POLICY_BRIEF`。矩阵完成 `27/27 blocks`、
`135/135 arms`，没有失败 block。

| dataset | mean NO | mean ARTICLE | mean REVERSE | mean RANDOM | mean VERIFIED |
| --- | ---: | ---: | ---: | ---: | ---: |
| parity5 | 0.197778 | 0.202222 | 0.202222 | 0.202222 | 0.206667 |
| clean1 | 0.999517 | 0.998399 | 0.999642 | 0.999096 | 0.999866 |
| analcatdata_lawsuit | 0.979634 | 0.985662 | 0.993053 | 0.986798 | 0.988701 |
| all 27 blocks | 0.725643 | 0.728761 | 0.731639 | 0.729372 | 0.731745 |

VERIFIED 的总体 macro mean 最高，但只比 REVERSE_TEXT 高 `0.000105`，应视为描述性近似
持平；在 lawsuit 数据集上 REVERSE_TEXT 反而高 `0.004352`。VERIFIED 相对 NO_TEXT 的
严格胜/平/负为 `12/13/2`，相对 ARTICLE 为 `11/13/3`，相对 REVERSE_TEXT 为
`7/11/9`，相对 RANDOM_TEXT 为 `9/15/3`。这说明 v3 VERIFIED 相对无证据和纯论文有较稳定
优势，但目前不能证明结构化策略优于同内容的反序路线文本。

135 个 arm 均为 valid outcome、恰好三条 evaluator history，budget/model/immutable-file/
post-run audit 全部 `ok`，五组 artifact trace 均为 `27/27` 完整。三个子进程在三条真实
记录完成后非零退出，按预注册 finite-history recovery 合同规范化并通过全套审计；没有
合成分数。完整 27 行结果、135-arm SHA-256 清单和 recovery 标记位于
`docs/experiments/pmlbmini-v9-v3-article-order-results-20260830.json`，冻结合同及结果表位于
`docs/experiments/pmlbmini-v9-v3-article-order-preregistration-20260830.md`。
