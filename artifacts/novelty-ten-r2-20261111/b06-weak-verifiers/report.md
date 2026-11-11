# B06：无强结果验证的经验验证——宽主张淘汰，窄改进有明确边界

日期：2026-11-11。主仓库只读；新增模型/GPU/训练/安装均为零。
**结论：不建议将“经验 + metamorphic relations + 投票/critic”作为 EGAB 独立创新。**
保留 low / conditional 的现有方法改进：在 SQL 经验入库前，分清原查询错误、变形查询错误和验证不可用。
本轮找到公开实现中的零有效检查边界，但这只是可修工程问题，未测得自然任务收益。

## 研究问题和证据标准

Deliverable：找一个无需强 outcome verifier、仍可辩护的经验验证增量，或给出明确淘汰理由。
Target：ReasoningBank v2、MRSQLGen FSE 2026、SQLens v1，以及 MRSQLGen 当前公开实现。
Need 1：是否已经能无真值验证经验/SQL？有直接方法，宽主张不能保留。
Need 2：验证器自己的错误是否有明确证据？MRSQLGen §8.2 给出实质失败分析。
Need 3：相关性建模、健康误改是否未被研究？SQLens 已直接覆盖，不能当新机制。
Need 4：可否用 CPU 确认一个真实实现边界？已确认，但无自然发生频率或任务净收益。
E = 实际读过原文/代码/本轮输出；I = 有前提的推断；? = 尚未测试。

## 初始候选和决定性碰撞

? 初始候选：将经验变成一组可执行关系，通过结果一致性验证，无须 gold outcome。
E ReasoningBank §3.2 已从无真值、self-judged 成功/失败轨迹抽经验；MaTTS 用同题多轨迹对比。
E MRSQLGen §5.3 已设计26条 targeted MR，含反转、分解、显化约束和错误类型反思。
E 其 §6 对原SQL和变形SQL执行结果做 equivalence/subset/superset 检查，并聚合关系违反比例。
E 全文给出的违反阈值为80%；不能只把它概括成朴素50%多数票。
I 普通等价改写、一致性投票、关系字段和引用正确性，都不能成为本 lane 的算法新颖性。

## 一次实质 pivot：先辨认验证失败归谁

E MRSQLGen §8.2 对100个随机失败检测案例作定性分析：
一是 HKB 检索错类型，所选MR没有针对原SQL错误，导致 false negative；
二是类型正确但辅助LLM生成变形SQL时引入新hallucination，破坏MR，导致 false positive。
E 作者未在该段给出两类的计数，不能把100例拆成虚构比例。
I 因此“违反MR”不自动说明原经验错；“MR通过”也不说明关系确实检验了可复用经验。
? 窄研究对象变为：经验验证的错误归因是否不对称，以及验证预算是否被失效的 follow-up 消耗。
? 目标不是学通用scope图，而是检验特定 SQL 关系对新schema/数据实例能否提供有用判别。

E SQLens §3.3 已用弱监督估计信号准确率和相关性；不能主张首次去相关或首次做弱验证聚合。
E SQLens §3.4 已有原/修查询 Auditor；§4.1–4.2 已报告 Nfix、Nbreak、净收益。
E 其 Appendix C 明说：空谓词可能是用户真实意图；未记录PK/FK可造成 join signal 假阳性。
I “加健康控制”“减少误拒”“检查schema/NULL/COUNT”是必需对照或已有工程条件，不是贡献。
I 与第一轮A02的差异仅能落在具体MR测量/归因和跨库验证成本；泛作用域修订仍属重合。

## 真实源码边界与 CPU probe

E 读取了 MRSQLGen 的 BugDetector、factory、BasicMRChecker、MRChecker 四个原文件，SHA256见raw。
E BasicMRChecker 遇原查询或变形查询执行错误时返回字符串 `error`，不是bool。
E BugDetector 仅累计 bool 检查为 effective，最后返回 `not(count >= threshold * effective)`。
E 当 effective=0，0 >= threshold*0 为真，返回 is_hallucination=False。
I 该返回只表示“没检出”；若下游把它当验收成功，会把无有效验证误当通过。
? 本轮没有读取完整调用链，不能声称所有error案例都被系统最终接受或经验实际入库。

已运行 `/usr/bin/python3 -I probe.py`，使用原始类/工厂定义和一次性内存 SQLite。
只移除包相对import以装载所读定义；未改checker/聚合逻辑；原文件哈希冻结。

| API边界输入 | 有效关系 | 公开代码 is_hallucination | 解释 |
|---|---:|---|---|
| SELECT 1 vs SELECT 1 | 1 | false | 正常等价控制 |
| SELECT 1 vs SELECT 2 | 1 | true | 正常不等控制 |
| SELECT 1 vs 缺列查询 | 0 | false | 验证不可用 |
| 原/变形均缺列 | 0 | false | 验证不可用 |
| 没有变形查询 | 0 | false | 验证不可用 |
| 一个等价、一个缺列 | 1 | false | 有效覆盖下降，剩余检查仍通过 |

