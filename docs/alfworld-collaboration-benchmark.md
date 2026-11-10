# ALFWorld 协作 Agent 开发测试

2026-11-11完成[14B同任务复现](../paper/results/notice-position-replication-14b-20261111.md)：108/108集、零基础设施错误，无说明/前置/尾置成功21/36、22/36、2/36。主front−tail为+55.56个百分点，21胜1负14平，p=1.0967254638671875e-5，95%区间[38.89,72.22]个百分点；前置相对无说明p=1。尾置34/36集、前置5/36集零环境动作。位置效应在同家族第二模型及相同36任务复现，但协作净收益与接口安全仍未建立，不能计成72个独立任务。

2026-11-10新增[同一控制器下的受控说明位置结果](../paper/results/notice-position-control-20261110.md)：36目标×3臂完整108集，absent/front/tail成功22/36、23/36、0/36；主front−tail为+63.89个百分点，p=2.384185791015625e-7。位置效应在该设置下得到支持，前置相对无说明p=1，仍未证明协作净收益。新实验与下述历史版本分开报告。

## 开发分支记录：revision 6，2026-10-27

revision 6已完成三个任务的smoke和30任务开发池，冻结配置与原生回执见[实验总览](../experiments/README.md)。30任务池两组各运行一次，baseline成功22/30、EGAB成功0/30，成对0胜22负8平，exact McNemar p=4.76837158203125e-7。EGAB每集平均35.7次模型调用、92,084.5输入token、929.23生成token、1.83环境步；baseline分别18.47次、35,349.73、235.67、14.47。三个任务smoke两组均0/3，仅为开发诊断。

这一版本加入公开执行记录的有界摘要、helper建议的可执行命令门控、一次有界重问，以及循环每次再现时的再次咨询；主Agent的交互命令若会被宿主改写，则在剩余额度允许时拒绝替换并反馈。说明仍位于首次调用的续写点之前。30任务池按预先记录的无结果筛选规则扩展旧12任务；任务均为已暴露开发任务，多项机制同时改变，不能作为独立确认或单项组件收益。

此前GitHub同步修复两项离线发现的实现问题：合法的`inventory`/`look`观察建议可通过命令提取；分析器正确关联被重问取代的请求和最终动作回执。定向57项测试通过。这两项revision 6修复尚未单独重跑该冻结，不改变上述结果。默认冻结接口仍为revision 4；revision 6由调用者显式选择。

## 既有接入：显式聊天 interface revision 4/5

2026-10-26 新冻结设置 collaboration_interface_revision=4，仍使用共同 `session.as_tool()`，helper 只回复 message/sources，观察问题直接写在正文中。宿主对话保留 sources 和有界 delivered_evidence。主 Agent 的普通 thought/action 直接回原宿主，不增加帮助后强制动作、归一化重试或宿主校验反馈。宿主继续只回传实际公开动作和观察，EGAB 没有环境执行权；原生终止与评分不变。会话配置累计求助 / 模型预算及共享 episode deadline，每轮仅交付有界的必要证据。

revision 4 相对 revision 3 只改三处，均来自 revision 3 首次真实复测的离线诊断（见下文“公开证据与命令身份：revision 3 首次真实模型复测”的“为什么一次都没求助”）：

- **说明位置**：可选 `ask_egab` 的说明不再放在提示开头，而是追加在原生 transcript 的续写标记 `>` 之前，使它与两条 `think:` 公开示范不再争夺同一次续写的续写点。原生 transcript 本身逐字不变。
- **对话投影**：一旦本集出现过交流，说明前面再插入本集已交付对话的有界投影（只含 `reply_id`/`status`/`message`），因此最新建议同样落在续写点前，而不是留在历史中段。
- **有界自动 check-in**：恢复 v11 的 stagnation 与低预算两类自动咨询，两者每集各至多一次；只有调用方显式声明求助上限（`egab_max_requests`）时启用，revision 2/3 的冻结重放保持纯聊天语义。

revision 4 与 revision 5 都已经接真实模型各跑完一轮 12 任务配对，结果分别见“公开证据与命令身份：revision 4”和“单变量对照：revision 5”。两轮观察到严重的环境行动退化，EGAB 臂 2/12 与 0/12，均显著低于共享 baseline 的 9/12。revision 5 只删掉说明里的 `think:` 菜单项，把 think 循环换成 ask 循环，成功率没有回升。2026-11-10 解释修正：这些版本与前置或无说明的历史版本还存在 actor 实现差异，不能把损失单独归因于说明位置。各区段仍各自冻结、不得拼接分数。

## 历史实验

日期：2026-10-22。状态：v11 已完成 12 任务、24 集配对，EGAB 与 baseline 均为 9/12，逐任务全平；137 项定向测试、32 个子测试及 3,228 条独立回执检查通过。各版本分别冻结，不拼接分数。最新结果见文末“公开证据与命令身份：v11 完整复测”。

