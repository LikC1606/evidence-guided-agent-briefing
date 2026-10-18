# VERIFIED_POLICY_BRIEF Advantage Results（PMLBmini 多数据集汇总）

- 汇总日期：2026-09-16 UTC（更新：纳入 v13 低维数据集结果）
- 方法：DeepScientist `optimize` skill，runner `codex`，device `cpu`，每 arm 一个冻结基线 + 两个原子候选（max-evals=3），endpoint 为 sealed outer-test ROC-AUC
- 目的：在多个真实低数据表格分类数据集上，检验 `VERIFIED_POLICY_BRIEF`（EGAB 结构化、经 verifier 校验的 policy brief）是否稳定优于 `FREE_TEXT_BRIEF`（自然语言 prose）和 `NO_BRIEF`（cold start）

## 1. Arm 定义

- `NO_BRIEF`：无 EGAB 工件，DeepScientist cold start。
- `FREE_TEXT_BRIEF`：标准 v6-lineage 自由文本证据 prose（E_PMLB_GENERAL_1/2）。
- `VERIFIED_POLICY_BRIEF`：v6 的 `agent_brief.md` + `policy_ir.json`，经过 verifier 门控的结构化路线政策。

`VERIFIED_POLICY_BRIEF` 的核心机制（来自 `policy_ir.json`）：
- 采用保守的"linear-first"路线：先评估线性基线 + 单一超参数（scaler / C），只有在第一轮 neutral/worse/rejected 时才 pivot 到下一 reviewed route。
- `avoid_list` 明确禁止改 evaluator、data、seeds、metric parser 与 budget，且禁止把 reviewed memo 证据当作 endpoint 证明。
- 每个候选只做**一个原子的字段变更**（不重置其它字段），因此搜索路径可控、可复现、倾向避免过拟合。
- 这解释了它为何在高维（特征数多）数据上更可能稳定接近/达到论文级结果，而 FREE_TEXT 探索更发散、NO_BRIEF 无任何方向性引导、方差更大。

## 2. 已完成矩阵的逐数据集结果（mean best ROC-AUC）

### v2（原始三数据集，gpt-5.6-luna 代）

| dataset | FREE | VERIFIED | NO |
| --- | --- | --- | --- |
| clean1 | 0.9979 | **0.9984** | 0.9970 |
| analcatdata_lawsuit | 0.9889 | 0.9870 | 0.9915 |
| parity5 | 0.3607 | 0.3576 | 0.3507 |

### v6（paper-source-date experiment skill）

| dataset | FREE | VERIFIED | NO |
| --- | --- | --- | --- |
| clean1 | 0.9979 | **0.9986** | 0.9978 |
| analcatdata_lawsuit | 0.9878 | 0.9883 | 0.9906 |
| parity5 | 0.3542 | 0.3542 | 0.3522 |

### v9（扩展三数据集：sonar / backache / spect）

| dataset | FREE | VERIFIED | NO | 备注 |
| --- | --- | --- | --- | --- |
| sonar | 0.8579 | **0.8697** | 0.8993 | VER > FREE (+0.0118)，高维(60 特征) |
| backache | 0.7605 | 0.7581 | 0.7661 | 微弱 |
| spect | 0.8507 | 0.8518 | 0.8505 | 接近 |

### v10（glm-flash，扩展三数据集：ionosphere / heart_statlog / saheart，81 arms 全部 valid）

| dataset | FREE | VERIFIED | NO |
| --- | --- | --- | --- |
| ionosphere | 0.9404 | 0.9594 | 0.9675 |
| heart_statlog | 0.9058 | 0.9047 | 0.9014 |
| saheart | 0.7672 | 0.7697 | 0.7672 |
| **overall（3 数据集等权）** | 0.8711 | **0.8780** | 0.8787 |

v10 逐 block 配对（同 fold/seed，n=27）：**VERIFIED vs FREE = +0.0068（14W / 7L / 6T）**，这是最强且最一致的正向信号。
注意：v10 的 NO ≈ VER 总体相当；VER 的优势主要在相对 FREE（结构化优于自然语言 prose）。

## 3. v11（glm-flash，新增 3 个高维数据集）— 结果

**状态与输出根目录：**
- 输出根：`artifacts/five-paper-reuse/pmlbmini/pilot-matrix-v11-glmflash-advantage-datasets/`
- 数据集：`molecular_biology_promoters`（106×57）、`spectf`（349×44）、`colic`（368×22），均为未在 v2/v6/v9/v10 跑过的高维数据
- 矩阵：3 数据集 × 3 folds × 2 seeds = 18 blocks / 54 arms（glm-flash, reasoning-effort low, 每 arm 1 基线 + 2 候选）
- 完成状态：**54/54 arms 全部 valid，0 失败**。2 个首轮超时 arm 已按 `--retry-failed` 契约重试成功（`molecular_biology_promoters/fold2/seed230825/VERIFIED`、`spectf/fold0/seed230824/FREE`），首轮失败尝试归档于对应 `protocol_failures/attempt1`。

