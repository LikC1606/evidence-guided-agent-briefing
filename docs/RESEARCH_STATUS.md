# EGAB 当前研究状态

更新：2026-10-23。

2026-10-23 当前工作树按 codebase-design 完成交付去重、adapter 检索接线和可选 v10 入口控制对照，本轮尚未运行真实模型。最近完整真实 `pilot-v9b` 的 A/B/C 各40题答对4/3/3题，仍无任务净收益。合法交付与任务效果分别核验：

1. 普通 `chat` 的 helper 回复只填 `message/sources`；提示、schema 和带完整工具外层的修复示例同源。问题直接写入正文，不再要求进度或观察请求表单。旧 `ask/reply_to/response_to` 握手由独立兼容 adapter 保留，和 chat 共享任务预算、截止时间及来源登记。
2. 成功的资料工具结果按稳定 T 编号登记。长 T 来源只按模型实际可见节选进入本轮引用和交付，原公开来源保留以供显式回读；T 标为资料工具来源，不冒充历史经验。来源可见、主动引用、实际交付和主 Agent 采用仍分开记录。
3. 数据库默认冻结仍使用 `protocol_revision=9` 三臂；显式 `--entry-control` 才启用 protocol 10 四臂。入口控制与 B/C 使用相同系统提示和 ASK 动作，返回五字段空帮助，不创建 EGAB 或使用经验，仍计 actor 调用。分析增加入口控制相对 baseline、B/C 相对入口控制的逐题结果和成本。ALFWorld 仍使用 `collaboration_interface_revision=3`。
4. 经验检索准备由领域 adapter 的 `prepare_experience(...)` 统一负责；relevance、stale_limit、char_budget、fact_limit 省略诊断及容量退役数独立保存在 report/event，不挤占 snapshot。通用 adapter 不自动归纳经验。主 Agent 仍只需 start/observe/chat/close，环境执行与最终提交由主 Agent 决定。

本轮定向回归为 627 项测试及 32 个子测试通过；全仓发现的额外 README 文本断言已修复，文档复验 8 项通过。全仓记录中的 23 项历史失败仍未解决，完整执行数字与后续修复证据见[数据库实验记录](database-experience-benchmark.md)。本轮没有真实模型或新任务收益结果。

v9b 冻结前通过594项相关测试及32个子测试，见[回归日志](../../egab-core-research-20261016/clbench-database-20261022/v9b-regression.log)；Python3.10[干净安装25/25](../../egab-core-research-20261016/clbench-database-20261022/v9b-wheel-install.json)及[wheel构建152项必需文件](../../egab-core-research-20261016/clbench-database-20261022/v9b-wheel-build.json)通过，[18项冻结源码hash](../../egab-core-research-20261016/clbench-database-20261022/v9b-source-match.json)与当时工作树一致。这些记录不代表本轮验证。真实模型的[公开合成预检 r5](../../egab-core-research-20261016/clbench-database-20261022/preflight/v9-reply-contract-r5/summary.json)早于末次长T投影修复，为9/9合法交付且含预期引用，但两个预期资料工具仅一个实际执行，计算场景没有执行 calculate；它不证明末次修复后的真实模型行为、语义正确或任务收益。

最近完整真实数据库结果为 `pilot-v9b`：A/B/C平均reward为0.046665 / 0.0416675 / 0.0416675，总token为534,170 / 805,538 / 897,415。B/C相对A均救回0题、丢失1题，token分别为1.51/1.68倍；C与B逐题成功相同、reward相同，成本多11.41%。baseline的公开outcome、QUERY、调用和token与v8b一致。原生评分、题序及完整费用复算通过，见[完整比较](../../egab-core-research-20261016/clbench-database-20261022/v9b-comparison.md)。

v9b的B/C分别7/12与5/7次咨询形成合法新交付；B另有5次request_limit，C另有2次delivery_limit。C的4条合法回复包含9次历史来源引用，展开为10次历史正文交付事件；关系经验唯一事实可见/交付/引用为6/3/3，类别和格式仍为0。B/C均无动作协议错误或缺必需回复字段错误，schema错误分别1/2次，均为sources超量。交付链路已实际通行，但不能由此证明建议语义、主Agent采用或经验净收益。见[公开机制复核](../../egab-core-research-20261016/clbench-database-20261022/v9b-mechanism-review.md)。该40题开发序列已反复使用，不作泛化或显著性结论。

