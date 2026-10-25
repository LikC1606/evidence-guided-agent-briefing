# CL-BENCH Database Exploration 经验实验

当前[逐题原生开发记录](../../egab-core-research-20261016/clbench-database-20261022/questionwise-20261025/review.md)保留每次失败、成本、配置与源码哈希。q0/q1/q2/q6 有各自开发版本的单题成功；逐题重启使用旧公开历史，不能替代同源码完整顺序成绩。当前单题验证使用32B helper、最多12请求/12调用，并预留一次答案复核；原7B Actor、原生 QUERY 预算与评分器不变，没有重跑 baseline。旧冻结保持各自模型与预算。

最新完成的[完整40题账本](../../egab-core-research-20261016/clbench-database-20261022/questionwise-20261025/c-only-final-public-ledger.md)对应 `c-only-scope-repair-20261025`：EGAB **9/40（22.5%）**，平均 reward **0.1300025**；复用 baseline **4/40（10%）**、平均 reward **0.046665**。EGAB 推理698调用、4,437,846 token，baseline 新调用为零。该冻结早于当前修复，仍须完成最终同源码顺序回归；当前没有40/40结果。

当前继续[逐题原生开发](../../egab-core-research-20261016/clbench-database-20261022/questionwise-20261025/review.md)。q00/q01/q02/q06 有不同开发版本的单题成功，不能拼成同源码总成绩。最新共同冻结 `e8bf446696bde2f41646bdb9b73e6c8ed9b3c8851b1d08160ce7a1017fec4e87` 的 q03 attempt14、q07 attempt03 **均 false/0**，合计609,340 token；两题各用满12次helper，q03还用满24次Actor。冻结前相关回归 **1874 passed、3 skipped**，不能据此声称任务收益。没有新增 baseline 调用。

这轮原生轨迹验证了旧标题误拒已消除、类别结构和取值提前到q07的O6/O7，但协作预算仍耗在重复价格建议、无效类别统计和协议修复。q07的重复计数把尚未解决的类别关系目标替换为通用重复查询目标，helper把等号改成LIKE仍获交付；q03则转成未知review结构、嵌套聚合及猜字段错误链，直到第15次QUERY才完成价格诊断。已保存两题的净化公开轨迹及失败分析，继续修当前目标的连续推进和可确定的SQL语法错误。q06既有成功仍见[attempt05分析](../../egab-core-research-20261016/clbench-database-20261022/questionwise-20261025/q06/attempt-05-32b-condition-encoding/public-review.md)。Actor/QUERY预算不变，helper仍12请求/12调用；最终仍须同源码、从零经验完整顺序40题回归。

最新局部开发见[自动咨询证据范围与三题复验](../../egab-core-research-20261016/clbench-database-20261022/evidence-supported-brief-20261025/review.md)：最终q5/q22/q27为2/3，上轮完整C对应1/3、历史baseline对应3/3。q5恢复、q27保留但效率变差，q22仍失败；排除启动后三题token增加53.07%。增加价格后续咨询及同输入32B helper均未救回q22，额外触发已撤回。六次尝试、成本和失败完整保留，没有重跑baseline，也没有更新下面的完整40题成绩。

## 历史完整结果：14B helper 顺序修复后，2026-10-25

已完成[完整B/C复验](../../egab-core-research-20261016/clbench-database-20261022/pilot-v11-ordered-fixes-20261025/review.md)，原7B actor、14B helper、protocol 11、brief、seed 42、run_index=0；B/C启用公开证据query guard、关闭semantic assistance。各从第0题跑40题，C从空经验积累本轮公开观察；baseline复用历史结果，新增baseline模型调用0。

| 原生成绩与成本 | baseline（历史） | 无经验EGAB | 保留经验EGAB |
| --- | ---: | ---: | ---: |
| 正确数 | 4/40（10%） | 1/40（2.5%） | 2/40（5%） |
| 平均reward | 0.046665 | 0.0083325 | 0.030000 |
| 迁移前 / 后正确数 | 2/20、2/20 | 1/20、0/20 | 1/20、1/20 |
| QUERY | 406 | 383 | 304 |
| actor / helper调用 | 457 / 0 | 436 / 99 | 383 / 90 |
| token | 534,200 | 974,188 | 1,228,587 |

B仅过q8，C过q8/q27，题号0-based。相对上一轮4/2/1，C恢复q8/q27却丢q5，B丢q5；相对baseline两组仍无救回题，C丢q5/q22。C token为baseline的2.300倍，当前没有超过baseline的任务净收益。q22/q35/q39在完整两组均失败，局部通过不能代替完整成绩。

轨迹显示C的q27直接采用EGAB的两表整表计数后通过；B却自行加猜测过滤，连续得到NULL。q5的失败分别来自减法方向反转与未验证表身份；q22并列采样仍未证明价格字段或数据集含义；q35未观察品牌实体便提交产品粒度计数；q39直到预算用尽仍未测得四个active/verified review均值。输入来源和建议可见不等于采用或语义正确；本轮B/C分别95/87条合法新回复，仍未带来净收益。

完整新增费用含启动共1,010调用、2,202,857 token，所有模型调用均正常返回，GPU未计价。此前顺序开发32次已评分尝试为1成功31失败、349调用、1,095,865 token，全部失败和超时usage保留；两部分不拼接分数。80份新episode、三组原生outcome及费用和输入完整性已[独立验收](../../egab-core-research-20261016/clbench-database-20261022/pilot-v11-ordered-fixes-20261025/verification.json)，逐题公开统计见[trajectory-diagnostics.json](../../egab-core-research-20261016/clbench-database-20261022/pilot-v11-ordered-fixes-20261025/trajectory-diagnostics.json)。

冻结源码包含价格并列采样、品牌年度交集/标量计数、review grain/active/verified/区间/NULL诊断、历史列引用和status结构检索等修复，相关回归908项通过。完整验收之后工作仓库另补舍入声明 `rounding` 词形漏检，会话回归先失败后通过，当前相关回归909项通过；冻结源码未改、未产生新原生分数。32B helper同源码q35对照及后续q39局部仍失败，本轮继续14B。这仍是一条反复开发的40题序列与历史baseline对照，不构成heldout、显著性或单项修复因果结论。

## 上一轮完整结果：v11，7B主Agent与14B helper（2026-10-24）

2026-10-24 用q10优化后的当前实现完成[完整重跑](../../egab-core-research-20261016/clbench-database-20261022/pilot-v11-14b-20261024/review.md)：protocol 11、brief、seed 42、run_index=0，B/C各40题，C从空库积累本轮经验；15次QUERY、24次actor、3请求/6次helper调用等预算不变。baseline匹配原输入后复用，没有新增baseline模型调用。

| 原生成绩与成本 | baseline（历史） | 无经验EGAB | 保留经验EGAB |
| --- | ---: | ---: | ---: |
| 正确数 | 4/40（10%） | 2/40（5%） | 1/40（2.5%） |
| 平均reward | 0.046665 | 0.026665 | 0.005000 |
| 迁移前 / 后正确数 | 2/20、2/20 | 2/20、0/20 | 1/20、0/20 |
| QUERY | 406 | 374 | 290 |
| actor / helper调用 | 457 / 0 | 418 / 93 | 331 / 94 |
| token | 534,200 | 938,006 | 1,182,271 |

