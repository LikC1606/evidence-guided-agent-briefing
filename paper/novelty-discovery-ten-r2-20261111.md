# EGAB：第二轮十代理创新筛选

2026-11-11；起点`56a1520`。承接[首轮十方向](novelty-discovery-ten-20261111.md)，另启动十个独立代理，最多三个子代理同时工作；十份报告均已完成。

本轮最值得先验证的是**记忆写入对旧查询的检索竞争（B07）**：已有真实更新序列和可精确重放的输入，下一步能直接检验是否造成任务损害。**SQL执行恢复与目标测量脱节（B10）**作为中低优先级实证问题保留。另有一项明确的归因修正：部分冷却案例中的最早加热来自宿主改写放置提案，不能直接作为模型遗忘目标的证据。

这三项都不构成已验证的新算法。本轮没有新任务收益，也没有实验模型评测、训练或生产数据库执行。文献和CPU筛查支持继续投入的先后顺序；创新主张仍须通过直接近邻及强简单对照。

## 十个方向的决定

E表示实际读到的正文、代码或运行记录，I表示据此推断，?表示尚未验证。取回全文不等于全文精读；改进已有方法可以有价值，但标准控制、字段命名或组件组合本身不足以立贡献。

| 方向 | 最近方法或实际检查 | 最后决定 |
| --- | --- | --- |
| [B01 负面搜索经验](../artifacts/novelty-ten-r2-20261111/b01-negative-evidence/report.md) | CaRT/RIVO已有停止、验证与改路；自然pencil案例未穷尽搜索，也未明确声称不存在 | 淘汰宽算法；低优先级等待真实假阴性 |
| [B02 异步协作](../artifacts/novelty-ten-r2-20261111/b02-asynchronous/report.md) | AsyncThink、HANDRAISER、Speculative Interaction Agents、AsyncLM覆盖主线；216份本地回执无helper在途actor观察 | 淘汰泛异步/取消；晚到建议残余价值缺数据 |
| [B03 目标恢复](../artifacts/novelty-ten-r2-20261111/b03-goal-drift/report.md) | GoalAct/Plan-and-Act/MiRA/ReSum已有目标与计划更新；710/710原题可见，7次放置被执行为加热 | 保留具体归因修正；不立新恢复算法 |
| [B04 同信息能力互补](../artifacts/novelty-ten-r2-20261111/b04-complementarity/report.md) | SCoRe/MAPoRL/ComplementaryRL覆盖纠错训练；12条公开run缺完整helper批评文本 | 低优先级固定actor、同实际成本的实证问题 |
| [B05 经验选择偏差](../artifacts/novelty-ten-r2-20261111/b05-selection-bias/report.md) | EGAB通用bank并不只收成功；Skill-Pro/ReasoningBank/BEAM已有相关机制，现日志无在线记忆闭环 | 淘汰当前算法；后续采集覆盖收缩仅假说 |
| [B06 弱验证](../artifacts/novelty-ten-r2-20261111/b06-weak-verifiers/report.md) | MRSQLGen/SQLens已有变形验证、相关信号与健康控制；零有效检查接口边界可重现 | 淘汰宽方法；验证错误归属只条件保留 |
| [B07 写入的跨查询影响](../artifacts/novelty-ten-r2-20261111/b07-bank-interference/report.md) | OAS明确限制repeated updates保证；真实40题更新引起旧查询暴露变化，39/39原快照精确复原 | 本轮优先做因果资格检验，仍为NEEDS_EVIDENCE |
| [B08 内化与检索](../artifacts/novelty-ten-r2-20261111/b08-internalization/report.md) | ComplementaryRL已有自蒸馏collapse，MDSKILL已有稳定gate；等质训练/服务/撤回成本缺失 | 淘汰泛蒸馏；撤回后恢复与连带遗忘低优先级保留 |
| [B09 协作贡献归因](../artifacts/novelty-ten-r2-20261111/b09-credit/report.md) | C3 v4已有同前缀消息替换与自由下游重跑；CAR已有区间及交互归因 | 拒绝当前方向；建议被采用不等于有因果贡献 |
| [B10 SQL测量失真](../artifacts/novelty-ten-r2-20261111/b10-database-discovery/report.md) | SQLens/MRSQLGen/EquiTrace/SWE-SQL直接约束宽主张；q36有真实结构缺陷和后续分母污染 | 中低优先级实证问题；先过普通绑定/比例检查 |

