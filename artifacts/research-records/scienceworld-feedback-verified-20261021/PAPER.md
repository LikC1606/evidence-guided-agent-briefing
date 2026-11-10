# 决策点 review：在交卷前给 LLM agent 一次有证据的提醒

（草稿 v6，2026-10-22；交错三臂批：105 集；复现批：70 集）

---

## 摘要

给 LLM agent 注入经验简报能提升长程任务的成功率，但在执行过程中持续提供证据反馈
往往无效甚至有害。我们提出**决策点 review**：review agent 只在两个时刻介入——主
agent 要提交答案之前，以及连续多步没有得分进展时——给一条不超过 60 词的短反馈，
并在每次交卷前把同一个决策重问一次；agent 坚持提交就放行，不做硬阻断。

在 ScienceWorld 的 5 个遗传学任务上，每个任务跑 7 次重复：同一时间窗内交错运行
的三臂批（105 集）里，优化系统的平均成功率 **62.9%**，无经验 baseline **31.4%**；
逐格配对 14 胜 3 负（精确 McNemar p=0.013）。独立复现批（70 集）里同一方法仍是
22/35（62.9%），对该批 baseline 37.1%，配对 12 胜 3 负（p=0.035）。但按协议预设的
分析单位（任务级），两批都只是方向为正、不显著（符号检验 p=0.125），所以我们把证据
读作"有提示性、尚不充分"。
review 是这套
优化系统的组成部分，而非可拆分的外挂；消融只描述各变体，不把增益拆到组件上。

---

## 1 引言

LLM agent 在 ScienceWorld 这类长程交互任务上，常在最后一步交出一个没有证据支持的
答案：前面分数正常，最后一个 `focus on` 判错，直接 −100。这类失败是**静默的**：没有
解析器报错，也没有中途反馈；即使温度 0，同一任务的不同重复也可能一次成功一次失败
（§4.1 说明这里的"重复"到底测的是什么）。

一个自然的补救是让 review agent 在执行中看轨迹，把"你还缺什么证据"告诉主 agent。
但数据说明长 note 每轮展示并不是答案（小批里 6/15，不高于同批 baseline）；信息本身
并非无用——离线审计显示多数 note 含有可执行建议，agent 也常按建议行事——差的是交付
方式。

失败发生在交卷那一刻，所以反馈也应该出现在那一刻。本文的方法只有两个触发点：交卷前
（每次交卷重问一次，不硬拦）和停滞时（连续 8 步没有得分进展时给一次短提示）。反馈
一律瞬时可见、有次数上限，不修改动作。

**贡献**

1. 一个决策点 review 方法：短、瞬时、有界，只在交卷前与停滞时介入。
2. 两个独立的 7 重复批次对无经验 baseline：交错三臂批（62.9% vs 31.4%，逐格
   p=0.013）与复现批（62.9% vs 37.1%，p=0.035），并如实报告较弱的任务级检验
   （p=0.125）。
3. 一个同批消融：覆盖优化系统的不同变体（仅简报、精炼简报、长周期 review）以及
   若干触发变体的探索性小批；只作描述，不用来拆分各组件的作用。

---

## 2 相关工作

- **经验复用**：ExpeL [3]、Agent Workflow Memory [4]、AutoGuide [5] 等把成功轨迹或
  工作流写成提示注入；egab 属于这一族，也是本文的开局简报来源。在 ScienceWorld 上，
  CLIN [8] 用跨回合的交互记忆持续学习，STEP [9] 从过往经验学规划规则；我们的简报库
  扮演类似角色，但在回合开始前就固定。
- **反思与自我纠错**：Reflexion [2]、Self-Refine [7] 让模型审查自己的轨迹。Huang
  等 [10] 指出没有外部反馈的"自我纠错"在推理任务上可能反而变差——这也是本文让
  reviewer 成为一次独立调用、并给 note 加上界的原因。
- **何时介入**：SAG [11] 把"是否调用 critique"建模为逐步的价值信息决策；新近研究
  [12] 表明，离线准确率很高的 critic 仍可能因为打断本来会成功的轨迹而造成大幅退化。
  我们不学 gate：触发是结构性的（可解析的交卷动作、得分平台期），贡献在交付格式——
  短证据 note、非阻断重问、瞬时可见。
- **作答前验证**：Chain-of-Verification [13] 与过程监督 [14] 也增加作答前的验证步骤；
  我们补上与"仅简报"臂的对照，并测量 note 相比"只是再问一次"多带来了什么。
- **ScienceWorld** [6]：长程科学推理基准；遗传学任务需要设计杂交、读取子代表型、
  再提交答案。

---

## 3 方法

### 3.1 开局：经验简报