两组均没有救回baseline失败题。B丢q22/q27，C再丢q8（题号0-based）；C相对A/B的token为2.213/1.260倍，当前仍有负收益。正式新推理936次、2,120,277 token；启动另2次/82 token，外部API费用0，GPU未计价。80份新episode、三组题序、原生success/reward及成本已[独立复算](../../egab-core-research-20261016/clbench-database-20261022/pilot-v11-14b-20261024/verification.json)，数据库前后摘要相同；原生[analysis.json](../../egab-core-research-20261016/clbench-database-20261022/pilot-v11-14b-20261024/run/analysis.json)保留历史成本标记。

q10在完整B/C均失败。完整C使用本轮历史，与单题attempt-04的旧Q0–Q9重建经验不同；第二次helper当前查询、预算及任务要求相同，但历史来源、画像、顺序及可读枚举不同，建议与O3动作随后分叉。B过早用完咨询额度后仍猜列；C把宽LIKE搜索、键值字典计数及品牌名过滤误当目标总体。单题通过不能代表完整序列稳定性；未做反事实对照，不单独归因某条经验。B有91次合法新交付及1次delivery_limit，C有94次合法新交付；合法交付与引用都未带来净收益。

这是“7B actor＋14B EGAB＋brief＋当前实现”的开发评测，与旧7B helper/ASK模式同时有多处变化。历史baseline没有同期重跑，该40题也已反复用于开发；不作独立泛化或单项改动因果结论。全部配置、公开分叉及验证边界见[完整报告](../../egab-core-research-20261016/clbench-database-20261022/pilot-v11-14b-20261024/review.md)。

## 当前实现：v11 动作前可选建议

2026-10-24 [q27同源码消融](../../egab-core-research-20261016/clbench-database-20261022/q27-query-guard-20261024/review.md)进一步区分检查的作用。attempt-06仅guard、关闭semantic，与05的所有模型输入、输出、用量、公开QUERY回执完全相同，仍以2 QUERY、1 helper、10,848 token通过（reward 0.8667）。attempt-07再关闭guard也以1.11通过，但错表SQL实际报错、helper重复原建议，变为3 QUERY、2 helper、18,906 token（reward 0.8）。guard的实测作用是省1次错误QUERY、1次helper及42.6214%的token；该题没有新增正确性收益，也没有观察到semantic的额外作用。两次共15次新模型调用、29,754 token、5 QUERY，零baseline；20份生产源码、15份原生源码、历史、模型和预算一致，只有声明的配置项变化。生产默认参数未改，相关回归沿用同源码886项及32子测试。q27是历史baseline已通过题，不能称为救回baseline失败题；完整40题4/2/1不变。逐项证据见[消融核对](../../egab-core-research-20261016/clbench-database-20261022/q27-query-guard-20261024/ablation-verification.json)。

2026-10-24 [q27 错表名 guard 与语义协助复验](../../egab-core-research-20261016/clbench-database-20261022/q27-query-guard-20261024/review.md)在明确启用query guard与semantic assistance的隔离配置下完成原生通过：最终attempt-05答`1.11`，success=true、reward=0.8667，2 QUERY、4 actor、1 helper，含双模型启动共7次模型调用、10,848 token。先前attempt-00至04均失败且完整保留。轨迹显示actor的不存在表名被完整目录在执行前拒绝后，actor采用EGAB建议查询正确名字并执行联合计数。guard仅在显式opt-in干预启用，PRAGMA探索仍可通过；这不是默认40题B/C成绩或总体收益结果，baseline未重跑，完整4/2/1保持不变。候选current/legacy表的业务身份仍缺独立类别映射验证。最终相关回归886项与32子测试通过。

2026-10-24 [单条SQL建议修复](../../egab-core-research-20261016/clbench-database-20261022/q27-single-command-20261024/review.md)后，q27从零查询原生通过：3 QUERY、4 actor、3 helper、reward=0.8，提交1.11。此前的普通文本SELECT和QUERY JSON绕过宿主建议检查，且v11未挂载旧宿主校验器；现在数据库Adapter在交付前拒绝单个明确命令块中的多语句，纠错消耗原请求步骤。普通多个备选仍合法，分步说明不会被误认成唯一调查目标。实际helper用第二步把三语句合成CTE，actor补SQL取整后执行，相对上轮总token从31,843降至26,581，QUERY从5降至3。

首次attempt-00原生也通过，但只把脚本变成分步说明，QUERY不减且helper成本上升，完整保留。两次共21次实际调用、66,106 token、8 QUERY，无新增baseline。最终864项测试及32子测试通过；旧q8全部11个公开前缀仍静默，零模型/SQL。helper仍错误声称LIMIT 0提供类型及缺ROUND的建议已取整，feed身份未全面核验；本轮不产生新完整40题结果，也不替代上面的4/2/1成绩。

2026-10-24 [属性行调查及原生局部验证](../../egab-core-research-20261016/clbench-database-20261022/q27-row-population-20261024/review.md)完成。最终q27从零查询原生通过：5 QUERY、6 actor、3 helper，reward=0.6667，实际取得属性表完整行数202543和182566，经SQL相除后提交1.11。数据库Adapter现在从目录或完整结构建立候选，记录当前抽样、过滤计数与整表计数的来源范围，按公开词汇安排下一项调查并复用已测操作数；旧版名称只作为候选线索。原题公开的数据集分表背景恢复给helper，开题旧预算仍排除。公开Interface、actor、查询与helper预算不变。

本轮q8以attempt-06原生通过（10 QUERY、11 actor、0 helper、reward=0.3333）；最终源码在全部11个真实公开前缀仍静默，公开行动与actor消息/输出保持上一批正确轨迹。836项相关测试及32子测试通过。八次q27与一次q8共124次实际调用、329,895 token、73 QUERY，baseline新增0；中间失败、子集比值通过和错误心算获容差通过均保留。最终helper仍生成过多语句建议、错误声称LIMIT 0会显示类型，feed角色尚无独立全面验证；局部通过不替代上面的完整4/2/1题结果，也不证明一般化经验收益。

2026-10-24 完整结果后[修复计数名词及无缺口介入](../../egab-core-research-20261016/clbench-database-20261022/q8-q27-followup-20261024/review.md)：of 后修饰语不再覆盖被计数外层实体；近期成功查询访问同名表、原题匹配历史类别标签均不足以单独调用 helper，相关经验仍可在明确缺口或显式 chat 中使用。最终同源码局部运行，q8恢复原生通过（10 QUERY、11 actor、0 helper，reward=0.3333），q27仍失败（15 QUERY、16 actor、3 helper，reward=0）。q27清单已正确，但helper仍以类别存在和产品结构替代属性feed总体证据。相关回归819项、32子测试通过；全部中止、失败和复验共55次调用、97,571 token、37 QUERY，没有重跑baseline，也没有新完整40题成绩。

