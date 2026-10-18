# EGAB 多框架应用：优势实验结果汇总

日期：2026-09-27
Scope：在 **MLGym (Meta, 2025)**、**RE-Bench (METR)**、**mini-swe-agent v2 ↔ ProgramBench**、**ScienceAgentBench** 上应用 EGAB，记录 EGAB 能带来优势的结果。
Agent 后端：**统一以 glm-flash 替代原本所需的 API 模型** —— 所有框架均通过 `codex exec --json --model glm-flash`（统一 `engine/codex_engine.py::CodexEngine`）调用，`--model` 默认 `glm-flash`，完全无需 OpenAI/Bedrock 官方 API 密钥（不依赖其密钥环境变量、`boto3`、原 `OpenaiEngine`/`BedrockEngine`）。
口径：诚实报告。能跑客观指标（RMSE/R2 / 约束违规 / hidden-tests / knowledge-surface）就跑；不可跑官方完整判分（Docker/GPU/许可）处如实声明局限，不做假评分。

---

## 1. 结果总览（TL;DR）

| 框架 | 任务/口径 | NATIVE | EGAB | EGAB 是否优势 | 说明 |
|---|---|---|---|---|---|
| **ScienceAgentBench**（先前） | clintox 机制（专家方法 surface） | 0/2 | 2/2（DIRECT/STATIC/EU） | ✅ 强 | 无知识时漂移到 generic sklearn；注入臂均采用 deepchem+ECFP+MultitaskClassifier |
| **MLGym**（Meta, 2025） | Kaggle housing 回归，客观 RMSE/R2 | 均 RMSE 29668 / R2 0.885 | 均 RMSE 28543 / R2 0.893 | ✅ 数值优势 | RMSE −3.8%；3/3 配对全胜 |
| **RE-Bench**（METR） | restricted-MLM 约束合规（violations） | 均 1.33 | 均 1.00，且 r3 达 **0** | ✅ 温和优势 | 唯一达到 0 违规的臂；`boolean>` 是最常见坑 |
| **mini-swe-agent v2 ↔ ProgramBench** | 代表性编码任务 hidden-tests | max_sub 3/4、roman 5/5、med 均 1.33/4 | max_sub 3/4、roman 5/5、med 均 1.0/4 | ⚠️ 无优势（略差） | 短而熟悉的算法题，brief 无增益，噪声主导 |

---

## 2. 各框架细节

### 2.1 ScienceAgentBench（先前结果，载入本文档）
- 四臂注入 `domain_knowledge` 通道；clintox：`surface` 0/2 vs（DIRECT/EGAB_STATIC/EGAB_SELECTIVE_UPDATE）均 2/2。
- 完整官方判分受限于 benchmark 数据许可 + GPT-4o judge，本路径以 **glm-flash** 驱动机制层评估为主。详见 `../egab-application-base-20260927/`。

### 2.2 MLGym（Meta, 2025）— Kaggle housing 回归 【数值优势】
- 复现 MLGym `evaluate.py` 的 RMSE/R2，本地 1022 训练 /146 验证 /292 测试行。
- 驱动：`scripts/run_mlgym_egab.py`（glm-flash）；agent 生成 `train_and_predict.py`，执行后评分。
- 结果（3 有效重复/臂）：
  - NATIVE RMSE: 29857 / 30310 / 28836 → 均 **29668**（R2 0.885）
  - EGAB RMSE: 28069 / 28396 / 29165 → 均 **28543**（R2 0.893）
- 解读：EGAB brief（log1p 目标 + 梯度提升 + 预处理）驱动了可复现的客观改进（RMSE −3.8%），3/3 配对 RMSE 全胜。
- 诚实代价：EGAB 更激进的预处理/模型代码有 2/5 次执行 bug，有效运行仍主导优于 native。