完整[十份报告、来源定位与机器汇总](../artifacts/novelty-ten-r2-20261111/README.md)保留每项机制、预测、最小实验和停止规则。各项没有因检索未命中便宣称首次，也没有把论文future work误记为已实现算法。

## 可以据实保留的三项结果

**1. 记忆内容未删除，也可能不再被旧查询看到。** B07读取同一数据库开发冻结的40题公开任务、bank及检索事件，使用该冻结的typed-property检索器；不是BM25实验。对q1–q39复原首次预动作检索，39/39快照逐对象一致。

排除跨stage边界后，29次自然更新形成269个旧query/update配对；65对的选中事实ID集合改变，58对丢失至少一条内容未变且仍标`current`的旧事实，容量退休导致的丢失为0。变化配对新增事实有公开属性支持，但`semantically_verified=false`；没有证明它们在任务语义上全部正确。

这些是相关配对，不能当269个独立样本。旧事实可能冗余，新事实可能更好；其中一个落选例是价格问题丢失review schema，可能完全无害。尚未运行actor续跑，也未确认旧任务退化。价值在于得到可验证的数据入口，而非已经发现记忆损害率。

[公开最小投影](../artifacts/novelty-ten-r2-20261111/b07-bank-interference/public-replay-inputs.json)不含动作、评分标签或终态结果。根代理另写入口，使用两份原冻结第一方源码独立重放，全部计数一致；[复算结果](../artifacts/novelty-ten-r2-20261111/shared/bank-independent-check.json)和输入哈希随包保存。

**2. 执行动作不能直接代表模型最初意图。** B03对36份7B无说明回执逐提案对齐：710次实际模型输入和710份native prompt全部保留完整原题，共541环境步。18份有完整upstream记录，341步双路交叉核对；另18份由prompt边界、raw response及trace重建。

7次明确跨操作替换集中在3个冷却任务：模型输出put/move，宿主执行heat。最清晰案例中，模型后来还明确说加热不合理、任务要求冷却。公开PDDL确认加热会移除冷却状态。后续也有模型直接输出heat，其原因仍未识别。

65步规范化文本差异含合法宏和别名，不是错误数或目标漂移率。revision6早已针对更早的改写加入检查，本轮不是首次发现整个机制；新增的是该批回执及案例的归因修正。正式分数和冻结字节不变，说明位置效应仍是其固定宿主条件下的结果；不能据此推断模型认知机制。[独立计数](../artifacts/novelty-ten-r2-20261111/shared/independent-check.json)可复算。

**3. 得到数值结果，仍可能没有测原题要的对象。** B10补读外部原始开发JSON，q36要求产品平均评分的百分比，实际SQL却用review行的`rtg`。公开schema显示`items_g1`没有`item_id`；未限定的内层同名引用被SQLite绑定到外层`fdbk_g1.item_id`。

使用原公开schema、零数据内存库，仅EXPLAIN四条原SQL，4/4报告相关子查询；限定为`items_g1.item_id`后4/4缺列。该缺陷和review粒度错误在首次timeout前已存在。子查询投影外层常量，正`LIMIT 100`在本例没有被证明改变语义，也没有抽样100个产品。

