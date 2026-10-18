# AppWorld 既有轨迹回查与研究裁决

2026-10-17。本轮只读回查七组既有正式 live 运行，共 41 条尝试、12 个任务、9 个场景。
40 条完整任务或续跑通过既有独立终态评分，另一次早期 provider 失败的任务结果和 usage 未知。
全部保存动作中仅发现一次显式执行错误：`decimal` 导入被沙箱拒绝，下一步自行改用整数分完成。
它只来自一个源场景；本次材料没有建立满足既定投入门槛的重复自然操作缺口。

据此暂停当前 AppWorld 人工内容筛选及其后续收益比较，保留实现、负结果和该恢复线索。
这项裁决限定本地预选开发语料，不支持经验普遍无效、模型无错误或成本已最优的结论。
本轮没有新模型请求、world 或 scorer 执行，也没有使用 FIRE 的 119 条保留记录。

## 固定分母与观察依赖

先按已报告 campaign 和路径固定分母，再扫描错误；包含各臂及早期失败，没有按成绩或错误选入。
具体路径保存在外置 `corpus-contract.json`，逐条身份与原件哈希保存在 `census.json`。

| 既有 campaign | 阶段 | 尝试 | 终态通过 | 结果未知 | NO_MEMORY 尝试 |
| --- | --- | ---: | ---: | ---: | ---: |
| original-baselines | 完整任务 | 3 | 2 | 1 | 3 |
| five-arm-full | 完整任务 | 10 | 10 | 0 | 2 |
| five-arm-prefix | 文档前缀续跑 | 10 | 10 | 0 | 2 |
| mutation-baselines | 完整任务 | 4 | 4 | 0 | 4 |
| bulk-target-baselines | 完整任务 | 2 | 2 | 0 | 2 |
| four-arm-content | 文档前缀续跑 | 8 | 8 | 0 | 2 |
| mechanism-baselines | 完整任务 | 4 | 4 | 0 | 4 |

完整任务和续跑分别为 23、18 条。按阶段和干预进一步分开：

| 阶段与臂 | 尝试 | 不同任务／场景 | 终态通过／未知 | 新显式执行错误 |
| --- | ---: | ---: | ---: | ---: |
| 完整任务 NO_MEMORY | 15 | 12／9 | 14／1 | 1 |
| 完整任务其他臂 | 8 | 2／2 | 8／0 | 0 |
| 文档前缀续跑 NO_MEMORY | 4 | 4／3 | 4／0 | 0 |
| 文档前缀续跑其他臂 | 14 | 4／3 | 14／0 | 0 |

不同臂、同任务重复、同场景变体和共享文档前缀相互依赖。
续跑覆盖的场景也包含于完整任务，不能相加成 12 个独立来源场景。
其他臂包含通用／强提醒、经验表示及文档策略，不能当作新增的自然无记忆失败来源。
这里的终态通过数用于核对分母，不合并成一般成功率或方法收益。
排除 scripted/preflight、无模型来源探针、无新增模型的 prefix capture、归档副本、未执行任务及其他项目记录。

## 唯一显式错误与恢复

`mechanism-baselines/d0b1f43_1` 的 `execute-004` 尝试
`from decimal import Decimal`，公开观察为：

> Usage of the following module is not allowed: decimal.

该次 execute 的原生 API dispatch 为 **0**。代码中的 API 名称只是拟执行操作，
不能把它们算作已发生的调用或 API 失败。
`execute-005` 去掉该导入，以 `round(transaction["amount"] * 100)` 累加整数分，
实际发生 7 次原生 API dispatch，输出 `Total sent: $1,068.00`；任务最终评分为 2/2。
公开代码与输出支持这次具体恢复，不能据此保证该舍入实现适用于所有货币值。
逐笔交易未打印，仍不能独立重加每笔金额或核对每个时间戳；详见[该批公开语义复核](appworld-next-candidate-screen-20261017.md)。

可以保留“沙箱不支持的模块及替代计算”作为候选生成线索。
当前同机制的自然来源场景数仅为 **1**，未达到本次合同要求的两个不同源场景。
该数量是本项目的投入门槛，不是论文证明的通用统计规则。
已看到恢复的开发题也不能再充当盲测迁移目标。
没有执行有／无该经验的对照，不能把一次自我恢复换算成经验能节省一次调用。

## 扫描和成本边界

扫描覆盖全部保存动作的 `status=error`、`error_type` 和明确失败观察，
并核对唯一命中的后续动作。它没有重新人工审查全部成功轨迹的每项语义。
零显式错误标记不能排除被捕获的 API 错误、静默语义错误或未打印的字段错误。
原生 API 日志只有 method/url/data 请求，没有 HTTP 响应状态；HTTP 失败数量保持未知。
一次 provider HTTP 401 单列为基础设施失败，不是任务能力缺口，缺失 usage 也不当作零。

保存动作共 **256 = 36 条历史前缀重放 + 220 条新动作**。
既有实际 provider 请求为 **221**，其中一次早期请求失败而没有对应 execute。
这两种计数不同；历史重放没有产生新 provider 请求，也不增加新自然错误来源。
已知 provider 用量为 **2,480,458 input + 31,529 output = 2,511,987 tokens**，
仅是固定语料的已知下界。由于早期失败 usage 未知，全体 total 与美元费用均保留 `null`。
历史逻辑 prefix debit 单列，cached/reasoning 子项不重复累计。
这些是既有证据的核算，本轮新增运行成本为零。

