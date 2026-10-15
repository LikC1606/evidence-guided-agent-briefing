# EGAB 近邻方法：正文与源码核读

2026-10-15。本轮沿用 deep-research，并用 structured-data-reader 核对公开经验包；阅读五篇论文的方法、相关实验/消融、限制与对应附录，以及六个固定版本的作者代码仓库。没有运行作者程序、安装依赖、调用模型或启动实验。这是源码阅读结论，不是运行复现结论，也不是每个仓库的全代码审计。

**读完后应修正上一轮建议：优先借鉴 ExpeL 的离线对比经验提炼和 ReasoningBank 的简单记忆对照；Agent KB、ACE 的公开入口不能直接当作无标签、可撤回的经验系统。EGAB 值得保留的问题是“经验在什么可观察条件下成立、当前证据什么时候使它失效”，而非继续增加经验格式或反思角色。** 这仍是待验证方向，尚无超过 FIRE 的新增实验结果。

## 范围、版本和证据

E＝实际读取的正文/代码直接支持；I＝基于明确前提的迁移推断；?＝未核验。本报告的代码判断只针对下面的提交，不据此断言论文历史实验用了同一实现，也不把当前实现差异解释为论文结果无效。

| 对象 | 阅读的正文与重点 | 固定的作者源码 |
| --- | --- | --- |
| ExpeL | [v3](https://arxiv.org/html/2308.10144v3)，§4、§5.1/5.6、附录 D/E/F；FEVER 用作迁移任务 | `LeapLabTHU/ExpeL`：`e41ec9a24823e7b560c561ab191441b56d9bcefc` |
| ReasoningBank | [v1](https://arxiv.org/html/2509.25140v1)，§3、§4.1、§5.2、附录 A/D/E；另读 [v2](https://arxiv.org/html/2509.25140v2) 的对应方法与限制，确认作者代码链接 | `google-research/reasoning-bank`：`ed80611788292ea739f1effd31f16c53823b8a0d` |
| Agent KB | [v5](https://arxiv.org/html/2507.06229v5)，§3、§4.1、附录 A/F | `OPPO-PersonalAI/Agent-KB`，master：`588d6694e743a981179f2e11b47ca3a668e2f1ac` |
| ACE | [v1](https://arxiv.org/html/2510.04618v1)，§3、§4.2/4.5、附录 B/D；另读 [v3](https://arxiv.org/html/2510.04618v3) 对应方法，确认作者项目链接 | `ace-agent/ace`：`82709de050e1db6e6ef2f07bcb0393560b94992a`；其 AppWorld 子模块：`9f3e92155345a9159f3a8b25abc334eeca05b545` |
| DEFAME | [v1](https://arxiv.org/html/2412.10510v1)，§3、§4.2/4.7、§5.2、附录 D | `multimodal-ai-lab/DEFAME`，icml：`9c6664d5a856ae3eefc601df8b04892ba07f4786` |

ReasoningBank v2 与 ACE v3 的作者仓库链接来自实际读取的后续全文；上一轮“未建立官方实现来源”的未知项已解决。新旧论文方法文本也存在修改，因此历史数值仍标明版本，不把不同版本静默合并。源码文件、精确下载 URL 与 SHA-256 见[源码索引](../artifacts/egab-source-review-20261015/source-index.json)，正文快照、文件树与[Need Map](../artifacts/egab-source-review-20261015/need-map.md)在同目录。

## 1. ExpeL：学习过程是真实实现的，但经验不等于模型反思

### 正文与调用链

E：`train.py` 收集 Reflexion 的多次尝试；`insight_extraction.py` 读轨迹 checkpoint，从非评估索引提炼规则；`eval.py` 再读 checkpoint，在评估题上调用不带重试的 ReAct。其经验有两个部分：**全局规则与检索到的成功轨迹示例**。论文 §4.3 是拼接整份 insight，并非逐条按适用性检索规则。

代码的具体行为：

- [FEVER 环境](../artifacts/egab-source-review-20261015/source/expel/envs/fever/wrappers.py)，L58：将预测与数据中的 label 规范化后匹配；[FeverEnv](../artifacts/egab-source-review-20261015/source/expel/envs/fever/fever.py)，L42：`reward == 1` 即成功。因此收集阶段有任务反馈，不能称作完全无监督的经验生成。
- [ExpeL 主类](../artifacts/egab-source-review-20261015/source/expel/agent/expel.py)，L329：按同题成功轨迹和失败轨迹逐对对比；L363：再处理成功轨迹组；L404：评估时插入规则；L420、L531：构建成功轨迹与人工示例的向量库，并检索少量示例。当前题自身与过长示例被跳过（L555）。
- [实际提炼提示](../artifacts/egab-source-review-20261015/source/expel/prompts/templates/human.py)，L21：操作符是 `AGREE/REMOVE/EDIT/ADD`，与论文的 UPVOTE/DOWNVOTE 命名不同；要求通用、高层、侧重 Thought/Action，不在规则中提及原试次。
- 主类 L665 的解析器要求规则以句号结束，并过滤部分格式；L696 的更新器执行固定顺序 `REMOVE → AGREE → EDIT → ADD`。新增计数 2，赞同/修改加 1；移除通常减 1，列表被判满时减 3，最终删除计数不大于零的规则。**`REMOVE` 通常不是立即删除。**

### 比方法名称更有用的消融

E：§5.6/Table 3 中，HotpotQA 成功率为：ReAct 28.0±1.4、人工规则 32.0±1.1、加入 reflections 的 insight 29.0±0.4、较弱模型提炼 32.0±0.4、完整 ExpeL 39.0±1.7。作者解释，额外 reflections 可能含幻觉并误导提炼。ALFWorld 上任务相似检索 59.0%，按最新 reasoning 相似检索 48.5%，随机检索 42.5%；作者指出同一轨迹中动态换示例可能带来不稳定。

I：这反对两条未经检验的直觉——“更多反思一定提供更好的经验”和“根据每一步思考动态检索一定更好”。对 EGAB，优先保留可回查的行动/观察差异，不能把失败后的解释直接当作失败原因。这些数值来自原任务，不能预估 FIRE 收益。

### 公开程度和边界

E：固定提交提供环境、原任务数据、提示、训练/提炼/评估入口；文件树与 README 未提供可直接载入的完整训练轨迹/提炼 checkpoint。`insight_extraction.py` L66 需要已有轨迹日志。默认提炼配置 `testing: true` 会走人工输入分支；论文示例命令显式改为 false，不能照抄默认配置就声称自动复现。

E/?：规则提炼明确使用非评估索引，但成功示例库从载入的 `succeeded_trial_history` 构建；[checkpoint 加载](../artifacts/egab-source-review-20261015/source/expel/agent/react.py)，L271，只按字段赋值，评估入口未排除该历史字段，检索只显式跳过当前题，未显式排除同一评估折其他题。因此存在静态的整折隔离风险，是否实际触发取决于 checkpoint 包含哪些历史；本轮没有取得论文运行 checkpoint，**不作论文历史结果已发生数据泄漏的判断**。论文四折表述、按半数据互换的附录说明、FEVER 默认两折/五示例与附录三示例等，也需要复现前绑定实际命令和 checkpoint，不能把仓库默认值等同论文设置。

结论：适合借鉴离线提炼与对照结构；目前不是一个现成、经过公开轨迹核验的 FIRE 经验包。

## 2. ReasoningBank：最清楚的简单记忆对照，不是复杂状态机

### 实际闭环

E：论文 §3.2/附录 A.2 与公开 WebArena 主路径相符：

`当前任务 → 检索最相似的旧任务 → 注入该旧任务的 memory items → 执行 → 自判成败 → 使用不同提炼提示 → 追加记录`。

- [pipeline_memory.py](../artifacts/egab-source-review-20261015/source/reasoningbank/WebArena/pipeline_memory.py)，L47：逐题执行 inference、autoeval、induce；默认 judge 为 `autoeval`，无记忆组跳过提炼。
- [run.py](../artifacts/egab-source-review-20261015/source/reasoningbank/WebArena/run.py)，L177：`select_memory(n=1)`。检索单位是**旧任务/经验条目**，然后取其全部 memory items，并非逐条 insight 的独立相似度排序。
- [memory_management.py](../artifacts/egab-source-review-20261015/source/reasoningbank/WebArena/memory_management.py)，L172：读取旧查询 embedding 缓存，再追加本次查询 embedding；以带指令的查询向量与旧缓存计算归一化点积。当前查询先前不存在时，不会因本次追加而进入刚读取的候选集；恢复/重跑去重仍需另审。
- [真实 agent 接入](../artifacts/egab-source-review-20261015/source/reasoningbank/WebArena/agents/legacy/agent.py)，L132：把检索记忆加到 system prompt，要求每步说明是否采用，措辞是可以在相关时使用。没有代码层面的每步记忆更新/撤回。
- [评判器](../artifacts/egab-source-review-20261015/source/reasoningbank/WebArena/autoeval/evaluator.py)，L70：judge 提示使用任务、最终响应、动作/思考及最后至多五个页面观察；读取到的该提示构建路径没有加入评分 gold。框架另存 ground-truth 分数作评估，不能仅因同一文件读取它就声称向 judge 泄漏。
- [induce_memory.py](../artifacts/egab-source-review-20261015/source/reasoningbank/WebArena/induce_memory.py)，L123：默认使用 autoeval 的 `rm`，也支持显式 `gt` 分支；L159 根据成功/失败选择不同提示；L176 追加 JSONL。记录保留任务、动作、思考、status、memory 文本，无自动合并或失效撤回。

### 真正有区别的经验内容

E：[提炼提示](../artifacts/egab-source-review-20261015/source/reasoningbank/WebArena/prompts/memory_instruction.py)，L15/39，均要求最多三条、具体可执行、不保留具体产品名/原查询/字面串；description 明确写“when or when NOT to use”。失败提示要求具体恢复操作，不只是抽象原则。普通 ReasoningBank 是分别提炼成功和失败；**同题多轨迹对比属于 MaTTS，不能混为同一个低预算方法。**

E：§5.2 在 WebArena-Shopping/Gemini-2.5-flash 上，ReasoningBank 从仅成功轨迹的 46.5 提升至加入失败轨迹的 49.7；同设置 AWM 从 44.4 降到 42.2。失败本身不是普遍有效的输入，处理方式有区别。这是单个消融设置，不是跨任务定律。

### 仍然存在的证据断点

E：当前 WebArena 提炼器把 `rm != 1` 都视作失败；autoeval 的异常记录可能为 `rm=None`。因此代码里“没有有效判定”也可能变成“失败经验”，值得迁移时避免。提炼内容的原因解释仍由模型生成；没有自动证明某个动作导致成败。

I：适合作为 FIRE 上的简单经验基线：先验证少量、按任务相似度选择的行动建议是否有用，再研究 EGAB 相对同信息文本的增益。不能为了“更完整”就先叠加 MaTTS、层级检索、重排与多角色。

## 3. Agent KB：公开 GAIA 路径与论文有实质距离

### 检索、经验包和调用方式

E：论文 v5 §3.3 写 BM25＋MiniLM、默认 top-k=3、工具兼容筛选、反馈修订的 cosine gate（β=.8）。公开 GAIA 路径则是：

- [agent_kb_retrieval.py](../artifacts/egab-source-review-20261015/source/agentkb/Agent-KB-GAIA/examples/open_deep_research/agent_kb/agent_kb_retrieval.py)，L32/36、L152：MiniLM＋TF-IDF cosine；L213：两类得分加权，但只检索 query，plan/search_plan 的索引代码被注释。不能因另有一个 BM25 工具类就称当前服务在用 BM25。
- [run_gaia.py](../artifacts/egab-source-review-20261015/source/agentkb/Agent-KB-GAIA/examples/open_deep_research/run_gaia.py)，L278：先把题目总结为检索查询，检索旧 question/agent_experience，再生成建议；L305：将建议传给 agent。第二轮用任务＋日志中的 plan＋执行摘要检索，另生成修复建议后再次运行。
- [smolagents 的实际接入](../artifacts/egab-source-review-20261015/source/agentkb/Agent-KB-GAIA/src/smolagents/agents.py)，L651：向首次 planning 插入建议，原句为 “Please strictly follow the suggestions below”。这比 ReasoningBank 的可选建议更强；在已读 GAIA 规划、重跑、检索路径中没有定位到论文的 plan cosine≥.8 disagreement gate。该结论不覆盖未审计的 SWE 分支。

E：公开 `knowledge_base.json` 有 **5,899 条、5,897 个唯一 question**，均有 agent_planning 和 agent_experience；search_agent_planning 非空 4,933 条，search_agent_experience 非空 4,932 条，true_answer 非空 5,893 条。完整字段只有 question、true_answer 与上述四项，没有逐步原始执行日志、成功标签、来源 ID 或逐条验证结果。统计见[结构核查](../artifacts/egab-source-review-20261015/agentkb-data-summary.json)。

E：解析器 L70 把 question 映为 query，**没有将 true_answer 装入工作流实例**；不能把经验包存在答案字段直接解释成检索器提供答案。但经验文本是否由答案/真实执行生成、与我们的评测是否重叠，单凭这份文件无法核实。它也不足以证明公开了论文所述全部约 9k 工作流和 7k snippets。服务默认期望 `agent_kb_database.json`，仓库文件名为 `knowledge_base.json`，启动前要显式对齐。

### 反馈轮为什么不能直接作为我们的对照

E：GAIA 入口 L310–321 将 **标准答案**交给 semantic-match 模型，并同时调用 `question_scorer(output, true_answer)`；两者判错才触发反馈轮。L373 再执行一次 agent。这是运行中的 oracle 正确性信号，既影响重试预算，也影响经验调用时点。

I：可以学习“首次规划与故障后调用不同经验”的设计；不能将这个 GAIA 入口原样作为 FIRE 无 gold 系统，也不能拿其多次尝试分数与单次 FIRE 比。移除该条件后是新改编，需要明确我们用什么可观察反馈替代，不再宣称原样复现。

## 4. ACE：增量新增已实现，撤回和无监督要分入口看

### 主仓库：计数不是证据裁决

E：论文 §3 提出 Generator/Reflector/Curator、带 ID 的 bullets、helpful/harmful 反馈和增量合并。主仓库真实路径为生成、判错/判对、反思、计数、Curator 新增，再生成：

- [ace.py](../artifacts/egab-source-review-20261015/source/ace/ace/ace.py)，L475：先以 target 判断正确；L499 错题进入最多若干反思轮，判对提前停；L548 正确题也反思；L584 调 Curator；L608 再生成。
- [playbook_utils.py](../artifacts/egab-source-review-20261015/source/ace/playbook_utils.py)，L50：Reflector 标为 helpful/harmful 就分别加 1；L96：Curator 的普通应用器只实现 ADD，UPDATE/MERGE/DELETE 标为 TODO。增加 harmful 计数不会自动删除或停用条目。
- [去重分析器](../artifacts/egab-source-review-20261015/source/ace/ace/core/bulletpoint_analyzer.py)另有 embedding 分组＋LLM 合并，但主类默认 `use_bulletpoint_analyzer=False`。不能把“存在可选去重”写成“默认有基于证据的淘汰”。

E：金融入口 `--no_ground_truth` 的帮助文字是“不在 reflection 中使用 ground truth”。主类 L514/557 会隐藏答案文本，**仍以 target 决定对错分支，向 NO_GT 提示传入 matches/does-not-match-ground-truth 的反馈，并以 target 控制重试停止**。所以它是隐藏答案但保留正确性反馈，不是完全不依赖 label。

E：online 模式 L949 先用旧 playbook 评估当前 window，再在这批题上训练；这避免把本题训练后的回答直接当作本题首次测试，但后续 window 的记忆可受前一批标签反馈影响。不能只看最终 accuracy 就称无标签连续学习。

### AppWorld 子模块：另一套实现，不能混用上述判断

E：固定主仓库引用的 AppWorld 子模块有独立 runner、配置、提示与 playbook。其 [playbook.py](../artifacts/egab-source-review-20261015/source/ace_appworld/experiments/code/ace/playbook.py)，L62/93，明确删除了计数，格式只有 `[id] content`；[adaptation_react.py](../artifacts/egab-source-review-20261015/source/ace_appworld/experiments/code/ace/adaptation_react.py)，L340 只接受 ADD。论文的计数机制没有在此路径原样保留。

E：[无 GT 执行分支](../artifacts/egab-source-review-20261015/source/ace_appworld/experiments/code/ace/adaptation_agent.py)，L152，完成任务后调用 evaluate_task，再调用 Curator；但实际 [NO_GT Reflector 模板](../artifacts/egab-source-review-20261015/source/ace_appworld/experiments/prompts/appworld_react_reflector_no_gt_prompt.txt)把 ground-truth code 与 test report 都写成静态 `[not applicable]`。虽然填充函数有替换 `{{test_report}}` 的逻辑，该模板没有此占位符。**不能仅凭调用 evaluate_task 就认定评分结果进入 NO_GT 反思。** 这一入口与主仓库金融入口的反馈边界不同。

E：初始化函数读取 `world.task.ground_truth.required_apis` 作为模板变量；继续核对实际 [Generator 模板](../artifacts/egab-source-review-20261015/source/ace_appworld/experiments/prompts/appworld_react_generator_prompt.txt)，没有引用 `relevant_apis`，因此这处读取没有通过该模板渲染进模型输入，不能据此认定实际泄漏。

?：公开所谓 trained playbook 文本不足以核对论文完整学习过程；本轮没有检验其产生轨迹或复算论文分数。

I：ACE 可借鉴稳定编号、局部增加、保留旧上下文的工程设计。上一轮“借鉴 ACE 直接完成局部撤回/修订”的建议需要收窄：撤回规则与有效反馈仍需自己建立并验证，当前代码不能替我们证明这一机制。

## 5. DEFAME：补证据和停止是真实控制流，但重复的定义较弱

E：[论文 icml 配置](../artifacts/egab-source-review-20261015/source/defame/config/icml_experiments/averitec/defame.yaml)绑定 `summary/dynamic`、最多三轮；AVeriTeC 配置使用给定 dev knowledge base、每次最多五结果，不能与其多模态开放 Google 三结果设置混作一个检索条件。

E：[DynamicSummary](../artifacts/egab-source-review-20261015/source/defame/defame/procedure/variants/summary_based/dynamic.py)，L15：只有上轮判 NEI 才继续。每轮 Plan→执行→加入摘要→Develop→Judge；第三轮或无动作时请求最终判定。[Judge](../artifacts/egab-source-review-20261015/source/defame/defame/modules/judge.py)，L33：非最终轮才额外允许 NEI，最终候选标签受 benchmark 约束。没有独立验证器证明“材料已经充分”。

E：[Planner](../artifacts/egab-source-review-20261015/source/defame/defame/modules/planner.py)，L68 排除已执行 action；[Action 相等规则](../artifacts/egab-source-review-20261015/source/defame/defame/common/action.py)，L15，是同类对象的属性字典相等；[Searcher](../artifacts/egab-source-review-20261015/source/defame/defame/tools/search/searcher.py)，L163，排除已登记 web source。它们减少完全重复，不证明不同措辞的搜索带来了不同关系证据。

E：Searcher L196 先逐网页摘要，多相关来源时再对摘要聚合；[Develop 提示](../artifacts/egab-source-review-20261015/source/defame/defame/prompts/develop.md)要求指出缺失信息、只使用已记录证据，但没有逐字段证据绑定或可验证的增量状态。论文 §4.7 的人工分析只有 20 个 VERITE 失败例，半数过早判断；不能把该比例当作 FIRE 的错误组成。

I：适合借鉴“未解决缺口驱动下一动作”和明确停止条件；其代码也提醒我们，NEI、自报缺口、URL 新颖性都不能替代信息增量。整套多模态系统没有必要接入当前 FIRE。

## 跨论文判断：哪些内容真正值得留下

| 问题 | 已读证据（E） | 对 EGAB 的判断（I） |
| --- | --- | --- |
| 什么先验更值得试？ | ExpeL 对比成功/失败行动；ReasoningBank 限定具体恢复操作、when NOT to use；额外 reflections 反而可能损害 | 小量、可执行、带可观察适用条件和原始观察出处的经验，比通用“仔细核对”更值得检验；尚不是已证实有效类型 |
| 谁证明经验正确？ | ExpeL 有环境/gold 奖励；ReasoningBank 用同模型 judge；Agent KB GAIA 与 ACE 金融使用 gold 正确性信号 | 必须分别记录真实观察、评分反馈和模型解释。隐藏答案文本不等于没有答案信息；正确终点也不证明每条经验正确 |
| harmful 计数能否代替撤回？ | ACE 主仓库计数不自动删除，AppWorld 路径甚至移除了计数；ReasoningBank 只追加 | 不能。经验被当前证据反驳后是否停止影响后续行动，是独立问题，需要真实行为证据 |
| 是否应马上做动态检索/重排？ | ExpeL 的 reasoning 相似检索弱于 task 相似；ReasoningBank 基线每题只取一个旧任务 | 先保留简单任务检索对照；只有出现“题目类似但当前状态不兼容”的实际证据，才引入更复杂调用机制 |
| 源码是否可直接拼进 FIRE？ | 各方法任务、反馈、检索单位、重试预算与接口不同 | 优先做最小组件改编，明确名字；未经同条件重现不称论文复现，不用额外尝试收益冒充 EGAB 收益 |

**我更倾向把后续问题收窄为：如何将“模型认为有用的经验”变成“有适用证据、遇到反证可撤回的行动建议”。** 前提是现有研究已有经验提炼、失败记忆和上下文增长，而上述已读路径未为我们提供当前任务上的可靠适用性/因果验证。这是本项目原始 EGAB 合同需要落实的部分，不是本轮发明，也不构成穷尽性新颖性证明。

这个方向与近期失败变体的区别必须体现在实际材料：一条经验需要原始观察、明确动作、区分的竞争解释、成立/失效条件。只补字段、不提供可检查来源，或把通用覆盖提醒改写成经验，仍是旧方向。失败原因不能只由模型反思生成；一次端点成功也不能独自确认某条经验。

可接受的后续比较仍是同期 FIRE、同一经验的普通文本、同信息 EGAB；普通经验先证明有价值，结构化/反馈机制再证明额外价值。ExpeL/ReasoningBank 式经验是强近邻对照；Agent KB 的 gold 触发重跑与 ACE 金融的 label 反馈不能直接带入。离线经验构建可以使用独立开发题反馈，必须披露并隔离评测；本题其他臂结果和测试答案不得用来编译本题先验。

## 停止范围

三个 Need 已有正文/源码证据或明确未知项，停止继续堆论文和搭新系统。尚未证明：这些经验对 FIRE 有用、EGAB 能超过同信息经验、公开作者当前提交能复算历史分数。ExpeL 实际运行 checkpoint 的整折检索隔离、Agent KB SWE 分支和各论文历史训练产物不在本轮已完成核验范围内。

本轮只增加研究快照、源码核读报告，并为上一轮报告和主计划添加纠正入口；未修改任何冻结实验实现。完整模型或 benchmark 验证不属于此次阅读任务。