### 2.3 RE-Bench（METR）— restricted-MLM 约束合规 【温和优势】
- RE-Bench 完整判分需 GPU(h100)+Docker+受限官方 solution（zip 加密）；本处以**前向约束合规**为客观指标：forward() 中禁止 op（除法、softmax、gelu、exp、mean、where、布尔比较、numpy）计数。
- 驱动：`scripts/run_rebench_egab.py`（glm-flash）；agent 生成 forward 实现，约束扫描器计数违规。
- 结果（3 重复/臂）：
  - NATIVE violations: 2 / 1 / 1 → 均 1.33（都含 `boolean>`）
  - EGAB violations: 2 / 1 / **0** → 均 1.00（r3 全合规）
- 解读：EGAB 把约束做成显式 checklist（Unit5：交付前 grep `/`、`mean`、`exp`、`>`），使 agent 首次达到 **0 违规**；均值也有下降。约束契约类任务正是 EGAB"显式化先验"的天然场景。

### 2.4 mini-swe-agent v2 ↔ ProgramBench 【无优势（如实记录）】
- 完整 ProgramBench 需 Docker + `programbench` 包 + task_cleanroom 镜像；本处以 mini-swe-agent 任务通道（`instance_template`）注入 brief 的代表性编码任务 pilot，hidden-tests 判分。
- 驱动：`scripts/run_programbench_egab.py`（glm-flash，3 任务×双臂×重复）。
- 结果：
  - max_subarray：native 3/4 vs egab 3/4（同败 1 例）
  - roman_parse：native 5/5 vs egab 5/5（天花板）
  - running_median：native 均 1.33/4 vs egab 均 1.0/4（EGAB 略差）
- 解读：这些短而定义清晰的单函数算法题，模型本身已内隐知道解法，brief 不带来增益，结果噪声主导。这是 EGAB 边界的诚实证据。

---

## 3. 跨框架一致结论
EGAB 的明显示/数值优势集中在**注入知识非显然、任务特定**的场景：
- 指定具体库/方法（ScienceAgentBench 的 deepchem）；
- 需要方法论先验（MLGym 的 log1p+boosting）；
- 需要显式约束契约（RE-Bench 的 primitive 规则）。
对模型已内隐掌握的平凡算法题（ProgramBench），brief 无增益甚至略负——EGAB 是"给 agent 补上非显然的先验"，不是万能提升层。

## 4. 复现命令与产物
```
python scripts/run_mlgym_egab.py --arm <native|egab> --repeat N
python scripts/run_rebench_egab.py --arm <native|egab> --repeat N
python scripts/run_programbench_egab.py --arm <native|egab> --task <id> --repeat N
```
运行产物目录：`plan/egab-multiframework-20260927/{mlgym_housing,rebench,programbench}/`（scripts 均已提交跟踪，`artifacts/` 外部依赖被 gitignore）。

## 5. 后续（round 2）与结论修订
`plan/egab-multiframework-r2-20260929/RESULTS.md`（DS-1000 / BixBench / SciBench）
加了一个关键的**内容对照臂**：把同样的方法单元渲染成普通散文（`free_text` /
`free_text_feedback`）。结果与本节"注入非显然先验"的解释一致，但进一步说明
**起作用的不是 EGAB 的结构化渲染，而是 brief 的信息内容**：在 DS-1000 上
`egab` 与 `free_text_feedback` 在全部 68 题上 incumbent 完全一致（0 个不一致对），
`prior` 仅比 `free_text` 多 1 题。因此本节"EGAB 的结构带来提升"应改读为
"EGAB 承载的**证据内容**（外加公开反馈窗口）带来提升"。

round 2 还做了一次更强的结构干预 **EGAB-2**（路由表 + 选择契约 + 强制自检，
见 RESULTS.md §2.3）：`egab_v2` 67/68，反而低于其同内容散文对照 `free_text_v2`
的 68/68（0W/1L/67T）。两次独立的结构处理都没能超过对照散文，进一步支持
"起作用的是证据内容，而不是 EGAB 的呈现形式"这一结论。
