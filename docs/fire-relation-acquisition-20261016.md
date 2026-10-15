关系定向补检索：48 条 BingCheck 开发题结果（2026-10-16）

本轮不支持采用通用的“关系缺口 → 定向查询”策略。关系臂两次分别答对 40/48、41/48，低于缓存证据对照的 42/48、42/48；通用补检索为 43/48、41/48。预先冻结的数量筛选为 false。两种补检索都没有在两次判决中稳定修正任何一道缓存对照错题。

| 条件 | 第一次正确数 | 第二次正确数 | 第一次 Macro-F1 | 第二次 Macro-F1 | 本轮调用数 | 本轮 token | 逻辑新增搜索 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 缓存证据 + 原作者最终提示 | 42/48 | 42/48 | 0.8333 | 0.8333 | 96 | 26,252 | 0 |
| 通用补检索 | 43/48 | 41/48 | 0.8571 | 0.8107 | 144 | 54,168 | 48 |
| 关系定向补检索 | 40/48 | 41/48 | 0.7641 | 0.7999 | 144 | 60,693 | 48 |

关系臂相对通用臂的配对改善/损害为第一次 0/3、第二次 1/1；相对缓存对照为 0/2、0/1。关系臂 token 比通用臂多 12.05%。缓存组两次没有答案变化，通用组有 2 题变化，关系组有 1 题变化。这里没有统计显著性的结论，更没有超过完整 FIRE 的结果。

48 条主张按 SHA256(relation-acquisition-v1:ID) 从全部 142 条 BingCheck 主张中固定抽取，未按标签、错误或难度筛选；含 35 True、13 False。每组 True/False 类命中数分别为缓存 33/9、33/9，通用 34/9、32/9，关系 33/7、33/8。保留全部标签，包括歧义及可能的时间/标注问题。

所有条件共享历史原始 FIRE 完整运行后的缓存证据；46 题含一次历史检索，2 题无历史检索。两种补检索臂各用一次规划、最多一次新查询，输出相同的三个平面字段；最终判决器不接收规划理由或策略。两臂采用相同的已知基准域名/名称过滤和作者 Serper 解析器。最终提示均为作者原始强制定案模板，deepseek，temperature=0.5，max_tokens=2048。每臂在固定取证结果上判决两次，轮换顺序。查询完全一致才共享响应，共 96 次逻辑搜索、93 次实际新搜索。

384 次模型输出全部有效，合计 141,113 token；审计核对了冻结输入、完整请求、搜索原始响应、标签、指标及 token。运行于 nv-h100-022 CPU，Slurm 127825 正常退出 0:0，耗时 4 分 3 秒，无 GPU 分配、无依赖下载，relay 已关闭。两次判决共享各臂的一次规划/检索，不能当作搜索策略的两次独立复现。调用与 token 表是本轮两次判决的累计成本，不是单轮部署成本。

四道分歧题已全部检查：

| 题目 | 观察 | 可支持的判断 |
|---|---|---|
| 0043，ENIAC 无存储器 | 通用查询返回军方报告中“累加器可存储数字”的片段，两次 False；关系查询加入 no memory，返回缺少区分数据/程序存储的片段，两次 True | 检索更贴近声明措辞，仍可能丢失关键反证 |
| 0106，南意奶酪奶源 | 两臂自报的目标关系完全相同；通用查询保留 cow/buffalo 选择，关系查询只写 sheep/goat；关系臂答案 True/False | 找到缺口不是关系臂独有能力，查询结果质量仍不稳定 |
| 0020，考拉指纹混淆犯罪现场 | 通用臂 True/False，关系臂 False/False；原标签 True。两臂首条 Snopes 摘要完全相同 | 不能用一次金标命中证明证据理解正确；该题另有原页核查，见下文 |
| 0103，Ourang Medan 沉船年代 | 片段称 reported/urban legend/allegedly；通用臂在同一证据下 True/False，关系臂 True/True | 单次相对获益混有判决变化和主张语义问题 |

48 题中，6 题两臂自报目标关系经简单大小写/标点归一后完全相同，4 题新增证据字符串完全相同；这只描述文字重叠，不是语义充分性评测。没有对这 48 题的全部证据关系进行人工事实裁定。

更具体的新发现来自一次独立的原页读取。两臂在 0020 题取得的 Snopes 摘要都是：

> There have been documented cases of koala fingerprints confusing crime-scene investigators because they're similar to human fingerprints.

读取同一 URL 的正文后确认，这句话逐字位于页面的 Claim 段；页面下一项 Rating 是 **Unfounded**。正文写道：

> Although it's true that koalas have fingerprints similar to humans', the claim that crime-scene investigators have confused the two is unfounded — we have found no evidence to support it.

也就是说，搜索摘要截取了正在被核查的说法，省略了来源给出的评级和结论。当前流程把这些片段并入 KNOWLEDGE，不能保留这种证据角色区别。该原页只用于事后分析，没有传给本轮 agent，没有新模型判决，也没有改写标签或重算正确率。Unfounded 是该来源的评级，不等于我们已独立证明基准标签应改成 False。

下一步候选因此应从继续调整关系提示，转为恢复已检索来源中的证据角色和段落上下文：区分页面复述的待核查声明、引用他人说法和来源自己的结论，再测试这类材料是否帮助 agent。验证时应保持选中的 URL、页面读取预算和判决提示一致，比较普通正文截取与保留角色的证据；既要看金标分数，也要核对实际引用是否反转了来源立场。当前只验证了一个角色错配案例，没有证明这一方法有效，也没有系统估计其发生频率。

这是开发实验，并非未见测试集。历史原始自适应 FIRE 在这 48 题上的 42/48 只作描述，不能与本轮不同流程的分数直接相减来声称因果增益；后续任何候选仍需完整自适应 FIRE 的同时对照。已知基准域名过滤不能消除所有泄漏，还可能屏蔽合法来源。共享原问题不可得，不能默认每条声明统计独立。

可核查材料：[冻结协议](../artifacts/fire-relation-acquisition-20261016/manifest.json)、[完整结果](../artifacts/fire-relation-acquisition-20261016/summary.json)、[请求与指标核对](../artifacts/fire-relation-acquisition-20261016/audit.json)、[四题分析](../artifacts/fire-relation-acquisition-20261016/analysis.json)、[摘要角色对照](../artifacts/fire-relation-acquisition-20261016/source-role-example.json)、[Snopes 正文快照](../artifacts/fire-relation-acquisition-20261016/source-checks/snopes.txt)、[HTTP 读取及哈希](../artifacts/fire-relation-acquisition-20261016/source-checks/snopes-read.json)。公开原页为 [Snopes](https://www.snopes.com/fact-check/koala-fingerprints-crime-scene/)，已实际读取，HTTP 200，未截断。deep-research 读取器因缺少 markdown_it 无法启动，本轮采用标准库 HTTP 和 HTML 解析作为回退。
