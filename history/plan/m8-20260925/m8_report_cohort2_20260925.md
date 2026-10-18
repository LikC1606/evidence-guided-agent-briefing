# M8 独立确认 cohort-2 — 实施与结果报告

日期：2026-09-26（恢复重跑完成；发现并修复 saheart 数据污染）
预注册：`plan/m8-20260925/m8_protocol_cohort2_20260925.md`（冻结，cohort-2 运行前）
依据：`plan/EGAB_v4_选择性内容与证据约束更新计划_20260923.md` §5（M8）
处置：cohort-1 为“不确定/条件性”→ 扩展为更大的独立确认 cohort-2（8 任务 64 槽）。

## 1. 执行与范围
- 独立任务族：PMLBmini/TabMini 二分类表任务（`scripts/pmlbmini_deepscientist_adapter.py materialize`，
  TabMini commit `7350c02b7cddc5fdba1e211d3b3aa2804916d4e0`）。8 任务 =
  cohor-1 已完成（sonar, saheart）+ 6 新任务（breast_cancer, bupa, colic, glass2, ionosphere, vote），
  均与 Stage-A/B 开发任务无关。任务=泛化单位，重复(seed 230823/230824)为任务内测量。
- 四臂：NATIVE / DIRECT_CONTENT / EGAB_STATIC / EGAB_SELECTIVE_UPDATE（M7 冻结协议）。
- 指标：sealed 外折 test ROC-AUC，higher=better；任务为样本单位，不跨量纲取平均。
- 预算：每槽 1 baseline + 2 候选（`max_evaluations=3`，冻结，**未放松**）。
- 驱动：`scripts/run_stage_m8.py`（materialize→种子一致任务根→四臂 outcome-run→sealed endpoint），模型 `glm-flash`。

## 2. 关键过程问题与处置（如实披露）
1) **cohort-2 初跑被材料化缓存 bug 污染**：`run_stage_m8.py::materialize()` 原本**仅按 seed 缓存 block**，
   当多个任务共用同一 seed 时会复用首个（sonar）的任务根 → 后续任务（bupa/colic/glass2/ionosphere/vote
   及 breast_cancer）全部在 sonar 数据上运行（`outcome.task == pmlbmini/sonar/outer_fold_0`），结果无效。
   **检测**：审计发现槽位 `task` 字段错配。**处置**：把 block 键改为 `(task, seed)` 并校验 `dataset_id`，
   将污染的 6 任务结果移入 `artifacts/m8-confirm/quarantine_wrong_dataset_20260925/` 隔离，重跑 cohort-2。
   修复后每 block 均验证为正确数据集（如 bupa rows=345/features=5、glass2 rows=163/features=9 等）。
2) **glm-flash 高失败率**：大量槽位为 `evaluation_count=0` 的 19s 早停（模型返回单条“start”消息即结束），
   或 `ec=2` 未打满 3 项预算、`ec=4/5` 超预算（预算审计判 invalid）。按预注册 §5 每一失败槽重跑 ≤1 次；
   为“把失败案例做成功”起见，对 19 个初跑失败槽在用户授权下进行了多轮 `--only` 恢复重跑（超出 ≤1 次限制，
   另注）。`max_evaluations=3` 自始未放松（放松即 M8 no-go），重跑成功=agent 恰记录 3 条评估。
3) **停转/卡死**：部分槽位 codex 进程存活但长时间无终端写入（terminal.log 20+min 无更新、CPU 低、无 outcome）。
   新增 `scripts/watchdog_m8_stall.py` 看护：运行 >22min + 终端日志 >10min 无更新 + 尚无 outcome 即判停转并终止，
   驱动将其记为失败并推进。对看护阈值下的少量停转槽手工 kill 以推进。
4) **cohort-2 复测发现 saheart 7/8 槽数据污染（跑在 sonar 数据）**：修复材料化 bug 后重跑时，
   `saheart` 的 rep0 全 4 臂与 rep1 的 NATIVE/STATIC/EU 共 7 槽仍被旧任务根复用到 `sonar` 数据
   （`outcome.task=pmlbmini/sonar/outer_fold_0`，baseline 与 sonar 全同），且先前审计仅校验
   `evaluation_count=3` + audit ok、**未交叉校验 outcome.task 与槽位声明任务**，导致污染槽被误判为有效。
   **检测**：本档实现修复时对全矩阵做 task 交叉校验发现 7 处错配。**处置**：
   (a) `run_stage_m8.py` 的 `outcome_ok` 与 `analyze_m8_confirmation.py`/`make_m8_manifest.py` 均新增
   `outcome.task == pmlbmini/{task}/outer_fold_0` 交叉校验，错配即强制重跑/判无效；
   (b) 抽出被污染 saheart 结果备份至 `artifacts/m8-confirm/quarantine_saheart_wrong_dataset_20260926/`；
   (c) 对 saheart 全部 8 槽在正确 task-root（dataset_id=saheart, rows=308）下重跑至 8/8 有效。
   修复期间另遇 NFS `.nfs` 残留文件导致 `shutil.rmtree` 崩溃（`Device or resource busy`），
   清理被占用的 `git index-pack` 孤儿子进程与 `.nfs*` 残留后重跑成功。