`pilot-v9` 只完成冻结及合成预检，发现长T投影问题后未启动真实benchmark推理；修复后全新 `pilot-v9b` 先通过[冻结源码原生120题合成预检](../../egab-core-research-20261016/clbench-database-20261022/preflight/v9b-explicit-chat-check/summary.json)，再从头完成真实三臂120题，未拼接旧A。[可比性记录](../../egab-core-research-20261016/clbench-database-20261022/v9b-comparability.json)确认与v8b保持相同上游、模型、预算和actor提示。当前用法见[系统说明](system.md)，完整现场见[数据库实验记录](database-experience-benchmark.md)。

历史v8b为A/B/C答对4/3/4题，平均reward为0.046665 / 0.0416675 / 0.045000，token为534,170 / 825,050 / 899,154。C相对A为1.68倍成本，救回1题、丢失1题，尚无净收益。C比B多答对1题，但11次协作回复全部unavailable，历史关系经验可见5条、引用和交付均为0，不能作为经验利用成功的证据。该冻结的公开校验记录显示C有9次缺少观察请求字段、2次引用超量及7次动作协议错误，helper在两步预算内未能形成合法交付。原生评分、配对题序和全部费用复算通过，baseline公开outcome与v7一致。见[历史完整比较](../../egab-core-research-20261016/clbench-database-20261022/v8b-comparison.md)和[机制复核](../../egab-core-research-20261016/clbench-database-20261022/v8b-mechanism-review.md)。

v8b前的历史工程验证为525项测试、32个子测试及25项Python3.10干净安装检查通过，wheel的150项必需文件齐全；这些检查不替代当前v9的安装与构建验证。首个 `pilot-v8` 因候选 QUERY 被工具 schema 拒绝而中止，现场保留；修复后v8b从头完成真实三臂120题，未复用中止轨迹。历史冻结和成绩均不改写。

此前按 codebase-design 的方案实施 v7：EGAB 实例负责公开结构化经验的生命周期、环境修订失效、每次求助的动态检索、证据物化及协作预算；宿主保留执行与提交权。观察请求使用明确编号回传，同一协作 job 沿用原截止时间；收到回执与模型给出有证据结论分开记录。模型可见、已交付、主动引用、是否采纳分开报告，不能由交付推断收益。

v7 数据库 adapter 默认按需求助：支持主 Agent 显式 ASK_EGAB，以及可配置的实际错误/空结果触发；取消固定开题咨询、强制终答检查和终检预算预留。原失败查询 guard 独立开关且默认关闭。protocol ≤ 6 兼容路径和已有冻结、负面结果保留；冻结前新协议通过518项相关回归及32个子测试、原生120题合成预检，wheel148项必需内容齐全。全仓检查为2298项通过、32项跳过、93个子测试通过，23项既有失败仍在，未声称全仓全绿。独立 pilot-v7 已完整结束，原生结果及费用复算通过，结果如下；v6c及更早负面结果继续保留。实现约定见[系统说明](system.md)。

历史完整 `pilot-v7` 为 baseline 4/40、按需无经验2/40、按需有经验2/40，原生平均reward为0.046665 / 0.031665 / 0.020000，总token为534,240 / 1,589,018 / 3,631,809；C相对A为6.80倍、相对B为2.29倍，仍无收益。B/C的28/15个观察请求全部没有显式关联回执；C有7条关系经验进入可见与交付、2条被引用，类别与格式仍为0。经验曝光改善没有转化为答题改善，不能把结构修复当成能力。见[完整比较](../../egab-core-research-20261016/clbench-database-20261022/v7-comparison.md)。

v7运行后已修复两处明确控制流问题：等待观察时重复ask返回原request和waiting_observation，不再抛出被宿主误报为Invalid action的异常，也不重建job、续期或花模型调用；自动错误/空结果咨询在会话预算耗尽后停止追加。数据库回复明确提示response_to编号，仍不把普通回执自动当作请求答案。修复后522项相关回归及32子测试、独立原生120题合成预检通过；尚未完整重跑真实模型，不声称观察闭环或原生成绩已改善。

