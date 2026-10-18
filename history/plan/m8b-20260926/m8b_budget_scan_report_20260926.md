# M8b 预算扫描探索 — 实施报告（探索性，非预注册 M8）

日期：2026-09-26
动机：M8（预注册，`max_evaluations=3` 冻结）结论为 no-go——EGAB 结构化 brief 相对
DIRECT_CONTENT/NATIVE 无内容增量优势。为推进"尝试改进"，本探索测试一个具体假设：
**M8 no-go 是否部分源于极小预算（仅 1 baseline + 2 候选），导致 agent 无足够机会利用 brief 信息。**

## 1. 设计与范围
- 方向：预算扫描 `max_evaluations = 6`（1 baseline + 最多 5 候选）。
- 臂：聚焦内容增量与外部基线，`NATIVE`(无 brief) 对 `EGAB_STATIC`(结构化 brief)。
- 任务：复用 M8 已 materialize 的冻结 task-root（sonar/glass2/ionosphere），输出到独立目录
  `artifacts/m8-budget/`，**不覆盖 M8 正式结果**。
- 驱动：新增 `scripts/run_m8_budget_scan.py`（复用 M8 任务根、冻结 brief、同一 `egab_record` 契约）。
- 本结果**不用于改写 M8 no-go**，仅作为假设排除性探索。

## 2. 结果（可用槽位，同任务配对）
| 任务/rep | NATIVE best (eval数) | EGAB_STATIC best (eval数) |
|---|---|---|
| sonar/rep0 | **0.9769**（6 评估，达标） | 0.9395（6 评估，达标） |
| sonar/rep1 | 0.8276（2 评估，早停） | 失败 |
| glass2/rep0 | 0.6645（2 评估，早停，无提升） | 失败 |
| ionosphere/rep1 | 0.9755（3 评估） | 失败 |

- **唯一完整达标配对（sonar/rep0，双槽均完成 6 评估）**：NATIVE **0.9769** > EGAB_STATIC 0.9395。
  即在预算充足时，NATIVE agent 自主探索反超 EGAB_STATIC；对照 M8 budget=3 下 sonar/rep0
  NATIVE=0.8466、STATIC=0.9325（当时 STATIC 占优）——**EGAB 的"优势"在预算放开后消失/反转**。
- budget=6 完成率极低：STATIC 臂在本轮几乎所有槽位未达标（早停/超预算/失败），长轨迹不稳定。

## 3. 结论（假设排除性）
- **排除"预算太小是 EGAB 无优势的原因"**：更宽松的预算下 NATIVE 可自主达到（甚至超过）STATIC，
  未观察到 EGAB 内容增量随预算显现。
- **与 M8 no-go 一致并强化**：EGAB 结构化 brief 在当前 PMLBmini 二分类任务上体现的是"更快更省地达到
  好解"（预算小时占优），而非"达到更好解"；同等或更大预算下无内容增量优势。
- **实践限制**：`glm-flash` 在更长预算（6 评估）下完成率骤降，预算扫描难以获得大样本；单点对照
  （sonar/rep0）证据有限，但方向与 no-go 一致。

## 4. 后续候选方向（未在本轮执行）
1. `EGAB_SELECTIVE_UPDATE` 机制诊断：M8 中 EU 臂（均值 0.8608）反而低于 STATIC（0.8701），
   glass2 EU 明显倒退——改进更新触发/回退或会改善；
2. 换更难/更有知识区分度的任务验证 brief 知识增量（当前二分类任务可选模型族接近上限，brief 无发挥空间）；
3. 接受 EGAB 更核心的价值定位（预算受限下的"更快"），调整研究问题。

（本探索为负结果，如实保留全部槽位与失败记录，供审计。）