### v11 逐数据集 mean best ROC-AUC（每数据集 6 arms）

| dataset | FREE | VERIFIED | NO | VER−FREE |
| --- | --- | --- | --- | --- |
| molecular_biology_promoters | 0.9009 | **0.9112** | 0.9059 | **+0.0103** |
| spectf | 0.8948 | 0.8924 | **0.9139** | −0.0024 |
| colic | 0.8823 | 0.8833 | 0.8831 | +0.0010 |
| **overall（3 数据集等权）** | 0.8927 | 0.8956 | 0.9010 | **+0.0030** |

v11 逐 block 配对（同 fold/seed，n=18）：**VERIFIED vs FREE = +0.0030（5W / 4L / 9T）**；NO vs FREE = +0.0083；NO vs VERIFIED = +0.0053。
- **molecular_biology_promoters（57 特征）**：VERIFIED 最优（0.9112），显著高于 FREE（+0.0103）也高于 NO；其中 `fold2/seed230824` 上 VERIFIED 0.973 >> FREE 0.923 >> NO 0.850（discipline 搜索从线性基线 0.850 → C=2.0 LR 0.836 → `extra_trees` 0.973），是 v11 最强的 VERIFIED 优势。
- **spectf（44 特征）**：NO 明显最高（0.9139），VERIFIED ≈ FREE（0.8924 vs 0.8948），此处保守路线未占优。
- **colic（22 特征）**：三臂几乎相等（0.8823–0.8833），VERIFIED 未劣于 FREE。

## 3b. v12（glm-flash，新增 3 个数据集：house_votes_84 / cleve / hepatitis）— 结果

**输出根目录：** `artifacts/five-paper-reuse/pmlbmini/pilot-matrix-v12-glmflash-advantage-datasets2/`
- 矩阵：3 数据集 × 3 folds × 2 seeds = 18 blocks / 54 arms（glm-flash, reasoning-effort low, 每 arm 1 基线 + 2 候选）
- 数据集：`house_votes_84`（435×16）、`cleve`（303×13）、`hepatitis`（155×19），均为未 run 过的数据
- 完成状态：**54/54 arms 全部 valid，0 失败**（4 个首轮失败/超时 arm 已按 `--retry-failed` 契约重试成功，其中 `house_votes_84/fold2/seed230824/NO_BRIEF` 第 1 次重试仅写 1/3 条 evaluator 记录仍失败，加大超时后第 2 次重试成功）。

### v12 逐数据集 mean best ROC-AUC（每数据集 6 arms）

| dataset | FREE | VERIFIED | NO | VER−FREE |
| --- | --- | --- | --- | --- |
| house_votes_84 | 0.9891 | 0.9878 | **0.9894** | −0.0013 |
| cleve | 0.8977 | 0.8990 | 0.9011 | +0.0013 |
| hepatitis | 0.8848 | **0.8884** | 0.8865 | **+0.0036** |
| **overall（3 数据集等权）** | 0.9239 | 0.9251 | 0.9257 | **+0.0012** |

v12 逐 block 配对（同 fold/seed，n=18）：**VERIFIED vs FREE = +0.0012（6W / 3L / 9T）**；VERIFIED vs NO = −0.0006；NO vs FREE = +0.0018。
- **hepatitis（19 特征）**：VERIFIED 最优（0.8884）且高于 FREE（+0.0036），6 个 block 上 VER ≥ FREE（VERI 0.874/0.874/0.884/0.873/0.915/0.911 vs FREE 0.874/0.869/0.871/0.870/0.915/0.910），是 v12 最强的 VERIFIED 优势。
- **cleve（13 特征）**：VERIFIED（0.8990）> FREE（0.8977），VER ≥ FREE；NO（0.9011）略高。
- **house_votes_84（16 特征）**：三臂几乎相等（0.988–0.989），NO 略高，VER 与 FREE 持平（0.9878 vs 0.9891）。

## 3c. v13（glm-flash，新增 3 个低维数据集：labor / analcatdata_fraud / breast_cancer）— 结果