历史完整 `pilot-v6c` 三臂120题已正常结束：baseline 4/40、EGAB 无经验0/40、保留经验0/40，平均reward为0.046665/0/0；总token为534,233 / 1,981,448 / 2,739,439。保留经验组成本为baseline的5.13倍，没有任务表现收益。原生评分/费用复算、协作、合同、语义边界及43,310项记忆检查均通过，但这些只证明实现一致性。关系经验新增26条，仅2次到helper、0次被引用或交给actor；类别画像与日期格式未取得。细节见[数据库实验记录](database-experience-benchmark.md)。

本轮已修复追问误拦、进度字段SQL/缺列矛盾漏检、工具读取耗尽回复预算、关系经验检索未交付和重复拒绝循环。v6c运行后公开复核仍发现裸表名“Identified relevant tables … for electronics”绕过类别核验，当前工作树已修复；真实两次公开断言的修复前后重放通过，441项相关回归及32子测试、公开原生120道合成预检通过。完整v6c成绩属于这一末次补丁之前的冻结，该补丁已进入v7冻结，但协议同时改变；v7成绩不能单独归因于它，也不能宣称全部语义错误已消除。

补丁前项目依赖环境全仓2255项通过、32项跳过、93个子测试通过，23项失败与v5/v6集合一致；集中于既有history缺失、系统ensurepip和旧Yelp隔离测试，不声称全仓全绿。首个v6在A40/B12后因生成错误中断，公开请求在新worker重放成功，原根因未知；仅增加脱敏定位日志。独立v6b完整为4/0/1，v6c为4/0/0，各自冻结和失败证据均保留，不拼接或回写历史成绩。

此前完成 [CL-BENCH Database Exploration 三组开发测试](database-experience-benchmark.md)：本地固定 Qwen2.5-7B，`run_index=0`，三组各 40 题、原生迁移前后各 20 题，主 Agent 每题重置。v4 baseline 正确 4/40、平均 reward 0.046665；EGAB 无经验为 2/40、0.0333325；EGAB 保留经验为 0/40、0。总 token 分别为 534,205、1,152,830、1,207,401。baseline 与 v2 路径和成绩一致；经验组仍无收益，且 C 相对 B 的正确数少 2。单序列不作显著性结论。

经验保留、历史来源、当前回执命名空间、终止反馈隔离、失败 SQL guard 和上下文证据去重已经修复，并由 344 项测试、32 个子测试和 120 道原生合成题验证。v4 C 仍为 0/40：公开轨迹中的错误是把存在性/类别/日期假设当成已验证 schema，不能靠协议修复自动解决。v4 独立审计 47 组通过、7 项证据限制、无失败；冻结 `pilot-v2`、`pilot-v3` 输入与全部失败记录保留，未用新策略改写历史成绩。

EGAB 定位为独立协作 Agent，通过 `EGAB(...).start(...)` 或 `egab collaborate` 配合已有 baseline 主 Agent。它自己运行模型与资料工具，提供信息、建议或追问；主 Agent 保留规划、环境工具执行和最终提交权。不需要手工串联经验构建、审计、选择。代码与交互协议见[系统说明](system.md)，接入方式见[快速开始](quickstart.md)。

`observe` 回传公开反馈而不调用模型，`chat` 按需求助（保留旧 `ask` 握手），`ask_egab` 可以接入主 Agent 现有工具接口。默认仅可读指定资料目录，未指定时不开放文件工具。多轮求助和追问共享会话调用预算与已知用量计数，失败返回 `unavailable`，主 Agent 可以继续。

上一轮直接文件读写与命令执行闭环属于通用内部工具循环验证，`egab run` 保留为调试入口。它不代表协作 Agent 获得主环境控制权，也没有产生 benchmark 成绩。

此前协作接口的定向回归为 137 项及 32 个子测试通过，覆盖协作公开回执与引用、命令身份、多轮追问、资料只读和共享预算。此前 Python 3.10 干净环境中的 23 项安装检查通过；在仓库外通过本地合成模型服务完成 stdio 追问与回答，验证报告和资料未变；当时 wheel 所需 140 项文件齐全。这些属于旧实现验证；全仓发布检查仍受既有历史归档文件缺失和旧链接问题影响。

