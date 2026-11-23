# EGAB AppWorld 优化交接

## 2026-11-22 用工具证据指导 Agent 决策

项目研究工具证据能否帮助 Agent 完成更多类型的任务。Qwen3.5-4B 在原版 AppWorld 完整 Dev 上，收到通用复查提醒时通过 **22/57**，加入工具回执后通过 **18/57**。配对差值为 **−7.02 个百分点**，95% 场景区间为 **[−17.54, 1.75]**。两组首次反馈的真实动作和结果在 36 道题中完全相同。回执改变了其中 27 道题的下一格代码。反馈前的原生输出中有 28 次认证拒绝，新增回执只记录了异常类型。下一套环境的筛选优先考虑能直接调用工具和原生评分的完整官方题集。[研究决定](decisions/0011-evidence-guided-agent-feedback.md) · [评测与开发实验](evidence-guided-feedback.md) · [候选环境](evidence-feedback-benchmarks.md)

## 2026-11-22 选择下一次读取

这轮单独研究同一候选集、同一预算下的读取选择。Agent 在第一次有足够上下文的写入或交卷前，先预测各候选查询能区分哪些情况，再分别比较模型直接选择、按信息区分数选择、按预期动作差异选择。每组只尝试一次额外的原生读取。

最终版对照使用 Qwen3.5-4B 和物理 GPU 0。Dev 的三组依次通过 **22、22、21 / 57**。Normal 的三组均通过 **57/168**，Challenge 均通过 **75/417**。两套完整测试共 585 题，三组的逐题通过判定完全一致。后果排序只在 Normal 改选 1 题，后续动作和官方评分一致。两套测试合计有 35 题生成至少两个有效候选，其中 32 题的最高后果分并列。

完整 Dev 的 7 条非首选读取已逐一执行。5 条属于直接选择失败的题，均未恢复。逐题取最佳观测结果仍为 22/57。另一个完整 Dev 对照按原查询参数读取模型漏掉的后继页，实读成功 30 题，接下来的首个操作改变 9 题。整题通过从 **22/57 变为 23/57**，逐题 3 胜 2 负，差值 **+1.75** 个百分点（95% 场景区间 **[−5.26, 8.77]**）。最后共核对 2,040 份原生评分，含两组各 57 题的 Dev 补测。三个正式对照和 Dev 补测的汇总均已从归档复算，输出逐字节一致。[已确认的研究决定](decisions/0010-study-next-evidence-read.md) · [协议、实现与复算](appworld-next-read.md)

## 2026-11-22 规划失败后的对话恢复

若准备阶段结束时仍未生成可执行调用，`--restore-receipt-on-plan-failure`
让 Actor 从规划前的分页回执对话继续。原生 API 账本、规划回合和请求开销均保留。
恢复组与保留失败反馈的对照组从同一失败点重新生成后续回复。两组共享待执行动作、
规划回复和准备过程。两套测试使用 Qwen3.5-4B、生成种子 42、相同预算和相同并发上限，
均在物理 GPU 0 上运行。
恢复协议（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-plan-audit-20261122.hCyw4SI4/feedback-isolation/study.md`） ·
对照协议（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-plan-audit-20261122.hCyw4SI4/retained-feedback/study.md`）

| 原版 AppWorld 分集 | 归档分页回执 | 保留失败反馈 | 恢复规划前对话 | 恢复相对保留的差值，百分点 [95% 场景区间] |
| --- | ---: | ---: | ---: | ---: |
| Dev | 21/57 | 23/57 | 23/57 | 0.00 [−5.26, 5.26] |
| Test Normal | 56/168 | 42/168 | 59/168 | +10.12 [4.17, 16.67] |
| Test Challenge | 79/417 | 58/417 | 80/417 | +5.28 [2.40, 8.63] |