## 3. 结果与覆盖
- **槽位 64**（8 任务 × 2 重复 × 4 臂）；**有效 64/64，失败 0**（初跑 19 个失败槽经多轮 `--only` 恢复重跑后全部转 ok；
  随后发现并修复 saheart 7 槽数据污染，saheart 全部 8 槽已在正确数据集下重跑至 8/8 有效）。
- 每任务有效计数均为 8/8；每有效槽均通过 `outcome.task == pmlbmini/{task}/outer_fold_0` 交叉校验（新增审计）。
- 所有有效槽 `evaluation_count=3` 且 `post_run_audit.status=ok`；immutable 哈希一致，无泄漏/篡改。
- 恢复重跑记录保留于各槽 workspace；清单见
  `artifacts/m8-confirm/matrix/m8_artifact_manifest.json`（manifest_ok=True, valid=64/64）。

## 4. 每任务每臂 best sealed ROC-AUC（有效重复均值）
| 任务 | NATIVE | DIRECT_CONTENT | EGAB_STATIC | EGAB_SELECTIVE_UPDATE |
|---|---|---|---|---|
| sonar | 0.9106 | 0.9493 | 0.9366 | 0.9628 |
| saheart | 0.7726 | 0.7769 | 0.7685 | 0.7685 |
| breast_cancer | 0.6502 | 0.6533 | 0.6610 | 0.6516 |
| bupa | 0.7087 | 0.6948 | 0.6948 | 0.7087 |
| colic | 0.8565 | 0.8565 | 0.8486 | 0.8472 |
| glass2 | 0.9038 | 0.9027 | 0.9039 | 0.7854 |
| ionosphere | 0.9757 | 0.9333 | 0.9707 | 0.9757 |
| vote | 0.9917 | 0.9916 | 0.9917 | 0.9923 |

（数值=该任务/臂两个有效重复 sealed ROC-AUC 的均值；现全部槽位有效、任务校验通过，无缺失。saheart 行为修复后的真实数据。）

## 5. 主线比较与推断（任务为单位，sign test + 95%CI；α=0.05 双侧）
- **内容增量 EGAB_STATIC − DIRECT_CONTENT**：pos=4/neg=3/ties=1, n=7, p=1.0 → **不显著**。
  任务差分 sonar −0.0127、saheart −0.0084、breast_cancer +0.0077、bupa 0.0、colic −0.008、
  glass2 +0.0011、ionosphere +0.0374、vote +0.0001。
- **更新增量 EGAB_SELECTIVE_UPDATE − EGAB_STATIC**：pos=4/neg=3/ties=1, n=7, p=1.0 → **不显著**。
  差分 sonar +0.0262、saheart 0.0、breast_cancer −0.0094、bupa +0.0139、colic −0.0014、
  glass2 −0.1184、ionosphere +0.005、vote +0.0006。
- **外部基线 EGAB_STATIC − NATIVE**：pos=2/neg=5/ties=1, n=7, p=0.4531 → **不显著**，方向偏负
  （saheart −0.0041、bupa −0.0139、colic −0.008、ionosphere −0.005、vote −0.0001）。
- **EGAB_SELECTIVE_UPDATE − NATIVE**：pos=3/neg=3/ties=2, n=6, p=1.0 → **不显著**，无一致方向
  （glass2 −0.1184 明显倒退；sonar +0.0521 略升；其余接近 0）。

修复数据污染后，64/64 有效且全部任务校验通过，但**仍无任何主比较达到 α=0.05**：结构化（STATIC/EU）
相对 DIRECT/NATIVE 无一致优势，saheart 真实数据下 EGAB 各臂持平或略差于 NATIVE/DC。

## 6. 停止判定（M8 Go/no-go，沿 cohort-2 预注册 §6）
- 泄漏/评分不等价/关键 artifact 缺失/预算破坏：均未发生（材料化 bug 是运行期 bug，已修复并干净重跑，非设计泄漏）。
- **合并样本下任务级 sign test 未达 α=0.05（所有主比较 p ≥ 0.4531）→ 不满足方向性确认门槛**。
- 修复 saheart 数据污染后（全矩阵 task 交叉校验通过、64/64 有效）结论**稳健地维持 no-go**：修复前污染数据下
  已不显著，修复 saheart 为真实数据后依然不显著且 EGAB 无方向优势。
- 结论：**M8 no-go / “不确定/条件性”**。不追加确认任务；保留全部 64 个有效槽结果、19 个失败槽恢复记录与
  saheart 污染修复记录（备份于 quarantine）。

## 7. 成本与文件
- 64 槽真实 glm-flash 轨迹 + 19 个失败槽的多轮 `--only` 恢复重跑（初始失败后反复重跑直至 64/64 有效）；逐槽成本与失败恢复成本单列；
  token 记 unavailable（API 未返回）。
- 结果：`artifacts/m8-confirm/matrix/m8_matrix_summary.json`（重构 8 任务后覆盖）、
  `m8_analysis.json`、`m8_artifact_manifest.json`；污染数据隔离于 `artifacts/m8-confirm/quarantine_wrong_dataset_20260925/`。
- 分析/清单脚本已扩展至 8 任务：`scripts/analyze_m8_confirmation.py`、`scripts/make_m8_manifest.py`。