此前完成 [ALFWorld v11 开发对照](alfworld-collaboration-benchmark.md)：相同 12 个已使用的 `valid_seen` 任务、24 集，两组均用本地固定 Qwen2.5-7B，原 ReAct 与 EGAB 都为 9/12，逐任务全平。五个任务共七次自动求助、八次协作生成；公开证据有稳定引用，主 Agent 原始提案不再混入执行历史，回复后拒绝改变命令身份的归一化。独立审计 3,228 条检查通过。EGAB 每集输入 40,340.75 token，比 baseline 多 10.60%，比 v7 少 4.24%；整体成功率尚无提高。盘子进度判断改善但仍未放置，灯光任务仍误读已发现物体，鸡蛋任务出现两次超量引用错误。早期 1/12、8/12、v7 的 9/12 以及 v8–v11 smoke 各自保留冻结记录；不拼接成绩。该轮没有历史经验库或在线训练，也不作独立确认集结论。

后续比较应使用原 baseline 与 baseline + EGAB，保持原环境、主工具与评分相同，将 EGAB 的额外调用、token 和延迟计入完整成本。外置 `reviewg` 和 ALFWorld 独立复查属于旧实验；6/12 不能移作当前协作系统成绩。

当前问题是：历史经验能否在相同当前信息和工具预算下，改善 agent 的动作选择与任务表现？
先检查经验是否包含有来源、可迁移的操作知识，再比较任务正确性和实际成本。
目前尚未建立经验可推广的平均任务收益；weak 档三次重复复现未达到预注册判据（p=0.25）。
按 baseline 结果条件统计，四轮 headroom 实验曾显示紧凑经验救回 14/15、只弄坏 2/56；
据此提出的"失败救援"主张在 2026-10-21 的预注册失败富集检验中未获确认
（7 目标 × 3 臂 × 3 重复，紧凑 16/21 vs baseline 10/21，目标级 p=0.125，
救援 9/11 但出现 3 次模型错误破坏，判定 not_supported）。
论文结论因此为负面：描述性方向仍在，确认的机制与"紧凑更安全"不成立，
只剩"紧凑呈现比 raw 省 token"这一成本结论。见[主张记录](../paper/claim.md)。

## 既有研究记录

以下研究与数字对应各自冻结的旧实验配置，不是当前协作 Agent 的测试结果。

已按四到六周完整会议论文目标建立[论文工作区](../paper/README.md)，
包含引言工作稿、四臂实验协议与八条既有开发续跑的可追溯复算。
新主实验拟研究来源经验的内容价值、迁移边界与完整成本；该轮 AppWorld 四臂尚未运行。
主问题在 2026-10-20 改为 headroom 依赖：[ScienceWorld 108 集](../paper/headroom-result.md)
已完成；2026-10-21 完成 weak 档三次重复的
[复现实验](../paper/headroom-replication.md)（108 集）。
预注册主结局未复现（egab−baseline +9.75，3/9/0，k=3，p=0.25，
判定 not_replicated）；同一经验下紧凑呈现优于 raw 呈现的 +15.06（6/6/0，p=0.031）复现。
复现中的 baseline headroom 为 11.7，原实验为 27.4。
据此曾把主张从"平均增益依赖 headroom"改为"经验是失败救援干预"：
四轮 headroom 实验 71 个有效配对中，紧凑经验救回 14/15 个 baseline 失败，
在 56 个 baseline 成功中弄坏 2 个（均为预算终止）；raw 为 6/15 与 7/56。
2026-10-21 用 12 个新变体做 baseline 筛选（36 集，保留 7 个至少失败一次的目标），
再跑 7 目标 × 3 臂 × 3 重复（63 集）确认：紧凑 16/21、raw 13/21、baseline 10/21；
紧凑救援 9/11 但破坏 3/10（均为模型错误），目标级 p=0.125、一个目标反转，
预注册判定 not_supported；raw 救援 8/11、破坏 5/10。
结论改为负面：描述性救援方向保留，经确认的失败救援机制与"紧凑更安全"均不成立。
证据、可反驳条件与结果见[主张记录](../paper/claim.md)与
[确认结果](../paper/failure-recovery-confirmatory.md)；确认集按"baseline 会失败"预先筛选，
而不是继续跑已饱和的目标。
来源／开发抽样顺序已记录；[首轮开发配置](../paper/pilot.md)已实现：
3 个来源任务、4 个开发任务、四组各重复 2 次，共 32 次目标运行。
结构轨迹经验提取、固定词项检索、原生四组入口和总预算检查已接通；
这一受控改编会丢失部分来源上下文，不能当作完整 ReasoningBank 复现。
已核对作者代码并补充[方法对照与离线来源准备](../paper/reasoningbank-parity.md)：
保留任务、实际执行代码和公开反馈，准备模型 judge，再按成功／失败分支提取；
定向遮蔽凭据并校验来源哈希，不读取私有评分。
该链路尚未接入付费调用或四组目标运行；语义检索、持续注入和新计划仍待完成。
费用上限与价格依据尚未给定，真实来源采集和目标模型调用均未启动，新颖性也未确立。
旧人工候选筛选的停止裁决继续有效；已看过的任务不重新作为确认集。

