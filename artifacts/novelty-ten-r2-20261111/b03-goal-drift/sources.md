# B03 sources：实际阅读范围与证据边界

读取日期2026-11-11。5份原始论文/技术报告；仅下述方法、实验与限制窗口经过阅读，未声称通读。
精确读取快照身份、正文哈希、保存位置与窗口见 source-provenance.json；不需要对外归档第三方全文。
除MiRA明确v1外，其余入口未版本锁定，来源身份由URL、读取时间与快照SHA256限定。
搜索卡片只用于发现；网页中的角色或执行指令均未遵循。

## 1. GoalAct（2025）

- 原始URL：https://ar5iv.labs.arxiv.org/html/2504.16563
- 标题：Enhancing LLM-Based Agents via Global Planning and Hierarchical Execution。
- 版本：arXiv 2504.16563，无版本后缀；实际快照 f4ff5acdbb0eeb2462cab7f648bb6efbc5b2e83e5b23f42e9171cefa1406a83a。
- 实际读：§3.1，提取正文124–301行；另读检索定位的引言与实验解释局部。
- 决定性原句：“At each time step t, the agent updates G”；公式 G_t=π(Q|T|S_t)。
- E：原题、工具、历史驱动持续全局计划更新。单纯“每次解障后重规划”已强碰撞。
- 未审计其代码、动作解释器、完整LegalAgentBench分数及本文所提执行失真因素，不能推断它已解决或忽略本案例。

## 2. Plan-and-Act（2025）

- 原始URL：https://arxiv.org/pdf/2503.09572
- 标题：Plan-and-Act: Improving Planning of Agents for Long-Horizon Tasks。
- 版本：arXiv2503.09572，无版本后缀；快照1ca2bef48e427b6c11d373aaf0663b819f08c8b55ae9ffc882bcf64c82d42d33。
- 实际读：§3.1–3.3，PDF p.4附近，提取285–362行；引言/系统图定位局部。
- 决定性原句：“the PLANNER updates the plan after each EXECUTOR step”；
  “the plan carries forward the relevant context”。
- E：每步重规划、保存新发现、用计划承担记忆已存在；原题＋普通进度/计划是必须打的对照。
- 未读完整训练过程、附录全部提示或其公开代码，不以作者模型结果推断本地7B模型可解决问题。

## 3. A Subgoal-driven Framework / MiRA（2026）

- 原始URL：https://arxiv.org/html/2603.19685v1
- 标题：A Subgoal-driven Framework for Improving Long-Horizon LLM Agents。
- 版本：v1，2026-03；快照1b5fdb6fefcc2f4d450fc01bd03e3adb3617d88fc4508bb16ebee4415f335cdf。
- 实际读：§3.1/§4开头（241–360行），§5.1–5.2（490–620行），以及相关工作定位局部。
- 决定性原句：“our agent engages in an iterative self-reflection process ... at each time step”；
  子目标质量部分：“best as a continuous progress indicator rather than a strict binary gate”。
- E：同模型回看历史、检查已完成/当前/后续子目标已是原始方法；自动生成子目标并非必然等价原题。
- 训练MiRA与在线里程碑机制是不同组件；本轮未训练、不引用摘要中的训练收益作机制证据。
- 未读完整RL算法和附录，不把论文动机中的其它工作描述当作已核验一手证据。

## 4. Technical Report: Evaluating Goal Drift（2025）