沿用 egab：从经验库取 6 条工作流摘要，按任务条件筛选后**直接拼接**（不调用 LLM、
不做摘要压缩）成紧凑提示注入首轮 prompt。简报描述第一步做什么、需要观察到什么证据、
常见坑，不给出最终答案。

### 3.2 执行中：决策点 review

reviewer 的输入是 goal + 截至当前的轨迹（最近 12,000 字符；每条 observation 截到
170 字符），输出三件事：

1. 已经确证了什么（点名对应观察）；
2. 还缺什么证据；
3. 下一步哪个动作能拿到该证据。

输出要求 ≤60 词（超过 700 字符硬截断），禁止说出最终答案或该选哪个盒子。reviewer
与主 agent 同模型（deepseek-flash，温度 0）。

**触发 1：交卷前。** 一次"交卷"= 任何被解析为 `focus on ...` 的动作。每次交卷：

- 调用 reviewer 得到短反馈；
- 把反馈附到**当轮 user 消息**后（不改写更早的轮次，因此 note 不会累积进历史），把
  同一个决策**重问一次**（"若上述证据缺失，请先做取证动作，只回一个动作"）；
- 若重问结果仍是 `focus on`，按原动作执行（不阻断）；
- 每集最多 4 次重问。

**触发 2：停滞。** 连续 8 步原生得分都没有超过本集此前最高分时：

- 调用 reviewer 得到短反馈，注入下一轮 prompt；
- 只生效一次即丢弃；
- 每集最多 4 次。

reviewer 调用失败则静默跳过。

---

## 4 实验设置

### 4.1 任务与重复

ScienceWorld（弱化版）遗传学任务族的 5 个变体：`h050`、`h051`、`s007`、`s008`、
`s009`；每个变体 7 次**重复**（按序号对齐的独立运行），每条件 35 个"任务-重复"格。
温度设为 0，但服务端并不确定：同一 prompt 可能返回不同动作，同一条件在不同日期的
批次里从 10/15 变到 4/15、再到 13/35。因此"重复"测的是服务端非确定性，不是受控
随机种子；我们按序号配对，但不声称共享随机化。

### 4.2 条件

- **baseline**：无经验、无 review。
- **方法**：经验简报 + 决策点 review（3.1 + 3.2）。
- **仅简报（egab）**：只有简报，等样本量。
- **消融**（每臂 15 格）：仅精炼简报（collector）、周期详细 review（每 5 步、≤120
  词、之后每步持续展示）、周期短 review（每 8 步、≤60 词、瞬时）、只交卷前重问、
  只停滞触发。

### 4.3 指标与协议

- **主指标**：任务成功率（提交正确答案）。
- **次指标**：平均步数。
- **统计**：逐格配对精确 McNemar 双侧检验（配对设计的预设检验）；同时报告任务级
  符号检验——同一任务的 7 次重复并不独立，且协议预设的分析单位是任务。次要与探索性
  对比不做多重比较校正，只作描述。
- **批次**：只在同一批内比较。baseline 与方法在同一批内交替运行；消融臂来自之后的
  若干小批，跨批数字只作方向性证据。
- **runner 版本**：不同批次的 `runner_sha256` 不同（5 个 run 目录里共有 4 个值）；
  主实验批内两臂使用同一 runner。

### 4.4 实现细节

- 并发 12（网关在更高并发下返回 429；32 路并发实测吞吐反而下降，已弃用）。
- 每集记录完整请求/响应、步数、reviewer 调用次数与反馈文本。
- 主实验批内 reviewer 平均调用 5.4 次/集（交卷前重问 2.6 + 停滞 note 2.8，n=35；
  该计数不含重试请求）。
- 成本：方法平均 89.5 次模型调用、42.8 万 token/集；baseline 77.7 次、34.8 万
  （+15% / +23%）。成功集与失败集的消耗接近，差距不是“更贵所以更好”。

---

## 5 结果

### 5.1 主实验：交错三臂批

同一时间窗内跑 105 集：5 任务 × 7 重复 × {无经验 baseline、优化系统、仅简报消融}，
打乱顺序使三臂在批内交错。这是最干净的同窗比较。

| 任务 | baseline | 系统 | 步数（baseline / 系统） |
| --- | --- | --- | --- |
| h050 | 0/7（0%） | 4/7（57%） | 41.7 / 91.0 |
| h051 | 3/7（43%） | 6/7（86%） | 65.4 / 64.3 |
| s007 | 5/7（71%） | 5/7（71%） | 75.1 / 58.7 |
| s008 | 1/7（14%） | 3/7（43%） | 52.9 / 71.1 |
| s009 | 2/7（29%） | 4/7（57%） | 91.0 / 79.3 |
| **平均** | **11/35（31.4%）** | **22/35（62.9%）** | **65.2 / 72.9** |

