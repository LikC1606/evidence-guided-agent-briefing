# ALFWorld 协作 Agent 开发测试

## 当前接入：显式聊天 interface revision 3

2026-10-23 新冻结设置 collaboration_interface_revision=3，使用共同 `session.as_tool()`，helper 只回复 message/sources，观察问题直接写在正文中。宿主对话保留 sources 和有界 delivered_evidence。首轮说明可选 ask_egab 聊天入口；主 Agent 的普通 thought/action 直接回原宿主，不增加帮助后强制动作、归一化重试或自动 stagnation/low-budget 咨询。宿主继续只回传实际公开动作和观察，EGAB 没有环境执行权；原生终止与评分不变。会话配置累计求助 / 模型预算及共享 episode deadline，每轮仅交付有界的必要证据。

新接入已通过公开合成 caller 合同和对应 analysis fixture；本次未跑真实模型。下述 v11、v7 和更早实验保持各自冻结，不能当作当前 interface 的效果。

## 历史实验

日期：2026-10-22。状态：v11 已完成 12 任务、24 集配对，EGAB 与 baseline 均为 9/12，逐任务全平；137 项定向测试、32 个子测试及 3,228 条独立回执检查通过。各版本分别冻结，不拼接分数。最新结果见文末“公开证据与命令身份：v11 完整复测”。

