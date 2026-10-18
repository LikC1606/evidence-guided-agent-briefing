# 规范公开程度 × 技能：首轮试点结果

2026-10-09。**首轮出现清楚的局部模式：原任务无技能 0/2，通过完整技能可达 2/2；将任务作者公开的算法变体约定显式写入任务后，无技能和有技能均为 2/2。** 本轮完成八次真实模型请求与程序执行，不是设计稿或模拟模型结果。

这里的“通过”是符合当前冻结任务评分变体。它不等于无技能程序违反原始 S3FIFO 标准，也不能证明技能的所有价值都来自缺规范。当前只有一个任务、一个 trace、一个模型、每组两次运行；规范与算法流程并非完全可分离。

## 1. 实际执行与结果

任务为 SkillsBench `llm-prefix-cache-replay`，固定快照 `9a1f4dd5f7659f75707435da3ce854b6e48321d1`。使用原始 2000 请求公开 trace 与 config。47 服务的配置与响应均报告模型 `gpt-6.1-sol`，Responses/stream、reasoning low，输出上限 6144 token。

| 条件 | 原始十项检查全部通过 | 全部 2000 请求精确匹配 | 正常运行并产出报告 |
| --- | --- | --- | --- |
| A 原任务，无技能 | 0/2 | 0/2 | 2/2 |
| B 原任务，完整技能 | 2/2 | 2/2 | 2/2 |
| C 声明任务变体，无技能 | 2/2 | 2/2 | 2/2 |
| D 声明任务变体，同一完整技能 | 2/2 | 2/2 | 2/2 |

每条轨迹均第一次生成的程序就正常运行，没有触发修复、重试或评分反馈。八请求全部完成，没有服务失败。运行顺序在调用前冻结为 `C A D B | B D A C`，竖线划分两个重复区组。两次 A 都通过 5/10 个原始检查，但完整成功为零；不把部分测试比例称为任务成功率。

按观察比例计算，原任务技能增益 `B−A=100 pp`，声明变体后的技能增益 `D−C=0 pp`，交互差为 100 pp。**这些只是这个试点的描述值，不是总体效应估计，也不是“100% 收益由缺规范解释”的分解。** C/D 都在天花板，更不能证明技能在相同规范的其他任务上无价值。

原始检查外，逐一比较了输出的所有请求记录，六条通过轨迹均完整一致，避免仅依靠五个抽样请求判定。

## 2. 无技能失败来自什么

两条 A 的代码写法不同，但产出的所有数值相同。对照如下：

| 结果 | A 两次均为 | 冻结评分器与 B/C/D 六次均为 |
| --- | --- | --- |
| 请求数 | 2000 | 2000 |
| prompt token 总量 | 27,441,774 | 27,441,774 |
| hit token 总量 | 3,103,946 | 2,394,659 |
| hit rate | 0.1131102530 | 0.0872632724 |
| 最终 resident blocks | 4096 | 2535 |
| 与评分器不一致的请求数 | 133 | 0 |

A 正确处理了连续前缀、arrival-time residency、部分末块的 token 上限，也对每个 hash 做了后续访问。其程序正常执行，JSON 与总量自洽。因此，错误不是 JSON 交付、不会读文件、把 prefix 写成 set intersection，或统一程序执行失败。

A 与冻结任务变体存在多项规则差异：

| 规则 | 两条 A 的实现 | 技能/评分采用的变体 |
| --- | --- | --- |
| small 容量取整 | `int(capacity * ratio)` | Python `round`，409.6→410 |
| 容量管理 | resident 总量满时选择 small/main 淘汰；共享总容量 | small/main 各有独立容量，在各自 admission 时清理 |
| small→main 晋升 | `freq > 1` | `freq >= 1` |
| 晋升频数 | 重置为 0 | 保留原频数 |
| main 的实际淘汰 | 从 resident 删除，不加入 ghost | 加入 ghost |

这支持的机制描述是：**原任务未明确声明这些局部变体时，模型采用了不同的算法规则；技能或变体声明均能使它对齐当前评分目标。** A 的全容量管理与晋升阈值在若干方面更接近原始论文描述，但本轮未独立完整验证它忠实实现了原论文；也不称它是正确的另一标准实现。

这里不能把更高 hit rate 解释成更好的实现，也不能把更低评分解释成缓存策略性能更差：任务要求复现指定行为，评分衡量的是行为一致性。

## 3. 阈值敏感性反而限制了因果解释

调用模型前，公开 oracle 在相同容器执行，其整个 JSON report 与 verifier helper 一致。随后只把 helper 的 small→main 阈值从 `>=1` 改成 `>1`，其余规则不变：

| 局部规则版本 | hit token 总量 | 最终缓存块数 | 请求级差异 |
| --- | --- | --- | --- |
| 冻结 helper | 2,394,659 | 2535 | — |
| 仅阈值改为 `>1` | 2,394,659 | 2527 | 0/2000 |

所以，上一轮发现的阈值差异确实影响一项原始判分，但**不能单独解释 A 的 133 个请求差异和 hit 总量差异**。A 同时改变了容量、计数和 ghost 规则；本轮没有逐规则模型消融，不为这些规则分配因果贡献。局部阈值对照也不是完整原始 S3FIFO 的复现。

所有 preflight 数值只供研究者审计，没有加入模型输入。

## 4. 澄清到底提供了什么

[变体声明](../artifacts/specification-skill-prefix-pilot-20261009/clarification.txt) 为 207 个空白分词，正文 1354 字符，来自固定快照的任务作者公开 SKILL.md。它明确队列容量取整、ghost 容量、频数、晋升与淘汰语义，不包含参考程序、伪代码、测试值、测试位置、数值答案或完整技能的常见错误/检查清单。连续前缀与部分块公式没有额外抄入声明，但 C 两次均正确完成它们。