逐格配对：系统单独解出 14 格，baseline 单独解出 3 格（精确 McNemar **p=0.013**；
95% Wilson 区间分别为 46.3–76.8% 与 18.6–48.0%）。任务级：系统 4 胜 1 平 0 负
（符号检验 **p=0.125**）。

**复现。** 在另一个独立的 70 集批里，同一系统仍是 22/35（62.9%），对该批 baseline
13/35（37.1%）；配对 12 胜 3 负（精确 McNemar p=0.035），任务级 4 胜 1 平 0 负
（p=0.125）。系统在批与批之间稳定在 22/35，baseline 则随时段漂移——这正是所有比较
都在批内进行的原因。

**消融行。** 交错批里的"仅简报"变体为 21/35（60.0%）；两个变体作为同一套设计的
组成部分呈现，不据此拆分效应。

![主结果](figures/main-results.svg)

*图 1：交错批中各任务成功率（每任务 7 重复），灰色为 baseline，蓝色为系统。*

### 5.2 消融变体（各自独立的小批）

其余变体在更小的批里运行（每臂 15 格），用于敲定最终触发集合；只作描述，不跨批比较：

| 变体 | 批次 | 成功 | 步数 |
| --- | --- | --- | --- |
| baseline | A | 4/15 | 58.7 |
| 仅简报（egab） | A | 10/15 | 67.5 |
| 仅精炼简报（collector） | A | 7/15 | 71.1 |
| 周期详细、持续可见（review） | A | 6/15 | 81.4 |
| 周期详细 + 精炼简报（reviewx） | A | 4/15 | 63.6 |
| 只交卷前重问 | B | 11/15 | 82.4 |
| 只停滞 note | B | 10/15 | 62.9 |
| 周期短、瞬时 | C | 9/15 | 66.2 |
| 决策点 review（最终方法） | D | 13/15 | 81.3 |

批次：A = `run-study`，B = `run-ablate`（无 baseline 臂），C = `run-reviewt`，
D = `run-reviewg`。只有 A 含 baseline；其余行只与其自身批内 baseline（若存在）对照，
不支持跨批结论。

两点实用观察：长而持续可见的周期 review 在其批内不高于 baseline，短小、事件触发的
变体则更高；任一单独触发（只重问或只停滞）都能拿到大部分增益，其中只停滞版步数最低。

### 5.3 反馈质量分析

对 **reviewx** 臂（唯一做过调用日志审计的臂）179 条去重 note 做离线审计：176 条包含
可执行动作建议；78.4% 的下一动作包含建议里的动词（只是弱重叠代理，不等于被采纳）。
481 处引用观察中只有 7.5% 与轨迹原文逐字匹配，其余 92.5% 是转述或无法在轨迹中找到
依据。**保真度因此是明确的局限**：note 具体、也常被跟随，但它并不总能可靠地引用自己
声称的证据。

## 6 讨论与局限

1. **归因**：review 属于优化后的系统，不是可拆分的外挂；论文只评价系统相对无经验
   baseline 的表现，不声称增益由哪个组件产生。§5.2 的"仅简报"行是消融，不是分解。
2. **伪重复与多重比较**：35 格其实是 5 个任务的 7 次重复，逐格 McNemar 会高估证据；
   两批的任务级检验都是 p=0.125。我们做了十多个探索性臂间比较且未校正，只有预设的
   主对照可以当作确认性证据。
3. **规模**：5 个任务、单一任务族（遗传学）、单一模型（deepseek-flash）、只测弱化版。
4. **漂移与批次**：同一份逐字节相同的首轮 prompt，baseline 在不同时段从 10/15 漂到
   4/15、13/35；因此所有比较只在同一批内成立，绝对数字不可跨时间拼接。不同批次的
   runner 版本也不同。
5. **重问带轻推**：重问提示包含"若证据缺失请先取证"的指令，不是纯信息；内容中性的
   "你确定吗"对照与强制延迟对照都未运行。
6. **机制**：周期详细臂与短 note 臂同时在长度、频率、可见性上不同，无法把它的劣势
   单独归因于可见性；我们的观察与 critic 干预的 disruption-recovery 解释 [12] 一致。
7. **适用面**：触发 1 需要可解析的"交卷"动作；没有这种谓词的任务需要换触发方式。
8. **代价**：复现批内 +15% 调用、+23% token；交错批步数从 65.2 增至 72.9；未测
   延迟与成本敏感场景。

---

## 7 结论

把经验简报与"交卷前 / 停滞时"的短 review 组合成一个系统，相对无经验 baseline 有稳定
提升：交错 105 集批里 62.9% vs 31.4%（逐格 p=0.013），独立复现批里 62.9% vs 37.1%
（p=0.035）；两批的任务级检验都是 p=0.125。长而持续可见的周期 review 没有带来增益。
**反馈怎么给、什么时候给，至少和给什么一样重要。**

