# CL-BENCH Database Exploration 经验实验

## 当前实现：可选 v10 入口控制对照

2026-10-23 按 codebase-design 顺序完成三项工程改动：普通 chat 只序列化五个公共字段并去重交付正文；经验检索准备收拢至领域 adapter，检索省略诊断独立存入 report/event，不占 snapshot 字符预算；新增 entry_control 空帮助对照臂。主 Agent 的接入 interface 不增加检索、投影或诊断配置。

`freeze --entry-control` 才生成 protocol 10 四臂计划，默认仍为 protocol 9 三臂。entry_control 与 B/C 使用字节相同的 ACTOR_INSTRUCTIONS + CHAT_ACTIONS；ASK_EGAB 消耗一次 actor 调用、零次原生 QUERY，回复固定为五字段 no_information 且 sources / delivered_evidence 为空。它不创建 EGAB/session，不使用 helper、资料工具、经验、guard、语义辅助或 consolidation。

analyze 保留 C-vs-A/B，并增加 control_vs_baseline、B_vs_control、C_vs_control 的逐题结果、原生分数和完整调用/token/生成耗时差值。前者区分求助入口及空帮助路径的整体影响，后两者比较真实协作相对空帮助的效果。当前只做本地合成验证，尚未运行本轮真实模型或四臂 benchmark；以下 v9b 和更早冻结、成绩保持原样。

本轮[定向回归](../../egab-core-research-20261016/clbench-database-20261022/v10-regression.log)为 627 项测试及 32 个子测试通过，覆盖交付、caller、领域 adapter、经验检索和入口控制。[全仓执行](../../egab-core-research-20261016/clbench-database-20261022/v10-full-regression.log)为 2392 项通过、24 项失败、33 项跳过及 93 个子测试通过；其中 23 项与历史 v7 失败名单一致，涉及历史文件/链接、ensurepip 和旧 Yelp 隔离检查。额外的 README 研究结论文本断言已修复，[文档定向复验](../../egab-core-research-20261016/clbench-database-20261022/v10-doc-regression.log)为 8 项通过。修复后未再次运行全仓，不声称全仓全绿。

## v9 简化回复与历史验证

2026-10-23 新数据库 freeze 使用 `protocol_revision=9`。普通 chat 的 helper 回复只需 `message/sources`，提示、schema和带完整工具外层的修复示例来自同一份合同；提问和不确定性直接写入正文，不再要求 kind/progress/request 表单。chat 直接进入会话内核，旧 ask 的严格握手保留在独立兼容 adapter；两者共享任务预算、截止时间和证据登记。ALFWorld 对应的新冻结为 `collaboration_interface_revision=3`。

成功资料工具结果登记为稳定 T 来源，区别于历史 M/Q 和本题环境 O 回执。长 T 来源只将模型实际可见的节选用于引用与交付，原公开来源可显式回读；不把资料工具结果标为历史经验。B/C 继续只由主 Agent 显式 ASK_EGAB，主 Agent 自行执行 QUERY/ANSWER，A 基础提示及原生评分不变，所有额外调用完整计费。

v9b 冻结前的[定向回归](../../egab-core-research-20261016/clbench-database-20261022/v9b-regression.log)为594项测试及32个子测试通过；Python3.10[干净安装25/25](../../egab-core-research-20261016/clbench-database-20261022/v9b-wheel-install.json)、[wheel构建152项必需文件](../../egab-core-research-20261016/clbench-database-20261022/v9b-wheel-build.json)通过，[18项冻结源码hash](../../egab-core-research-20261016/clbench-database-20261022/v9b-source-match.json)与当时工作树一致。这些历史检查不代表本轮工作树验证。真实模型的[公开合成预检 r5](../../egab-core-research-20261016/clbench-database-20261022/preflight/v9-reply-contract-r5/summary.json)早于末次长T投影修复，为9/9合法交付且含预期引用，两个预期资料工具仅一个实际执行，计算场景未执行 calculate。它不证明末次修复后的真实模型行为、语义正确或任务收益。

`pilot-v9` 只完成冻结及合成预检，发现长T来源问题后停止在真实推理之前。修复后的全新 `pilot-v9b` 先通过[冻结源码原生120题合成预检](../../egab-core-research-20261016/clbench-database-20261022/preflight/v9b-explicit-chat-check/summary.json)，再从头完成真实三臂120题，不拼接旧A或部分轨迹。[可比性记录](../../egab-core-research-20261016/clbench-database-20261022/v9b-comparability.json)确认与v8b的非hash计划差异仅为campaign、protocol_revision和context_delivery，上游、模型、预算及actor提示等保持相同。历史v8b冻结和以下结果保持原样。

## 最近完整真实结果：v9b

| v9b 真实实验 | A：baseline | B：简化聊天无经验 | C：简化聊天保留经验 |
| --- | ---: | ---: | ---: |
| 正确数 | 4/40 | 3/40 | 3/40 |
| 原生平均 reward | 0.046665 | 0.0416675 | 0.0416675 |
| QUERY | 406 | 472 | 482 |
| actor / helper 调用 | 457 / 0 | 522 / 9 | 527 / 10 |
| 总 token | 534,170 | 805,538 | 897,415 |
| 模型生成秒 | 223.99 | 264.18 | 278.50 |

B/C相对A均救回0题、丢失1题，token分别为1.51倍和1.68倍。C与B逐题成功和原生reward相同，token多11.41%，没有经验净收益；迁移前A/B/C均答对2题，迁移后为2/1/1。baseline的题序、公开outcome、system prompt hash、406次QUERY、457次actor调用和534,170 token与v8b一致。原生评分、题序及逐题/逐臂费用复算通过，见[完整比较](../../egab-core-research-20261016/clbench-database-20261022/v9b-comparison.md)及[机器复算](../../egab-core-research-20261016/clbench-database-20261022/v9b-comparison.json)。

B的12次咨询中7次形成合法新交付，5次request_limit；C的7次咨询中5次形成合法新交付，另2次delivery_limit。B/C带candidate分别4/5次。两臂均无动作协议错误或缺必需回复字段错误，回复schema错误分别1/2次，全部为sources超量；这三次拒绝之后仍有成功工具回复。C的7次成功helper handoff中，2次在最终物化交付时超限，因此合法工具回复不等于actor已收到消息。见[独立公开机制复核](../../egab-core-research-20261016/clbench-database-20261022/v9b-mechanism-review.md)。