2026-10-24 指定 q10（第11题）从零查询开始的[单题原生开发](../../egab-core-research-20261016/clbench-database-20261022/q10-until-pass-20261024/review.md)已通过。原题是“哪个品牌关联的乐器产品最多”；[attempt-03](../../egab-core-research-20261016/clbench-database-20261022/q10-until-pass-20261024/attempt-03/run/summary.json)及修正排名标签格式后的[最终attempt-04](../../egab-core-research-20261016/clbench-database-20261022/q10-until-pass-20261024/attempt-04/run/summary.json)均为 **success=true、reward=0.5333**，行动、答案及token一致；每次7次QUERY、8次actor、3次helper，含启动共13次调用、33,699 token。actor固定原7B/greedy/512 token，helper采用获准的14B；保持15次QUERY、24次actor、3次咨询/6次helper调用、每请求两步/20秒及240秒任务期限。没有重跑baseline，C经验仅从Q0–Q9非终局公开QUERY回执重建。

此前原7B/7B及首次修复后7B/7B均失败；仅切换14B helper的attempt-02也失败，直接把另一数据集的品牌排名提交。随后修复完整属性结构后的值级调查触发，attempt-03才实际走过键值采样、空结果纠偏、另一属性表结构与品牌值、按品牌计数。公开O7返回Fender/243，actor提交同一标签，由原生task.step独立评分；终局正文和metadata在进入EGAB前替换为占位，不导出参考答案或参考SQL。

任务清单新增分组、计数实体及最多/最少方向；完整结构接续明确转向值/总体，排名结果在预算允许时可提示核对数据集和计数粒度。成功轨迹的排名后核查没有实际执行，三次咨询均已用完；helper未主动引用来源，表的数据集身份及属性行去重尚未独立验证。这是同一道开发题的原生通过，不能据此声称总体通过率、经验净收益或单项改动因果已改善。相关回归806项及32子测试通过；所有失败、源码快照、调用账本和最终验证保留于[单题记录](../../egab-core-research-20261016/clbench-database-20261022/q10-until-pass-20261024/review.md)。

2026-10-24 已完成[顺序改进及真实恢复检查](../../egab-core-research-20261016/clbench-database-20261022/ordered-improvements-20261024/review.md)：计数实体不再取自后续谓词，统计量明确传递；超预算类别及NULL保留为带遗漏数的部分画像。唯一明确命令可建立一个私有调查目标；候选、近期实际动作和待调查命令中的明确对象优先检索。结构与同字段受限值观察可组合使用，新结构不会更新迁移前编码。q35品牌粒度、q17类别观察及q39 items_g1首选检索均已用原公开材料复核，未产生新分数。

两轮四路真实恢复发现并修复“已有结构被最后成功统计遮挡”“重复属性占满三条提示”“精确普通文本命令未接续”三个问题。属性调查只使用本轮未讨论前提，合并同字段来源、优先新未知项后限三条；已讨论前提不会因普通成功查询反复触发。建议为唯一JSON/代码命令或明确标注、分号结尾的普通文本SQL时，后续严格匹配的同阶段回执可触发investigation_result；泛泛、多命令和否定示例不自动跟踪，不扩大五字段回复，也不推断采用或完成。

| 真实诊断轮次 | actor/helper/启动 | 新SQL | 已验证及剩余问题 |
| --- | ---: | ---: | --- |
| 首轮B/C默认及candidate | 18/5/1 | 12 | 默认一直静默；候选路径反复猜brand或把产品ID当品牌 |
| 修复触发后四路 | 24/13/1 | 17 | 默认交付具体PRAGMA并有实际成功执行；普通文本命令尚未接续，仍重复查结构、猜列或删范围条件 |
| 修复命令识别后，仅B-default | 7/3/1 | 6 | 成功PRAGMA触发后续解释，actor实际执行采样；helper仍错误质疑已完整结构，actor未统计最多便选首个品牌 |

三轮均为原7B actor/helper、同一公开前缀、新3请求/6调用helper预算与240秒任务期限；起点计入7次QUERY及已知一次ASK，不重放旧建议正文或恢复旧讨论状态，不能称为原v10精确续跑。candidate提案先讨论不执行，随后必须重新调用actor。最终只追加B-default单路验证，没有继续全量反复跑切片。21份源码分别冻结，原数据库哈希运行前后相同。

合计73次实际调用、253,456 token、35次只读SQL，启动123 token已包含；外部API费用为0，GPU未计价。最终相关回归为797项、32子测试通过。没有baseline、原生终局提交或评分；SQL成功及品牌答案文字不能证明原题正确。技术接续有真实证据，helper解释/actor语义决策及candidate收益仍未通过；没有新完整benchmark通过率。原始轨迹、各路答案、成本及解释范围见[本轮报告](../../egab-core-research-20261016/clbench-database-20261022/ordered-improvements-20261024/review.md)。

新 `freeze` 默认 `--assistance-mode brief`、protocol 11。宿主在主 Agent 正常生成动作前调用 `session.brief()`；数据库自动咨询还要求有新的相关正向证据，实际错误/空结果/重复尝试不能单独证明替代对象。自动咨询按实际对象及已有具体取证目标收窄历史和回读，保留M→Q依赖；未展示的历史不标为已讨论。静默返回 None，不添加 actor 消息；所有臂使用原 ACTOR_INSTRUCTIONS 和 QUERY/ANSWER 语法，没有 ASK_EGAB 提示扩展。`--entry-control` 可增加同样静默的无帮助控制臂。`--assistance-mode chat` 保留显式讨论，旧冻结缺少该字段时继续走原聊天路径。

内部检索采用结构化 RetrievalIntent：先分别清理 task/question 的原始说明，candidate/最近观察只取字段值，不索引展示 JSON 的键与转义字符；缺失字段/表错误必须匹配完整缺失标识符，不能只因 g1、count 等碎片或同表而选中。本题已知的相同属性和当前完整目录覆盖的历史子集在选择前排除，归入 relevance 省略。字符串 snapshot 调用保留原匹配语义。

内部 `prepare_turn` 将原题、主 Agent 问题、要求、预算、当前障碍、候选及进度索引统一呈现到 request。通用 session 不解读数据库诊断种类，也不再补写数据库提示或第二份原题；brief/chat 的 job 与请求历史都保留原始问题。Generic adapter 自行呈现原任务和公开 JSON。数据库优先识别候选矛盾、重复候选或最新实际错误/空结果/重复查询；实际 request 先呈现原题与主问题，再列已知障碍，要求推进原题的一个待决问题。最新失败不自动成为必须修复的查询；建议须给出使用已观察标识符的精确公开命令，说明结果能区分什么，或明确证据不足。被完整结构反驳的候选在 JSON 前直接标注应替换；gap 索引仅保留原因和来源，不重复问题与目标。历史主动提示须匹配原题或候选的完整表名，不能因 g1、count 或泛泛角色相近而触发。近期成功 QUERY 访问同名表，或原题匹配历史类别标签，均不足以单独触发咨询；相关结构和画像仍可用于明确缺口和显式 chat，也不证明总体或新旧 feed 对应。一次选择一个相关对象，新增来源必须属于该对象。