E 六个作者构造接口case，三个零有效case全部返回false；总CPU墙钟约0.018秒，精确值见raw。
probe将threshold固定为0.8，只测试接口，不代表作者正式运行配置。
这些不是六个自然失败，也不是实际模型输出；不用于估计MRSQLGen效果、EGAB收益或发生率。
I 直接修正是返回UNKNOWN/coverage并禁止把零有效检查标作验证通过，无需新模型或新算法。
I 此probe让工程缺口具体可复核，也表明当前最直接增量很可能被简单修复耗尽。

## 与最近方法的比较

| 方法 | 已有内容 | 本lane尚可检验的差异 |
|---|---|---|
| ReasoningBank v2 | 无gold自评、成功/失败抽经验、MaTTS对比 | 同等总体judge准确率下，错误集中于可复用SQL家族是否更伤下游 |
| MRSQLGen FSE26 | targeted MR、HKB检索、执行关系、80%违反阈值 | 分离原/变形错误与无有效覆盖，减少健康查询误拒；尚无收益 |
| SQLens v1 | 多源信号、准确率/相关性聚合、Auditor、Nbreak | 用变形执行本身的控制定位验证不可用；不能仅重复健康审计 |

E ReasoningBank p.11/Fig.8 用真值标签随机翻转模拟50%–100%准确率；原judge准确率72.7%。
E 该实验支持作者所测WebArena-Shopping条件的稳健性，没有直接测SQL关系迁移或家族集中误验。
I “随机噪声稳健”不能推出“同家族系统误验稳健”，但这是实验边界，不是已证实新发现。
? 不建议把上述多个组件串成一个新缩写方法；当前没有合格的自然效果证据支撑它。

## 最强简单基线与可证伪预测

B0：现有原方法；把all-error/zero-effective单独报UNKNOWN，提供相同有效关系数。
B1：B0 + 普通SQL parser、schema字段检查、bag/set/order语义、NULL/COUNT与空结果适用条件。
B2：SQLens式多源信号与保留原查询审计，给同模型、同公开信息和相同总预算。
B3：同token预算对每个变形查询进行普通独立语义判断；原SQL与变形SQL必须对称可见。
? 窄预测：若auxiliary错误是自然FP主要来源，显式归因应在等有效覆盖下降低健康误拒。
? 更强预测：它在未见数据库减少错误经验入库及后续错误复用，且净任务收益超过B0/B1。
? 系统性误验的实证预测：保持总体judge准确率与成本不变，家族集中误验比独立翻转更伤迁移。
三项预测均未测试；不能只因任一成立就默认另外两项成立。

## 最小决定性实验和停止规则

阶段0：取得MRSQLGen真实原/变形SQL、问题、schema、执行结果及离线标签，含原本正确的控制。
先按数据库冻结至少20个自然失败组、20个健康组；该数字只作小型筛选，不是论文功效计算。
原/变形SQL的错误归属由离线独立评估确认；运行时不可读gold SQL/标签。
先运行B0/B1，报告：original错、follow-up错、两者错、MR不适用/无信息、不可识别。
若有效组不足或仅parser、NULL、COUNT和zero-effective修复已消除差距，停止算法方向。

阶段1只在阶段0仍留有自然可归因缺口时进行；固定原查询与预算，比较窄改进和B0–B3。
首要指标：原查询错误检测、健康误拒、UNKNOWN率与有效关系覆盖；不能用弃权换虚假精度。
成本计所有变形生成、再生成、语义检查和执行；不只报最后一次判定成本。
阶段2再按数据库分离经验构建/复用，测完整原生成功率及错误经验复用率，禁止同题修订泄漏。
若改进只来自更多调用、删除困难case或oracle关系标签，淘汰论文主张。

## 可行性和最终建议

E 3篇最近原始方法的相关正文已读；MRSQLGen公开接口代码可用，CPU复现无依赖新增。
? 尚未取得含完整执行和双边错误标注的自然队列；未执行新模型或取得任务提升。
E 本lane对q03/q07只读报告、未核验raw；repo目录只含报告，外部输出仍有native-run原始JSON。
不据此推断actor输入或验证归因；外部raw由其他lane独立补核。
E 未使用7B36 put/move→heat主机重写作为目标遗忘证据，也未读取历史确认性保留集。
建议：reject宽泛独立创新；零有效检查属于可执行工程修正；研究pivot只保留low/conditional。
下一步先取自然队列并跑B0/B1，不申请GPU、不先实现学习器，不将scope字段改名当算法。