C的4条合法新回复有9次历史来源显式引用，并展开为10次历史正文交付事件；M引用可展开多个Q正文，因此两者计数不同。历史唯一来源visible/delivered/cited为37/9/9，关系经验唯一事实为6/3/3，类别和格式仍为0。合法交付与历史经验交付已发生，仍不能证明引用支持正文、主Agent采用或经验改善答题；这里只读取公开元数据，不独立判断建议语义。反复使用的开发40题不属于heldout，也不支持显著性或泛化结论。

## 历史完整真实结果：v8b

v8冻结使用 protocol_revision=8。B/C 的 ASK_EGAB 统一调用 `session.as_tool()`，不再扩展 QUERY 的 response_to，不因错误或空结果自动咨询，也不固定历史 evidence slot。主 Agent 照常选择并执行 QUERY/ANSWER，宿主被动记录非终态公开观察；主 Agent 再次聊天时 EGAB 重新分析，不把收到观察当作请求已满足。A 基础提示不变，B/C 使用一致聊天扩展。

每轮回复携带必要引用及依赖正文；活跃交付集合被替换，全部来源留在会话 registry 供回读。最终序列化回复按 max_delivery_chars 限额，超限返回 delivery_limit 而不保留缺少依据的结论。预算耗尽后相同 reply identity 不重复追加到主 Agent 历史。数据库解释由内部 adapter 负责，保留 / 逐题清空经验仍为 C/B 对照差异。所有 actor/helper 调用继续完整记账。

新 caller 合同使用公开合成 fixture 验证。首个真实 `pilot-v8` 已因接口故障中止：A 完成 40 题为 4/40，B 只完成 28 题；B 的 17 次带候选 SQL 的求助全部被工具 schema 拒绝，未实际调用 helper，C 未运行。不能把该局部结果解释为协作效果。[中止记录](../../egab-core-research-20261016/clbench-database-20261022/v8-abort.md)保留完整事实。

候选 JSON 校验已修复，并新增主 Agent 携带候选 QUERY 的定向回归；525 项测试、32 个子测试和 25 项干净安装检查通过。修复后独立冻结 `pilot-v8b`，不拼接旧 A 或局部 B。v8b 的模型、数据、题序、原生评分、baseline 提示与 actor 预算均和 v7 一致。冻结源码的[原生合成预检](../../egab-core-research-20261016/clbench-database-20261022/preflight/v8b-explicit-chat-check/summary.json)通过全部120题，随后真实三臂也已完整结束；下面 v7 及更早成绩继续属于各自历史冻结。

### v8b 完整真实对照

| v8b 真实实验 | A：baseline | B：显式聊天无经验 | C：显式聊天保留经验 |
| --- | ---: | ---: | ---: |
| 正确数 | 4/40 | 3/40 | 4/40 |
| 原生平均 reward | 0.046665 | 0.0416675 | 0.045000 |
| QUERY | 406 | 480 | 478 |
| actor / helper 调用 | 457 / 0 | 527 / 13 | 527 / 18 |
| 总 token | 534,170 | 825,050 | 899,154 |
| 模型生成秒 | 221.86 | 264.88 | 287.28 |

B 相对 A 没有救回题、丢失1题，token为1.54倍；C相对A救回1题、丢失1题，正确数持平、原生reward略低，token为1.68倍。C比B多答对1题、没有丢失题，token增加8.98%。迁移前A/B/C为2/2/3题，迁移后为2/1/1题。原生评分、查询、逐题及逐臂费用均已复算通过；baseline的题序、公开outcome、system prompt hash和457次actor调用与v7一致，总token少70，未宣称调用费用字节一致。A记录一次已处理timeout，B/C没有模型调用错误；三臂均完整结束。

接口故障已消除：B/C分别8/11次显式咨询，其中4/7次带candidate，候选参数拒绝均为0，回复最大7,933/896字符。实际交付质量仍有问题：B只有5次合法回复（4个question、1个suggestion）；C的11次回复全部unavailable，其中9次step_limit、2次request_limit。C的helper记录9次缺少need_observation.request必需字段、2次引用超量和7次动作协议错误，18次调用没有形成合法交付。C有5条关系经验对helper可见，但历史来源没有被引用或交付给actor，类别与格式曝光仍为0。

因此，C比B多答对1题不能视为经验利用成功；失败回复和不可用状态也可能改变actor轨迹。v8b成本相对v7明显下降，仍未建立对baseline的任务净收益。这些校验错误促成v9的回复合同简化，但不能解释所有答题失败，也不能证明经验内容没有价值。这里仍是反复使用的开发40题，不是heldout或显著性证据。完整结果见[比较报告](../../egab-core-research-20261016/clbench-database-20261022/v8b-comparison.md)、[机器复算](../../egab-core-research-20261016/clbench-database-20261022/v8b-comparison.json)和[公开校验机制复核](../../egab-core-research-20261016/clbench-database-20261022/v8b-mechanism-review.md)。

## 历史实现：v7 按需协作

2026-10-23 按 codebase-design 方案重构。当时新 freeze 默认 protocol_revision=7，既有 v2–v6c 冻结和成绩不改写。冻结前通过518项相关回归、32个子测试与原生120题合成预检，wheel148项必需内容齐全。全仓检查为2298项通过、32项跳过、93个子测试通过，23项既有失败仍在，未声称全仓全绿。独立 pilot-v7 已完成全部120题；运行后窄修复通过522项相关回归、32子测试及另一独立原生120题合成预检，尚无修复后的完整真实模型成绩。

- A 保持原 actor 提示和原生 QUERY/ANSWER、15 次 QUERY、原生评分；B/C 在同一基础系统提示后追加一致的协作动作语法，允许显式 ASK_EGAB，该动作计 actor 调用，不消耗原生 QUERY；协作扩展与基础提示均记录 hash。
- B/C 默认没有开题咨询或强制终答检查。实际 sql_error/empty_result 可触发按需帮助；主 Agent 可明确求助并传入候选动作。
- EGAB 持续实例负责经验提取、保留/丢弃、修订失效、每次求助检索、历史证据交付与预算。B 每题重置经验，C 同 run 保留；宿主只交公开非终止观察。
- need_observation 携带缺口、影响和建议观察；只有主 Agent 提交匹配 response_to 的 QUERY，且原环境实际执行并回传后，才继续同一协作 job。等待时间计入原截止时间，调用预算累计。普通回执不自动回答请求。
- 历史材料交付不依赖 helper 主动引用；有界来源及过期标签进入单一证据槽。可见、交付、引用分别记录，adoption 保持 not_observed。
- query_guard_arms 默认空列表；freeze 的 --query-guard-arms 可单独启用实验。主三臂比较不混入原 guard、任务清单硬拦和强制答案修复。
- 原生成绩、完整 actor/helper 成本，与 requested/observed/model_supported/expired/unresolved 分开报告。model_supported 仅表示 helper 对实际回执给出有引用且无显式未知的结论，不是独立语义验证或原生答对。