helper 先看当前回执，再看历史资料；当前 action/observation 与历史 Q 正文各展示一次，M 保留索引，progress 只含来源、属性种类、表/列、outcome 与重复关系。默认回读选项只含被省略或文本截断的来源；新截断 T 产生后同步更新，完整可见但 stale/不完整 schema 无需回读。原题条件、文本标签与数值标记的区分、来源 stage/status 和预算保留。输入整理不启动语义否决或替主 Agent 执行查询。brief/chat 共用推理路径、预算、截止时间及五字段交付；start/observe/close 不调用模型。

进度索引现在同时定位当前与非 stale 历史属性，历史定位保留 stage/status/semantically_verified，M/Q 不作为两份独立观察；截断和终局材料排除，历史 SQL 不计为本题执行，索引不复制结构列、SQL 或结果正文。缺列诊断仅报告观察到的缺列，不推断表角色选错。数据库 Adapter 单独保留 SQLite 与 QUERY（SELECT/PRAGMA/.tables）/ANSWER 环境能力，Generic 不接收这些领域规则。

回放共用正式 host 的配置、预算 context、advice 序列化及 actor_context；默认不传旧 candidate，显式 `--candidate-diagnostic` 才读取旧候选。每个切片仍是新建公开状态：QUERY 对重编码、actor 已用调用按 QUERY 数重建，helper 预算及截止时间全新，不恢复旧 ASK、建议、已讨论状态或消耗。B 每题清空经验，C 保留前题经验。本地 parity 测试核对相同新状态下的实际消息、max_tokens、timeout、调用和请求数，不证明旧 v10 会话的精确续跑。

2026-10-24 [参考建议采纳诊断](../../egab-core-research-20261016/clbench-database-20261022/reference-advice-adoption-20261024/review.md)固定 7B actor，在相同两个公开切片分别交付此前 7B message/sources 和人工参考。四组都通过实际回复工具、引用校验、五字段交付及 actor_context；成对 actor 输入除建议及所选证据外一致，正文和来源完整可见，18 份源码快照与 15 项现场检查通过。共 4 次实际 actor、9,817 token，启动另计 1 次/41 token；原建议重放及人工参考各自为 scripted Adapter，零实际 helper 推理，没有 SQL、评分或 baseline。

| 采纳诊断 | 原建议后的 actor 提案 | 参考建议后的 actor 提案 |
| --- | --- | --- |
| q10 candidate | 继续查询 items_g1 不存在的 brand | 精确提出 `PRAGMA table_info(attrs_g3)`，属于未执行的新观察，不证明找到品牌 |
| q29 after14 | 把 item_id/verified_status 错配到 fdbk_g3 | 改用结构支持的 g1 字段，却把画像改成聚合，假定 Office/active/true 编码和连接；`IN ('true', NULL)` 排除空标签 |

本轮只新增诊断材料，未把人工 SQL 或强制采纳规则加入运行时。q10 说明具体、有依据的建议可以改变该 actor 的下一动作；q29 表明结构正确的参考仍可能被改写为语义错误。其切片仅余一次 QUERY，参考画像本来不足以完成原题，建议又是可选，不能把偏离本身算作协议错误或独立归因于 actor 能力。人工正文与选源一起变化，也不构成自动 EGAB 性能、精确续跑或泛化证据；目前仍没有新 benchmark 成绩。

2026-10-24 [修复后 7B 真实诊断](../../egab-core-research-20261016/clbench-database-20261022/source-bound-advice-20261024/post-fix-7b/summary.json)仍使用完整公开输入、greedy、512 token、两步/20 秒；2 次 helper 共 11,647 token、请求 3.87 秒、worker 3.86 秒，另计一次 41 token 启动。q10 建议重查 O2 已完整显示的 items_g1 结构；q29 建议 `SELECT name, type FROM fdbk_g1 LIMIT 100`，两个字段都不在所引完整结构中，且本题 SELECT name 已失败。两项建议均未通过质量检查，没有 actor、SQL、评分或 baseline。

14B 已完成固定 revision 权重校验与[同输入诊断](../../egab-core-research-20261016/clbench-database-20261022/source-bound-advice-20261024/post-fix-14b/summary.json)：消息、工具和预算与 7B 一致，2 次 helper、11,545 token，另计一次 41 token 启动。q10 只泛称在 items_g1/g2 查 brand，q29 正确列出属性表结构后又要求泛查已知反馈表字段；两例都没有具体新观察，sources=[]，建议质量仍未通过。14B 补充精简视图保留全部证据和资格，只移除重复指令、索引及 caller metadata；2 次 helper、8,844 token，q10 转而查询 items_g2 不存在的 brand，q29 用数值 vrf 代替文本标签，仍无效且未并入运行时。

此前同消息“事实—未知—观察”与逐行证据两项试验合计 4 次 helper、24,602 token，也未通过并已撤回。全部原始输入、输出、人工判定、预算脚本中止及补跑记录见[进一步诊断](../../egab-core-research-20261016/clbench-database-20261022/source-bound-advice-20261024/review.md)。本轮共 10 次 helper、56,638 token，另计 4 次启动、164 token，没有 actor、SQL、评分或 baseline。截断、超时及交付改写均无实际证据；合法交付、扩大模型与精简视图均不能作为任务收益证明，目前没有新 benchmark 成绩。

2026-10-24 在 Adapter 输入归位和 brief/chat 原始问题历史统一后，完成[两例完整/精简证据对照](../../egab-core-research-20261016/clbench-database-20261022/adapter-view-evidence-load-20261024/run/summary.json)。仍用 Qwen2.5-7B、greedy、512 token、每咨询两步/20 秒，只运行 helper；共 4 次实际调用、17,411 token，请求累计 13.55 秒（含启动）、worker 生成 6.51 秒，没有 actor、SQL、评分、回读或 baseline。19 份实现/实验脚本哈希核对通过。每对的原题、实际问题、候选、诊断、预算、系统消息及工具一致，保留来源正文和资格不变；精简只筛选正文及相关定位索引，可引用登记相应收窄。

| 切片 | 完整组实际建议 | 精简组实际建议 |
| --- | --- | --- |
| q10 candidate | 承认缺 brand，却编造目录中没有的 items_g4，未给出精确命令 | 给出与可见 O1 完全相同的 sqlite_master 目录查询，未取得新信息 |
| q29 after14 | 为查 name 重检已完整可见的 fdbk_g1 结构，没有推进原题条件 | 将 fdbk_g1/g3 的 body/vrf 错配到 product_attributes_g3，并用数值 vrf 代替文本标签 |

输入字符分别从 16,926 降至 11,344、25,887 降至 14,741（减少 32.98%/43.06%），四次均合法交付，但建议质量均未通过人工检查。两组均不足以直接求出最终答案；人工选择同时改变相关性、负担和引用可见范围，不能把结果单独归因于长度，或当作自动检索及 benchmark 效果。首个完整组承担启动，不用请求耗时之比推断速度收益。详细输入、输出、成本及解释范围见[本轮报告](../../egab-core-research-20261016/clbench-database-20261022/adapter-view-evidence-load-20261024/run/review.md)。

