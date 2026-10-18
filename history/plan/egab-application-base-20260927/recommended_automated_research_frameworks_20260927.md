# 自动化科研框架选型推荐（Automated-Research-Framework Recommendations）

日期：2026-09-27
用途：在 ScienceAgentBench 上应用 EGAB 的同时，整理一份面向用户的"自动化科研框架"推荐。
视角：从"知识管理优先注入 + 本地可落地 + 可复现评估"三个维度打分，帮助选择把 EGAB 这类证据引导先验层接在哪些基座上。
依据：`docs/ai-scientist-related-work-inventory.md`（23+ 篇论文盘点）、`docs/egab-related-papers/papers/`、本地 `artifacts/external/` 可运行资产、ScienceAgentBench 应用 pilot 的经验。

---

## 1. 推荐的框架清单（分三层）

### 第一层：Benchmark / 评估层（最易闭环，推荐优先）
| 框架 | 类型 | 为什么推荐 | 本地落地难度 |
|---|---|---|---|
| **ScienceAgentBench**（本次已接入） | 科研 coding benchmark（102 任务，4 领域） | 纯评估闭环，无基座本体部署成本；EGAB 以 `domain_knowledge` 通道做四臂注入最自然；有 `eval_script_name`+`gold_program` 官方判分钩子 | ✅ 已接入 codex+glm-flash |
| MLE-bench / EXP-Bench | Kaggle / 实验复现 benchmark | 端点到客观指标，适合测"知识路由+端点" | 部分（Kaggle 地区受限） |
| MLAgentBench | 研究 agent benchmark | 已在 EGAB pilots 中集成，工具链复用 | ✅ 已集成 |
| AgentHPOBench | HPO 类 agent 评估 | 预算感知维度与 EGAB 强相关 | ✅ 已有 adapter |

### 第二层：可部署的完整 AI-scientist（研究价值最高，工程量大）
| 框架 | 类型 | 为什么推荐 | 备注 |
|---|---|---|---|
| **DeepScientist** | goal-oriented 自主发现 | EGAB 主战场（本地 M5-M8 已验证）；长程 findings 循环与预算感知最契合 | ✅ 本地已集成 |
| AI Scientist / AI Scientist-v2 | 端到端自动科研 | 知名度最高；EGAB 在 tree-search 根节点前注入 prior 最符合定位 | 需部署完整 pipeline |
| Agent Laboratory | HITL 科研实验室 | 文献→实验路由未结构化，是 EGAB 补强的典型弱点 | 需部署 |
| MLR-Copilot | 自主 ML 研究 | idea→实现→执行 agent 化，prior 内隐 | 需部署 |

### 第三层：先验/记忆薄弱、EGAB 补强窗口最大的轻量基座
| 框架 | 弱点 | EGAB 注入点 |
|---|---|---|
| Reflexion | 仅"反思"迭代，无显式文献/方法学先验层 | 反思循环外挂 frozen prior |
| ScienceAgentBench | agent 100% 依赖内隐知识，无先验层 | `domain_knowledge` 通道四臂注入（本次已做） |
| AI co-scientist | 假设生成靠多 agent 内隐 | 在 ideation 前注入带来源的 policy brief |

---

## 2. 三维评分表（1–5，越高越好）

| 框架 | 知识管理弱窗口 | 本地可落地 | 评估可闭环 | 综合 |
|---|---:|---:|---:|---:|
| ScienceAgentBench | 5 | 5 | 4 | **14** |
| DeepScientist | 4 | 5 | 5 | 14 |
| MLAgentBench | 4 | 5 | 4 | 13 |
| Reflexion | 4 | 4 | 4 | 12 |
| AgentHPOBench | 4 | 5 | 5 | 14 |
| Agent Laboratory | 5 | 2 | 3 | 10 |
| AI Scientist-v2 | 4 | 2 | 3 | 9 |
| MLR-Copilot | 4 | 2 | 3 | 9 |

> 注：ScienceAgentBench 完整 benchmark 数据集受 SharePoint 许可限制，本地无法全量落地评估；本 pilot 以机制层评估为主（详见 `scienceagentbench_runs/`）。

---

## 3. 给用户的推荐结论

- **想要最快验证"EGAB 先验注入是否改变 agent 行为"** → 用 **ScienceAgentBench**（本次已给出四臂 adapter + pilot）。
- **想要完整、有说服力的研究闭环** → 用 **DeepScientist**（EGAB 主战场，端点+过程指标齐全）。
- **想研究"知识路由 vs 反思"互补** → 用 **Reflexion**。
- **想要预算感知/HPO 场景** → 用 **AgentHPOBench**。

---

## 4. ScienceAgentBench 应用小结（本次）

- 接入方式：EGAB 四臂注入到 `domain_knowledge` 通道，Agent 后端 = `codex exec --json --model glm-flash`（`engine/codex_engine.py::CodexEngine`）。
- 四臂：
  - `NATIVE`：不注入知识（对应 `use_knowledge=False`）；
  - `DIRECT_CONTENT`：注入原始 `domain_knowledge` 文本；
  - `EGAB_STATIC`：把 `domain_knowledge` 编译成结构化、来源锚定的 EGAB brief（method units + applicability + 决策路由）；
  - `EGAB_SELECTIVE_UPDATE`：EGAB brief + 一次选择性更新契约（冲突才 revise，否则 `no_change` 记账）。
- 评估：机制层（程序可提取 / 语法可编译 / knowledge-usage 覆盖）；官方 GPT-4o judge + 完整 benchmark 受限于无 OpenAI key 与许可数据，未做假评分，已如实记录局限。

## 5. 下一步建议
- 扩到多实例跨领域对照（每臂 3–4 个实例）。
- 若可取得 benchmark 数据集/评估脚本：补 `eval_script_name` 运行 + 输出文件校验，再汇总官方指标。
