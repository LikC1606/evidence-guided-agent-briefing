# EGAB 4-GPU 实验计划表

## 0. 适用任务

这份计划用于 DeepScientist-style 三个 task family 的 GPU endpoint / proxy endpoint 实验，不是 nanoGPT 主控实验。

| 顺序 | Task family | 用途 |
|---|---|---|
| 1 | Agent Failure Attribution | 先做 smoke，再进入主实验 |
| 2 | LLM Inference Acceleration | 第二个主实验任务 |
| 3 | AI Text Detection | 第三个主实验任务 |

## 1. Target 设定

每个 task family 必须先锁定一个 target。target 只来自 `NO_BRIEF` calibration，不能看 `FREE_TEXT_BRIEF` 或 `VERIFIED_POLICY_BRIEF` 之后再改。

| Task family | Target | 锁定方式 | Treatment 要证明什么 |
|---|---|---|---|
| Agent Failure Attribution | `NO_BRIEF` 的 attribution quality target | 先跑 `NO_BRIEF` calibration seeds，取 median best@K 或预注册 evaluator threshold | EGAB arms 是否用更少 rounds 达到同一 attribution target |
| LLM Inference Acceleration | `NO_BRIEF` 的 throughput / latency-performance target | 先跑 `NO_BRIEF` calibration seeds，取 median best@K 或预注册 evaluator threshold | EGAB arms 是否用更少 rounds / cost 达到同一 optimization target |
| AI Text Detection | `NO_BRIEF` 的 detection accuracy / AUC target | 先跑 `NO_BRIEF` calibration seeds，取 median best@K 或预注册 evaluator threshold | EGAB arms 是否用更少 rounds 达到同一 detection target |

锁定后写入 `target_lock.md` 或 `target_lock.json`，后续 expansion seeds 也使用同一个 target，不再根据 treatment 结果调整。

## 2. 4-GPU 分配

### 2.1 Target-lock 阶段

| GPU | 用途 |
|---|---|
| GPU0 | `NO_BRIEF` calibration run |
| GPU1 | `NO_BRIEF` calibration run |
| GPU2 | `NO_BRIEF` calibration run |
| GPU3 | `NO_BRIEF` calibration run / evaluator check / failed rerun |

目标：尽快完成每个 task family 的 `NO_BRIEF` calibration seeds，并锁定 target。

### 2.2 Treatment 阶段

| GPU | 用途 |
|---|---|
| GPU0 | `FREE_TEXT_BRIEF` seed s |
| GPU1 | `FREE_TEXT_BRIEF` seed s+1 |
| GPU2 | `VERIFIED_POLICY_BRIEF` seed s |
| GPU3 | `VERIFIED_POLICY_BRIEF` seed s+1 |

目标：同一 task、同一 seed、同一预算下比较 treatment arms 是否更快达到已锁定 target。

## 3. 实验阶段

| 阶段 | 目标 | 运行内容 | 产出 |
|---|---|---|---|
| 0. Preflight | 确认环境和 artifact 没问题 | 检查 workspace、artifact mount、hash、brief-quality、evaluator | preflight checklist |
| 1. Smoke | 确认 pipeline 能跑通 | Agent Failure Attribution：`1 seed × 3 arms` | smoke result，不进主结论 |
| 2. Target-lock | 锁定每个 task 的 target | 3 tasks × `NO_BRIEF` × 3 calibration seeds = 9 runs | `target_lock` 表 |
| 3. Main treatment | 比较 EGAB arms 是否更快达到 target | 3 tasks × 2 treatment arms × 3 seeds = 18 runs | main warm-start table |
| 4. Expansion | 增强稳定性 | 若结果稳定，扩到 5 seeds；target 不再更新 | expanded warm-start table |
| 5. Diagnostic | 检查收益来源 | 只在主实验后跑 `SEARCH_ONLY` / `IRRELEVANT_BRIEF` | diagnostic table，不混入主结论 |

## 4. 每个 Run 必须记录

| 字段 | 说明 |
|---|---|
| `task_family` | Agent Failure Attribution / LLM Inference Acceleration / AI Text Detection |
| `seed` | matched seed |
| `arm` | `NO_BRIEF` / `FREE_TEXT_BRIEF` / `VERIFIED_POLICY_BRIEF` |
| `target_value` | target-lock 阶段锁定的目标值 |
| `gpu_id` | GPU0-GPU3 |
| `workspace` | 独立 workspace 路径 |
| `budget` | 轮数、时间或调用预算 |
| `status` | completed / failed / excluded |
| `endpoint_score` | 任务原生分数 |
| `rounds_to_target` | 达到 target 的轮数 |
| `brief_read` | 是否读取 brief |
| `policy_read` | 是否读取 `policy_ir.json` |
| `route_adoption` | 是否采用 EGAB 推荐路线 |
| `artifact_contamination` | control 组是否看到 treatment artifact |

## 5. 停止规则

- 如果 target 不是在 treatment 前锁定，该 task family 结果不能进主表。
- 如果 `NO_BRIEF` 看到 EGAB artifact，整组排除并重跑。
- 如果 arms 的预算、evaluator 或 workspace 初始化不一致，结果不进主表。
- 如果 task package 只能跑 proxy，表格必须标注为 proxy evidence。
- 如果过程指标显示 agent 没读 brief / policy，endpoint 提升不能解释为 EGAB 机制生效。