2026-10-23 上一轮[原题决策回放](../../egab-core-research-20261016/clbench-database-20261022/brief-v11-task-decision-fragments-20261023/summary.json)仅调整咨询 framing：与上一轮对应回放的 public-inputs 逐字一致，调用配置、helper 系统提示、工具及证据正文不变。三个固定切片共 4 次新调用（helper 1、actor 3）、12,077 token，请求累计 10.59 秒（含启动）、worker 生成 3.00 秒。[独立 q10 候选诊断](../../egab-core-research-20261016/clbench-database-20261022/brief-v11-task-decision-candidate-20261023/summary.json)另用 2 次调用、7,441 token、请求 9.23 秒、生成 2.09 秒。两组各 18 份源码哈希与当时实现一致，均零回读、未执行 SQL、未评分或重跑 baseline。

| 切片 | 该轮实际建议与下一提案（均未执行） |
| --- | --- |
| q10，7 QUERY，默认无候选 | brief 仍静默；actor 仍重新按 items_g1.main_cat 统计，未推进 brand |
| q29，14 QUERY | helper 给出 `SELECT body FROM fdbk_g1 LIMIT 100`，actor 采用同一命令。但 helper 仍误称原题需要 name，并把已知存在且为 TEXT 的 body 当作待确认项；具体命令不等于有区分力的建议 |
| q29，15 QUERY | 零预算仍静默；actor 仍提议 ANSWER -2.0 |
| 独立 q10 候选诊断 | helper 正确指出缺 brand，不再推荐原错误查询，但只模糊建议查找含 brand 的表；actor 改为编造同一完整 schema 中也不存在的 main_brand |

该轮两次 helper 均在首次调用交付。q29 在提案层面出现具体化和采纳，仍错误理解任务要求；q10 仍未形成有效替代动作。修改没有通过建议质量检查，也没有新任务成功率。证据对齐、前后输出和成本见[该轮检查](../../egab-core-research-20261016/clbench-database-20261022/brief-v11-task-decision-fragments-20261023/review.md)。

此前的[正式配置公开切片回放](../../egab-core-research-20261016/clbench-database-20261022/brief-v11-prepared-fragments-20261023/summary.json)使用两步/20 秒、整题六调用/三咨询；三个固定切片共 4 次新调用（helper 1、actor 3）、14,322 token，请求累计 11.83 秒（含启动）、worker 生成 4.15 秒。[独立 q10 候选诊断](../../egab-core-research-20261016/clbench-database-20261022/brief-v11-prepared-candidate-20261023/summary.json)另用 2 次调用、6,159 token、请求 8.90 秒、生成 1.75 秒。两组各 18 份源码哈希与当时实现一致，均零回读、未执行 SQL、未评分或重跑 baseline。

| 切片 | 上一轮实际建议与下一提案（均未执行） |
| --- | --- |
| q10，7 QUERY，默认无候选 | 弱相关历史不再触发，零 helper；actor 提议重新统计 items_g1 的 main_cat，仍未推进 brand |
| q29，14 QUERY | helper 一次直接交付，但把 product_attributes_g3 的 name 缺列泛化成所有表缺 name，建议模糊检查 body。actor 仍用 vrf 替代文本标签、引用 items_g1 不存在的 item_id，遗漏舍入与空字符串排除，并猜测类别/状态编码 |
| q29，15 QUERY | 零预算保持静默，actor 仍提议 ANSWER -2.0 |
| 独立 q10 候选诊断 | helper 引用 O4 正确指出 brand 缺失，却又建议执行含 brand 的原查询；actor 继续 SELECT brand |

该轮消除了正文重复和冗余回读，建议质量仍未通过人工检查。q10 在输入已明示矛盾及修复目标时仍生成自相矛盾建议，q29 仍未把可见结构转成具体有效动作；合法交付不证明帮助。再早两轮采用三步/60 秒并传入旧 candidate，该轮的调用合同与输入已变化，成本差值不能归因于单一改动，也没有新原生成绩。完整检查见[该轮记录](../../egab-core-research-20261016/clbench-database-20261022/brief-v11-prepared-fragments-20261023/review.md)。

此前的[第二轮公开切片回放](../../egab-core-research-20261016/clbench-database-20261022/brief-v11-focus-fragments-20261023/summary.json)使用与首轮逐字相同的 public-inputs、模型、greedy 配置及三步/60 秒诊断预算；18 份源码哈希与当时实现一致。共 9 次新调用（helper 6、actor 3）、57,596 token，请求累计 16.12 秒（含启动）、worker 生成 8.86 秒。token 比首轮增加 52.41%；没有执行 SQL、跑分或重跑 baseline。

| 公开切片 | 第二轮建议与下一动作 |
| --- | --- |
| q10，7 次 QUERY 后 | 无关历史错误和目录子集不再入选，helper 引用 O4 正确指出缺少 brand；但仍回读已展示的 O7/O4，建议“identify or add”而无新观察方案。actor 仍在 items_g3 查询 brand |
| q29，14 次 QUERY 后 | helper 不再误说 g3 缺 body，也提及 active、文本标签、无正文和舍入条件；但回读可见的 Q28:O4/Q21:O5 后只复述目标，未提供字段与验证步骤。actor 仍以 vrf 分组，并使用 items_g1 完整 schema 中没有的 item_id/active，遗漏 office 过滤、ROUND 和空字符串排除 |
| q29，15 次 QUERY 后 | brief 返回 None、零 helper 调用，actor 仍猜测 ANSWER -2.0 |

这些结果说明错误来源选择和一处结构误述有所改善，不能视为建议有效。任务条件与关键类型已在实际 helper 输入中，未被压缩遗漏；剩余问题发生在把可见证据转成具体建议，以及主 Agent 使用建议生成动作的过程。两个有预算的切片均未形成可用的下一动作，成本反而增加。这里未执行 SQL 或取得新原生成功率，不能据此声称 benchmark 提升。

2026-10-23 [首轮局部真实回放](../../egab-core-research-20261016/clbench-database-20261022/brief-v11-fragments-20261023/summary.json)使用 Qwen2.5-7B，从 v10 的非终局公开回执重建此前经验，只检查三个固定切片的建议及下一动作。诊断每片最多 3 次 helper 调用、60 秒，与正式默认的两步、20 秒不同，不能当作正式配置跑分。共 7 次新调用（helper 4、actor 3）、37,791 token，请求累计 15.11 秒，worker 生成 7.58 秒；没有执行 SQL、重跑 baseline 或计算新分数。原始请求、新回复、引用、源码哈希及成本保留在该目录。

| 公开切片 | 结果与限制 |
| --- | --- |
| q10，7 次 QUERY 后 | 不再建议重做 COUNT，但仍要求确认已知缺失的 brand；所引历史错误不支持 brand 判断，actor 继续使用该缺失列 |
| q29，14 次 QUERY 后 | helper 仍遗漏 verified_status、active office 范围和 ROUND；声称 g3 无 body 与同次可见 schema 矛盾，actor 猜测提交 -2.0 |
| q29，15 次 QUERY 后 | brief 正确返回 None，零 helper 调用；actor 输入无额外消息，但仍猜测提交 -2.0 |

这些切片验证了入口、成本和预算行为，同时暴露建议质量仍有问题；不是完整 benchmark 或收益证明。此前完整 v10 四臂成绩继续保留。配置一致时用 `--baseline-from` 复用已有 baseline。