两组共核对 1,284 份原生评分。Normal 逐题 20 胜、3 负，Challenge 27 胜、5 负。
两套测试的完整通过场景分别由 6/56 增至 13/56、由 4/139 增至 9/139。
相对归档分页回执，恢复组在 Normal 和 Challenge 的差值区间均包含零。
Dev 的两组并发不同。保留组是在看到恢复组与归档旧执行的初步 Normal 结果后补设的对照。
Dev 配对审计（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-plan-audit-20261122.hCyw4SI4/retained-feedback/dev-paired.json`） ·
Normal 配对审计（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-plan-audit-20261122.hCyw4SI4/retained-feedback/test_normal-paired.json`） ·
Challenge 配对审计（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-plan-audit-20261122.hCyw4SI4/retained-feedback/test_challenge-paired.json`）

单独扣除相同的规划回合时，两套测试中原回执组的通过数从 56 和 79 降到
54 和 76。CPU 重放重建并重新评分了 117 个被截短的终态，覆盖完整 Dev、Normal
和 Challenge 的逐题对照。[扣轮实验](appworld-executable-action-plans.md#reserving-the-planning-turns-in-the-receipt-trajectory)

论文附录记录了准备成功率、同一计划的独立复核对照、扣轮重放与两组实时续跑。
更新稿（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-plan-audit-20261122.hCyw4SI4/final-checks.O8uLTGhX/appworld-pagination-review.pdf`） · [附录源码](../paper/acl-appworld/plan-failure-recovery.tex)

在原运行环境中执行下面的命令。复算在 CPU 上完成，配对审计和扣轮重放都写入新目录。

~~~bash
(
set -euo pipefail
AW_ROOT=/data/lzh/workspace/outputs/research
AW_STUDY="$AW_ROOT/egab-appworld-executable-plan-compat-20261122.dQnNdkig"
AW_RUN="$AW_ROOT/egab-appworld-plan-audit-20261122.hCyw4SI4"
AW_LIVE="$AW_RUN/feedback-isolation"
AW_CONTROL="$AW_RUN/retained-feedback"
AW_PY="$AW_ROOT/egab-appworld-agent-20261119/.venv/bin/python"
AW_NEW=$(mktemp -d "$AW_ROOT/egab-appworld-plan-recompute.XXXXXXXX")
(cd "$AW_RUN" && sha256sum -c verified-replays.sha256)
for AW_ARM in "$AW_LIVE" "$AW_CONTROL"; do
  (cd "$AW_ARM" && sha256sum -c frozen.sha256 && sha256sum -c audit-code.sha256)
done
for AW_SPLIT in dev test_normal test_challenge; do
  "$AW_PY" -B "$AW_CONTROL/analysis/appworld_plan_feedback_results.py" \
    --run "$AW_LIVE" --retained "$AW_CONTROL" --split "$AW_SPLIT" \
    --out "$AW_NEW/$AW_SPLIT-paired.json"
  cmp "$AW_NEW/$AW_SPLIT-paired.json" "$AW_CONTROL/$AW_SPLIT-paired.json"
done
for AW_SPLIT in dev test_normal test_challenge; do
  "$AW_PY" -B "$AW_LIVE/analysis/appworld_plan_turn_cost.py" \
    --study "$AW_STUDY" --split "$AW_SPLIT" --out "$AW_NEW/turn-cost-$AW_SPLIT"
  cmp "$AW_NEW/turn-cost-$AW_SPLIT/report.json" "$AW_RUN/turn-cost-4b-$AW_SPLIT/report.json"
done
printf '%s\n' "$AW_NEW"
)
~~~

## 2026-11-22 可执行动作计划

