# 实验前资料补齐包

本文档用于在正式跑 DeepScientist / research-agent 实验前，确认所有资料已经足够支撑可审计、可复现实验。它不是结果报告，也不声称 EGAB 已经提升 endpoint 分数。

## 1. 开跑前必须先冻结的资料

| 资料 | 目的 | 当前依据 | 状态 |
|---|---|---|---|
| Benchmark / task 身份 | 防止把 proxy 当成原始 DeepScientist 任务汇报 | [deepscientist-task-family-mapping.md](deepscientist-task-family-mapping.md), [deepscientist-aisb-preflight.md](deepscientist-aisb-preflight.md) | 已有；正式实验前需再次确认 direct asset 是否已安装 |
| Arm 定义 | 确认比较的是 `NO_BRIEF`、`FREE_TEXT_BRIEF`、`VERIFIED_POLICY_BRIEF`，而不是临时拼接实验 | [mechanism-metrics-and-ablation-protocol.md](mechanism-metrics-and-ablation-protocol.md), [unified-experiment-design-package.md](unified-experiment-design-package.md) | 已有 |
| Artifact isolation 合同 | 保证 control 组看不到 EGAB artifact，treatment 组只看到声明过的 artifact | [artifact-isolation-contract.md](artifact-isolation-contract.md) | 已有；每个 run 启动前必须生成 manifest 和 hash |
| Target-lock 规则 | 防止看完 treatment 结果后再挑 target | [target-lock-pre-registration.md](target-lock-pre-registration.md) | 已有；具体 threshold 需由 `NO_BRIEF` calibration 后冻结 |
| GPU / API 预算 | 保证 matched arms 使用相同 budget、seed、backend 和 evaluator | [gpu-run-budget-sheet.md](gpu-run-budget-sheet.md), [gpu-experiment-plan-4gpu-2026-06-07.md](gpu-experiment-plan-4gpu-2026-06-07.md) | 已有；正式扩展前需填 smoke 后的成本估计 |
| Brief / policy 质量标准 | 证明 brief 不是泛泛提示，而是 evidence-linked、metric-aware、可审计的 prior | [brief-policy-quality-rubric.md](brief-policy-quality-rubric.md) | 已有；每个任务 artifact 需打分归档 |
| 结果抽取字段 | 保证 endpoint、rounds-to-target、route adoption、contamination 等字段能统一聚合 | [deepscientist-aisb-run-matrix.md](deepscientist-aisb-run-matrix.md), [research-agent-benchmark-plan.md](research-agent-benchmark-plan.md) | 已有；需要在 run manifest / results table 中落实 |

## 2. 当前最需要补齐的三类材料

### 2.1 Direct benchmark asset 证明

正式论文实验必须先确认三个 paper-facing task 是否真的可跑：

| Task family | 开跑前需要补齐 | 不补齐的后果 |
|---|---|---|
| Agent Failure Attribution | direct DeepScientist package 或明确标注的 `T1` public-main proxy 证明 | 只能写 proxy evidence，不能写 direct DeepScientist result |
| LLM Inference Acceleration | direct package 或合理 acceleration proxy 的安装、初始化、评价命令 | 该任务不能进入主 endpoint 表 |
| AI Text Detection | direct package 或合理 detector-design proxy 的安装、初始化、评价命令 | 该任务不能进入主 endpoint 表 |

补齐方式：每个可用 task 至少保存一组 `workspace init -> evaluate -> submission validate` 的命令、日志路径、starter score、metric direction 和 public/proxy/direct 标签。

### 2.2 `NO_BRIEF` calibration 资料

正式 treatment 前必须先跑 baseline calibration，并冻结 target。

每个任务至少记录：