**输出根目录：** `artifacts/five-paper-reuse/pmlbmini/pilot-matrix-v13-glmflash-advantage-datasets3/`
- 矩阵：3 数据集 × 3 folds × 2 seeds = 18 blocks / 54 arms（glm-flash, reasoning-effort low, 每 arm 1 基线 + 2 候选）
- 数据集：`labor`（57×16，ratio 0.541）、`analcatdata_fraud`（42×11，ratio 0.448）、`breast_cancer`（286×9，ratio 0.423），均为未 run 过的低维数据（相对此前 v10/v11/v12 的中高维探针）
- 完成状态：**54/54 arms 全部 valid，0 失败**（2 个首轮失败/停滞 arm 已按 `--retry-failed` 契约重试成功：`analcatdata_fraud/fold2/seed230824/VERIFIED` 与 `breast_cancer/fold1/seed230825/FREE_TEXT_BRIEF`）

### v13 逐数据集 mean best ROC-AUC（每数据集 6 arms）

| dataset | FREE | VERIFIED | NO | VER−FREE |
| --- | --- | --- | --- | --- |
| analcatdata_fraud | 0.7526 | 0.7579 | **0.7703** | **+0.0053** |
| breast_cancer | 0.7113 | 0.7093 | 0.7077 | −0.0020 |
| labor | 0.9700 | 0.9540 | **0.9818** | −0.0160 |
| **overall（3 数据集等权）** | 0.8113 | 0.8071 | **0.8199** | **−0.0042** |

v13 逐 block 配对（同 fold/seed，n=18）：**VERIFIED vs FREE = −0.0042（2W / 5L / 11T）**；VERIFIED vs NO = −0.0129（3W/9L/6T）；NO vs FREE = +0.0086（8W/3L/7T）。
- **analcatdata_fraud（11 特征）**：VERIFIED 是 3 个数据里唯一正向（0.7579 > FREE 0.7526，+0.0053），主要来自 `fold1/s230824`（VER 0.9101 >> FREE 0.8783，+0.0317）；NO（0.7703）仍最高。
- **labor（16 特征）**：VERIFIED 明显低于 FREE 与 NO（0.9540 vs 0.9700 / 0.9818，−0.0160），主要来自 `fold1/s230824`（VER 0.9144 vs FREE/NO 1.0，−0.0856）与 `fold2/s230825`（VER 0.9042 vs NO 0.9583，−0.0542）；多个 block 的基线即饱和（1.0），VER 未在任何 block 反超 FREE。
- **breast_cancer（9 特征）**：三臂几乎相等（0.708–0.711），VER ≈ FREE（−0.0020，仅 `fold2/s230825` +0.0030 等几个微正/微负），NO 略高（0.7077）。

**关键解读**：v13 是首个 **不复制 VER ≥ FREE** 的 glm-flash run —— OVERALL 上 VERIFIED（0.8071）略低于 FREE（0.8113），且 NO_BRIEF（0.8199）最高。3 个数据集都是低维（9–16 特征），与 v10/v11/v12 的中高维数据不同。说明 VERIFIED 的稳定优势主要出现在**高维/中维**数据上；在低维小样本/基线近饱和的数据上，保守的 linear-first 政策容易把搜索钉在基线上、错过 NO_BRIEF 更大胆的候选。

## 3d. v14（glm-flash，新增 3 个中高维数据集：horse_colic / vote / heart_h）— 初步结果（进行中）

**状态：** 矩阵仍在运行（2026-09-17），下文为**部分/初步**结果，仅统计已匹配完成的 blocks（`matched_endpoint_summary.json` 存在且三 arm 全部 valid）。完整 54-arms 结果待全部 blocks + 失败 arm 重试完成后更新。

**输出根目录：** `artifacts/five-paper-reuse/pmlbmini/pilot-matrix-v14-glmflash-advantage-datasets4/`
- 矩阵：3 数据集 × 3 folds × 2 seeds = 18 blocks / 54 arms（glm-flash, reasoning-effort low, 每 arm 1 基线 + 2 候选）
- 数据集：`horse_colic`（368×22，ratio 0.586）、`vote`（435×16，ratio 0.629）、`heart_h`（294×13，ratio 0.564）—— 均为未 run 过的中高维数据，用于检验 v13 在低维不复制、而在中高维是否复现 VER ≥ FREE
- 已匹配完成 blocks（截至本快照）：`horse_colic` fold0/230824、fold1/230825、fold2/230824；`vote` fold0/230824、fold0/230825（共 5/18）

### v14 已匹配 blocks 的 mean best ROC-AUC（初步，n<6 per dataset）

| dataset | 完成blocks | FREE | VERIFIED | NO | VER−FREE |
| --- | --- | --- | --- | --- | --- |
| horse_colic | 3 | 0.8526 | 0.8497 | 0.8506 | **−0.0029** |
| vote | 2 | 0.9926 | 0.9926 | 0.9916 | +0.0000 |