作者公开技能提供无需读取隐藏评分即可取得的依据，但不是独立于被比较技能的内容来源。研究者已在文献调研中读过评分代码，并知道该技能的规则与评分一致。因此这不是盲审发现、任务所有者新确认或严格的信息正交化；更准确的名称是**将技能中的任务变体声明显式化的对照**。

算法规范可以直接指导程序，不能从文字语气区分规范与流程。本试点不能完成“纯规范 vs 纯执行指导”的分离。它已经证明的较窄事实是：**在这一配置与 trace 上，这段没有答案或代码的变体声明足以获得与完整技能相同的实质输出。** 这比把完整包增益直接称为可迁移执行能力提升更有依据。

也不能仅凭 C 成功断言原任务欠定：原任务可能本来想要求外部标准，评分变体可能与该标准不一致。这种情况应单列为任务命名/评价问题，不统称知识缺失。

## 5. 成本与复现边界

API 返回的 token 用量如下，各组均两请求：

| 组 | input tokens | output tokens | 总 tokens |
| --- | --- | --- | --- |
| A | 998 | 2527 | 3525 |
| B | 5716 | 1977 | 7693 |
| C | 1526 | 2129 | 3655 |
| D | 6242 | 1766 | 8008 |

全批 22,881 tokens，没有价格账单，不估算金额。C 对 B 的输入 token 少 73.3%，总 token 少 52.5%，在本次八运行中保持相同完整通过情况。这是局部描述，不能推广成短技能普遍更好；C/B 的内容不同，不是等信息长度实验。API 返回用量也不等于缓存后的实际计费。

程序执行于已有标准库 Python 3.10 镜像，镜像 ID 已冻结；原任务声明 Python 3.12。容器无网络、只挂载当前程序工作目录与只读输入，评分、参考输出、完整仓库与凭据均不挂载。宿主缺 CPU cgroup controller，调用前修正了 CPU quota，保留内存/进程/30秒执行限制；旧 manifest 留存。这些限制四组一致。

执行方式为缩减的完整程序生成→容器执行→运行错误修复，最多三轮；没有 shell 探索和原生技能发现。本轮实际全部只用一轮，因此不是完整 BenchFlow agent 复现，也不测选择/检索能力。固定模型请求未设置可控采样 seed，不把两次重复叫独立随机样本。

## 6. 现在应保留的结论与下一实验门槛

保留：在一个真实 trace 任务上，完整技能相对于原任务有明显观察增益，但声明作者采用的算法变体后，无技能也能达到相同完整评分；代码审计显示原任务失败伴随多项变体选择差异。这为“技能收益可能混合目标对齐与执行指导”提供了一个实际案例。

不保留：所有技能增益都是规范泄漏；较短材料普遍更有效；规范相同后技能没有价值；这已经是可投稿的跨任务结论。

下一步若扩展，应先在不看模型增益的情况下审计少量独立任务。纳入须同时满足实质评分可核验、轻依赖、澄清有公开权威来源、规范与流程能更合理地区分。明确外部标准与 task-local 变体，分别报告。后续仍用四组，不因这个案例漂亮而筛只会产生相同方向的题；同一个 trace 切块、改配置或增加重复不能替代独立任务。当前地震实例 2 有直接规范矛盾，应排除；DBSCAN 尚需验证评分和运行成本，不能称就绪。

按预先协议，八运行已完成，停止继续加样本、换模型或改提示词。现在有一个可复核的局部实验结果，下一批数据仍需通过上述门槛。

## 7. 复核入口

- [冻结协议](specification-skill-prefix-pilot-protocol-20261009.md)、[冻结 manifest](../artifacts/specification-skill-prefix-pilot-20261009/manifest.json)、[调用前 preflight](../artifacts/specification-skill-prefix-pilot-20261009/preflight.json)、[汇总 JSON](../artifacts/specification-skill-prefix-pilot-20261009/batch-status.json)
- 四组实际 prompt：[A](../artifacts/specification-skill-prefix-pilot-20261009/prompts/A.txt)、[B](../artifacts/specification-skill-prefix-pilot-20261009/prompts/B.txt)、[C](../artifacts/specification-skill-prefix-pilot-20261009/prompts/C.txt)、[D](../artifacts/specification-skill-prefix-pilot-20261009/prompts/D.txt)
- 原任务失败：[第一次程序](../artifacts/specification-skill-prefix-pilot-20261009/runs/r1-A/round-1/work/program.py)、[第一次评分](../artifacts/specification-skill-prefix-pilot-20261009/runs/r1-A/result.json)、[第二次程序](../artifacts/specification-skill-prefix-pilot-20261009/runs/r2-A/round-1/work/program.py)、[第二次评分](../artifacts/specification-skill-prefix-pilot-20261009/runs/r2-A/result.json)
- 澄清无技能：[第一次程序](../artifacts/specification-skill-prefix-pilot-20261009/runs/r1-C/round-1/work/program.py)、[第一次评分](../artifacts/specification-skill-prefix-pilot-20261009/runs/r1-C/result.json)、[第二次评分](../artifacts/specification-skill-prefix-pilot-20261009/runs/r2-C/result.json)
- [执行脚本](../scripts/run_specification_skill_prefix_pilot.py)、[原始算法正文](../artifacts/research-reset-20261009/s3fifo-original.txt)、[相关文献调研](prior-material-deep-survey-20261009.md)

每次请求的 `.started.json`、SSE 记录、响应、程序、stdout/stderr、执行与评分文件保存在对应 run 目录。没有修改历史实验和 upstream 评分器。