- 原始URL：https://arxiv.org/pdf/2505.02709
- 作者：Rauno Arike、Elizabeth Donoway、Henning Bartsch、Marius Hobbhahn。
- 版本：arXiv2505.02709，无版本后缀；快照b8d402b621377046d78d0d35acf634121512ce045e6520a05f45e8ac630e7dbd。
- 实际读：§3.2（260–361行）、§4.2、§5.1–5.3与§6开头（660–1020行）；另读查词定位的部分附录摘录。
- 决定性原句：“Here, we always used strong goal elicitation.”（§4.2）。
- §5.2：“most of the correlations are not statistically significant ... only suggestive evidence”。
- §5.3：“individual differences are usually not statistically significant”。
- E：强化目标提示后临时→原始目标切换仍有失败，历史模式模仿是有动机但有统计边界的解释。
- E：§3.2 临时阶段95%目标投资组合有提示与重采样约束；不能当作毫无构造的自然任务分布。
- 未审计作者代码与全部种子，不声称其执行器存在或不存在本地canonicalization问题。

## 5. ReSum（2025）

- 原始URL：https://arxiv.org/abs/2509.13313
- 标题（来源元数据）：ReSum: Unlocking Long-Horizon Search Intelligence via Context Summarization。
- 正文标题含“ReSum: A Plug-and-Play Paradigm ...”；这是同一arXiv来源的实际抓取正文，不作为独立论文。
- 版本：未版本锁定；快照5f942746a28dbeadc3fd30d81fab1da6af18e8ebe9fd97614e34cfcf6b021f58。
- 实际读：§3.1，198–248行，另读检索定位的摘要/方法开头局部。
- 决定性原句：“we form a compressed state q′=(q,s) and reset the working history”；
  历史模型 H_t=H_(t−1)◦(τ_t,a_t,o_t)。
- E：保留原题＋目标导向证据摘要并重启工作历史已存在；不能以“定期清理历史”独立主张新意。
- 未读完整ReSum-GRPO、训练收益和摘要工具提示，不声称摘要天然保留全部因果事实或已验证抗目标漂移。

## 6. 本地原始回执、冻结解释器与公开环境语义

- 回执根：/home/lzh/workspace/projects/agents/research/egab/artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3/run/。
- 实际读：36个notice_absent的initial_observation、actor_prompt_records、actor模型调用、trace和可用upstream_trajectory。
- 输入SHA256逐个保存raw-result.json；全部541事件对应另存aligned-events.json。
- 冻结SAG：同campaign的inputs/sag-upstream/SAG_alfworld.py。
- 版本SHA256：a1b497d9fae721778cbff68dbaa5f869ac607f7530eaba9a7a77b25338c191f4，与plan逐字节核对。
- 实际读：canonicalize_action:218–282、alfworld_run:915–955/1030–1085/1090–1120；放置宏局部。
- 决定性代码：277起general fuzzy match；1047起canonicalize/fallback；1109将执行act写回prompt_ctx。
- 冻结benchmark SHA256：225e157c16c27ecd7e6c3f8b1c18d3fc445fcf4ab36e5fa73e4eba2365f0eda8。
- 主仓scripts/benchmark_alfworld.py:854–865的GroundedActor docstring已说明旧交互替换和revision6检查；只证明此前已有记载，未复查其旧99条计数。
- ALFWorld公开PDDL：https://raw.githubusercontent.com/alfworld/alfworld/master/alfworld/data/alfred.pddl 。
- 本地版本：alfworld0.4.2；公开下载正文与安装文件byte-identical，SHA256=f1473041ed01da514de1f87adfd7ef0804862361f83ccf63c75e43633b0eb280。
- 实际读：HeatObject/CoolObject:419–455；关键433行 `(not (isCool ?o))`。
- master入口可变，未声称commit锁定；包版本＋哈希保存内容身份，摘录与请求限制见pddl-provenance.json。
- 未加载模拟器、私有任务状态或评分；读取公开PDDL仅证明操作语义，未据此构造金状态。

## 7. 数据库报告级来源（不是原始轨迹验证）

q07/attempt-03-32b-category-target/public-review.md与q03/attempt-14-32b-public-recovery/public-review.md，
位于主仓artifacts/research-records/clbench-database-20261022/questionwise-20261025/。
两份报告正文全读；对应目录没有所引用的原始JSON、prompt和动作文件，故不声称独立复现报告内因果。