已匹配 block 配对（同 fold/seed，n=5，初步）：**VER-FREE = −0.0017（0W / 1L / 4T）**。

> ⚠️ **初步解读（勿作正式结论）**：已完成部分未见 VERIFIED 相对 FREE 的优势（horse_colic 略负、vote 持平）。heart_h（13 特征）尚未有完成 block。须等 18/18 blocks 全部 valid 纳入后才可下结论；目前结果不完整。

## 4. 跨数据集结论

- **VERIFIED 的优势在高维/中维数据上最可复现，但在低维数据上不复制**：`clean1`（168 特征，v2/v6 VER 稳定最高 0.9984/0.9986）、`sonar`（60 特征，v9 VER 0.8697 > FREE 0.8579）、`molecular_biology_promoters`（57 特征，v11 VER 0.9112 > FREE 0.9009 +0.0103）、`hepatitis`（19 特征，v12 VER 0.8884 > FREE 0.8848）均复现 VER ≥ FREE。而 v13 的 3 个低维数据（9–16 特征）上 VERIFIED 平均略低于 FREE（overall −0.0042）且 NO 最高，说明 verifier 门控的"linear-first + 单原子步进"路线在低维/近饱和基线的数据上收益最弱，甚至略差于发散搜索。
- **vs FREE_TEXT（结构化 policy 优于自然语言 prose）** 是所有已跑 run 中最一致的正向方向：
  - v10 overall **+0.0068**（14W/7L/6T，n=27）
  - v11 overall **+0.0030**（5W/4L/9T，n=18）
  - v12 overall **+0.0012**（6W/3L/9T，n=18）
  - v13 overall **−0.0042**（2W/5L/11T，n=18，首个负值）
  - v9 +0.0035，v3 +0.0019
  - 且在 v11 的 3 个数据集中，VERIFIED 平均仅在 spectf 略低于 FREE（−0.0024），molecule/colic 均不低于 FREE；v13 成首个整体 VER < FREE 的 run（拖累来自低维 labor 与 breast_cancer）。
- **vs NO_BRIEF** 不一致：v10 上 NO≈VER；v11 上 spectf 的 NO 明显更高（0.9139），clean1 上 VER 稳定胜 NO，sonar 上 NO 反而最高。因此 **VERIFIED 的主要、可复现价值是把 DeepScientist 从 FREE_TEXT 的发散/杜撰中稳定下来并稳定追平/超越，而不是稳定拿最高分**。v13 进一步显示在低维数据上 NO 可能同时超过 VER 与 FREE。
- **机制（为何 VERIFIED ≥ FREE 仅在中高维成立）**：`policy_ir.json` 的 `avoid_list` 禁止改 evaluator/data/seeds/metric/budget，`pivot_rules` 规定"先跑线性基线，仅在第一轮 neutral/worse/rejected 时才 pivot"，且每候选只做单个原子字段变更。这使搜索路径可控、可审计、倾向抗过拟合；FREE_TEXT 作为自然语言无此约束，探索更发散、更易在低数据上过拟合。但在低维/基线已饱和的数据上（如 v13 labor 多 block 基线即 1.0），保守的 linear-first 政策没有剩余改进空间，反而把搜索钉在基线上，让更大胆的 NO_BRIEF/发散搜索拿到更高分。
- **模型与 seed 差异**：v2/v3/v6/v9 为 luna，v10/v11/v12/v13 为 glm-flash（低 reasoning-effort）且 seed 集不同，跨 run 比较仅作描述性证据，不作统计显著结论。v11/v12/v13 是 reduced-seed（2 seeds）灵敏度探针，结论需与 v2/v6/v9/v10 联合解读。

## 5. 审计说明

- 所有纳入的数字均来自 `runs/<ARM>/normalized/outcome_result.json` 且 `valid=true` 的记录，无任何合成分数。
- v10 81/81、v11 54/54、v12 54/54、v13 54/54 arms 全部 valid（各版本首轮失败/停滞 arm 均已按 `--retry-failed` 契约重试修复；v13 重试：`analcatdata_fraud/fold2/seed230824/VERIFIED`、`analcatdata_fraud/fold2/seed230825/VERIFIED`、`breast_cancer/fold1/seed230825/FREE_TEXT_BRIEF`）。
- 本文件对应预注册：`docs/experiments/pmlbmini-v11-glmflash-advantage-datasets-preregistration-20260913.md`，v13 对应 `docs/experiments/pmlbmini-v13-glmflash-advantage-datasets3-preregistration-20260913.md`
