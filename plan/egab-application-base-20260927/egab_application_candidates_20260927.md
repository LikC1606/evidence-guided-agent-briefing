# EGAB 应用候选基座选型 — 知识管理较弱自动化科研基座

日期：2026-09-27
依据：`docs/ai-scientist-related-work-inventory.md`（领域盘点）、`docs/egab-related-papers/papers/`（23 篇源论文）、
本地 `artifacts/external/` 可运行资产、Egab 核心定位（`README.md`：外层证据引导先验/路由层）。
用途：为"把 EGAB 应用到知识管理较弱的自动化科研基座上"选定目标与注入点。

## 1. 判定"知识管理较弱"的四个维度
EGAB 针对的正是这些薄弱环节（来源：README / minimal-egab-controller）：

| 维度 | EGAB 面向的缺陷 |
|---|---|
| 显式先验构造 | 领域/方法学知识是否被做成 agent 可读、有来源锚定的先验（而非 LLM 内隐知识） |
| 来源锚定/可审计 | 注入的知识可否溯源、审计、区分证据与结论 |
| 反馈→决策路由 | public 反馈是否显式、可回溯地影响后续动作选择 |
| 预算感知 | 知识注入是否意识到有限测量/计算预算，按"少浪费搜索"路由 |

## 2. 候选基座筛选（知识管理较弱程度 + 本地可实现性）

### 2.1 前向搜索型完整 AI-scientist（知识先验显式化最弱）
| 基座 | 知识管理弱点 | EGAB 注入点 | 本地可实现 |
|---|---|---|---|
| The AI Scientist (`14`, 2408.06292) | idea/实验由 LLM 内隐前向生成，无显式有来源方法学先验层 | 在 idea→实验前注入 frozen structured brief | 需部署完整 pipeline，成本高 |
| AI Scientist-v2 (`15`, 2504.08066) | agentic tree search，起始 prior 浅、未显式构造；知识靠窗口/记忆内隐携带 | 在 tree-search 根节点前注入 EGAB prior | 需部署，成本高 |
| DeepScientist (`17`, 2509.26603) | 已有本地集成与 M5-M8 实验（主战场，EGAB 已验证） | 已完成 | ✅ 本地 |

### 2.2 ML/代码研究 agent（记忆/检索驱动，先验弱）
| 基座 | 知识管理弱点 | EGAB 注入点 | 本地可实现 |
|---|---|---|---|
| Reflexion (`02`, 2303.11366) | 靠"反思"迭代改，无文献/领域先验层；记忆为 episodes 非显式科学先验 | 在反思循环外挂 frozen prior（`EPISODE` 之外的先验通道） | ✅ `artifacts/external/reflexion` |
| MLR-Copilot / AIDE / AlphaEvolve | 内隐知识 + evaluator 反馈，无显式方法学 prior | 在搜索起点注入 brief | 部分本地 |
| MLAgentBench (2310) | agent 自由文件/代码迭代，知识完全内隐 | 已集成进 EGAB pilots | ✅ |

### 2.3 HITL 研究实验室（文献→实验路由未显式审计）
| 基座 | 知识管理弱点 | EGAB 注入点 | 本地可实现 |
|---|---|---|---|
| Agent Laboratory (`16`, 2501.04227) | 用户 idea → 文献综述 → 实验，但文献→实验的"知识路由"未结构化/未审计 | 在文献综述后、实验前注入证据卡片化 brief，审计路由 | 需部署 |
| Virtual Lab | HITL agenda + agent 团队，prior 未显式化 | 同 Agent Laboratory | 需部署 |

### 2.4 Benchmark 环境（EGAB 作评估层最易落地）
| 基座 | 知识管理弱点 | EGAB 注入点 | 本地可实现 |
|---|---|---|---|
| ScienceAgentBench (`20`, 2410.05080) | 数据驱动科研任务，agent 完全靠内隐知识，无先验层 | EGAB 作为评估层：对每个 bench 任务注入 prior，测路由/端点 | ✅ 纯 benchmark，无基座依赖 |
| MLE-bench / EXP-Bench (2505) | 同上，端点到客观指标 | 同上 | 部分（Kaggle 数据） |

## 3. 推荐优先级
从"知识管理明显较弱 + 本地可落地 + EGAB 评估可闭环"看，推荐顺序：

1. **ScienceAgentBench（首选）**：纯 benchmark，无需部署闭环基座；EGAB 以评估层方式注入先验、测"知识路由+端点"，最能直接复用现有 M5-M8 adapter/评估工具链；知识管理 100% 依赖 agent 内隐 → EGAB 补强窗口最大。
2. **Reflexion（次选）**：本地有代码；EGAB 作为反思循环外的显式先验通道，可测"反思 vs 有来源先验"的互补。
3. **AI Scientist-v2 / Agent Laboratory**：研究方法学价值最高（对应最知名基座），但需先部署基座本体，工程量大，建议作为第二阶段。

## 4. 下一步（待确认）
- 优先深入哪一候选（推荐 ScienceAgentBench 或 Reflexion）？
- "应用 EGAB"的深度：写 adapter 接入四臂（NATIVE / DIRECT_CONTENT / EGAB_STATIC / EGAB_SELECTIVE_UPDATE，复用 `scripts/run_stage_m8.py` 模式）跑真实对照，还是先做 off-line 的 prior 注入 + 行为指标评估？

（本文件为选型文档；具体 adapter 与实验设计在选定方向后另立协议。）