| 字段 | 要求 |
|---|---|
| `task_family` | 使用 paper-facing 名称，不用 `B4/B6/B8/T1/T3` 代替 |
| `asset_label` | `direct` / `public-main-proxy` / `process-proxy` / `unavailable` |
| `metric` 和 `direction` | 明确 higher-is-better 或 lower-is-better |
| `K` | baseline@K 的 K 值，先声明再聚合 |
| `NO_BRIEF` run IDs | calibration seeds / repeats |
| `target_threshold` | 从 `NO_BRIEF` median best@K 或 benchmark-defined threshold 得到 |
| `target_lock.json` | treatment 运行前生成并归档 |

禁止事项：不能看完 `FREE_TEXT_BRIEF` 或 `VERIFIED_POLICY_BRIEF` 后再回头修改 target。

### 2.3 每个 arm 的 artifact 资料

每个 task / seed / arm 开跑前都要有独立 manifest。

| Arm | 必须证明 | 关键检查 |
|---|---|---|
| `NO_BRIEF` | workspace 中无 EGAB memo、brief、policy、evidence summary | contamination scan 为 0 |
| `FREE_TEXT_BRIEF` | 只挂载 prose brief；与 policy arm 使用同一 evidence fingerprint | 不含 `policy_ir.json` 或结构化 route checklist |
| `VERIFIED_POLICY_BRIEF` | 挂载 `agent_brief.md`、`policy_ir.json`、manifest 和 hash | policy schema 通过；brief-policy 一致 |
| `SEARCH_ONLY` | 只挂载 search/evidence summary | 不含 reviewed memo 和 policy |
| `IRRELEVANT_BRIEF` | brief 与任务无关但形式相近 | 不含 task-specific evidence |

核心论文比较先保证前三臂；诊断臂在核心臂稳定后再跑。

## 3. 开跑顺序

1. 确认 direct / proxy / unavailable 状态，并更新 task-family mapping。
2. 对每个可用 task 跑一次 smoke，记录 evaluator 是否可用、starter score、metric direction、耗时和 GPU/API 成本。
3. 为该 task 生成三臂 artifact，并记录 evidence fingerprint 与 artifact hash。
4. 跑 `NO_BRIEF` calibration seeds。
5. 从 calibration 结果冻结 target，生成 `target_lock.json`。
6. 用相同 seed、budget、backend、evaluator 跑 `FREE_TEXT_BRIEF` 和 `VERIFIED_POLICY_BRIEF`。
7. 做 contamination、brief-read、policy-read、route-adoption 和 valid-run curation。
8. 只对 valid runs 聚合 endpoint 和 mechanism metrics。

## 4. 最小可执行资料包

正式开始一个 task 前，目录中至少应有：

| 文件 / 表 | 用途 |
|---|---|
| `run_manifest.json` | 记录 task、arm、seed、budget、backend、workspace、artifact hash |
| `artifact_hashes.csv` | 固定每个 arm 挂载内容 |
| `target_lock.json` | 固定 target threshold 和 K |
| `results.tsv` 或等价结果表 | 保存每轮 endpoint / best-so-far / valid submission |
| `trace_audit.json` | 保存 artifact read、brief read、policy read、contamination 信息 |
| `curation_table.tsv` | 标记 valid / excluded 及原因 |
| `brief_quality.json` 或等价评分表 | 保存 brief / policy 质量评分 |

如果这些文件不齐，不应进入正式主表；最多作为 smoke 或 pilot 记录。

## 5. 当前结论

现有项目已经有实验协议、arm 定义、artifact isolation、target-lock、GPU 分配和质量 rubric。正式开跑前真正缺的是三件事：

1. 补齐或确认 direct benchmark asset；否则必须明确写成 proxy。
2. 跑 `NO_BRIEF` calibration，并把 target 冻结成 `target_lock.json`。
3. 对每个 arm 生成 manifest、hash、brief-quality 和 trace-audit 资料，保证后续结果能被审计。

在这三项完成前，不应声称 EGAB 有 endpoint 提升；完成后才可以进入 matched treatment 实验。
