# reviewg 消融计划（下一批实验）

## 目的

确认批回答"完整方法 vs baseline"；消融回答"是哪一部分在起作用"。reviewg 只有两个
组件，拆开各跑一组即可：

| 臂 | 交卷前重问 | 停滞触发 | 说明 |
| --- | --- | --- | --- |
| reviewg | 有（≤4 次） | 有（≤4 次） | 已完成，13/15 |
| reviewr | 有 | **无** | 只保留交卷前 |
| reviews | **无** | 有 | 只保留停滞 |
| reviewt | 无（周期 8 步） | 无 | 已有：9/15 |

## 实现（host.py 小改，跑前一次性打补丁）

- 新臂 `reviewr`：触发条件只保留 `focus on` 分支；
- 新臂 `reviews`：触发条件只保留停滞分支；
- 复用 reviewg 的短 prompt、瞬时注入、计数（reask_count / stagnation_reviews）；
- 记 `review_calls`、`reask_count`、`stagnation_reviews` 到 episode.json。

## 规模

- 第一轮：2 臂 × 5 目标 × 3 重复 = **30 集**（12 并发，约 25–35 分钟）；
- 若某组件明显占优，再按 7 重复扩到 70 集；
- baseline 直接复用 run-confirm 的批内 baseline（同一时段），不重复跑。

## 读法

- reviewr ≈ reviewg 且 reviews 明显低 → 增益主要来自"交卷前重问"（符合失败诊断：
  静默、临门一脚交卷）；
- reviews ≈ reviewg 且 reviewr 低 → 增益来自"停滞时打破无效循环"；
- 两者都低 → reviewg 的增益需要两者配合（重问找到缺口、停滞给第二次机会）。

## 边界

- 消融在同一模型、同一任务族上做；模型漂移意味着一轮数据只能和同轮 baseline 比。
- 重问提示带"缺证据就先取证"的轻推，属于方法的一部分；若要做"纯信息不重问"的对照，
  需要额外设计（只注入 note、仍执行原动作，效果预期为零，可作 sanity check）。