在原版 AppWorld 上比较四种 Agent 策略。分页回执基线继续由 Actor 写代码。
其余三组在同一待执行动作处共享计划、准备过程的 API 响应和待发参数，分别直接执行、
把资料交回 Actor 重写，或交独立模型复核后按决定执行。三组使用相同的单题预算。
本轮推理仅用物理 GPU 0。冻结协议（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-executable-plan-compat-20261122.dQnNdkig/study.md`）

Qwen3.5-4B 在完整 Dev 的四组通过数依次为 **21、20、19、20 / 57**，
在完整 Test Normal 为 **56、42、40、41 / 168**，在完整 Test Challenge 为
**79、52、50、53 / 417**。直接执行相对分页回执分别下降 **8.33** 和 **6.47**
个百分点，配对 95% 场景区间为 **[−16.07, −0.60]** 和 **[−10.07, −3.12]**。
直接执行与重写或独立复核的四个差异区间均含零。两套测试共 386 道题尝试规划，
41 道生成可执行调用。尝试后未生成调用的 345 道题，相对分页回执共 11 赢 52 输。
2B 在完整 Dev 只尝试了两题，均未生成可执行调用。两道用到后续页的 4B Dev 计划在只保留
首页时重算出了不同的提交或写入，完整输入下两题均未通过。用官方评分器重新核对的
24 份 4B Dev 评分完全一致。本轮核对的 2,682 份评分包含 699 份归档基线评分。
[逐组结果与证据边界](appworld-executable-action-plans.md#frozen-comparison-with-preparation-repair-and-reply-reuse)

冻结归档为 `egab-appworld-executable-plan-compat-20261122.dQnNdkig`。
每组的 `run.json` 记录数据版本、原版分集指纹、模型、预算和上游轨迹。
三个 4B 分集的 `study.exit` 和 2B Dev 的 `execute.exit` 都为 0。
下列命令在 CPU 上重新汇总评分、匹配的计划和成本，无需启动模型服务。
重跑时，`study.sh` 会在执行组完成后自动启动同分集的重写和独立复核。
单独启动一个尚无结果目录的组可用 `run.sh qwen3.5-4b <split> <arm> <jobs>`。
两组对照都依赖完整的执行组。

```bash
AW_ARCHIVE=/data/lzh/workspace/outputs/research
AW_STUDY="$AW_ARCHIVE/egab-appworld-executable-plan-compat-20261122.dQnNdkig"
AW_PY="$AW_ARCHIVE/egab-appworld-agent-20261119/.venv/bin/python"
(cd "$AW_STUDY" && sha256sum -c frozen.sha256)
for AW_SPLIT in dev test_normal test_challenge; do
  if ! "$AW_PY" -B "$AW_STUDY/analysis/appworld_executable_plan_results.py" \
    --run "$AW_STUDY" --model qwen3.5-4b --split "$AW_SPLIT" --require-controls \
    --out "$AW_STUDY/qwen3.5-4b-${AW_SPLIT//_/-}-recomputed-audit.json"; then
    break
  fi
done
"$AW_PY" -B "$AW_STUDY/analysis/appworld_executable_plan_results.py" \
  --run "$AW_STUDY" --model qwen3.5-2b --split dev \
  --out "$AW_STUDY/qwen3.5-2b-dev-recomputed-audit.json"
```

## 匿名稿和附件

本地匿名送审包已完成核验。论文研究跨应用工具 Agent 如何在写入或提交前，
利用原生 API 账本定位可能漏读的页面。主实验采用两套完整原版 AppWorld 测试集，
并在相同待执行动作上比较分页指令、查询历史和带后继页码的回执。

归档标识 `egab-appworld-paper-20261120/LATEST_REVIEW` 指向
`runtime-supplement-final.82HOzGKa`。该目录下的 PDF、软件和证据压缩包用于送审，
合并压缩包便于本地解包复算。各文件的 SHA-256 写在同名 `.sha256` 文件中。
正文结论在第 8 页。50 项 AppWorld 回归测试通过。解包核验覆盖 161 个文件、
40 组配对统计、10 组运行时对照和 6 个缓存分集，另复算了三款 Qwen 的 Dev 补读结果
及论文的十模型效果图。

从两份匿名附件重新解包后，用附件内的脚本核对了 27B 主实验的 2,340 份原生评分
和 4B 独立复跑的 1,170 份原生评分。复算生成的分集审计与归档逐字节一致。PDF 已核对
工作区源文件和论文表格，离线演示也从官方 Dev 轨迹重新生成并核对了评分。

Qwen3.5-27B 相对明确的分页指令在 Normal 通过 115/168 → 128/168，
在 Challenge 通过 204/417 → 226/417。相对查询历史只加后继页码时，Challenge
通过 213/417 → 226/417，增加 3.12 个百分点，95% 场景区间为 [0.48, 6.24]。
在单张物理 GPU 0 上，两组 Qwen3.5-4B 从每题初始状态独立跑完 585 题并核验
1,170 份原生评分。Normal 通过 55/168 → 69/168，Challenge 通过 69/417 → 76/417。
后者的 95% 场景区间为 [−1.68, 5.28]。两组使用同一生成种子，独立复跑的差异也包含
首次复核前的轨迹差异。[完整分集审计](appworld-fresh-rollouts.md)

论文源文件位于 `paper/acl-appworld`。本地 `main` 的基准提交为
`e97507d10080e05cff0df55be0b5805857a7782b`，上述论文和实验更新保存在工作区。
首次本地 LaTeX 构建缺少 `lineno.sty`，补上现有 `local-tex` 搜索路径后重新编译通过。
归档保留冻结驱动、原生评分和运行日志，供完整复算。论文图和匿名统计可从附件重建。
后续实验继续使用物理 GPU 0。当前是本地送审状态，外部投稿待作者办理。
[ARR 表单记录](../paper/acl-appworld/ARR_CHECKLIST.md)

## 运行器与历史实验

运行入口 `--mode selective-page-receipts` 现已默认启用固定账号资料和已确认重复写入拒绝的复用。
两款小 Qwen 的动作恢复轨迹在原版 AppWorld 的 Dev、Normal、Challenge 共完成
1,284 次严格回放。两套完整测试集的实际 API 派发从 39,013 降至 35,586（−8.78%），
比旧版缓存再少 1,305 次。逐题工具观察、原生请求日志、终态数据库和官方评分一致。
[分集结果和运行方式](appworld-selective-pages.md#pagination-receipts-with-action-recovery-and-read-reuse) ·
完整审计（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-selective-default-20261121.UPhUNsPl/aggregate.json`）

