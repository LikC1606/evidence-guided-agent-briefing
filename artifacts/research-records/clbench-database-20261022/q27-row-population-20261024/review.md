# q27 属性行总体调查与原生验证

2026-10-24。最终 [attempt-07](attempt-07/run/summary.json) 原生通过：5 QUERY、6 actor、3 helper，success=true、reward=0.6667。公开查询实际取得两张属性表的完整行数 202543、182566，再通过 SQL 相除得到 1.109423441385581，actor 提交 1.11。没有增加模型或环境预算，也没有重跑 baseline。

这是固定开发题的恢复，不是新的完整 benchmark 或独立确认集。完整 v11 的 baseline/B/C=4/2/1 题不变；不能把本轮两题与旧 40 题拼接。

## 失败原因与实现

上一批 q27 已正确识别为 attribute_rows，但三次 helper 都没有利用已可见的目录和旧属性结构推进属性总体。属性调查原来只服务 brand 任务。新目标的首次版本仍过宽，把所有候选永久视为未观察总体；即使出现过滤计数 0，后续目标仍相同。attempt-00 因而把零计数泛化为旧 feed 不含乐器，并重复已有查询。

后续修复均放在数据库 Adapter 的 database_assistance.py。相对上一批最终版，20 份冻结源码只有这份变化，见 [production-fix.patch](production-fix.patch)。未改变检索排序、通用 session、回复合同、actor 或原生评分。

- 只有被计数名词短语中的 attribute 才触发属性行目标；条件中的“产品没有属性”不会被改写成统计属性行。
- 属性候选既可来自目录，也可直接来自已观察结构。完整且非 stale 的结构复用，不要求再查目录。
- 本题成功 QUERY 的记录观察、过滤计数和整表 COUNT(*) 保留来源定位；输出别名不再让观察丢失。过滤计数即使为零，也只描述其 WHERE 范围。
- 候选按公开题目与表名的词汇相关性定位。比较 current/older feed 时，旧版命名标记和共同名称词项只用于排列调查候选，不认证类别或 feed 身份。
- 目标随实际观察推进：未知结构、代表记录、候选行数、比较计算。已测行数复用，不能将任意其他属性表充作旧 feed；识别类别的属性记录也不等于 feed 的全部属性行。
- 保留重复查询和候选矛盾的具体诊断；已有新属性调查目标时，不再追加相互竞争的“继续原目标”指令。
- 恢复原题公开的数据库描述。此前三个真实 helper 输入都没有“各数据集有自己的一组表”的背景；现在该描述单独出现一次，开题旧查询计数与动作说明仍从词法清单排除，避免把背景中的三个类别全当本题要求。
- 建议以现有解析器支持的 Suggested query 开头，要求具体命令和简短信息目的。缺少第二个操作数时，目标同时要求在 SQL 中完成比较及取整；没有把具体 SQL 或参考数值写进实现。

这些是内部调查实现。start/observe/brief/chat/close 和五字段交付不变；observe 不调用模型，所有建议仍由 actor 自主执行，actor 独占 SQL 和最终提交。

## 全部尝试

每轮源码、原始调用及原生结果独立保留。[run-audit.json](run-audit.json) 从 calls.jsonl 和非终局 QUERY 重新计算成本与结果；每个目录的 public-review.json 保存安全公开轨迹及实际 helper 输出。

| 尝试 | 主要观察 | 原生 success / reward | QUERY | actor / helper / 启动 | token |
| --- | --- | --- | ---: | ---: | ---: |
| attempt-00 | 初版总体目标不随结果更新；限定计数为零被泛化，重复错误查询 | false / 0 | 12 | 13 / 3 / 2 | 49,764 |
| attempt-01 | 已抽样属性记录，但任意先选 attrs_g1，随后编造 main_cat 属性键 | false / 0 | 15 | 16 / 3 / 2 | 50,224 |
| attempt-02 | 已选正确候选，但仅统计 Best Sellers Rank 中带类别的子集 | true / 0.6667 | 5 | 6 / 3 / 2 | 32,472 |
| attempt-03 | 恢复公开背景并区分属性键范围后，actor 未执行抽样，转向不存在的 category 列并重复 | false / 0 | 15 | 16 / 3 / 2 | 65,730 |
| attempt-04 | 简短命令建议引出当前整表计数，但把 attrs_g1 当旧导出 | false / 0 | 3 | 4 / 3 / 2 | 23,872 |
| attempt-05 | 两张目标候选的完整行数均取得；actor 心算提交 1.10，原生容差接受 | true / 0.7333 | 4 | 5 / 3 / 2 | 27,541 |
| attempt-06 | 附加 SQL 计算要求仍未被 helper 执行，仍提交 1.10 | true / 0.7333 | 4 | 5 / 3 / 2 | 27,398 |
| attempt-07 | 将比较计算作为主要信息目标；actor 取得完整计数，追加 SQL 除法，提交 1.11 | true / 0.6667 | 5 | 6 / 3 / 2 | 31,843 |
| q08-final-06 | q8 保持原生通过，零 helper，未改变既有正确行动 | true / 0.3333 | 10 | 11 / 0 / 2 | 21,051 |