## 已知结果

- ALFWorld 决策复查：12 个 `valid_seen` 开发任务、36 集完成。无反馈 ReAct 与 SAG 冻结推理策略均为 9/12，即时复查独立适配为 6/12；主对照 exact McNemar p=0.375。原始 `egab_review` 只是历史臂 ID，没有额外 EGAB 来源经验干预，不能将 6/12 归为整个 EGAB 系统的成绩。细节见[实验记录与命名修正](alfworld-review-pilot.md)。
- ScienceWorld：headroom 108 集完成（weak/mid/strong 各 36 集）；weak 档三次重复复现另跑 108 集，0 基础设施错误。预注册主结局 egab−baseline +9.75（3 胜 9 平 0 负，k=3，精确 p=0.25）判定 not_replicated；egab−raw +15.06（6/6/0，p=0.031）复现。复现后的 baseline headroom 为 11.7，原单次实验为 27.4，原 weak 估计被偏低的 baseline 抽样抬高。
- AppWorld：五臂、相同前缀与内容比较均完成；已确认经验交付，尚未观察到相对强提醒或无记忆的明确额外收益。后续候选的自然基线已能正确处理预选机制，相关批次按原条件停止。
- OS：来源 294 完成格式诊断和模型恢复；同类缺口仍只有一个来源组，经验比较门槛未满足。流中断、重复来源和未知用量保留原记录。
- SWE：来源侧准备与部分固定镜像初始化预检完成；MONAI 4642 已通过环境与空提交检查。855 尚未拉取或启动，也未执行真实模型、来源任务或评分。清理后本地空间已超过旧磁盘门槛；继续执行仍需独立冻结预算和评分隔离，`ready_for_live=false`。
- FIRE：经验来源与适用条件已审计，尚未验证准确率提升。

当前主入口是 EGAB 协作会话。高级兼容能力包括[操作经验](operation-memory.md)、[五臂比较](operation-study.md)、
[AppWorld 接口](appworld-episode.md)和 [OS 接口](os-interaction-episode.md)。
研究依据见[经验研究设计](egab-action-knowledge-research-20261016.md)。

## 证据与历史

- [SWE MONAI 恢复记录](../history/docs/swe-monai-recovery-20261018.md)
- [AppWorld 内容比较结果](../history/docs/appworld-content-study-20261017.md)
- [AppWorld 自然基线与停止结果](../history/docs/appworld-next-candidate-screen-20261017.md)
- [OS 来源恢复](../history/docs/os-source-recovery-20261017.md)与[阶段收尾](../history/docs/os48-technical-rebuild-20261017.md)
- [FIRE 来源审计](../history/docs/fire-action-knowledge-audit-20261016.md)
- [完整阶段状态原文](../history/snapshots/docs/RESEARCH_STATUS.md)
- [历史总索引](../history/README.md)

旧报告中的“下一步”表示当时计划。归档不修改实验结论、原始结果或冻结哈希。
先前论文工作稿、实验设计、既有结果复算和来源提取记录继续保留。
原生回归使用旧任务、临时环境与固定响应，不计为新的经验收益实验；内部工具循环和协作接口的本地验证也不产生 benchmark 收益结论。