后续有效性比较使用完整 A/B/C 序列和新的独立冻结。当前40题均已用于开发，不能作为未见确认集或显著性证据。协议链路和合成测试通过不等于 7B 模型能力改善。

### v7 完整真实对照

| v7 真实实验 | A：baseline | B：按需无经验 | C：按需有经验 |
| --- | ---: | ---: | ---: |
| 正确数 | 4/40 | 2/40 | 2/40 |
| 原生平均 reward | 0.046665 | 0.031665 | 0.020000 |
| QUERY | 406 | 470 | 329 |
| actor / helper 调用 | 457 / 0 | 629 / 148 | 495 / 177 |
| 总 token | 534,240 | 1,589,018 | 3,631,809 |
| 模型生成秒 | 218.81 | 445.35 | 772.08 |

B相对A救回1题、丢失3题；C相对A救回0题、丢失2题。C相对B一题救回、一题丢失，总正确数不变、原生成绩更低，token为2.29倍；相对A为6.80倍。迁移后B/C均为0/20。baseline的system hash、正确数、成绩及457次actor调用与v6c一致；两轮总token存在7个token差异，未宣称费用字节完全一致。原生成绩、查询数、逐题/逐臂费用与调用账本复算通过，详见[比较报告](../../egab-core-research-20261016/clbench-database-20261022/v7-comparison.md)及[机器结果](../../egab-core-research-20261016/clbench-database-20261022/v7-comparison.json)。

公开过程显示三处瓶颈。第一，B/C分别提出28/15个观察请求，但没有任何显式关联回执，observed和model_supported均为0；这不代表全部没有执行所请求观察。第二，B/C的102/106次ASK中68/64次因待观察状态抛异常，被宿主误报为动作格式错误；B至少3题、C至少1题执行了请求中的同一SQL，却没有response_to。C的这次同SQL回执仍是SQL error，说明补关联本身也不等于解决问题。第三，B/C有126/162次unavailable，包含84/95次request_limit；后者不调用模型，仍反复向actor上下文追加。helper最终可用的finding仅C有6次，B为0。

C的历史关系经验可见/交付/引用为7/7/2，类别与格式为0/0/0。交付改造让关系经验实际曝光，但没有证明actor采用或帮助答对；类别、值编码和日期等条件仍缺经验。该轮能够确认以上机制故障与负收益并存，不能按单次开发序列把全部错误归因于其中一条链路或证明经验本身有害。

### v7 运行后窄修复

等待观察期间再次ask现在返回原request、原job及waiting_observation状态，并提示如何用response_to关联；不花模型调用、不增加求助预算、不新增观察请求，也不延长deadline。逾期仍返回timeout；错误编号继续拒绝，未关联观察仍不算请求回执。数据库adapter把当前request编号的QUERY关联方法交给actor；预算耗尽时不再自动为每个错误/空结果重复咨询，显式求助仍得到明确状态。

这些修复针对实际发生的误报和重复消息，没有改pilot-v7冻结、原生执行或评分。修复后522项相关回归和32子测试、独立原生120题合成预检通过；合成B/C各10个请求均完成显式回传，只验证接口。尚未完整重跑真实模型，不能把4/2/2解释为修复后成绩，也不能保证7B模型以后会正确填写response_to。

## 既有冻结结果与协议

下述开题咨询、强制终检、宿主经验提取与引用交付描述属于 v6 及以前版本的历史约定；当前新冻结使用 v9。


以下为 **v6 历史协议、完整 v6c 对照与当时的运行后修复**。v6c 三臂为 baseline 4/40、EGAB 无经验0/40、保留经验0/40；经验组token为baseline的5.13倍，没有收益。v6c运行后发现并修复裸表名类别断言漏检；不能把冻结v6c的成绩当作后续修复或 v7 的效果。中间v6b为4/0/1、v5为4/0/0、v4为4/2/0、v3为0/2/2，历次负面开发结果均保留。

本实验使用原生 Database Exploration 任务，比较同一本地模型在连续题目中的经验积累效果，属于前瞻性配对开发实验，不是官方 leaderboard 复现。实现入口为 [benchmark_database.py](../scripts/benchmark_database.py)。