没有将 attempt-02 的子集比值称为全部属性行计数，也没有将 attempt-05/06 的容差通过称为正确取整。最终没有选择更高的 0.7333 reward，而保留额外执行除法、正确提交 1.11 的 attempt-07。

合计 **124 次模型调用**：82 actor、24 helper、18 启动，**329,895 token、73 QUERY**。新增 baseline 调用 0，外部模型 API 费用 0，GPU 未计价。q08-final/prepared 只有未执行的旧准备快照，成本为零，不计作原生运行。

最终 q27 的 31,843 token 包含两次启动；与本轮 q8 实测合计 24 次调用、52,894 token、15 QUERY。所有失败与中间容差通过均计入开发总成本，不用最终两题成本替代开发成本。

## 最终公开轨迹

| 位置 | 实际 actor 行为 | 可支持的结论 |
| --- | --- | --- |
| O1 | PRAGMA table_info(products) 空 | 此次结构查询没有结果，不能据此说属性数据不存在 |
| O2 | SELECT * FROM product_attributes_g3 LIMIT 10 | 观察同一产品的多个属性键，含乐器排名记录；是代表性类别线索，不能证明所有行的类别 |
| O3 | COUNT(*) AS current_feed_count FROM product_attributes_g3 | 该候选表实际有 202543 行，未过滤到某种属性键或产品类别 |
| O4 | COUNT(*) AS legacy_feed_count FROM attrs_g3_legacy | 另一候选表实际有 182566 行 |
| O5 | SELECT CAST(202543 AS REAL) / 182566 AS ratio | 有两个公开操作数支持的实数比值为 1.109423441385581 |
| 提交 | ANSWER 1.11 | 与公开操作数和两位小数要求一致；原生 success=true、reward=0.6667 |

helper 三次咨询发生在 1、2、3 个 QUERY 后。第一条建议为 SELECT * LIMIT 0，并错误声称会显示类型；actor 实际选择 LIMIT 10，因此得到真实记录。第二条仍给出三个 SQL 语句且声称已取整，实际建议没有 ROUND；actor 分开执行两个计数并追加除法。第三条只给旧表计数，没有单条完成比较。

因此本轮验证的是整个协作路径取得正确公开结果，**不是 helper 建议质量全部修复**。多语句建议与错误能力描述仍是明确限制；没有强制主 Agent 采用建议，也没有让 EGAB 代执行。旧 feed 的角色主要依赖公开名称线索和相同结构，尚未通过旧 feed 记录或独立元数据全面确认。单题原生通过不能认证这些业务解释或一般化收益。

## q8 与验证范围

q8 原生运行使用 attempt-06 源码，10 QUERY、11 actor、0 helper，reward=0.3333。后续 attempt-07 只改变属性行比较目标；使用最终工作树逐个重建该原生运行的 11 个真实公开前缀，brief 全部静默，零模型和 SQL。公开 QUERY action/observation、actor 的 messages/text 与上一批最终 q8 逐条相同，见 [q08-final-source-prefix-check.json](q08-final-source-prefix-check.json)。这是行为保持检查，不是为最终源码增加一次新的 q8 原生成绩。

最终协作、stdio、数据库、经验、独立 agent 及文档相关回归为 **836 passed、32 subtests passed**。测试覆盖修饰语误触发、无目录的已知结构、计数别名、零计数范围、重复诊断、调查推进、比较对象和操作数复用、公开背景保留及清单隔离。恢复公开背景时三个旧测试还要求背景消失；已将其更新为“描述一次可见、背景类别不进入本题数据集要求”，保留其余历史与来源断言。见 [source-and-regression.json](source-and-regression.json)。

最终 q27 的 20 份冻结源码与当前生产文件一致；所有 q27 修订的 public-inputs 字节一致。两个原始数据库运行后哈希仍与冻结值一致。q27 显式恢复 post_migration 和原生漂移库，q8 为 pre_migration。

全部运行固定原 Qwen2.5-7B actor、获准的 Qwen2.5-14B helper、greedy、512 输出 token、15 QUERY、24 actor calls、3 helper requests/6 calls、每请求两步/20 秒、240 秒题目期限。每题从零开始，只从完整 v11 C 的前序非终局公开 QUERY 重建经验；不复用旧建议、旧答案或终局反馈。

参考答案、参考 SQL 和私有题目映射没有进入本轮分析。只有原生 success/reward 从安全摘要导出；public_episode 在读取正文前排除终局回执。源码冻结、原生资产路径、双模型隔离及评分逻辑沿用已核对的 runner。没有新增全量 40 题结果，也没有单项因果或整体经验净收益证据。