本轮会话、stdio、数据库、经验、独立 Agent 与文档相关回归为 **710 passed，32 subtests passed**；输入修复阶段为 686 项，前一轮为 685 项。新增覆盖独立 helper 的冻结校验、真实 brief 路由与费用，以及正式运行和回放的 baseline 复用。未重复历史完整 self-test：此前为 10/12，失败的 doc_links 与 repository_manifest 均涉及既有历史归档/证据缺失，不声称全仓检查通过。

## 历史 v10 入口控制对照

2026-10-23 按 codebase-design 顺序完成三项工程改动：普通 chat 只序列化五个公共字段并去重交付正文；经验检索准备收拢至领域 adapter，检索省略诊断独立存入 report/event，不占 snapshot 字符预算；新增 entry_control 空帮助对照臂。主 Agent 的接入 interface 不增加检索、投影或诊断配置。

当时 `freeze --entry-control` 生成 protocol 10 四臂计划，默认为 protocol 9 三臂（现在可通过 `--assistance-mode chat` 选择）。entry_control 与 B/C 使用字节相同的 ACTOR_INSTRUCTIONS + CHAT_ACTIONS；ASK_EGAB 消耗一次 actor 调用、零次原生 QUERY，回复固定为五字段 no_information 且 sources / delivered_evidence 为空。它不创建 EGAB/session，不使用 helper、资料工具、经验、guard、语义辅助或 consolidation。

analyze 保留 C-vs-A/B，并增加 control_vs_baseline、B_vs_control、C_vs_control 的逐题结果、原生分数和完整调用/token/生成耗时差值。前者区分求助入口及空帮助路径的整体影响，后两者比较真实协作相对空帮助的效果。独立 `pilot-v10` 已完成四臂真实测试与公开元数据复算；以下 v9b 和更早冻结、成绩保持原样。

本轮[定向回归](../../egab-core-research-20261016/clbench-database-20261022/v10-regression.log)为 627 项测试及 32 个子测试通过，覆盖交付、caller、领域 adapter、经验检索和入口控制。[全仓执行](../../egab-core-research-20261016/clbench-database-20261022/v10-full-regression.log)为 2392 项通过、24 项失败、33 项跳过及 93 个子测试通过；其中 23 项与历史 v7 失败名单一致，涉及历史文件/链接、ensurepip 和旧 Yelp 隔离检查。额外的 README 研究结论文本断言已修复，[文档定向复验](../../egab-core-research-20261016/clbench-database-20261022/v10-doc-regression.log)为 8 项通过。修复后未再次运行全仓，不声称全仓全绿。

## 历史完整真实结果：v10 四臂

本次使用提交 `20a16d3` 的[独立冻结](../../egab-core-research-20261016/clbench-database-20261022/pilot-v10/plan.json)，Qwen2.5-7B、原生 seed 42、run_index=0，每臂完整 40 题。模型、数据、上游、actor 提示、题序和预算等固定输入与 v9b 一致。正式运行前[原生合成预检](../../egab-core-research-20261016/clbench-database-20261022/preflight/v10-explicit-chat-check/summary.json)通过四臂 160 题；合成成绩只验证执行合同。

| v10 真实实验 | A：baseline | B：EGAB 无经验 | C：EGAB 保留经验 | D：空帮助 |
| --- | ---: | ---: | ---: | ---: |
| 正确数 | 4/40 | 4/40 | 3/40 | 4/40 |
| 原生平均 reward | 0.046665 | 0.0416675 | 0.0416675 | 0.0416675 |
| QUERY | 406 | 483 | 477 | 483 |
| actor / helper 调用 | 457 / 0 | 527 / 9 | 519 / 8 | 526 / 0 |
| 总 token | 534,200 | 797,211 | 806,979 | 754,769 |
| 模型生成秒 | 220.63 | 257.78 | 255.35 | 245.98 |

[完整比较](../../egab-core-research-20261016/clbench-database-20261022/v10-comparison.md)及[机器复算](../../egab-core-research-20261016/clbench-database-20261022/v10-comparison.json)核对 160 题完整、四臂同序、原生 reward/成功数、逐题及逐臂费用。D 相对 A 救回一题、丢失一题，正确数持平、reward 降低，token 增加 41.29%。B 与 D 逐题成功和 reward 相同，token 多 5.62%；C 比 D 少答对一题、reward 相同，token 多 6.92%。正确数与 reward 同时报告：原生成功题若用满 15 次查询，其 reward 仍为零，因此正确数差异不一定改变 reward。

B/C 分别 7/7、6/6 次咨询形成合法新交付，没有交付超限、helper 协议错误或回复工具拒绝；actor 动作校验错误分别 4/3 次。C 主动引用 15 个唯一历史来源，产生 18 次历史引用和 23 次依赖正文交付事件，说明资料已实际交付，但不证明语义正确或被采用。C 六次检索累计 258 次候选事实曝光，选中 38 次、省略 220 次；省略原因为字符预算 196、stale_limit 20、relevance 4，这些是事件次数，不是唯一事实数。D 的六次求助均为 no_information，helper、检索和经验为零。接口改善与任务净收益仍须分开，本轮没有超过 baseline 或空帮助对照。

后续迭代用 `freeze --baseline-from <已有 campaign>` 复用匹配 baseline，只重新运行 EGAB 和新增对照；来源及历史成本单独标记。复用功能是在本轮冻结之后加入，未改写 `pilot-v10`；[真实 v9b 结果兼容核对](../../egab-core-research-20261016/clbench-database-20261022/v10-baseline-reuse-validation.json)没有发起推理。[合并回归](../../egab-core-research-20261016/clbench-database-20261022/v10-baseline-reuse-regression.log)为 669 项及 32 个子测试通过，随后补测旧计划兼容与合同修订拒绝，复用专项共 35 项通过。新调用账本不导入旧 baseline 调用。该开发 40 题已反复使用，不作 heldout、显著性或泛化结论。

## v9 简化回复与历史验证

2026-10-23 新数据库 freeze 使用 `protocol_revision=9`。普通 chat 的 helper 回复只需 `message/sources`，提示、schema和带完整工具外层的修复示例来自同一份合同；提问和不确定性直接写入正文，不再要求 kind/progress/request 表单。chat 直接进入会话内核，旧 ask 的严格握手保留在独立兼容 adapter；两者共享任务预算、截止时间和证据登记。ALFWorld 对应接入在 2026-10-26 升级为 `collaboration_interface_revision=4`（说明在续写点前，恢复有界自动 check-in）；revision 3 的冻结产物保持不变。

成功资料工具结果登记为稳定 T 来源，区别于历史 M/Q 和本题环境 O 回执。长 T 来源只将模型实际可见的节选用于引用与交付，原公开来源可显式回读；不把资料工具结果标为历史经验。B/C 继续只由主 Agent 显式 ASK_EGAB，主 Agent 自行执行 QUERY/ANSWER，A 基础提示及原生评分不变，所有额外调用完整计费。