本轮测试[当前 EGAB 协作接口](system.md)，比较原 ReAct 主 Agent 与 ReAct + EGAB。相关论文为 [SAG](https://arxiv.org/abs/2610.07335v1)，复用其固定作者代码的 ALFWorld 动作循环、两条公开 few-shot、动作归一化和 fallback；本轮关闭 SAG critic、在线训练和示例累积，不是完整 SAG 复现。

## 比较合同

以下合同与结果描述 v1–v11 各轮已经完成的实验；小节里的“当前版本”“新接入”都指该轮冻结时的实现，不是 revision 4。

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

受控说明位置接口在冻结时同时指定 `--notice-position-study --collaboration-revision 5`，生成 `notice_absent`、`notice_front`、`notice_tail` 三臂。三臂共用同一控制器、helper、主动/自动咨询、拒绝处理和预算；`absent` 仅不呈现工具说明，不是原 ReAct baseline。既有 chat 统一放在原生 transcript 之前，只有 notice 的位置变化；hard ceiling 关闭，不能同时传 `--hard-request-ceiling`。设计、样本边界和执行门槛见[受控协议](../paper/notice-position-control-protocol.md)。

下面仅示范协议中的三个已暴露 smoke 任务。先设置 `EGAB_PILOT_ROOT` 为固定 pilot 路径、`EGAB_CAMPAIGN` 为尚不存在的新目录，并在仓库根目录、协议约定的本地运行时中执行。正式确认须将 `--tasks` 换为 pool 的完整 `confirmation_task_ids`，不能把兼容保留的旧任务并入确认集。

```bash
python scripts/benchmark_alfworld.py --freeze \
  --pilot-root "$EGAB_PILOT_ROOT" --out "$EGAB_CAMPAIGN" \
  --pool paper/notice-position-control-pool.json \
  --tasks pick_and_place-00 look_at_obj-02 pick_two_obj-10 \
  --notice-position-study --collaboration-revision 5
python "$EGAB_CAMPAIGN/source/scripts/benchmark_alfworld.py" --preflight \
  --plan "$EGAB_CAMPAIGN/plan.json" --out "$EGAB_CAMPAIGN/preflight.json"
python "$EGAB_CAMPAIGN/source/scripts/benchmark_alfworld.py" --run \
  --plan "$EGAB_CAMPAIGN/plan.json" --out "$EGAB_CAMPAIGN/run"
python "$EGAB_CAMPAIGN/source/scripts/benchmark_alfworld.py" --analyze --out "$EGAB_CAMPAIGN/run"
```

研究开关只用于 `--freeze`；后续三阶段读取冻结合同。`--preflight` 的输出是文件，`--run` 的输出是全新目录，`--analyze` 读取该运行目录。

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

v7 资产位于同级 `alfworld-collaboration-20261022-v7/`：[合同](../artifacts/research-records/alfworld-collaboration-20261022-v7/plan.json)、[原生回执复算](../artifacts/research-records/alfworld-collaboration-20261022-v7/run/analysis.json)、[逐任务及介入前一致性审计](../../egab-core-research-20261016/alfworld-collaboration-20261022-v7/optimization-audit.json) 和可重跑的 `audit_optimization.py`。合同 SHA256 为 `913e0ec6693b9fe794b98b2b27810a6ba4f51b0484b75a1c6bbe52a8f293f99f`，冻结 benchmark 源码 SHA256 为 `ea9a4dc5e879cc8a6e5964edeaa7dbdad4f0fec791e182759ec1cc2d78646c95`；这是该轮实现的快照，后续改动另行冻结。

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
| [v8](../artifacts/research-records/alfworld-collaboration-20261022-v8-smoke/run/analysis.json) | 0/3 | 1/3 | 32.67 | 89,413 | 788 |
| [v9](../artifacts/research-records/alfworld-collaboration-20261022-v9-smoke/run/analysis.json) | 1/3 | 1/3 | 30.33 | 82,381.67 | 667.67 |
| [v10](../artifacts/research-records/alfworld-collaboration-20261022-v10-smoke/run/analysis.json) | 0/3 | 1/3 | 30.67 | 70,269.33 | 459.67 |
| [v11](../artifacts/research-records/alfworld-collaboration-20261022-v11-smoke/run/analysis.json) | 1/3 | 1/3 | 29 | 65,797.33 | 448 |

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

v11 资产：[冻结合同](../artifacts/research-records/alfworld-collaboration-20261022-v11/plan.json)、[24 集复算](../artifacts/research-records/alfworld-collaboration-20261022-v11/run/analysis.json)、[独立审计](../../egab-core-research-20261016/alfworld-collaboration-20261022-v11/evidence-audit.json)、[可复跑审计脚本](../../egab-core-research-20261016/alfworld-collaboration-20261022-v11/audit_evidence.py)、[逐任务与 smoke 一致性](../../egab-core-research-20261016/alfworld-collaboration-20261022-v11/development-comparison.json)、[验证记录](../../egab-core-research-20261016/alfworld-collaboration-20261022-v11/verification.json)和[交付记录](../../egab-core-research-20261016/alfworld-collaboration-20261022-v11/completion.json)。合同 SHA256 为 `3fad686a176d7ee8cbf9b4566c534775f375210f51a8ddb5cb7b9c27e3427c2d`；benchmark 源码为 `69a24efdc59e814537369356343ca71ce2775c4b46d6c0fb7afd6bcd7492428b`。

## 公开证据与命令身份：revision 3 首次真实模型复测

日期：2026-10-26。revision 3 此前只通过公开合成 caller 合同和对应 analysis fixture，本轮第一次接真实模型。资产在新建目录 `alfworld-collaboration-rev3-20261026/`，任务、种子、预算、两条公开示范和调度顺序与 v11 相同；没有复用任何旧运行的输出目录。

同时取消 v11 的自动介入：不再有 stagnation 和低预算 check-in，也没有帮助后的强制动作、归一化重试或宿主校验反馈。主 Agent 只有主动写出 `ask_egab:` 才会联系协作模型，求助本身消耗它自己的一次调用。

| 冻结身份 | SHA256 |
| --- | --- |
| 合同 `plan.json` | `c22890d8057eb9e7370fb13e251d8b4c327ea5954afed12bc5eb0ab48fe15b6c` |
| 快照 `source/scripts/benchmark_alfworld.py` | `28f1a3c939c7ca153988329a9cc5d013ef319c2b465be0b09a57b6ccd16109a9` |
| 复算 `run/analysis.json` | `be105c424dde0d27c9b64747089f0152eaf05631796e1f1702ad93f0ae7424a6` |
| 启动脚本 `runtime.sh` | `2cac72abbb12d06dc6c3779267633a2147fdca364d10de4fa8a75cfab72b437c` |

`--preflight` 重置 12 个原生任务，模型调用为零，回执与 v11 逐字一致。24 集全部完成，共 146.9 秒，没有 episode 基础设施错误，所有 `limit_reason` 为空。

| revision 3 条件 | 原生成功 | 每集模型调用 | 每集输入 token | 每集生成 token | 每集环境步数 | 每集秒数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | 9/12 | 18.75 | 36,476 | 222.67 | 15.17 | 5.78 |
| EGAB | 7/12 | 19.75 | 40,583 | 264.58 | 15.17 | 6.46 |

成对为 1 胜、3 负、8 平，exact McNemar 双侧 p=0.625；这是开发集描述，不证明差异。相对 baseline，实际调用多 5.33%（225 → 237）、输入 token 多 11.26%（437,712 → 486,996）、生成 token 多 18.82%（2,672 → 3,175）；两臂环境步数完全相同。

### 主 Agent 一次都没有求助

12 个 EGAB 任务的 237 次主 Agent 生成中，`ask_egab:` 出现 0 次：会话记录 0 次求助、0 次协作模型调用、0 次交付，`egab_report.requests` 全为零。`--analyze` 对 revision 2 以上版本的断言（自动求助数为零、全部交流为 voluntary）在空交流集上照常通过。因此 EGAB 臂与 baseline 的唯一实测差别，是每次生成前多出的 464 字符聊天说明；已逐条核对覆盖 237/237 次调用，且没有任何一次提示里出现过协作回复。

7/12 因此只衡量这段说明对 7B 主 Agent 行为的影响，不是协作能力成绩，也不能和 v11 的 9/12 比较协助价值。

离线的自动只读检查确认这不是接入故障：

- 12/12 个 baseline 原生轨迹与 v11 baseline 逐字相同，baseline 侧没有漂移，差异只可能来自 EGAB 臂新增的前缀。
- v2 当时也是零求助、常驻 394 字符前缀，得 8/12；两轮逐任务结果只在 `pick_heat_then_place-06` 不同（v2 的 EGAB 臂成功、本轮失败）。两个零求助版本在 11/12 个任务上一致，进一步说明观察到的波动来自主 Agent 对前缀的敏感性，而不是会话内容。
- v11 的七次求助全部由自动 stagnation 和低预算 check-in 产生，本轮把它们删掉后，协作通道的实际使用降到零。

| 任务 | baseline 成功 | EGAB 成功 | 模型调用 baseline / EGAB | 环境步数 baseline / EGAB | EGAB 求助数 |
| --- | --- | --- | ---: | ---: | ---: |
| look_at_obj-02 | 是 | 是 | 13 / 10 | 9 / 6 | 0 |
| look_at_obj-03 | 否 | 是 | 29 / 9 | 26 / 5 | 0 |
| pick_and_place-00 | 是 | 是 | 18 / 24 | 16 / 22 | 0 |
| pick_and_place-01 | 是 | 是 | 11 / 11 | 7 / 7 | 0 |
| pick_clean_then_place-04 | 是 | 是 | 13 / 13 | 8 / 8 | 0 |
| pick_clean_then_place-05 | 是 | 是 | 12 / 14 | 9 / 9 | 0 |
| pick_cool_then_place-08 | 否 | 否 | 29 / 29 | 25 / 25 | 0 |
| pick_cool_then_place-09 | 否 | 否 | 29 / 29 | 26 / 27 | 0 |
| pick_heat_then_place-06 | 是 | 否 | 10 / 29 | 6 / 25 | 0 |
| pick_heat_then_place-07 | 是 | 是 | 11 / 11 | 7 / 7 | 0 |
| pick_two_obj-10 | 是 | 否 | 26 / 29 | 23 / 23 | 0 |
| pick_two_obj-11 | 是 | 否 | 24 / 29 | 20 / 18 | 0 |

四个不同任务都不是协作导致的：

- `look_at_obj-03` 是本轮唯一的胜例，但两臂都没有求助，EGAB 臂在 5 步内 `take pillow 2` 后用 desklamp 1 完成，baseline 反复 `examine sidetable 2` 耗尽 29 次调用。这是纯主 Agent 路径差异。
- `pick_heat_then_place-06` 中 EGAB 臂加热了 `mug 1`，随后连查 cabinet 1、2、3、9、10 直到 29 次调用；baseline 加热 `mug 3`，一次 cabinet 1 后 6 步完成。前缀改变了它早期选中的物体，后面就没有补救机会。
- `pick_two_obj-10` 的 EGAB 臂停在 `go to ottoman 1`，未放置；`pick_two_obj-11` 在 drawer、shelf、safe 之间反复搜索。两者都零求助，失败原因是没有协作信息可用，而不是收到了差建议。

### 为什么一次都没求助

这不是格式没对上或额度耗尽，而是这个选项根本没有进入模型的候选集：237 次输出里 `egab`、`ask`、`chat`、`help`、`assistant` 五个字符串各出现 0 次，连近似的错误写法都没有；生成长度最长 90 token（上限 100），不存在想写但被截断的情况；十二条轨迹也从未触发 29 次调用以外的中途终止。可核对的三项观察指向同一类原因。

**一、说明位置。** 唯一真的产生过主动求助的是首轮：把同类说明放在续写点前 530 字符处，4 个 episode 各问一次（共 329 次生成），提问都在第 3–4 次调用。本轮 464 字符的说明放在最前面，首个提示里距生成点 4,034–5,636 字符，中间隔着 3,767 字符的两条公开示范和整段 transcript。

把历次运行的每次主 Agent 生成按说明所在位置汇总（按前缀首行与 `OPTIONAL COLLABORATION TOOL:` 标记判定，不靠字符距离）：

| 说明位置 | 参与汇总的生成 | 主动求助 |
| --- | ---: | ---: |
| 提示开头（v2 224、v7 54、v11 51、rev3 237） | 566 | 0 |
| 续写点前（首轮 329） | 329 | 4 |
| 提示里没有说明（v7、v11 介入前） | 350 | 0 |

也就是说，三个独立 campaign 的 566 次开头位置的生成一次都没有求助。这是位置假设目前最强的证据；但它仍然不是因果实验——首轮说明文字更长、措辞不同，v2 与 rev3 的开头说明又各自不同，三者同时变化。首轮那四次提问发生在 `pick_clean_then_place-04/05` 和 `pick_cool_then_place-08/09`，其中后两个任务本轮也失败、也一次没问；本轮另外失败的两个任务在该轮都没问过，需求与时机并不完全对应。

**二、示范与说明冲突。** 两条公开示范示范的是 `think: … > 动作`，从不示范聊天写法；说明本身只有一句“output: ask_egab:”。把说明移到最前面，等于先用 90 token 声明一个可选入口，紧接着 3,767 字符（约 1,300 token）的示范用更长的 `think: …` 句法把续写拉回 think/action。首个 think 采用示范模板句（`to solve the task, I need to find and take …`）的比例从 baseline 的 6/12 升到 12/12（Fisher 双侧 p=0.014），同期 baseline 里有 4/12 会在首个 think 里写出“某物体更可能出现在某几类容器”这类位置先验、本轮只剩 1/12（p=0.32，不足以下结论）。前者说明前缀确实把开头推理拉向了示范的句法，后者提示它没把开头推理拉向更细致的搜索计划；两项都指向“示范的句法压过了说明”，而这正是求助句式没有被选中的同一机制。

**三、没有触发条件。** v11 的七次求助全部来自 stagnation 和低预算 check-in；v11 在说明出现后的 51 次生成里同样没有过一次主动求助。revision 3 删掉自动介入后，唯一入口是“主 Agent 自愿认为自己需要帮助”，而 237 次输出里没有一次表达卡住（`stuck`、`not sure`、`cannot find` 等模式 0 次命中）；失败的 episode 里它的 think 始终是“下一步我再去查 cabinet 3”。在贪心解码下求助要成为该步 argmax，而这些轨迹里它从未接近过。

**成本分解。** 每次调用固定多 90 个 prompt token，237 次共 21,330，占总增量 49,284 的 43%；其余 27,954（57%）来自多出的 12 次调用和更长的轨迹。首个主 Agent 输出在 10/12 个任务上与 baseline 不同，首个环境动作在 5/12 个任务上不同；同样带常驻前缀的 v2 分别是 8/12 和 2/12，v7、v11 因说明只在介入后加入而为 0/12。本轮的主 Agent 行为漂移是这几轮里最大的。

### 复核

独立标准库审计 301 项检查零失败：源码与七项输入哈希、两个上限、每集单一终态、baseline 隔离、EGAB 侧公开轨迹相等、同任务 reset 与示范一致、行序和 analysis 复算。事后重跑 `--analyze` 得到逐字节相同的分析结果。

受影响代码 `tests/test_benchmark_alfworld.py` 40 项通过；`pytest tests -k "alfworld or collaboration or chat"` 通过 468 项、跳过 2 项。

资产：[冻结合同](../artifacts/research-records/alfworld-collaboration-rev3-20261026/plan.json)、[24 集复算](../artifacts/research-records/alfworld-collaboration-rev3-20261026/run/analysis.json)、[独立审计输出](../../egab-core-research-20261016/alfworld-collaboration-rev3-20261026/evidence-audit.txt)、[可复跑审计脚本](../../egab-core-research-20261016/alfworld-collaboration-rev3-20261026/audit_evidence.py) 和 [启动记录](../../egab-core-research-20261016/alfworld-collaboration-rev3-20261026/launch.json)。

结论：revision 3 的接入没有破坏原生循环，预算、终态和隔离全部成立；但在这个 7B 主 Agent 上，纯可选的求助入口实际上不会被使用。只要没有自动触发，协作机制就是空转，提示前缀本身还带来 11% 的输入 token 开销和可观察到的主 Agent 行为漂移。后续要么让求助入口在真实轨迹上被实际使用（例如恢复有界自动 check-in，并单独冻结重测），要么换成会主动提问的更强主 Agent；在此之前，本接口不存在可测量的协作收益。当前没有历史经验库、训练或独立泛化收益证据。

## 接口重构：revision 4

日期：2026-10-26。这次只改接入接口，不改动任何历史冻结产物：v11、rev3 及更早 campaign 的 `plan.json`、`source/` 快照、`run/` 与审计文件保持原样，仍按各自冻结的 revision 重放。revision 4 与 revision 5 都已接真实模型跑完 12 题配对（结果见下文两节），结论是否定的：两条 revision 都显著变差。本节只记接口合同与工程测试；成功率与成本结论一律以冻结 campaign 的 `analysis.json` 为准。

### 改了什么

| 位置 | revision 3 | revision 4 |
| --- | --- | --- |
| 可选工具说明 | 提示开头，距续写点 4,034–5,636 字符 | 追加在原生 transcript 的 `>` 续写标记之前 |
| 已交付对话 | 仅在发生过交流后作为前缀插入提示开头 | 同样插入，但和说明一起放在续写点前 |
| 自动介入 | 无，只有主 Agent 主动 `ask_egab:` | stagnation 与低预算 check-in，各每集至多一次 |
| 回复后行为 | 无强制动作、无归一化重试、无宿主校验 | 不变 |
| 原生 transcript | 逐字不变 | 逐字不变（只在末尾 `>` 前追加） |

说明正文本身也重写：`OPTIONAL COLLABORATION TOOL:` 段落显式写出“你可以继续 `think:`、一条 household 命令、或一行 `ask_egab:`”，说明求助消耗一次主 Agent 调用、EGAB 看不到隐藏状态、且允许在被卡住之前就提问，最后附本集剩余请求数。这样说明和示范示范的是同一组续写选项，而不是让 `think: … >` 示范独占续写点。

两类自动 check-in 直接复用 v11 的触发器与配额：连续四次纯 thought，或连续两次完全相同的 `(action, observation)`；以及最后八次主 Agent 调用前的低预算提醒。自动咨询在回执的 `context.automatic_trigger` 中标注，主动求助不带该字段。自动咨询只在调用方显式传入求助上限时启用，因此 revision 2/3 的冻结重放通过同一个类仍走纯聊天路径，不需要保留第二份实现。

### 合同与测试

`--freeze` 现在写入 `collaboration_interface_revision: 4`，以及 `interface_format`、`egab_auto_triggers`（stagnation / low_actor_budget 两条“at most once per episode”）、`egab_instruction_placement`、`egab_post_reply_action_required: false` 和 `egab_host_validation_feedback: false`。`--analyze` 对 revision 4 增加逐调用与逐交流检查：

- 每条 actor 提示内恰好出现一次 `OPTIONAL COLLABORATION TOOL:`，位于续写点前的最后一行，且以 `Requests left in this episode: <n|unlimited>.` 加 `\n>` 结尾；非 actor 调用（EGAB 自身）的提示不得包含该说明。
- 每个交流的 `trigger` 属于 `voluntary`/`stagnation`/`low_actor_budget`，两类自动触发器各自计数至多一，`voluntary` 交流不带 `automatic_trigger`。
- `context` 只含 `actor_calls_used`、`actor_calls_remaining`、`automatic_trigger`，剩余调用数与冻结上限自洽；低预算交流的已用调用数必须已进入最后八次。
- 回复序列化长度不超 `egab_max_delivery_chars`，且不出现 `followup`/`response_required` 之类的回复后强制字段。
- 求助计数分成两个上界：被拒绝的求助（`reply.status == "request_limit"`）仍然消耗一次主 Agent 调用，所以它的上界是 `max_actor_calls`；真正送达工具的求助数不得超过 `egab_max_requests`。早先两者合并成 `min(max_actor_calls, egab_max_requests)` 的写法会把一个反复越界发问的 actor 判成回执不合法，而不是把越界发问记成行为证据。

`tests/test_benchmark_alfworld.py` 新增三项针对 revision 4 的用例：说明落在续写点前且示范仍在提示开头、两类自动 check-in 各只发生一次、主动求助的后续提示同时含本集对话与剩余请求数；并断言不带求助上限构造的 `ChatActor` 保持 revision 2/3 的零自动咨询语义。另有四项：拒绝式求助计入尝试而非送达、冻结时记录 `egab_hard_request_ceiling` 且不改提示正文、硬边界下越界发问直接结束本集、硬边界下的回执不得出现 `request_limit`。`tests/test_collaboration_callers_v8.py` 的宿主合同断言同步改为尾部布局。当前完整结果：`tests/test_benchmark_alfworld.py` 与 `tests/test_collaboration_callers_v8.py` 共 71 项通过；`pytest tests -k "alfworld or collaboration or chat"` 通过 476 项、跳过 2 项。

### 下一步

revision 4 与 revision 5 中入口实际被使用（revision 4 每集平均 1.92 次、revision 5 每集平均 4 次送达），同时观察到环境行动退化。2026-11-10 解释修正：历史版本没有隔离位置与 actor 实现；硬边界实验检验了成本截停，没有检验关闭求助后允许继续执行时的恢复。下面保留原后续研究安排；第 1 项现已由[2026-11-10受控实验](../paper/results/notice-position-control-20261110.md)完成，第 2 项是既有成本截停记录，第 3 项后由[同任务14B复现](../paper/results/notice-position-replication-14b-20261111.md)检验，仍未建立协作净收益：

1. 把说明移回提示开头或整段去掉，作为“续写点放置”这一单变量的反向对照；v2/v6/rev3 与 v7/v11 已经分别提供 7–9/12 的证据，缺的是同一代 actor 类的直接对照。
2. 硬边界的成本截停效果已经验证（此项已完成）。开关是冻结合同里的 `egab_hard_request_ceiling`（`--freeze --hard-request-ceiling`），默认 `false`，只影响宿主侧行为、不改提示正文。2026-10-27 的 `alfworld-collaboration-rev5-ceiling-20261027` 把它打开跑完一整代：计划与 revision 5 只差 `campaign`、`egab_hard_request_ceiling` 与基准脚本哈希三个字段，零调用 preflight 的回执与 revision 5 逐字节相同。结果成本端完全按设计生效（送达 48 次、零拒绝、提问轮 292 → 57、主 Agent 调用 348 → 112），但原生成功仍是 **0/12**（配对 W0/L9/T3，精确 McNemar p = 0.00390625），12 集里 10 集在零环境步数时以 `request_ceiling_reached` 结束。2026-11-10 解释修正：开关直接终止 episode，没有给予 actor 在关闭求助后继续行动的机会，因此不能据此排除持续咨询对失败的作用，也不能判断允许继续执行时能否恢复。证据见 `paper/alfworld-notice-position.md` 的 request-ceiling follow-up 一节与可复算的 `paper/results/alfworld-notice-position.md`。
3. 换成会主动提问的更强主 Agent；在当前 7B 上，这个接口不存在可测量的协作收益。

这些历史 campaign 尚未显示协作收益；它们记录了所测尾部布局版本中的严重行动退化，不能单独归因于放置位置。

## 公开证据与命令身份：revision 4

日期：2026-10-26。资产在新建目录 `alfworld-collaboration-rev4-20261026/`，任务、种子、预算、两条公开示范、调度顺序与模型权重与 v11/rev3 相同，没有复用旧输出目录。

| 冻结身份 | SHA256 |
| --- | --- |
| 合同 `plan.json` | `99bc6c1ce991fb1cfc0a21506b294e507b173b5701bce70d43db946da613c344` |
| 快照 `source/scripts/benchmark_alfworld.py` | `1cb2d2a50d7a603d1d378954e826c832829f417fcec56debf23576327a3b9937` |
| 复算 `run/analysis.json` | `f02ff4ae3621c5a3b7163731ceb650582d6fbd019987c4d65c8ceef8a8f047f8` |
| 启动脚本 `runtime.sh` | `84af0be7812152014b37643680147c90344f736c26dd6500254db3ae5c296a9f` |

| revision 4 条件 | 原生成功 | 每集模型调用 | 每集主 Agent 调用 | 每集输入 token | 每集生成 token | 每集环境步数 | 每集秒数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | 9/12 | 18.75 | 18.75 | 36,476 | 222.67 | 15.17 | 5.87 |
| EGAB | 2/12 | 29.92 | 26.17 | 75,553 | 876.67 | 5.75 | 14.51 |

成对为 0 胜、7 负、5 平，exact McNemar 双侧 p=0.015625。这是显著变差，不是并列。

两个问题同时有了答案，但答案与设计意图相反：

- **入口确实被用起来了**：每集平均 1.92 次送达求助（v11 为 0.58、revision 3 为 0），两个自动 check-in 各按配额触发。
- **主 Agent 不再执行动作**：egab 臂 314 次主 Agent 输出里 241 次是纯 `think:`、4 次是 `ask_egab:`，只有 69 次是环境指令，环境步数从 15.17 掉到 5.75。12 集里有 2 集一步未走（revision 3 与 v11 均为 0 集）。

集内对照：12 集里从未发生过交流的 2 集全部成功（2/2），交付过建议的 10 集全部失败（0/10），单侧 Fisher p=0.015152。也就是说，失败不需要建议内容参与；没有收到任何建议的那两集反而赢，说明起作用的不是建议质量，而是“说明出现在续写点”这件事本身。

## 单变量对照：revision 5 删掉 `think:` 菜单项

日期：2026-10-26。revision 5 与 revision 4 只差说明正文的一处：把 `CHAT_TAIL` 里的 `` `think: <reasoning>`, `` 和引入三元菜单的 `one of: ` 前缀删掉，得到 `CHAT_TAIL_PLAIN`。`plan.json` 除 `campaign`、`collaboration_interface_revision`、`egab_notice_text` 外逐项相同，18 个源文件哈希里只有 `scripts/benchmark_alfworld.py` 不同。

| 冻结身份 | SHA256 |
| --- | --- |
| 合同 `plan.json` | `f6917c8fd911e7236d81478a0a2ca0a7fd26e19497e003fa37884b476748125f` |
| 快照 `source/scripts/benchmark_alfworld.py` | `07ff14172ce51aa0631c91509a0a7ac2369b43df6a024993499ec60bfd0844a2` |
| 复算 `run/analysis.json` | `8b22dd6898307b95021bf9a1775d19a25d1bed3aa99afa74e1ac7f142c731cdb` |
| 启动脚本 `runtime.sh` | `6414913bae037acf17be49d8f202d4669f95366ca12e501bd5ce2257485d3f10` |

| revision 5 条件 | 原生成功 | 每集模型调用 | 每集主 Agent 调用 | 每集输入 token | 每集生成 token | 每集环境步数 | 每集秒数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | 9/12 | 18.75 | 18.75 | 36,476 | 222.67 | 15.17 | 5.81 |
| EGAB | 0/12 | 35.83 | 29.00 | 99,799 | 1,076.00 | 4.17 | 17.83 |

成对为 0 胜、9 负、3 平，exact McNemar 双侧 p=0.00390625。

行为换了形态，没换结果：

| 条件 | 主 Agent 调用 | `think:` | `ask_egab:` | 环境指令 | 环境步数 | 零步集数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | 225 | 45 | 0 | 180 | 182 | 0 |
| revision 4 | 314 | 241 | 4 | 69 | 69 | 2 |
| revision 5 | 348 | 6 | 292 | 50 | 50 | 10 |

删掉 `think:` 项后，think 从 241 掉到 6，ask 从 4 升到 292，成功率从 2/12 掉到 0/12。所以“`think:` 这个菜单 token 造成 think 循环”是错的：菜单决定的是掉进哪种非动作循环，续写点放置决定的是还要不要执行动作。rev5 里 10 集在 4 次送达用尽后仍继续发问，全部零环境步。

求助计数需要区分两个量：`rows.json` 的 `egab_requests` 记的是**尝试**（rev5 共 293 次），`egab_report.requests` 记的是**送达**（48 次）；其余 245 次被会话以 `request_limit` 拒绝。`ChatActor.complete` 不会在送达上限用尽后停止接受 `ask_egab:`，因此尝试数可以一路涨到主 Agent 调用上限。这属于 harness 的缺口，数据本身完整：24 份回执、`rows.json` 与复算 `analysis.json` 三次独立核对一致。分析器现在把两个上限分开断言（尝试 ≤ `max_actor_calls`，送达 ≤ `egab_max_requests`），此前合并成 `min(max_actor_calls, egab_max_requests)` 的写法会把这种回执判成不合法。

这个缺口现在有两个出口，互不替代：一是分析器把两个上限分开断言（上段）；二是宿主侧硬边界 `egab_hard_request_ceiling`，冻结时打开后 actor 在送达数用尽时直接以 `request_ceiling_reached` 结束本集，不会再产生 `request_limit` 回执。后者会改变可观测行为，所以只作为新 campaign 的显式开关，不回填到任何已冻结结果。

## 单变量对照：revision 5 + 硬求助上限

日期：2026-10-27。目的是回答上一节留下的问题：revision 5 的失败是不是越界发问造成的开销。与 revision 5 相比，`plan.json` 只差 `campaign`、`egab_hard_request_ceiling`（`false` → `true`）和 `source_hashes["scripts/benchmark_alfworld.py"]` 三个字段；任务、种子、调度顺序、预算、模型权重、revision 5 说明正文全部相同，零调用 preflight 的 12 条重置记录与 revision 5 逐字节相同。资产在新建目录 `alfworld-collaboration-rev5-ceiling-20261027/`，没有复用任何旧输出目录。

| 冻结身份 | SHA256 |
| --- | --- |
| 合同 `plan.json` | `16e7e2a092d0b20822dc73220410d0f32d89b654136551072dbf5c839aa0b894` |
| 快照 `source/scripts/benchmark_alfworld.py` | `765c6ed342d4c51ed5e26efa94e72216de14fbf6ebaa0a23bf35f3d1d0dac36a` |
| 复算 `run/analysis.json` | `44a2a1bcc8692b4d6ee7e176b1b6dcfb4139ef5a82917fb74f7c01faf17c6b6d` |
| 启动脚本 `runtime.sh` | `36c6f68e82bca3cffe37087b6d9948a499b2c688b98184af059de5c7080dc760` |

| 条件 | 原生成功 | 每集模型调用 | 每集主 Agent 调用 | 每集输入 token | 每集生成 token | 每集环境步数 | 每集秒数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | 9/12 | 18.75 | 18.75 | 36,476 | 222.67 | 15.17 | 5.80 |
| EGAB（硬上限） | 0/12 | 16.17 | 9.33 | 45,482 | 687.17 | 4.17 | 11.14 |

成对为 0 胜、9 负、3 平，exact McNemar 双侧 p=0.00390625，与 revision 5 完全一致。

| 条件 | 主 Agent 调用 | `think:` | `ask_egab:` | 环境指令 | 环境步数 | 零步集数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| revision 5 | 348 | 6 | 292 | 50 | 50 | 10 |
| revision 5 + 硬上限 | 112 | 5 | 57 | 50 | 50 | 10 |

硬上限在成本端完全按设计生效：48 次尝试全部送达，`request_limit` 拒绝为零（revision 5 是 245 次），提问轮从 292 降到 57，主 Agent 调用从 348 降到 112。但成功数没有变化，行为画像也没有变化——同样的 50 条环境指令、50 个环境步数、10 集零步。12 集里 10 集在送达数用尽的那一问处以 `request_ceiling_reached` 结束（`steps=0`）；另外 2 集确实在动作，但把 29 次主 Agent 调用耗尽，停在 25 步并以 `actor_call_limit` 结束。

2026-11-10 解释修正：硬上限减少了继续咨询的开销，但触发时直接结束 episode，并未测试关闭求助后允许继续执行的恢复行为。因此不能据此排除持续咨询机制，也不能断言 actor 在关闭求助后仍不会行动。这一代仍是 12 个已暴露 `valid_seen` 任务的开发证据，不构成新的收益声明；在 `paper/alfworld-notice-position.md` 里它只作为 `ceiling` 单行（`rev5+ceiling`）出现，并被排除在“放置”这一合并对照之外，因为它是宿主策略开关而不是放置变量。
