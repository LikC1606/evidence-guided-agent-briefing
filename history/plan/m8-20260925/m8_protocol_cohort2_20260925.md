# M8 独立确认 — 扩展队列 cohort-2 预注册（冻结）

日期：2026-09-25
依据：`plan/EGAB_v4_选择性内容与证据约束更新计划_20260923.md` §5（M8）
前置：cohort-1（sonar/saheart，k=2）已完成为“不确定/条件性”，任务级功效不足。
处置：**扩展为更大独立确认队列作为新的预注册研究 cohort-2**，任务集与分析方法在 cohort-2 运行前冻结，
不因 cohort-1 部分结果选择有利任务、不事后追加到显著；cohort-1 与 cohort-2 单独报告，也可合并为任务级总样本，
但合并前先固定合并分析规则（见 §6）。

## 1. Cohort-2 独立任务集（8 个，冻结）
`sonar`、`saheart`、`breast_cancer`、`bupa`、`colic`、`glass2`、`ionosphere`、`vote`
全部来自 PMLBmini/TabMini（commit `7350c02b7cddc5fdba1e211d3b3aa2804916d4e0`），
均与 Stage-A/B 三开发任务无关。任务为泛化单位，重复(seed 230823/230824)为任务内测量。
- 其中 `sonar`、`saheart` 已在 cohort-1 以相同四臂/种子/管道完成，作为 cohort-2 的开头两任务纳入同一任务级分析。
- 新任务 6 个（`breast_cancer`、`bupa`、`colic`、`glass2`、`ionosphere`、`vote`）在本协议冻结后运行。

## 2. 臂、指标、划分、方向
- 四臂：NATIVE / DIRECT_CONTENT / EGAB_STATIC / EGAB_SELECTIVE_UPDATE（M7 冻结协议）。
- 主指标：sealed 外折 test ROC-AUC，方向 higher=better；每任务原始量纲，任务为单位，不跨量纲取平均。
- 划分：外折 3 / 内折 3，`split_seed` 固定；每种子单独 materialize 保证种子一致；endpoint 用 sealed 外折。

## 3. 槽位
8 任务 × 2 重复 × 4 臂 = **64 槽**。
已完成：sonar+saheart 的 16 槽（含已补齐/失败槽位的现状，见 §5 失败处理）。
待运行：6 新任务 × 8 槽 = 48 槽。

## 4. 主线比较与推断（任务为单位）
- 内容增量：`EGAB_STATIC − DIRECT_CONTENT`
- 更新增量：`EGAB_SELECTIVE_UPDATE − EGAB_STATIC`
- 外部基线：EGAB_STATIC / EGAB_SELECTIVE_UPDATE − NATIVE
- 推断：以任务为样本的配对差分符号检验（sign test）与 95% CI（任务数 ≥5 时）。cohort-2 单独报告；
  若需合并 cohort-1+2，合并规则先固定：以全部有效任务的任务级差分计符号检验，缺失任务像素按预注册 §5 处理。

## 5. 失败/无效处理（冻结）
- 每失败槽重跑 ≤1 次；重跑后仍无效则计该槽失败，不拼接、不隐去。
- 有效槽 `evaluation_count=3` 且 audit ok；否则失败。
- 报告全部 64 槽 + 失败恢复成本。

## 6. 停止与 Go/no-go（沿 M8 规则）
- 泄漏/评分路径不等价/关键 artifact 缺失/预算合同破坏 → 停止、修复后重新冻结，不拼接旧数据。
- 若合并样本下任务级符号检验达到显著性阈值（α=0.05，双侧）且成本可披露，方可作方向性确认；
  否则沿 M8 no-go：保留失败结果、归为“不确定/条件性”，不追加任务。

## 7. 成本
- 64 槽真实 `glm-flash` 轨迹 + 失败重跑；逐槽成本与失败恢复成本单列；token 记 unavailable（API 未返回）。