v9b 冻结前的[定向回归](../../egab-core-research-20261016/clbench-database-20261022/v9b-regression.log)为594项测试及32个子测试通过；Python3.10[干净安装25/25](../../egab-core-research-20261016/clbench-database-20261022/v9b-wheel-install.json)、[wheel构建152项必需文件](../../egab-core-research-20261016/clbench-database-20261022/v9b-wheel-build.json)通过，[18项冻结源码hash](../../egab-core-research-20261016/clbench-database-20261022/v9b-source-match.json)与当时工作树一致。这些历史检查不代表本轮工作树验证。真实模型的[公开合成预检 r5](../../egab-core-research-20261016/clbench-database-20261022/preflight/v9-reply-contract-r5/summary.json)早于末次长T投影修复，为9/9合法交付且含预期引用，两个预期资料工具仅一个实际执行，计算场景未执行 calculate。它不证明末次修复后的真实模型行为、语义正确或任务收益。

`pilot-v9` 只完成冻结及合成预检，发现长T来源问题后停止在真实推理之前。修复后的全新 `pilot-v9b` 先通过[冻结源码原生120题合成预检](../../egab-core-research-20261016/clbench-database-20261022/preflight/v9b-explicit-chat-check/summary.json)，再从头完成真实三臂120题，不拼接旧A或部分轨迹。[可比性记录](../../egab-core-research-20261016/clbench-database-20261022/v9b-comparability.json)确认与v8b的非hash计划差异仅为campaign、protocol_revision和context_delivery，上游、模型、预算及actor提示等保持相同。历史v8b冻结和以下结果保持原样。

## 历史完整真实结果：v9b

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
| B：EGAB 无跨题经验 | `egab_no_experience` | 每题保留 live 协作会话，最多咨询 6 次；题末 host 提取结构化知识，下一题前丢弃 |
| C：EGAB 保留跨题经验 | `egab_experience` | 与 B 使用相同协作和 host 提取流程，保留本 run 已完成题目的结构化知识 |

每个 `run_index`、每个实验臂都单独运行完整原生 task：共 40 题，迁移前 20 题、迁移后 20 题。保留 task 生命周期及原生迁移通知，每题只重置 actor 对话和当题协作会话；不调用 `reset_baseline_instance`，也不通过切分单题 task 构造 B。经验库在每个 run、每个实验臂开始时新建。

task seed 固定为 **42**；`run_index` 控制原生题目顺序，不代表另一个 seed。同一个 `run_index` 的 A/B/C 按相同题目顺序配对。保留原生 **15 次 QUERY 预算**、QUERY/ANSWER 接口、观察和奖励评分；提交的 ANSWER 结束当前题。

## 协作与固定 baseline

B/C 使用同样的题内会话：实际 SQL 的非终止回执通过 `observe` 被动记录，v11 在正常 actor 生成前拉取 `brief`；无新信息或查询/actor 预算为零时跳过。每题最多 6 次实际咨询，每次最多 2 个决策步骤，整题最多 6 次 helper 模型调用；修复会消耗总调用预算，失败调用也计费。没有固定开题咨询、答案检查或额外 actor 重议。题末关闭会话，下一题重新建立。

EGAB 登记历史 `M1`、`Q0:O1` 等来源，使用 `historical_experience` 标签；本题 `O1` 等回执只由当前会话的 `observe` 产生。回复校验拒绝未知或被省略的引用，最多允许 8 个 ID。历史证据的 `stage`、`status`、`semantically_verified` 及结构化属性保留；actor 收到五字段建议与选中证据正文。历史知识和 stale 提示不能证明本题已完成，失败 SQL 只支持针对该次尝试的负面结论。

v11 所有臂共享与 v2 字节一致的原始 actor 提示；A 不接入建议，B/C 的查询 guard 默认关闭。`--query-guard-arms` 是独立可选实验，按同阶段公开回执拦截已知失败提案，不代替 actor 执行 SQL；启用后必须按包含 guard 的共同干预解释结果。B/C 的默认差异只在 C 跨题保留结构化经验。

历史 `M` 索引属性和 `Q` 来源，结构化证据按 `Q` 去重。actor 仅接收本轮实际引用及依赖正文，默认 brief/chat 不使用固定证据槽。原始 helper 回复、经验快照、检索诊断和执行回执留在 host 归档中。

## 知识与信息边界

C 保留 host 可从公开回执判定的 schema、值格式、受限类别画像、明确声明的 PK/FK、负面约束及受限公开探查。探查只接受单表无过滤、至多10行的多列直接采样，整表总行数与至少两个字段的非空计数，以及同一对字段双向缺失计数和比值范围诊断；其余聚合与带任务过滤的查询不进入经验。不依据名字、数值量级或一次空查询猜测整表类别映射、单位、时间戳 epoch 或未声明的表间关系。

题末直接执行确定性的 typed extraction，默认 **0 次模型 consolidation**；B/C 相同提取，只有 C 跨题保留。只有上述公开探查在历史 Q 来源中保留原样动作及回执，供下一题 `read_public_evidence` 和既有字段决策复用；普通 AVG、median、单列结果、任务过滤 COUNT、完整 solution SQL 和终局反馈仍排除，QUERY 超预算终止也排除。探查 claim 只说明观察范围，不认证业务映射或单位。事实仍带来源及 `semantically_verified: false`，继续受 snapshot 字符预算与迁移 stage 失效约束。

经验库最多 48 条 live facts，整个序列化 snapshot 最多 8,000 字符。收到原生公开迁移通知后，旧阶段事实标为 stale，相关旧知识可作为核查提示；新阶段必须重新验证。检索和 schema 解析有覆盖范围，无法容纳或无法识别的知识会省略。

actor 和 helper 共用离线本地 `Qwen/Qwen2.5-7B-Instruct`，贪心解码，不更新模型参数。worker 容器禁网，只挂载只读模型、运行环境及 worker 脚本，不挂载 benchmark 题文件、数据库或评分器。模型接收当前公开 prompt、当题执行回执和按臂提供的协作信息；未来题目、私有参考 SQL 和评分器字段留在 evaluator 侧。

## 预算与超时

| 项目 | 当前默认值 |
| --- | --- |
| actor 每题调用上限 / 每次输出 | 24 次 / 512 token |
| helper 每题咨询 / 每次修复步骤 / 每题模型调用 | 最多 6 次 / 2 步 / 6 次 |
| helper 单次咨询时限 / 每次输出 | 20 秒 / 512 token |
| 题后模型 consolidation | 0 次，使用 host typed extraction |
| 原生单次响应时限 | 60 秒，宿主预留 2 秒 |
| 生成动作的单题墙钟预算 | 240 秒 |
| worker 上下文容量 / actor 历史字符预算 | 24,576 token / 48,000 字符 |

每个原生响应窗口在初始或后续咨询前建立，helper 与 actor 共用该窗口及 240 秒题级 deadline；helper 自身还受 20 秒咨询限制。宿主在生成返回后复查 deadline，迟到输出即使是有效 JSON 或因 EOS 正常结束，也不会执行；改用带 `latency_timeout: true` 的响应进入原生零分路径。上游 runner 的 timeout hook 尚未接线，不能据此声称 runner 会在 60/240 秒精确中断进程。题末 host 提取和归档不再调用模型。