后续O11→O12把WHERE从`rtg>=0`改成与分子相同的`rtg>=4.5`，非空比例结构性成为100%。helper还将`SELECT AVG(rtg) ... LIMIT 10`误述为前10值平均。它们证明具体测量缺陷和先后关系；没有证明timeout造成错误、总体发生率或新方法收益。[公开节选](../artifacts/novelty-ten-r2-20261111/b10-database-discovery/public-q36-extract.json)与[独立编译结果](../artifacts/novelty-ten-r2-20261111/shared/sql-independent-check.json)分开保存。

## 其他可行性检查如何解释

B02独立审计216份说明位置回执：411次请求、493次回复、2042个actor观察，helper在途观察0；82条无新请求回复全是request_limit。现有同步日志不能用时间戳平移估计真实异步收益。

B04锁定公开commit，审计两个任务×两个seed×三个协议的12条结果。MAgICoRe四次run共有6个后续候选，均劣于各自初稿；保留历史最好方案使终局dev未退化。其报告token为63,253，Self-Refine为27,890，Best-of-N为42,276。便捷取样、缺helper原文、相同seed不等于相同前缀，均不支持整体胜负或纠错因果判断。

B05确认通用operation bank保留执行错误，不能概括为成功筛选。108份开发回执无可直接使用的数值行为概率字段；缺字段不等于零概率、无探索或无支持。该静态说明协议没有在线历史经验积累，不能验证自确认循环。

B06用公开原类与一次性SQLite跑6个作者构造接口输入，3个零有效检查案例均返回“未检出”。未审完整下游接受链，不能把它称为认证错误或自然系统故障；直接三值化和覆盖报告是简单工程对照。B08仅核对论文成本输入，没有adapter成本、恢复成本与短检索等质对照，数值ROI不可识别。B09的重复建议歧义是真实测量边界，C3/CAR已直接研究相应干预；字符串采纳不建立贡献。

以上日志审计、公开结果、构造接口输入和论文数据量审计分别报告，不合成新任务成功率。“零新增模型调用”指本轮benchmark评测/训练，代理调研本身不属于这份实验调用账本。

## 创新点怎样才有机会提高

优先沿B07做小规模因果资格检验：最多4个更新、每个2个受影响旧查询，先验证旧bank可完成，再固定公开前缀比较旧bank、新bank、普通去重/utility门槛及容量控制。按原query缓存旧snapshot可以机械保住暴露，必须列作简单控制；还要测新相关查询及新事实收益，避免全部拒绝写入取胜。

若没有至少两处可重现的旧任务损害，或普通去重、重排、容量策略已解决，停止新方法投资。只有在任务损害成立、强对照仍不足、回放成本低于损失时，“按受影响查询分配少量回放再准入”才有方法改进空间。当前未执行这一步，不把检索保持率当成功指标。

B10先补至少两个来源的20条公开repair轨迹，区分超时前既有错与恢复新增错。普通列绑定、WHERE蕴含比例条件、聚合后LIMIT解释和一次NL统计单位自检必须先跑；SQLens是直接方法对照。合格自然队列足够后，才比较同前缀、同总预算下timeout反馈与真实结果反馈；若没有可重复差异，撤回性能反馈的因果假说。

第一轮A02作用域修订、A03问题/来源联选仍是条件候选，本轮没有替它们补出新收益。与继续增加新缩写相比，当前更有价值的是用已有真实入口淘汰或支持B07与B10的具体预测。

## 交付与验证

[归档入口](../artifacts/novelty-ten-r2-20261111/README.md)提供十份报告/候选、实际阅读范围、输入与源码哈希、主要CPU重放入口和范围限制。原始完整数据库JSON、第三方论文缓存及部分公开源码仍是外部输入，未宣称所有代理probe都已自含。

根代理独立复算回执、记忆暴露及SQL绑定，核对JSON、Python语法、文件身份和新增导航链接。本轮只更新研究记录和导航；既有ScienceWorld确认性负面结果、ALFWorld正式位置对照及当前系统验收范围分别保留。