本轮测试[当前 EGAB 协作接口](system.md)，比较原 ReAct 主 Agent 与 ReAct + EGAB。相关论文为 [SAG](https://arxiv.org/abs/2610.07335v1)，复用其固定作者代码的 ALFWorld 动作循环、两条公开 few-shot、动作归一化和 fallback；本轮关闭 SAG critic、在线训练和示例累积，不是完整 SAG 复现。

## 比较合同

沿用此前按固定路径哈希选出的 12 个 `valid_seen` 开发任务，六类任务各两个。每任务两组各一次，按固定种子交错运行。任务已在[旧复查实验](alfworld-review-pilot.md)中使用；这轮只能说明开发集上的表现，不是独立确认集或官方 `valid_unseen` 成绩。运行前冻结任务、预算、调度与源码快照，运行期间不调整策略。

| 条件 | 主 Agent | 协作信息 |
| --- | --- | --- |
| `react_baseline` | 原作者 ReAct 提示和动作循环 | 无 EGAB |
| `react_egab` | 相同提示和动作循环，新增可选 `ask_egab:` 接口 | 由真实 EGAB 会话回答，主 Agent 自行选择后续动作 |

模型均为固定 revision 的 `Qwen/Qwen2.5-7B-Instruct`，同一本地 FP16 权重、greedy 解码和 SDPA 后端。每集重建上下文与 EGAB 会话；同任务两组使用相同种子。EGAB 使用该模型的 chat template，主 Agent 保留原 continuation 格式。

主 Agent 可通过 `ask_egab: 具体问题` 与 EGAB 交互。EGAB 返回信息、建议或问题后，主 Agent 再次决策；若需要实际检查环境，可以先行动，再用同一接口回答待澄清问题。首两轮只提供可选求助入口，后续版本增加下述自动 check-in；接入方始终由主 Agent 生成环境动作。

首轮在动作续写位置追加较长的工具说明。查看完整首轮后，第二轮改为简短协议和协作对话前缀，使原始 household transcript 的末尾保持完整。两轮均单独冻结并重新运行完整配对，不拼接分数；第二轮是依据开发结果修改接入方式后的复测。

EGAB 接收当前任务初始观察、本集真实执行的动作与公开观察，以及主 Agent 的问题。当前版本另外共享主 Agent 已有的同两条公开示例，作为独立参考消息；示例有身份和原文哈希，不能证明当前任务状态。所有 fallback/helper 动作逐次记录。EGAB 不接收 `reward`、`won`、游戏文件、隐藏状态、合法动作列表、其他评测任务轨迹或对照结果；本轮没有额外知识目录或历史经验库。它的默认工具仅为交还回复的内部工具。

新接入版本把连续 thought 阈值设为四次，另保留连续两次完全相同的 `(action, observation)` 检测，并在最后八次主 Agent 调用前做一次预算 check-in。阈值来自旧回执的离线审计：两轮 baseline 的最长连续 thought 都是两次；v1 有七个失败任务达到四次，v2 的失败 `pick_cool_then_place-08` 则表现为 23 次重复检查及相同观察、连续 thought 最长只有一次。该回放只用于选择触发器，不是新策略的实测成绩。

v7 曾把最近四条主 Agent 输出作为单独的有界上下文传给 EGAB，标为模型生成且未经验证。当前版本将这些输出仅存入审计回执，不再旁路传给协作模型，避免未执行计划影响其进度判断；主 Agent 明确提出的问题照常传入。执行过的动作和观察仍由环境回执提供。后续求助也会收到上一轮命令被拒绝或选定的宿主反馈，明确标注它不是环境状态。

每次收到 EGAB 回复后，主 Agent 最多获得四次生成来执行命令或回答 EGAB 的追问；最终回执记录实际调用数和结果。停滞自动触发与低预算触发每集至多各一次。EGAB 的公开回执按时间顺序呈现一次，回复可提供带引用的 `completed`、`remaining` 进度判断；引用只验证来源存在，判断本身仍由模型负责。没有新增独立 reviewer 或摘要模型。

当前采用按事件介入的接入方式：首次求助前直接透传原始主 Agent 提示；触发协作后才加入协议和本集对话。对话前缀仅保留问题、建议和可选进度判断，不复制费用、证据原文或审计字段；按完整条目选择近期对话并报告省略数量，始终保留最新回复及关联澄清。最新建议、具体命令要求和重复动作提醒放在 transcript 末尾的续写标记之前。

回复后的提案会按原宿主相同顺序预览规范化：先原文，失败后再剥离 `Action:`；若仍不可解析、会落回刚才连续产生相同观察的动作，或归一化改变了动作身份，就要求主 Agent 在同一四次调用额度内重试。身份检查仅允许大小写、空白和既有 `Action:` 前缀差异，保守拒绝同义写法；模型根据反馈自行决定先导航或重新交互。这里不给模型合法动作列表，也不替主 Agent 选择其他动作。守卫仅保护回复后的当前决策窗口，上游 placement helper 后续的导航、放置和核查照常保留。

回执区分原始提案、规范化后选定动作、拒绝原因、调用额度耗尽和回复前的原生步数。`environment_action` 表示选出了可规范化命令；实际执行及任务是否完成仍需查看原生 trace，放置 helper 可能先导航再放置和核查。

| 每集限制 | 两组共同规则 |
| --- | --- |
| 主 Agent 模型调用 | 最多 29 次，包含提出求助和收到回复后的再次决策 |
| 原生环境动作 | 最多 50 次，包含全部 helper 动作 |
| 全部模型调用 | 最多 45 次，主 Agent 和 EGAB 合计 |
| 全部生成 token | 最多 4,500，主 Agent 和 EGAB 合计 |
| 运行时间 | 900 秒，模型与原生调用前后检查，晚到的原生成功不接受 |
| 单次生成上限 | 主 Agent 100 token；EGAB 256 token，均受剩余总量限制 |
| EGAB 局部限制 | 最多四次求助、八次模型调用；每次求助最多两步、60 秒 |

两个条件共享预算上限，不代表实际花费相同；应同时报告成功率、实际调用数、token、步数和耗时。EGAB 的请求本身也消耗主 Agent 一次调用，不能只用原循环的 29 次外层迭代约束它。

任务成功以 ALFWorld 原生 `won` 为准，不读取 EGAB 的自报完成。终态后拒绝继续执行 helper，保留最后一步原生成功。真实推理错误保存回执并停批；模型输出格式错误和协作弃权按方法行为保留。

## 实现与复核

[benchmark_alfworld.py](../scripts/benchmark_alfworld.py) 提供 `--freeze`、`--preflight`、`--run` 和 `--analyze`。`--freeze` 从既有 pilot 资产生成全新合同与所需源码快照；后续从快照运行并验证代码、任务和权重身份。模型不调用外部 API，不自动下载。

首轮资产位于主仓库同级的 `egab-core-research-20261016/alfworld-collaboration-20261022/`，路径以该目录为根：

- `plan.json` 与 `source/`：冻结调度、预算和八项源码 SHA256。
- `runtime.sh`、`launch.json`、`runtime-amendment-01.json`：本地镜像身份、GPU 绑定、只读输入挂载、禁用网络与容器用户映射修正。修正发生在任何 episode 和模型推理之前，启动失败日志单独保留。
- `preflight.json`：12 个原生任务 reset、身份核对成功，模型调用为零。
- `run.log`、`run/`：新对照的逐集原生轨迹、完整模型请求与输出、EGAB 会话和成本。
- `run/analysis.json`：完成后从全部配对回执复算的结果；不混用旧实验回执。

第二轮位于同级的 `alfworld-collaboration-20261022-v2/`，其 `launch.json` 绑定首轮分析 SHA256 并说明接入修改。两轮输入、模型和预算一致，源码快照分别保留。

## 开发结果

两轮各 24 份回执均通过原生成功、配对、全部调用及生成 token 上限复核，没有 episode 基础设施错误。两轮分别保存启动和分析产物；模型加载前的容器用户配置故障不计作 episode。

| 首轮条件 | 成功数 | 每集模型调用 | 每集输入 token | 每集生成 token |
| --- | ---: | ---: | ---: | ---: |
| 原 ReAct | 9/12 | 18.75 | 36,476 | 222.67 |
| EGAB，末尾工具说明 | 1/12 | 27.75 | 61,371.58 | 572.42 |

首轮协作条件四个 episode 各发起一次求助，共四次 EGAB 模型调用；得到两次信息回复和两次追问，主 Agent 未续答追问。成对为 1 胜、9 负、2 平。9 个退步任务中，7 个根本没有调用 EGAB，不能把差异全归因为协作建议质量；“是否求助”也是干预后的行为，不能以此分组作因果判断。

例如 `pick_heat_then_place-06`：baseline 10 次主 Agent 调用、6 步成功；首轮协作条件零求助，用满 29 次调用、仅执行 9 步。打开目标柜子后，末尾连续 12 次重复同一句准备放置的 thought，实际没有放置。这个失败例没有收到 EGAB 回复。

| 第二轮条件 | 成功数 | 每集模型调用 | 每集输入 token | 每集生成 token |
| --- | ---: | ---: | ---: | ---: |
| 原 ReAct | 9/12 | 18.75 | 36,476 | 222.67 |
| EGAB，简短前缀说明 | 8/12 | 18.67 | 37,636.92 | 240.42 |

第二轮成对为 1 胜、2 负、9 平，exact McNemar 双侧 p=1.0；这是开发性描述，不证明等效。第二轮主 Agent 零次请求 EGAB，所以 8/12 只反映可选工具说明存在时的整体运行，不能当作实际协作能力成绩。缩短及前置说明同时改变，不能把两轮差异单独归因为放置位置。

针对轨迹中的重复 thought、重复动作和调用预算耗尽，后续代码增加了上述自动 check-in 与回复后动作回接。下面的新实验分别冻结源码、任务和结果；旧 48 个结果仍对应之前两版协议，不用于声称此次修改有效。

两轮 baseline 的 12 个初始观察、全部原生轨迹和返回动作均与旧无反馈冻结结果一致。可选工具说明本身足以改变主 Agent 的行为，而第二轮没有实际求助，不能据其成功率判断实际协助价值；这也是后续增加可观测自动 check-in 的原因。

本轮没有训练 EGAB，也没有验证历史经验的迁移效果。旧 `egab_review` 的 6/12 继续只属于独立即时复查实验。

## 动作回接优化与 v7 复测

诊断发现 `open cabinet 1` 被作者规范化器的通用 fuzzy match 变成 `examine cabinet 1`，随后重复相同观察。这次不是后续显式 fallback 分支；旧回执的 `llm` 与 `exec` 可逐条核对。同时，放在长 transcript 前面的 EGAB 建议容易被后续续写忽略。为此加入末尾建议和动作要求、同宿主顺序的规范化预览、有额度的拒绝与重试，以及上述按事件介入方式。

三个诊断 campaign 分别保存在同级 `alfworld-collaboration-20261022-v3-smoke/`、`-v4-smoke/`、`-v5-smoke/`。v3 的第三任务是 `pick_heat_then_place-07`，后两轮是 `pick_heat_then_place-06`，不能把整组成功率当成相同样本的改进。共同任务 `pick_two_obj-10` 在 v4 中于回复后立即去 sofa、取第二个遥控器并完成；v3 则继续检查 drawer 6、7，最后少一次放置而耗尽预算。共同任务 `pick_cool_then_place-08` 的连续重复检查从 23 次降为两次，但仍失败：EGAB 已看到取盘子和冷却成功的观察，却继续建议寻找盘子。

v5 试过在协作 Agent 的通用提示中强调保留已完成进度，未改善盘子任务，遥控器任务也退步。该提示修改已撤回，v7 协作 Agent 指令与首两轮相同。随后 v6 用 12 任务完整复测得 9/12，配对 1 胜、1 负；退步的书本任务在求助前就因常驻协议改变了搜索路线。因此 v7 将协议说明推迟到首次介入后，保留 v6 的动作回接修复，再单独冻结重跑。

| 同一 12 任务上的版本 | EGAB 成功数 | baseline 成功数 | 相对当轮 baseline 的配对 |
| --- | ---: | ---: | --- |
| v2，常驻简短前缀、零求助 | 8/12 | 9/12 | 1 胜、2 负、9 平 |
| v6，末尾回接和规范化预览 | 9/12 | 9/12 | 1 胜、1 负、10 平 |
| v7，首次介入前透传原始提示 | 9/12 | 9/12 | 0 胜、0 负、12 平 |

v7 的 24 份回执全部通过原生评分、任务配对、调用、token 和终态边界复核。baseline 的 225 条 prompt/原始输出、182 步完整原生轨迹均与 v2 一致；每个协作任务首次求助前的 prompt、输出与环境轨迹也和当轮 baseline 前缀一致，共 175 次生成、134 步。七个无求助任务整集一致。这里验证的是接入前不再引入提示干扰，不能据此声称 EGAB 已提升求解能力。

最终共七次自动求助，发生在五个任务中：两次重复动作停滞、五次低预算；EGAB 共生成九次，没有主动求助或四次连续 thought 触发。五次回复后首个生成即选出并实际执行命令；另两次在灯光任务各拒绝四条无法规范化的 `examine pillow ... with desklamp 2`，随后用满四次生成仍未恢复行动。真实回执因此覆盖了无效命令守卫和调用上限；重复动作守卫的拒绝分支、主动求助与追问交互仍只有单测证据。

| v7 条件 | 成功数 | 每集模型调用 | 每集输入 token | 每集生成 token | 每集环境步数 |
| --- | ---: | ---: | ---: | ---: | ---: |
| baseline | 9/12 | 18.75 | 36,476 | 222.67 | 15.17 |
| EGAB，按事件介入 | 9/12 | 19.83 | 42,125.92 | 270.83 | 14.42 |

v7 资产位于同级 `alfworld-collaboration-20261022-v7/`：[合同](../../egab-core-research-20261016/alfworld-collaboration-20261022-v7/plan.json)、[原生回执复算](../../egab-core-research-20261016/alfworld-collaboration-20261022-v7/run/analysis.json)、[逐任务及介入前一致性审计](../../egab-core-research-20261016/alfworld-collaboration-20261022-v7/optimization-audit.json) 和可重跑的 `audit_optimization.py`。合同 SHA256 为 `913e0ec6693b9fe794b98b2b27810a6ba4f51b0484b75a1c6bbe52a8f293f99f`，冻结 benchmark 源码 SHA256 为 `ea9a4dc5e879cc8a6e5964edeaa7dbdad4f0fec791e182759ec1cc2d78646c95`；这是该轮实现的快照，后续改动另行冻结。

v7 恢复了两个物体任务的成功，并使未介入阶段与 baseline 一致；当时仍没有高于 baseline 的整体收益。冷却和灯光任务仍失败，实际建议也存在重复已完成子目标、忽略已持有物体的问题。

## 公开证据与命令身份：v11 完整复测

这次沿真实失败轨迹检查了输入、进度判断和执行回接。v7 的首次求助确实包含此前全部公开执行历史，问题不能解释为历史被截断；协作模型当时没有收到主 Agent 的两条公开示范。四组离线诊断共生成 39 次：仅补示范、仅整理时间线、要求逐字引证都未稳定纠正进度；将主 Agent 未执行的原始输出移出上下文后，盘子进度判断改善。将原任务放在时间线末尾，也比另试的短指令、扩展实体状态格式更合适，但灯光任务仍然误判。短指令和实体状态版本还输出了不存在的环境工具，未采用。

离线诊断只比较已暴露的三个首次请求，不能当作完整任务成功证据。原提示重放与 v7 三条首回复逐字相同；[前 30 次诊断](../../egab-core-research-20261016/alfworld-progress-replay-20261022/diagnostic-analysis.json)和[后 9 次诊断](../../egab-core-research-20261016/alfworld-task-focus-replay-20261022/diagnostic-analysis.json)保留逐条输出及适用边界。

最终实现保留独立 EGAB 会话，没有增加摘要或 reviewer 调用：

- 每条公开回执有稳定 `O1`、`O2` 编号，原文时间线只呈现一次；回复可提供 `completed`、`remaining` 和出处回读，未知或已省略引用在原预算内报错。引用验证来源，不验证模型对状态的解释。
- EGAB 获得与主 Agent 相同的两条公开示范，独立标成其他任务的示例。最近四条主 Agent 原始输出仅存审计回执；回传主 Agent 的协作前缀只保留对话和可选进度，不重复费用、证据正文或校验记录。
- 回复后的四次主 Agent 调用内，拒绝会改变动作身份的归一化，并把原提案、映射结果和必要的先导航提示交还主 Agent。宿主不替它选择目标；同义写法可能被保守拒绝，后续放置 helper 也不在这项文字身份保证内。

实现经过四份独立冻结 smoke，每份都用相同的盘子、灯光、书本三个任务，各跑两组共六集。退步版本也保留，不拼接出最优成绩。

| smoke | EGAB | baseline | EGAB 每集模型调用 | EGAB 每集输入 token | EGAB 每集生成 token |
| --- | ---: | ---: | ---: | ---: | ---: |
| [v8](../../egab-core-research-20261016/alfworld-collaboration-20261022-v8-smoke/run/analysis.json) | 0/3 | 1/3 | 32.67 | 89,413 | 788 |
| [v9](../../egab-core-research-20261016/alfworld-collaboration-20261022-v9-smoke/run/analysis.json) | 1/3 | 1/3 | 30.33 | 82,381.67 | 667.67 |
| [v10](../../egab-core-research-20261016/alfworld-collaboration-20261022-v10-smoke/run/analysis.json) | 0/3 | 1/3 | 30.67 | 70,269.33 | 459.67 |
| [v11](../../egab-core-research-20261016/alfworld-collaboration-20261022-v11-smoke/run/analysis.json) | 1/3 | 1/3 | 29 | 65,797.33 | 448 |

v8 暴露了“放书到 desk”被上游归一化成“放回 bed”；v9 加入身份守卫后恢复成功。v10 缩短回传前缀、调整目标位置后，主 Agent 连续四次提出远程放置而被拒绝，书本再次失败。v11 在拒绝反馈中明确提示先导航，恢复成功。多项改动同时存在，这些 smoke 不支持单个组件的因果收益或未见任务结论。

v11 完整复测的源码与其 smoke 八项哈希完全相同，运行前再次验证。24 份回执都通过原生评分、预算及终态检查；三项 smoke 的全部六集在完整运行中重现相同 prompt、原始输出、token 数和原生轨迹，耗时另行保留。

| v11 完整条件 | 原生成功 | 每集模型调用 | 每集输入 token | 每集生成 token | 每集环境步数 | 每集秒数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | 9/12 | 18.75 | 36,476 | 222.67 | 15.17 | 5.81 |
| EGAB | 9/12 | 19.50 | 40,340.75 | 302.17 | 14.08 | 6.83 |

逐任务 0 胜、0 负、12 平，exact McNemar p=1.0；平局不证明等效。相对 baseline，EGAB 实际调用多 4.00%、输入 token 多 10.60%、生成 token 多 35.70%。相对 v7，输入 token 少 4.24%、调用少 1.68%，生成 token 多 11.57%；耗时受本机运行影响，仅作描述。减少部分上下文没有带来成功率提升。表中为本轮逐集实际成本；此前离线诊断、smoke 和各完整旧轮的开发开销分别保留，没有摊入此表。

| 任务 | baseline 成功 | EGAB 成功 | 模型调用 baseline / EGAB | 环境步数 baseline / EGAB | EGAB 求助数 |
| --- | --- | --- | ---: | ---: | ---: |
| pick_and_place-00 | 是 | 是 | 18 / 18 | 16 / 16 | 0 |
| pick_and_place-01 | 是 | 是 | 11 / 11 | 7 / 7 | 0 |
| look_at_obj-02 | 是 | 是 | 13 / 13 | 9 / 9 | 0 |
| look_at_obj-03 | 否 | 否 | 29 / 31 | 26 / 16 | 2 |
| pick_clean_then_place-04 | 是 | 是 | 13 / 13 | 8 / 8 | 0 |
| pick_clean_then_place-05 | 是 | 是 | 12 / 12 | 9 / 9 | 0 |
| pick_heat_then_place-06 | 是 | 是 | 10 / 10 | 6 / 6 | 0 |
| pick_heat_then_place-07 | 是 | 是 | 11 / 11 | 7 / 7 | 0 |
| pick_cool_then_place-08 | 否 | 否 | 29 / 31 | 25 / 24 | 2 |
| pick_cool_then_place-09 | 否 | 否 | 29 / 31 | 26 / 23 | 1 |
| pick_two_obj-10 | 是 | 是 | 26 / 28 | 23 / 24 | 1 |
| pick_two_obj-11 | 是 | 是 | 24 / 25 | 20 / 20 | 1 |

书本任务中，EGAB 读到 book 3 已放到 desk、book 1 已拿起，建议放置 book 1。守卫拒绝 `move book 1 to desk 1` 被改成 `move book 1 to bed 1`；随后主 Agent 自选 `go to desk 1` 并正确放置，原生 `won=True`。baseline 同样成功，因此这是回接故障修复的实例，不是新救回的任务。

盘子任务的两次进度判断均正确引用 `O4`、`O6`，承认已取得并冷却盘子；建议仍只有“拿到柜子放进去”，主 Agent 继续搜索柜子而未完成放置。低预算时 `take plate 1 to cabinet 5` 映射到 `move plate 1 to cabinet 5` 被保守守卫拒绝，也说明纯文字身份检查会牺牲部分同义写法。

灯光任务仍把 `O2` 已出现的枕头说成未找到，继续要求检查床。首轮四次提案均被映射回重复的 sidetable 检查而遭拒；后续主 Agent 仍反复看床，没有取枕头。来源引用有效仍可伴随错误进度判断。

鸡蛋任务一次求助的两次生成均列出 18 条引用，超过 schema 的 8 条上限；第二次没有修正，EGAB 按原两步预算返回 `unavailable`。这两次生成及一次重试全部计入成本。主 Agent 最后找到并冷却鸡蛋，但未放入 microwave。这项失败同时包含协作格式错误和后续任务预算耗尽，不能归因于被修复的动作身份问题。

独立标准库审计通过 3,228 条检查、零错误：八项运行源码与仓库一致；baseline 的 225 次生成、182 步与 v7 逐字一致；首次介入前共 175 次生成、134 步与 baseline 一致，七个无求助任务整集一致。七次自动求助实际生成八次，六个进度回复接受了 20 个引用；未知引用错误为零，引用数量 schema 错误两次。回复后拒绝四次重复动作映射、两次身份变化。审计检查信息来源、回读、成本和选择过程，不验证进度语义或端到端动作保证；主动求助和追问继续主要由工程测试覆盖。

本轮受影响代码的验证为 137 项测试、32 个子测试通过，命令如下；没有重跑未知的全仓外部测试：

```bash
uv run --no-project --with pytest --python .venv/bin/python python -m pytest -q \
  tests/test_benchmark_alfworld.py tests/test_collaboration_agent.py \
  tests/test_collaboration_evidence.py tests/test_run_collaboration.py \
  tests/test_agent.py tests/test_agent_model.py tests/test_agent_tools.py tests/test_run_agent.py
```

v11 资产：[冻结合同](../../egab-core-research-20261016/alfworld-collaboration-20261022-v11/plan.json)、[24 集复算](../../egab-core-research-20261016/alfworld-collaboration-20261022-v11/run/analysis.json)、[独立审计](../../egab-core-research-20261016/alfworld-collaboration-20261022-v11/evidence-audit.json)、[可复跑审计脚本](../../egab-core-research-20261016/alfworld-collaboration-20261022-v11/audit_evidence.py)、[逐任务与 smoke 一致性](../../egab-core-research-20261016/alfworld-collaboration-20261022-v11/development-comparison.json)、[验证记录](../../egab-core-research-20261016/alfworld-collaboration-20261022-v11/verification.json)和[交付记录](../../egab-core-research-20261016/alfworld-collaboration-20261022-v11/completion.json)。合同 SHA256 为 `3fad686a176d7ee8cbf9b4566c534775f375210f51a8ddb5cb7b9c27e3427c2d`；benchmark 源码为 `69a24efdc59e814537369356343ca71ce2775c4b46d6c0fb7afd6bcd7492428b`。

当前系统已经能按公开证据提供可追溯进度，并把归一化拒绝结果交回主 Agent；剩余瓶颈是进度语义、具体下一步建议和格式错误后的有效修正。后续应在开发任务上修正这些行为，再冻结未参与本轮开发的新任务验证。当前没有历史经验库、训练或独立泛化收益证据。