actor 上下文按完整动作及连续多条反馈分组保留近期交换。单条超宽观察使用明确标记的 head/tail 摘录，host 原始回执不变；最小交换连同目标与题首建议仍超限时，以 `actor_context_limit` 进入原生零分路径，不生成 SQL。上下文或请求超时同样走宿主限制路径。传输或 worker 错误不自动重试；无效动作在 actor 预算内要求重写。调用、错误、token 和耗时均归档，外部模型 API 费用为零，GPU 硬件费用未估算。

## 冻结、运行与分析

上游固定 commit 为 `5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26`，数据库 dataset revision 为 `a0cc57eeb9a54f01c0490a1b46cb705b4e05aa19`。冻结时核对数据库 manifest，并记录源文件、上游文件、本地模型和资产的哈希；正式运行前重新校验。

开发迭代复用已有且配置一致的 baseline，不必每轮重跑。冻结时传入 `--baseline-from`，将该 campaign 已完成的 baseline 结果及来源计划固定在新目录的 `baseline/` 中；历史 campaign 保持不变。模型及 worker、数据与上游、任务与 seed、actor 提示、解码和预算必须匹配，每个请求的 run_index 都须有完整 40 题 baseline。只改 helper、经验或增加入口控制臂可继续复用；baseline 执行行为改变时须更新 `baseline_contract_revision` 并重跑。

在仓库根目录运行，先填入实际绝对路径；`--out` 必须尚不存在。`--run-indices` 默认 `0`，也可显式列出多个不重复的非负整数。首次建立 baseline 时省略 `--baseline-from`；已有结果后的常用四臂开发命令如下：

```bash
database_campaign=/absolute/path/to/new-campaign
database_model=/absolute/path/to/Qwen2.5-7B-Instruct
database_upstream=/absolute/path/to/continual-learning-bench
database_assets=/absolute/path/to/database-assets
database_baseline=/absolute/path/to/completed-baseline-campaign
python3 egab.py benchmark-database freeze \
  --upstream "$database_upstream" \
  --assets "$database_assets" \
  --model-path "$database_model" \
  --out "$database_campaign" \
  --run-indices 0 \
  --entry-control \
  --baseline-from "$database_baseline"
```

只回归保留经验的 C 臂时，将上面的冻结命令替换为以下命令。`--arms egab_experience` 冻结一次从空经验开始的 40 题顺序运行；`--baseline-from` 继续固定历史 baseline 作为比较行，新增模型推理仅为 C。下面显式使用 12 次 helper 请求/调用、每次咨询 40 秒，与默认 6 次请求/调用、20 秒不同；Actor 仍为 15 QUERY、24 次调用、单次响应 60 秒、整题 240 秒。

```bash
database_helper=/absolute/path/to/Qwen2.5-32B-Instruct
python3 egab.py benchmark-database freeze \
  --upstream "$database_upstream" \
  --assets "$database_assets" \
  --model-path "$database_model" \
  --out "$database_campaign" \
  --run-indices 0 \
  --arms egab_experience \
  --baseline-from "$database_baseline" \
  --helper-model-path "$database_helper" \
  --helper-model-name Qwen/Qwen2.5-32B-Instruct \
  --helper-model-revision 5ede1c97bbab6ce5cda5812749b4c0bdf79b18dd \
  --helper-calls-per-question 12 \
  --helper-requests-per-question 12 \
  --helper-timeout-seconds 40 \
  --query-guard-arms egab_experience \
  --semantic-assistance \
  --reserve-answer-check-requests 1 \
  --reserve-answer-check-calls 2 \
  --max-answer-repairs 2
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

需要仅替换 EGAB 模型时，在 `freeze` 同时指定 `--helper-model-path <本地权重目录>` 和 `--helper-model-name <模型名称>`；可用 `--helper-model-revision` 记录上游版本，`--helper-context-tokens` 单独设置上下文上限，缺省 24,576。计划在 `helper_model` 中冻结这些配置及权重哈希，运行前一起校验。主 Agent 继续使用原 `--model-path/--model-name`，配置匹配的 `--baseline-from` 仍可复用；未指定 helper 时沿用单 worker 路径。

独立 helper 复用相同离线 worker，只有 helper、旧 consolidation 及 helper 协议预检调用走第二模型。两个 worker 的实际请求分别保留在 `actor-calls.jsonl`、`helper-calls.jsonl`，统一 `calls.jsonl` 保留全局调用编号、实际模型、角色、错误、token 和耗时，咨询及题级成本使用这个统一账本。start/observe/close 和公开回复不增加模型调用或字段。

`run` 先做不含 benchmark 题目的模型协议预检，配置独立 helper 时也单独预检并记费，再依次运行各 run 的新实验臂。已冻结复用的 baseline 直接导入结果，不创建会话或发起 baseline 模型调用，也不复制旧题级记录或旧 calls 账本；原题级记录仍在来源 campaign。新运行的每臂必须产生 40 个原生 outcome 和 40 份题级记录。当前没有续跑选项，已有 `run/` 不会被覆盖。完整运行结束自动写出 `run/analysis.json`；也可重算并向 stdout 输出分析：

```bash
python3 egab.py benchmark-database analyze \
  --campaign "$database_campaign"
```

`run --arms egab_experience` 还可只执行已有冻结计划中的这个臂，选择会写入 `run/launch.json`。不传 `--arms` 时沿用整个冻结计划。Actor/helper worker 在循环开始前各创建一次，40 题共享已加载权重，结束后统一关闭；Actor 上下文仍逐题清空，只有 C 的公开经验跨题保留。无需反复启动单题 runner。

`analyze` 默认按 launch 中实际执行的臂分析，也接受 `--arms` 指定冻结计划的子集；只计算已选臂之间及可用历史 baseline 的比较。C-only 没有 B 行时，不要求 B 的结果文件，也不生成 C–B 差值。未指定新选项的旧计划保留原三/四臂行为。

冻结计划为 `plan.json`，源快照为 `source/`、`upstream/`。`run/` 下保留 `launch.json`、`model-preflight.json`、`calls.jsonl`、`worker.log`，以及每题 `<arm>--run-<index>--q-<number>.json` 和每臂 `<arm>--run-<index>--result.json`。题级记录包括实际回执、经验快照、协作事件、host 提取结果、限制和成本。协议版本以计划字段和源码 hash 为准；当前 JSON 结构标识仍为 `egab.clbench.database.v2`，不等于计划中的协议修订号。

campaign、数据库、模型和本机预检证据存放在仓库外，不随 Git 仓库、wheel 或发布包带出。下文相对链接仅在保留相邻研究目录的本机工作区有效；复现者需自行准备授权资产和运行环境，发布前另行分发所需实验归档。

分析报告原生 score、累计 reward、正确数、查询数、迁移前后平均 reward，以及 C 相对 A、B 的逐题配对差值。复用行的 `provenance.execution` 为 `reused`，记录来源路径与哈希，原 baseline 的成本仍可用于比较；`cost_accounting` 将历史成本与本轮新调用、token 分开，后者不包含协议预检。`calls.jsonl` 仅记录本轮实际调用。B/C 的实际输入 token 可以不同，按实报告。单个序列属于开发 pilot，不支持独立显著性结论，也不证明论文原始 stateful 收益已经复现。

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