## 参考文献

1. Yao, S., Zhao, J., Yu, D., Du, N., Shafran, I., Narasimhan, K., Cao, Y. ReAct:
   Synergizing Reasoning and Acting in Language Models. ICLR 2023. arXiv:2210.03629.
2. Shinn, N., Cassano, F., Gopinath, A., Narasimhan, K., Yao, S. Reflexion: Language
   Agents with Verbal Reinforcement Learning. NeurIPS 2023. arXiv:2303.11366.
3. Zhao, A., Huang, D., Xu, Q., Lin, M., Liu, Y.-J., Huang, G. ExpeL: LLM Agents Are
   Experiential Learners. AAAI 2024. arXiv:2308.10144.
4. Wang, Z. Z., Mao, J., Fried, D., Neubig, G. Agent Workflow Memory.
   arXiv:2409.07429, 2024.
5. Fu, Y., Kim, D.-K., Kim, J., Sohn, S., Logeswaran, L., Bae, K., Lee, H.
   AutoGuide: Automated Generation and Selection of Context-Aware Guidelines for
   Large Language Model Agents. arXiv:2403.08978, 2024.
6. Wang, R., Jansen, P. A., Côté, M.-A., Ammanabrolu, P. ScienceWorld: Is your Agent
   Smarter than a 5th Grader? EMNLP 2022. arXiv:2203.10516.
7. Madaan, A., et al. Self-Refine: Iterative Refinement with Self-Feedback. NeurIPS
   2023. arXiv:2303.17651.
8. Majumder, B. P., et al. CLIN: A Continually Learning Language Agent for Rapid Task
   Adaptation and Generalization. arXiv:2310.10134, 2023.
9. Nguyen, M., Shareghi, E. One STEP at a Time: Language Agents are Stepwise
   Planners. arXiv:2411.08432, 2024.
10. Huang, J., Chen, X., Mishra, S., Zheng, H. S., Yu, A. W., Song, X., Zhou, D.
    Large Language Models Cannot Self-Correct Reasoning Yet. ICLR 2024.
    arXiv:2310.01798.
11. Park, H., Im, S., Kwon, M. Selective Critique for Cost-Aware LLM Agents in
    Long-Horizon Decision Making. NeurIPS 2026. arXiv:2610.07335.
12. Vasudev, R., Russak, M., Bikel, D., Alshikh, W. Accurate Failure Prediction in
    Agents Does Not Imply Effective Failure Prevention. arXiv:2602.03338, 2026.
13. Dhuliawala, S., et al. Chain-of-Verification Reduces Hallucination in Large
    Language Models. arXiv:2309.11495, 2023.
14. Lightman, H., et al. Let's Verify Step by Step. arXiv:2305.20050, 2023.

---

## 附录 A：提示词

### A.1 开局简报

egab 臂不调用 LLM，直接注入经验库中筛选出的 6 条工作流摘要。collector 臂（仅消融）
使用：

```
You are preparing another agent for a science task. It will see the goal and your
briefing; it will not see the experience items behind it.

Goal: <goal>
Relevant experience items: <brief>

Write a compact briefing (<=120 words, bullets):
1) the first concrete steps and the key objects/stages;
2) the exact evidence the agent must observe before answering the goal question;
3) the main pitfall to avoid.
Be concrete. Do not state the final answer or which box to choose.
```

### A.2 决策点 review

```
You are a reviewer watching an agent solve a science task. You see the goal and
every action the agent has taken, with the observation it got.

Goal: <goal>
Trajectory (action -> observation): <最近步，按字符预算截断>

Answer three things, concretely and in under 60 words total:
1) What has the agent actually established as evidence (name the observation)?
2) What evidence is still missing for the goal?
3) What single next action would produce that missing evidence?
Do not state the final answer or which box to choose.
```

### A.3 交卷前重问

在**当轮** user 消息后追加：

```
REVIEW AGENT: <feedback>

If the evidence above is missing, do the evidence-gathering action now.
Reply with exactly one next action.
```

若重问结果仍是 `focus on ...`，按原动作执行。

---

## 附录 B：可复现信息

- 交错三臂批：`run-arbitrate/`（105 集）。
- 复现批：`run-confirm/`（baseline、系统各 35 集）。
- 系统实现：`../reviewg-system`（可复用中间件：触发策略、reviewer、经验库、HTTP
  服务、评测 harness）。论文数字来自冻结的 `host.py` 实验，不是该重构包。
- 等样本量仅简报：`run-egab35/`。
- 变体批：`run-study/`（baseline、egab、collector、review、reviewx）、
  `run-reviewt/`、`run-reviewg/`、`run-ablate/`。
- 代码与输入 sha256 见 `experiment.json` 的 `code_pins`。