此前在分页回执轨迹上的固定账号资料缓存实验有独立记录。它在两个完整测试集上
将实际派发从 40,280 降至 36,057（−10.48%）。
[历史实验和复算命令](appworld-supervisor-read-reuse.md)

空动作恢复在 9B 上已有同服务实时对照。完整 Normal 的通过数为
82/168 → 90/168，完整 Challenge 为 131/417 → 138/417。
两次配对任务差值的 95% 场景区间都在零之上。
将新版缓存接入同一组动作恢复轨迹后，585 道测试题的通过判定逐题一致，
两套完整测试集的实际派发从实时对照的 19,746 降至 18,169（−7.99%）。
组合版逐题审计（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-supervisor-read-reuse-20261121.2vCBOAaW/verified-action-recovery/aggregate.json`） ·
[实时对照与共享前缀](appworld-action-recovery-handoff.md)

复核后开启 512 token 推理在三套分集的对照都已完成。Normal 上 4B 通过
60/168 → 61/168，9B 通过 88/168 → 90/168。Challenge 上 4B 通过
80/417 → 82/417，9B 通过 138/417 → 141/417。四次测试对照的任务差值
区间都包含零，推理保持可选。
[实验协议、分集指标和复算命令](appworld-review-reasoning.md)

本轮 50 项 AppWorld 回归测试通过，覆盖缓存预设、关闭缓存和复核后推理的启用范围。
缓存实验对应的历史稿（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/acl-default-cache.bPTbnZfS/appworld-pagination-review.pdf`）

## 恢复和复算

归档基目录为 `/data/lzh/workspace/outputs/research`。
固定资料缓存的完整统计见 `egab-appworld-supervisor-read-reuse-20261121.2vCBOAaW/aggregate.json`。
同一目录的 `verified-action-recovery` 使用新增缓存重放 9B 的动作恢复轨迹，
并用 `compare_action_recovery.py` 与原有的实时对照核对。

复核推理运行位于 `egab-appworld-review-reasoning-20261121.KUnbyRQE`。
两款模型的 Challenge 均在 `finish.exit` 记录退出码 0，每款覆盖 834 份
原生评分。9B 对照组的三道超时题已从保存的前缀续跑，结果位于
`qwen3.5-9b/test_challenge/control-recovered`。逐题审计记录在各分集的
`audit.json`。

```bash
AW_ARCHIVE=/data/lzh/workspace/outputs/research
AW_CACHE="$AW_ARCHIVE/egab-appworld-supervisor-read-reuse-20261121.2vCBOAaW"
AW_DEFAULT="$AW_ARCHIVE/egab-appworld-selective-default-20261121.UPhUNsPl"
AW_REASON="$AW_ARCHIVE/egab-appworld-review-reasoning-20261121.KUnbyRQE"
AW_PY="$AW_ARCHIVE/egab-appworld-agent-20261119/.venv/bin/python"
(cd "$AW_DEFAULT" && sha256sum -c frozen.sha256 && sha256sum -c aggregate.sha256)
"$AW_PY" -B "$AW_DEFAULT/aggregate.py"
(cd "$AW_CACHE" && sha256sum -c frozen.sha256 && sha256sum -c aggregate.sha256)
"$AW_PY" -B "$AW_CACHE/compare_caches.py"
(cd "$AW_CACHE" && sha256sum -c action-recovery.sha256)
"$AW_PY" -B "$AW_CACHE/compare_action_recovery.py"
(cd "$AW_REASON" && sha256sum -c frozen.sha256 && sha256sum -c study.sha256 &&
  sha256sum -c timeout-recovery.sha256)
```