逐文件核对 **1,133 个允许原件哈希**，跨产物身份／计数／usage 不一致为 0。
只读 census 的 `--check` 重新从固定原件生成并逐字段比较；哈希一致验证身份，
不保证语义正确、来源独立或全部费用已知。
另一位审查者未导入 census 或执行器，独立按合同重建计数和全部允许原件哈希，
并扩查 traceback、异常类型行及模块拒绝标记；结果一致，没有新增显式错误或阻断项。
本轮不读取私有 GT、compiled solutions、playbooks、评分测试正文或数据库内容，
也不读或哈希实际数据库；只使用已有评分 aggregate。

## 文献如何约束裁决

本轮只核读已下载正文的相关窗口，采用 `local_only`，没有在线请求；
文献用于解释证据和研究设计，不替代本地自然缺口。
以下本地文本路径均相对外置资料根 `egab-core-research-20261016/`。

ReasoningBank v2（`2509.25140v2`）§3.2、PDF p.5，
`library/papers/reasoningbank--2509.25140v2.txt` L337 起，按完整轨迹由 judge 标注成败再提炼。
因此最终成功中的恢复不能仅凭中途异常改称失败任务。
Figure 7、PDF p.11、L1267–1275 的 WebArena-Shopping/Gemini-2.5-flash 消融中，
加入失败轨迹使 ReasoningBank 46.5→49.7，AWM 44.4→42.2；失败是否有用依赖处理方法。
这些作者结果支持保留恢复为候选，不能证明本地一次错误值得注入或能迁移。

SkillWeaver（`2504.07079v1`）附录 D.2.4、PDF p.38，
`library/papers/skillweaver--2504.07079v1.txt` L2044–2049 明确报告生成 API 后 agent 仍不调用。
附录 D.2.1、PDF p.35、L1898–1902 又指出，吞掉异常可能造成错误的 verified 标记。
这支持分别核对交付、采用与真实后置条件。
上一轮建议确实进入本地请求而没有新增采用，不能只以建议存在、未报错或评分通过宣称收益；
也没有依据强制采用后再将效果归为自然经验使用。

CMP v3，*Causal Memory Policy: Making Memory Utility Identifiable by Intervening on Retrieval*
（`2610.02070v3`，2026-10-08），§2.3、PDF p.4，
`library/papers/cmp--2610.02070v3.txt` L239 起要求有／无记忆的时刻可比较。
附录 H.6、PDF p.37、L2987–2989 的 LoCoMo 实验中，per-query AUC 为 0.784、pooled 为 0.581，
作者写道 “The estimator works; the estimate does not transfer.”
该结果限定事实记忆效用与保留决策，不能外推为程序经验不能迁移。
它要求我们独立验证新 query 的增益，而不是从一题恢复或一题效用推定迁移。
上一轮 advice 已实际加入请求，动作上未采用不能归因于“从未被检索进上下文”；
提供商完整处理情况仍为 unknown。

## 暂停范围与重启条件

暂停当前人工预选 AppWorld 内容路线：不继续扩刚结束的四题，不弱化自然基线，
不据这次单错误启动来源实践、经验库扩充、选择器或新的内容对照。
既有批量方案的手写等价／成本验证仍保留为条件性诊断；
没有新增自然采用和完整成本收益证据时，它不自动转成有效经验。

后续只有获得真实、公开可核查的重复自然缺口，或另经同状态测量验证的具体效率机会，
才重新考虑候选。进入来源实践前仍须满足两个不同源场景、机制和恢复后置条件明确；
再隔离新目标，冻结当前观察／状态／预算、预期动作和新增信息，
比较无记忆、匹配提醒、同信息文档策略与来源经验，分别记录交付、采用、质量和完整成本。
这些是未来重启条件，本轮没有新任务或性能实验已经满足它们。
“经验如何提升 agent 任务表现”仍是开放问题；当前材料只支持停止这一轮缺乏合格缺口的投入。

## 外置原件与只读复核

证据目录为外置资料根下的 `appworld-existing-trajectory-audit-20261017/`。
`corpus-contract.json`、`need-map.md` 固定范围和投入门槛；
`census.py`、`census.json` 保存逐条 phase/arm/task/scenario、动作、原件哈希及成本边界；
`public-recovery-review.json` 保存唯一错误的去认证摘录和语义限制。
`independent-review.md/json` 保存独立重算、扩展错误扫描、恢复检查和裁决边界。
研究快照、逐字证据卡及 Need 状态保存在 `.deep-research/`；
`research-status.json` 和 `delivery-verification.json` 分别保存研究收尾及工程检查结果。
首版 census 的 action-count 口径澄清前 JSON 原样保留，不覆盖既有运行原件。

census 代码 SHA-256 为
`a138879f9f435aaeacc5903f031e920ab704e96835ce80800770414dfd1380f9`；
census 内容指纹为
`4b7d570be94aafadfa91309f98a8bde646714b449a1250a939d99456c016dca6`。
后者是排除指纹自身后按排序 JSON 计算的内容身份，不是文件字节哈希。
复核需要这些外置原件；仓库报告和 wheel 均不是自包含实验复现包。

```bash
# 只读取固定原件并比较已保存 census；不会新运行任务或评分。
python /path/to/appworld-existing-trajectory-audit-20261017/census.py --check
```

本轮只新增研究报告、更新入口并注册必需打包路径，不改冻结执行模块。
受影响核验覆盖 14 项 repository manifest 测试、268 个必需路径、139 项 wheel 内容，
以及文档链接、release safety、cleanliness 和 diff 检查；逐项结果以外置交付记录为准。
文档链接策略仍允许 638 个已声明的外置证据目标缺失，不能将其通过解释为自包含复现验证。