论文为 [Continual Learning Bench: Evaluating Frontier AI Systems in Real-World Stateful Environments](https://arxiv.org/abs/2606.05661)，[官方代码](https://github.com/pgasawa/continual-learning-bench)。不同题目复用数据库 schema、值格式及接口约束，前题公开观察可能减少后题探索；中途迁移同时检验旧知识的失效处理。原生奖励同时反映答题正确性和查询成本：正确题为 `1 - 查询数/15`，错误、超时或超预算为 0。`TaskResult.score` 是已取四位小数的逐题 reward 的均值，正确率另报。

## v6 增量修复与验证

v5 的完整实测和公开轨迹复核又发现四处实现问题：询问如何验证类别的追问被当作身份断言；进度字段中的 SQL 和缺列矛盾绕过建议检查；两步咨询全部用于资料读取而没有留下回复；声明关系被相关性过滤或大 schema 挤出实际经验快照。v6 对应修复这些路径，保留 v5 冻结及负面结果，不按题号或表名写答案规则。

建议检查覆盖 `message`、`progress.completed` 和 `progress.remaining` 中明确标记的 SQL，以及正文中可确定边界的 PRAGMA。类别检查区分断言、疑问、条件和显式未验证假设；窄范围列存在断言须与所引公开回执一致。引用按观察时序核对，后来的确认 schema 可以解除旧缺列证据，引用顺序不能改变这一点。这些识别器仍不覆盖任意自然语言或 SQL 语义。

协作内部循环在最后可用决策或调用前明确要求回复或追问，该步不执行新的资料读取；模型如果忽略要求，仍返回不可用并计入已发生调用，不追加隐藏生成。每题仍最多 3 次咨询、6 次 helper 调用、每次 2 步。相关的已声明 PK/FK 和类别画像获得快照覆盖机会，完整结构体保留在 Q 来源中，schema 的重复解释缩为来源定位；不推断未声明关联，仍遵守 48 条和 8,000 字符限制。

同一公开观察之后连续 2 个提案被拒绝，host 提供基于已知标识符的可选 schema 探索示例；连续 4 次仍无新观察则记录 `proposal_repair_limit` 并走原生失败路径。示例由主 Agent 选择，不是 host 执行动作；这项上限防止一次缺列错误消耗全部 24 次 actor 调用，不保证模型能恢复。只有 B/C 启用，baseline 不变。

初始 v6 定向回归为 468 项及 32 个子测试通过。最终 v6c 使用 15 个相关测试文件完成 **435 项及 32 个子测试**，另有 11 项上下文交付测试通过；两次测试范围不同，不相加比较覆盖率。公开原生生命周期合成预检共 120 题通过，包含迁移、查询超预算与终止信息排除，不能作为真实模型效果。七个相关模块的预检 hash 与 v6c 冻结一致，原 actor system hash 与 v4/v5 一致。wheel 检查 147 项所需文件完整、785 个包文件且无 history。

首个 v6 实测在 A40/B12/C0 时因 helper 的一次本地生成错误中断；这 52 题和原冻结保留，不拼接成完整结果。同一公开请求在新 worker 中生成成功，原 worker 没有记录底层异常位置，因此根因尚不明确。仅增加脱敏异常类和代码位置日志，响应协议、模型参数及其他 12 个冻结源文件不变，88 项 worker/适配器回归通过。独立完整重跑 `pilot-v6b` 的三臂成绩见下文；最终窄修复使用另一独立 campaign `pilot-v6c` 验证。见[中断记录](../../egab-core-research-20261016/clbench-database-20261022/v6-interruption.json)。

### v6c 完整对照与运行后补丁

v6c 完整120题正常结束，无生成异常。原生评分、查询数、逐题/逐臂费用复算通过，原baseline的40题动作与v4一致；单一run_index=0开发序列，不是独立确认集。

| v6c 真实实验 | A：baseline | B：EGAB 无经验 | C：EGAB 保留经验 |
| --- | ---: | ---: | ---: |
| 正确数 | 4/40 | 0/40 | 0/40 |
| 原生平均 reward | 0.046665 | 0 | 0 |
| QUERY / 模型调用 | 406 / 457 | 422 / 758 | 294 / 623 |
| 总 token | 534,233 | 1,981,448 | 2,739,439 |

C相对A丢失4题、没有救回题，token为5.13倍；相对B正确数相同但token更多。v6b正确的q36在v6c失败：helper仅引用schema，就用裸表名声称已经识别electronics相关表，绕过依赖引号的类别断言识别。actor随后用未经核实的类别常量及join得到NULL/0，再提交0.0；仅用2次QUERY且无host limit，终答追问没有落实为类别验证。详见[最终公开复核](../../egab-core-research-20261016/clbench-database-20261022/v6c-final-review.md)。

当前工作树已统一识别该前置断言中的裸表名和引用列表，保留疑问/条件/明确未验证假设。真实两次公开helper断言重放均从接受变为拒绝；441项相关测试及32子测试、公开原生120道合成预检通过。该运行后补丁没有完整模型对照，不能声称它提高正确率。只改变database_assistance.py行为源码，不改v6c冻结和原生评分。

[协作审计](../../egab-core-research-20261016/clbench-database-20261022/audit-v6c-collaboration.md)27项全部触发、0失败；[记忆审计](../../egab-core-research-20261016/clbench-database-20261022/audit-v6c-memory.md)43,310项通过；[合同审计](../../egab-core-research-20261016/clbench-database-20261022/audit-v6c-contract.md)与[语义边界](../../egab-core-research-20261016/clbench-database-20261022/audit-v6c-semantic-boundaries.md)通过。这些验证实现与既定边界，不证明任意语义正确。新增关系26→snapshot2→helper2→引用0→actor0，类别与日期提取为0。见[经验曝光](../../egab-core-research-20261016/clbench-database-20261022/v6c-memory-exposure.md)和[原生复算](../../egab-core-research-20261016/clbench-database-20261022/v6c-comparison.md)。

### v6b 完整中间对照

v6b 三臂 120 题已完成，原生得分、查询和成本复算通过。它不是当前工作树的最终成绩：公开审计发现“Identified relevant tables: … for electronics products”把 schema 当作类别身份，绕过原来的后置动词识别；当时补上带引用表名的前置识别断言，同时保留疑问、条件和明确未验证假设的合法性，7 项新增回归通过。独立重跑使用 pilot-v6c，后来发现的裸表名漏检及修复见上文，不覆盖 v6b。v6c冻结前相关回归435项及32个子测试通过，另有11项上下文交付测试通过；公开合成原生120题通过，七个行为模块hash与该冻结一致。补丁前全仓2255项通过、32项跳过、93个子测试通过，23项失败与修复前相同，没有新增失败。

| v6b 真实实验 | A：baseline | B：EGAB 无经验 | C：EGAB 保留经验 |
| --- | ---: | ---: | ---: |
| 正确数 | 4/40 | 0/40 | 1/40 |
| 原生平均 reward | 0.046665 | 0 | 0.02 |
| QUERY / 模型调用 | 406 / 457 | 422 / 758 | 278 / 595 |
| 总 token | 533,949 | 1,981,448 | 2,587,618 |

C 比 v5 多答对 q36，但仍比 A 少3题；相对 A 救回1题、丢失4题，token为4.85倍，不能称总体改善。该题当前公开计数2595/6570及百分比39.4977支持39.5；此前 helper 仅引用 schema 就宣称 electronics 身份，所以不能据此证明类别推断已可靠。

[协作审计](../../egab-core-research-20261016/clbench-database-20261022/audit-v6b-collaboration.md)27项通过；[记忆审计](../../egab-core-research-20261016/clbench-database-20261022/audit-v6b-memory.md)42,495项通过；[合同审计](../../egab-core-research-20261016/clbench-database-20261022/audit-v6b-contract.md)与[语义边界](../../egab-core-research-20261016/clbench-database-20261022/audit-v6b-semantic-boundaries.md)通过。这些是实现一致性证据，不证明任意SQL或自然语言语义正确。关系经验新增26条，仅2次进helper、0次被引用、0次进入actor；类别和日期格式提取均为0。参见[实际曝光](../../egab-core-research-20261016/clbench-database-20261022/v6b-memory-exposure.md)、[完整复算](../../egab-core-research-20261016/clbench-database-20261022/v6b-comparison.md)及[旧失败题公开复核](../../egab-core-research-20261016/clbench-database-20261022/v6b-known-regression-review.md)。

## v5 修复范围与中间结果

v5 保留原 baseline 的 actor system、反馈路径和预算；仅在 B/C 启用公开题意检查、建议校验和辅助工具。任务清单保留目标、统计粒度、日期、verified/active、价格、分母和输出格式。确定性识别器只对可明确识别的矛盾拒绝提案，例如用日期常量替换数据日期、把 COUNT 与 ID 集直接 EXCEPT；未知语义只给诊断，不证明 SQL 正确。复杂 CTE、合法日期阈值、合法空集/NULL 和探索性部分查询有专门回归。

B/C 每题仍最多 3 次咨询、6 次 helper 模型调用、每次 2 步；前序咨询最多占 2 次请求，并为终答检查保留 1 次请求和 2 次调用。首次终答即检查，不依赖之前是否 error/empty；显式矛盾最多要求 2 次修改，预算耗尽后记录未解决提交，不能称为彻底杜绝错误答案。host 不代替 actor 执行 SQL。

helper 新增两个纯工具：`read_public_evidence` 读取已登记的公开 M/Q/O，`calculate` 对显式表达式执行有界 Decimal 四则运算和舍入。计算不选择公式或操作数、不证明总体与单位，工具回执单独交给 actor，不能冒充当前数据库 O 回执。泛型协作 agent 新增可选建议验证钩子和请求级调用上限，旧式 final 也经过验证，无隐藏模型重试。

经验新增受限的低基数类别画像与公开声明的 PK/FK：仅无过滤的描述性类别发现，保存类别标签不保存计数；只从明确元数据提取关系，不凭相似列名推断 join。单例、排名答案、ID、自由文本、数值单位/epoch 推断均不写入这两类经验。`property_verification` 只验证这项公开投影，整体 `semantically_verified` 仍为 false；类别样本不证明整张表的数据集身份。检索结合题目需求和已观察字段，预留相关 schema 及目录的覆盖机会。

v5 在独立 campaign 中按相同 run_index=0 完成三臂开发配对；测试通过和合成夹具分数没有转化为真实正确率提升。

| v5 真实实验 | A：baseline | B：EGAB 无经验 | C：EGAB 保留经验 |
| --- | ---: | ---: | ---: |
| 正确数 / 平均 reward | 4/40 · 0.046665 | 0/40 · 0 | 0/40 · 0 |
| QUERY / 模型调用 | 406 / 457 | 431 / 778 | 236 / 573 |
| 总 token | 533,959 | 2,017,498 | 2,282,990 |

[原生复算](../../egab-core-research-20261016/clbench-database-20261022/v5-comparison.md)、[协作审计](../../egab-core-research-20261016/clbench-database-20261022/audit-v5-collaboration.md)、[任务条件审计](../../egab-core-research-20261016/clbench-database-20261022/audit-v5-contract.md)与[记忆审计](../../egab-core-research-20261016/clbench-database-20261022/audit-v5-memory.md)保留完整证据。71 个实际首次 ANSWER 提案全部触发检查，9 题没有 actor ANSWER 提案另计；4 个辅助工具结果被实际交给 actor。链路通过不代表核验有效：B 的两道回退题没有条件硬拦截或 host limit，却仍选错数据组、遗漏均价阈值或耗费目录探索；C 的40题未把已提取的13个声明键属性交入快照，类别画像提取为 0。

中间冻结 `pilot-v5b` 在完整 v5 审计暴露更多问题后停止于冻结阶段，未执行真实推理；其预检保留，不能写成已完成 benchmark。后续 `pilot-v6` 实测中断，完整重跑使用独立 `pilot-v6b`。

## 三臂与生命周期

| 实验臂 | 脚本标识 | 每题行为与跨题状态 |
| --- | --- | --- |
| A：baseline | `baseline` | actor 直接完成题目，无 EGAB 协助，无跨题 actor 上下文 |
| B：EGAB 无跨题经验 | `egab_no_experience` | 每题保留 live 协作会话，最多咨询 3 次；题末 host 提取结构化知识，下一题前丢弃 |
| C：EGAB 保留跨题经验 | `egab_experience` | 与 B 使用相同协作和 host 提取流程，保留本 run 已完成题目的结构化知识 |

每个 `run_index`、每个实验臂都单独运行完整原生 task：共 40 题，迁移前 20 题、迁移后 20 题。保留 task 生命周期及原生迁移通知，每题只重置 actor 对话和当题协作会话；不调用 `reset_baseline_instance`，也不通过切分单题 task 构造 B。经验库在每个 run、每个实验臂开始时新建。

task seed 固定为 **42**；`run_index` 控制原生题目顺序，不代表另一个 seed。同一个 `run_index` 的 A/B/C 按相同题目顺序配对。保留原生 **15 次 QUERY 预算**、QUERY/ANSWER 接口、观察和奖励评分；提交的 ANSWER 结束当前题。

## 协作与固定 baseline

B/C 使用同样的题内会话：题首咨询一次；每次实际 SQL 的非终止回执都通过 `observe` 交给 helper。SQL 错误、空结果、重复失败提案或待提交答案检查可以触发后续咨询，每题最多 3 次 `ask`。每次咨询最多 2 个决策步骤，校验错误会反馈用于一次有界修复；整题最多 6 次 helper 模型调用。题末关闭会话，下一题重新建立。

host 显式登记历史 `M1`、`Q0:O1` 等来源，使用 `historical_experience` 标签；本题 `O1` 等回执只由当前会话的 `observe` 产生。回复校验拒绝未知或被省略的引用，最多允许 8 个 ID，并要求选择最少相关来源。历史证据的 `stage`、`status`、`semantically_verified` 及结构化属性保留；actor 收到 `progress`、建议及可解析的证据 ID。历史知识和 stale 提示不能证明本题已完成，失败 SQL 只支持针对该次尝试的负面结论。

三臂共享与 v2 字节一致的原始 actor 提示。A 不接入 EGAB 建议或查询 guard；B/C 保留相同的协作和失败 SQL guard。guard 依据同阶段公开回执拒绝已知失败的重复提案，拒绝本身不执行 SQL、也不消耗原生 QUERY；actor 调用预算仍照常消耗。新成功 schema 可以解除旧负面限制，stale 历史不产生主动 veto，无法可靠解析的作用域和别名不推广为缺列结论。host 不代替 actor 查询数据库；B/C 对比估计保留经验的作用，B/C 对 A 包含协作和 guard 的共同作用。

历史 `M` 仅索引属性和 `Q` 来源，完整结构化证据按 `Q` 去重。actor 按 helper 实际引用接收知识；同题只有一个固定证据槽，不再同时附完整经验快照和反复展开的引用。当前 `O` 优先指向已有原始执行反馈；上下文裁剪移除原反馈时，证据槽补回带完整性标记的有界 readback。原始 helper 回复、完整经验快照和执行回执仍在 host 归档中。

## 知识与信息边界

C 仅保留 host 可从公开回执判定的 schema、值格式、受限类别画像、明确声明的 PK/FK 和负面约束。可提取内容包括表与列、类型、可识别日期格式、少量描述性类别标签、声明键，以及明确的缺表、缺列或多语句错误；不依据名字、数值量级或一次空查询猜测整表类别映射、单位、时间戳 epoch 或未声明的表间关系。这是结构化知识复用实验，不能称为开放规则的语义学习。

题末直接执行确定性的 typed extraction，默认 **0 次模型 consolidation**；B/C 相同提取，只有 C 跨题保留。库中不保存原始动作 SQL、结果行、完整 solution SQL 或终局反馈；ANSWER 终止和 QUERY 超预算终止都排除。原始回执留在 evaluator 轨迹归档中，不作为下一题经验。事实仍带来源及 `semantically_verified: false`，host 的有限识别器不能证明任意自然语言推断。

经验库最多 48 条 live facts，整个序列化 snapshot 最多 8,000 字符。收到原生公开迁移通知后，旧阶段事实标为 stale，相关旧知识可作为核查提示；新阶段必须重新验证。检索和 schema 解析有覆盖范围，无法容纳或无法识别的知识会省略。

actor 和 helper 共用离线本地 `Qwen/Qwen2.5-7B-Instruct`，贪心解码，不更新模型参数。worker 容器禁网，只挂载只读模型、运行环境及 worker 脚本，不挂载 benchmark 题文件、数据库或评分器。模型接收当前公开 prompt、当题执行回执和按臂提供的协作信息；未来题目、私有参考 SQL 和评分器字段留在 evaluator 侧。

## 预算与超时

| 项目 | v6 默认值 |
| --- | --- |
| actor 每题调用上限 / 每次输出 | 24 次 / 512 token |
| helper 每题咨询 / 每次修复步骤 / 每题模型调用 | 最多 3 次 / 2 步 / 6 次 |
| helper 单次咨询时限 / 每次输出 | 20 秒 / 512 token |
| 题后模型 consolidation | 0 次，使用 host typed extraction |
| 原生单次响应时限 | 60 秒，宿主预留 2 秒 |
| 生成动作的单题墙钟预算 | 240 秒 |
| worker 上下文容量 / actor 历史字符预算 | 24,576 token / 48,000 字符 |

每个原生响应窗口在初始或后续咨询前建立，helper 与 actor 共用该窗口及 240 秒题级 deadline；helper 自身还受 20 秒咨询限制。宿主在生成返回后复查 deadline，迟到输出即使是有效 JSON 或因 EOS 正常结束，也不会执行；改用带 `latency_timeout: true` 的响应进入原生零分路径。上游 runner 的 timeout hook 尚未接线，不能据此声称 runner 会在 60/240 秒精确中断进程。题末 host 提取和归档不再调用模型。

actor 上下文按完整动作及连续多条反馈分组保留近期交换。单条超宽观察使用明确标记的 head/tail 摘录，host 原始回执不变；最小交换连同目标与题首建议仍超限时，以 `actor_context_limit` 进入原生零分路径，不生成 SQL。上下文或请求超时同样走宿主限制路径。传输或 worker 错误不自动重试；无效动作在 actor 预算内要求重写。调用、错误、token 和耗时均归档，外部模型 API 费用为零，GPU 硬件费用未估算。

## 冻结、运行与分析

上游固定 commit 为 `5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26`，数据库 dataset revision 为 `a0cc57eeb9a54f01c0490a1b46cb705b4e05aa19`。冻结时核对数据库 manifest，并记录源文件、上游文件、本地模型和资产的哈希；正式运行前重新校验。

在仓库根目录运行，先填入实际绝对路径；`--out` 必须尚不存在。`--run-indices` 默认 `0`，也可显式列出多个不重复的非负整数。

```bash
database_campaign=/absolute/path/to/new-campaign
database_model=/absolute/path/to/Qwen2.5-7B-Instruct
database_upstream=/absolute/path/to/continual-learning-bench
database_assets=/absolute/path/to/database-assets
python3 egab.py benchmark-database freeze \
  --upstream "$database_upstream" \
  --assets "$database_assets" \
  --model-path "$database_model" \
  --out "$database_campaign" \
  --run-indices 0
```

正式 `run` 必须使用冻结目录内的脚本。宿主 Python 需满足冻结上游的运行依赖；worker runtime 需包含本地模型依赖，并能在指定的本地 Docker 镜像中运行。填写下面四个运行配置；镜像使用 `--pull=never`，不会在线拉取。

```bash
database_evaluator_python=/absolute/path/to/evaluator/python
database_runtime=/absolute/path/to/worker-runtime
database_image='<LOCAL_DOCKER_IMAGE_ID>'
database_gpu=0
"$database_evaluator_python" "$database_campaign/source/scripts/benchmark_database.py" run \
  --campaign "$database_campaign" \
  --image "$database_image" \
  --runtime "$database_runtime" \
  --gpu "$database_gpu"
```

`run` 先做不含 benchmark 题目的模型协议预检，再依次运行所有 run 和实验臂；每臂必须产生 40 个原生 outcome 和 40 份题级记录。当前没有续跑选项，已有 `run/` 不会被覆盖。完整运行结束自动写出 `run/analysis.json`；也可重算并向 stdout 输出分析：

```bash
python3 egab.py benchmark-database analyze \
  --campaign "$database_campaign"
```

冻结计划为 `plan.json`，源快照为 `source/`、`upstream/`。`run/` 下保留 `launch.json`、`model-preflight.json`、`calls.jsonl`、`worker.log`，以及每题 `<arm>--run-<index>--q-<number>.json` 和每臂 `<arm>--run-<index>--result.json`。题级记录包括实际回执、经验快照、协作事件、host 提取结果、限制和成本。协议版本以计划字段和源码 hash 为准；当前 JSON 结构标识仍为 `egab.clbench.database.v2`，不等于计划中的协议修订号。

campaign、数据库、模型和本机预检证据存放在仓库外，不随 Git 仓库、wheel 或发布包带出。下文相对链接仅在保留相邻研究目录的本机工作区有效；复现者需自行准备授权资产和运行环境，发布前另行分发所需实验归档。

分析报告原生 score、累计 reward、正确数、查询数、迁移前后平均 reward，以及 C 相对 A、B 的逐题配对差值。B/C 的实际输入 token 可以不同，按实报告。单个序列属于开发 pilot，不支持独立显著性结论，也不证明论文原始 stateful 收益已经复现。

## v4 验证状态

v4 [冻结计划](../../egab-core-research-20261016/clbench-database-20261022/pilot-v4/plan.json)的 `protocol_revision` 为 4，模型、数据库、上游文件和题序配置与 v2 相同；actor 提示哈希为 `a6738f810822aa0658a24584d243943112ae37d15ce72cba0826672d2d83d15c`。定向回归 **344 项及 32 个子测试通过**，覆盖原 baseline 反馈、按引用交付、catalog 多投影、旧 O 裁剪、marker 回显及负面/格式限定语保留。

[最终合成预检](../../egab-core-research-20261016/clbench-database-20261022/preflight/v4-release-check/repair_native_preflight.json)共 120 题通过：A 没有 EGAB 查询拒绝，B/C 对重复失败 SQL 有拒绝；三臂各 34 道故意可答对的题通过，另外 6 道故意错答或超预算，用于检验终止信息隔离，不能当作真实模型效果。代码哈希与冻结源码一致。[静态投影检查](../../egab-core-research-20261016/clbench-database-20261022/preflight/v4-context-projection.json)确认完整历史列和资格标记保留，C 历史 registry 字符数减少 51.33%；这不是实际 token 或成绩结论。

真实 v4 A/B/C 已完成。结果如下：

| v4 真实实验 | A：baseline | B：EGAB 无经验 | C：EGAB 保留经验 |
| --- | ---: | ---: | ---: |
| 原生正确数 / 平均 reward | 4/40 · 0.046665 | 2/40 · 0.0333325 | 0/40 · 0 |
| 原生查询 / 模型调用 | 406 / 457 | 381 / 630 | 226 / 415 |
| 总 token | 534,205 | 1,152,830 | 1,207,401 |

v4 的 A 与 v2 A 完全相同（4/40、0.046665），说明恢复原 actor 提示、原始错误反馈及无 guard 的 baseline 路径有效。B 相对 A 少 2 道正确题、增加 618,625 token；C 相对 B 再少 2 道正确题、增加 54,571 token。C 的 39/40 题携带历史快照，但这条单序列不支持把失败归因于某条记忆规则。

公开轨迹显示，C 的 q8 只按 `items_g1/g2/g3` 的 `main_cat` 分组和 `review_count` 探索，没有得到日期或 feedback 回执；q27 先在 `product_attributes_g3` 假设不存在的 `category`，随后转到 `attr_key/attr_val` 两表计数并提交没有当前回执支持的比值。C 共 66 个 SQL error、36 个空结果、31 次 host guard 拒绝，均无 host limit；错误后改变查询且成功的 28 次没有落在 native-correct 题中。这些是公开失败模式，不能据单轨迹证明 retained memory 的因果作用。

[v4 比较报告](../../egab-core-research-20261016/clbench-database-20261022/repair-comparison-v4.md)和[v4 独立审计](../../egab-core-research-20261016/clbench-database-20261022/audit-pilot-v4-final.md)核对了 360 个 native outcomes、9 臂结果的 reward/cost 完整性；审计为 47 组通过、7 项证据限制、无失败。容器持续隔离、依赖环境全量冻结、每次原生方法调用的进程级证明、SQL 独立重放和私有答案重判仍是限制。

## v3 验证与真实结果

最终公开合成预检见 [repair_native_preflight.json](../../egab-core-research-20261016/clbench-database-20261022/preflight/final-v3-check/repair_native_preflight.json)，完整公开合成 episodes、calls 和 native 边界见 [repair_native_records](../../egab-core-research-20261016/clbench-database-20261022/preflight/final-v3-check/repair_native_records/)。预检使用临时 SQLite schema 和自造 20+20 题，三臂共 120 题，不读取正式题目、数据库或参考 SQL，不运行真实模型推理。

预检确认题序配对、q20 原生迁移、live helper 回执、未知引用及超限引用的两步修复、每题最多 6 次 helper 调用和 0 次 consolidation；故意错答与 QUERY 超预算路径暴露的 6 个未查询答案值均未进入模型消息或记忆，原始结果行未保留。四个核心源码 hash 与最终报告一致。合成分数只检验协议行为，不作为 v3 实际效果证据。

| v3 真实实验 | A：baseline | B：EGAB 无经验 | C：EGAB 保留经验 |
| --- | ---: | ---: | ---: |
| 原生正确数 / 平均 reward | 0/40 · 0 | 2/40 · 0.035 | 2/40 · 0.040 |
| 原生查询 / 模型调用 | 316 / 408 | 266 / 477 | 272 / 504 |
| 总 token | 826,498 | 1,019,932 | 3,845,534 |

v3 三臂都新增了 schema-first 提示和查询 guard，因此不是相对原 baseline 的单因素比较。A 丢失的四道 v2 成功题均无 host 拦截或 host 预算终止，公开轨迹仍出现方向、类别、数据组及日期格式错误，不能归因于 guard 耗尽预算。恢复固定 baseline 是 v4 的协议修正，不预先保证成绩恢复。

C 对 B 救回 index=27、丢失 index=8，index=36 共同成功；正确数不变，reward 仅增加 0.005，token 增加 277.03%。同题已失败 SQL 的再次实际执行为零，旧版错误 SQL 的传播链不再出现，但模型仍会误用存在性证据推断类别和格式。记忆在 index=27 提供了相关表名，index=8 的检索则没有提供所需反馈表 schema。完整[配对分析](../../egab-core-research-20261016/clbench-database-20261022/repair-comparison.md)保留这些公开轨迹和成本。

定向回归 **333 项与 32 个子测试通过**。[v3 独立审计](../../egab-core-research-20261016/clbench-database-20261022/audit-pilot-v3-final-complete.md)为 42 组通过、7 项证据限制，无失败；首次审计的 runner metadata 对齐失败报告也保留。冻结[计划](../../egab-core-research-20261016/clbench-database-20261022/pilot-v3/plan.json)及[原生结果](../../egab-core-research-20261016/clbench-database-20261022/pilot-v3/run/analysis.json)未修改。审计复算原生奖励，未读取私有答案独立重判；例如 index=27 的原生通过不等同于严格两位舍入正确。

## 历史 pilot-v2 结果

v2 冻结 `run_index=0`，只在每题开始咨询一次 helper，题末调用一次模型整合；经验快照为 48 条、6,000 字符，原始公开回执摘录可能含结果行和终局反馈。下表及后续诊断仅描述该历史配置。早期预检见本机 [preflight README](../../egab-core-research-20261016/clbench-database-20261022/preflight/README.md)、[native_preflight.json](../../egab-core-research-20261016/clbench-database-20261022/preflight/native_preflight.json) 和 [adapter_preflight.json](../../egab-core-research-20261016/clbench-database-20261022/preflight/adapter_preflight.json)。

| 首轮结果 | A：baseline | B：EGAB 无经验 | C：EGAB 保留经验 |
| --- | ---: | ---: | ---: |
| 正确数 / 正确率 | 4/40 · 10% | 3/40 · 7.5% | 0/40 · 0% |
| 原生平均 reward | 0.046665 | 0.0433325 | 0 |
| 累计 reward | 1.8666 | 1.7333 | 0 |
| 迁移前 / 后正确数 | 2 / 2 | 0 / 3 | 0 / 0 |
| 原生查询计数合计 | 406 | 464 | 426 |
| 模型调用 | 457 | 588 | 553 |
| 输入 token | 514,200 | 648,692 | 676,297 |
| 输出 token | 20,038 | 21,331 | 22,161 |
| 总 token | 534,238 | 670,023 | 698,458 |
| 各题归档墙钟时间之和（秒） | 377.80 | 230.66 | 258.28 |

B/C 各包含 40 次 helper、40 次题后整合；actor 分别调用 508、473 次。三组用量完整，另有 1 次不含目标题的 ready 预检，共 1,599 次生成、1,902,760 token。外部模型 API 费用为零，GPU 费用未估算。A 有一次模型响应超时；B/C 没有宿主时间限制终止。查询计数使用原生口径，包含触发预算检查的尝试。墙钟时间受不同 SQL 路径影响，不据此主张稳定加速。

C 比 A 多用 30.74% 总 token，比 B 多用 4.24%；正确数和 reward 均下降。C 相对 A 为 0 个救回、4 个丢失成功，另 36 个共同失败；相对 B 为 0 个救回、3 个丢失成功。一个序列不能建立显著性，也不能把这些差值归因于某一条规则。

冻结计划、模型版本和完整归档见 [pilot-v2](../../egab-core-research-20261016/clbench-database-20261022/pilot-v2/plan.json)、[原生分析](../../egab-core-research-20261016/clbench-database-20261022/pilot-v2/run/analysis.json)和[轨迹诊断](../../egab-core-research-20261016/clbench-database-20261022/pilot-v2/trajectory-diagnostics.json)。首个 `pilot-v1` 在模型加载时因容器 uid 缺少账户记录失败，未进入正式题目；指定容器内 PyTorch/Triton 缓存目录后重新冻结 v2，旧记录保留。

## 历史 v2 失败过程

主 Agent 的数据库探索能力较弱。A 的 406 次查询中，166 个返回含 SQL 错误，题内重复查询 39 次；B/C 分别有 194/154 个 SQL 错误返回和 62/45 次题内重复查询。重复计数仅合并大小写、空白及末尾分号，不判定不同 SQL 的语义等价。基线正确率只有 10%，当前模型配置尚未稳定完成 schema 探索和语义映射。

协作建议有时把探索引向错误方向。题序 index=5 中，B/C 建议按类别词过滤表名，actor 在多个空结果后继续做同类搜索，最后答错；A 则最终列出实际表名、检查列并答对。index=27 中 C 持续猜测类别命名的表，消耗查询预算。新建议需要利用已经观察到的 schema，并在空结果后改变探索方法。

经验被保存，但质量不足。C 共接受 15 条规则、拒收 29 条，结束时 8 条仍在库中；早期多条仅要求“使用正确的表”，没有形成足够具体的类别映射、单位或编码知识。M10 把缺少 `name` 列的错误归纳为表不存在，与同题公开表清单冲突；M12 同时混淆缺列错误和表名。它们分别进入后续题的经验快照。来源哈希和时间检查能确认这些规则来自过去回执，不能证明推断成立。

经验引用还影响建议交付。C 的 8 次 `unavailable` 中，5 次引用了校验器未注册的历史 Q/M 标识，3 次超过 8 个引用上限；v2 会话只在 caller context 中收到经验，没有建立合法历史来源命名空间。一次 helper 调用的预算无法纠正这些错误。B 的 4 次 `unavailable` 来自 JSON/参数格式问题。因此 C−B 同时包含经验内容和建议交付成功率的变化，不能解释为纯经验内容消融。

这些轨迹促成 v3 的历史来源注册、有界修复、题内观察与结构化提取。v3 放弃无机械证据支持的类别、单位等开放推断；真实结果未建立经验收益，v2 保留为负面开发证据。

## 历史验证与结论边界

v2 交付时定向回归为 **177 项与 81 个子测试通过**。当时公开合成题另验证三组完整生命周期、迁移、超时 SQL 不执行及题后整合失败恢复。v2 真实 worker 使用 Python 3.12.13、PyTorch 2.11.0+cu130、Transformers 4.50.1、Tokenizers 0.21.4 和 H200，版本记录在 `worker.log`；evaluator 的独立依赖清单随 campaign 保存。

[v2 独立审计](../../egab-core-research-20261016/clbench-database-20261022/audit-pilot-v2-final.md)完成 20,028 项断言，23 组通过、0 失败；题序、20+20 阶段、逐题 actor 重置、B/C 调用预算、历史证据时间与哈希、模型输入投影、费用账本和冻结输入哈希一致。另有 5 项明确不支持：运行态容器证明、依赖文件树冻结、规则语义及严格排除答案缓存、独立 SQL 重放、私有答案重新判分。容器 launch 命令与依赖版本可查，相关运行态及文件树证明未保留。

v2 的历史公开终局反馈会进入有界回执摘录，实际检索中也出现过正确答案反馈；这符合前向时间边界，仍不能声称 v2 严格排除了答案缓存。v3 起 retained memory 已改用不含这些内容的结构化投影。作者论文的 stateful 收益尚未由当前 EGAB 配置复现，单个开发序列也不能判定整个 benchmark 或所有 EGAB 配置的上限。
