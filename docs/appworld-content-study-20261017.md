# AppWorld 四臂内容续跑与成本比较

2026-10-17。承接[四臂内容协议](appworld-content-protocol-20261017.md)，
本轮新增正式续跑、独立评分和原始成本复算入口。
八条正式续跑全部完成并通过独立评分，原始记录复算通过。
来源经验相对无记忆没有新增正确完成，合计模型调用和 API 相同、tokens 多 154。
逐条动作核查没有发现建议策略的新增采用；这些是已知开发任务的单次结果。

## 八条正式结果

下表只计新增续跑；API 包含认证、文档和任务操作，字节排除认证响应。
独立评分列为通过数/总数。第二题按预定逆序执行，表中保留实际顺序。

| 任务 | 臂 | 新模型调用 | 新 API | 新 tokens | API 响应字节 | 独立评分 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `692c77d_2` | NO_MEMORY | 5 | 52 | 60,497 | 8,952 | 7/7 |
| `692c77d_2` | GENERIC_REMINDER | 5 | 49 | 60,258 | 9,957 | 7/7 |
| `692c77d_2` | DOC_STRATEGY | 5 | 46 | 60,540 | 9,439 | 7/7 |
| `692c77d_2` | SOURCE_EXPERIENCE | 6 | 52 | 71,873 | 8,952 | 7/7 |
| `aa8502b_2` | SOURCE_EXPERIENCE | 4 | 16 | 43,611 | 9,869 | 4/4 |
| `aa8502b_2` | DOC_STRATEGY | 4 | 16 | 43,719 | 9,869 | 4/4 |
| `aa8502b_2` | GENERIC_REMINDER | 4 | 16 | 43,628 | 9,869 | 4/4 |
| `aa8502b_2` | NO_MEMORY | 5 | 16 | 54,833 | 9,869 | 4/4 |

`run-v1/analysis.json` 为 `status=ok`、`verification_performed=true`。
8/8 条完成、评分成功、在预算内；没有失败、重试、未启动项或缺失 usage。
八个 actor 和八个 scorer 的 PID 独立；38 次请求构造、逻辑发送、完整响应、
模型身份与用量验证、获准进入原生循环的响应均逐一对应。
未出现 provider、API/HTTP、execute 或 guard 失败。

## 实际采用与结果解释

`692c77d_2` 的四臂均完整取得 14 个 library song IDs，随后调用 14 次
`show_song_privates`，`show_liked_songs` 均为 0 次。
它们识别相同的 7 个 unliked 目标，另查 review 数据，完成 5 个新增及 2 个更新，
并按 ID 回读核验。采用核查只使用公开 API 返回和动作代码，独立评分不作采用证据。
没有观察到用完整 liked 集合替代逐歌曲查询。

DOC 的 46 次 API 比无记忆少 6 次，差异来自 review 读取路径和文档调用：
无记忆有 23 次 `show_song_reviews`；DOC 有 7 次 `show_song_review`、
9 次 `show_song_reviews`，并多 1 次文档调用。
DOC 的 tokens 反而多 43、API 响应多 487 字节，不能将 API 减少归因为批量 liked 策略。
14 个目标还需要 review 数据，逐对象方案具有合理性；日志没有显式比较完整 liked
集合大小与总成本，不能反推它是最优方案或 brief 指导下的主动选择。

`aa8502b_2` 的四臂均在修改前完整读取 liked 页，`page_limit=20`，
连续返回 20/18/0 条，共 38 个唯一 song IDs。
它们从 `song.artists[].id` 构建 liked artist ID 集合，与 9 个 following 的
`artist_id` 比较，均正确取消 5 个并回读核验剩余 4 个。
这展示 liked 列表到 artist 关系的汇总；同期无记忆同样采用，不能算经验新增能力，
也没有展示逐 song_id 的 privates 查询被集合查询替代。
三个建议臂比无记忆各少 1 次模型调用，API 均为 16，属于执行分步差异。

来源经验相对同期无记忆的逐题差为：

| 任务 | 模型调用差 | API 差 | tokens 差 | 新增正确完成 |
| --- | ---: | ---: | ---: | ---: |
| `692c77d_2` | +1 | 0 | +11,376 | 0 |
| `aa8502b_2` | -1 | 0 | -11,222 | 0 |
| 合计 | 0 | 0 | +154 | 0 |

GENERIC 合计比无记忆少 1 次调用、3 次 API、11,444 tokens；
DOC 少 1 次调用、6 次 API、11,071 tokens。
来源经验比 GENERIC 多 1 次调用、3 次 API、11,598 tokens，
比同正文的 DOC 多 1 次调用、6 次 API、11,225 tokens。
这些差异没有形成经验独有的正确性、采用或调用/API 收益证据。
本轮结束该候选在这两个开发任务上的比较，保留实现与负结果；
下一候选应先核查自然基线是否确有程序或知识缺口，再冻结新增信息和采用判据。

## 冻结与可比边界

沿用原协议 `b92cecfb48d421cb3fc9d09322922fb43c96145339791f18fb18ac1366e3000d`，
保留两个已知 train 开发任务、四臂内容、顺序、纯文档前缀及预算。
新执行计划 `frozen-v1/plan.json` 的内容指纹为：
`5b1c136243bdaba4286b6fb2ba296da704fb751ecbbb621e790fc86a1eada9c3`。
执行代码在冻结后不再修改；旧失败、旧计划及自然基线均保留。

`NO_MEMORY`、`GENERIC_REMINDER`、`DOC_STRATEGY`、`SOURCE_EXPERIENCE`
每任务各一次，共八条，无重试、重选或替换。
第一题 `692c77d_2` 是明确同来源场景的开发例外；
`aa8502b_2` 保留为自然已采用批量状态读取的阴性回归。
文档策略和来源经验正文逐字相同，仅来源标签不同，因此两者只比较 framing；
本轮不能识别历史独有知识、自动经验学习或一般任务迁移的收益。

模型保持 `gpt-6.1-sol`、Responses、low、stream=true、store=false。
环境 seed 123，provider 不发送 seed/temperature；一次运行的差异不能排除采样变化。
每条历史前缀扣除 2 次模型调用、2 次 execute、7 次文档 API 及其真实 token 用量。
剩余 38 次模型调用、38 次 execute、793 次 API，续跑墙钟 1,200 秒；
重建另设 120 秒并单独记账，不把历史时间算成新剩余墙钟。

## 新执行代码的原生预检

`readiness-v1` 的指纹为：
`6132c499847802629bad99df93d28dd4d772d16a5253b9fc8f6bf695949b6a4b`。
独立只读复核确认 306 个原始产物哈希匹配。
八个首请求逐字段等于上一轮实际 capture；同任务四臂的 checkpoint、
Python RNG、namespace、持久消息、API 序列、计数和剩余预算完全相同。

共 8 个独立进程和 experiment，捕获 8 个首请求，
重放 16 次历史 execute、56 次文档 API；0 provider、0 新任务 execute、0 guard 触发。
每条 world 均已关闭，没有新的真实或模拟 assistant 响应。
首条重建后另用无模型凭证、无网络的独立进程评分，完整计数为 1/7；
该 smoke 仅证明评分链路可工作，不是正式无记忆成绩。

## 正式执行与停止规则

Actor 使用原生 `base_react.solve_task`、prompt、parser 和工具循环。
首个真实请求发出前再次核对冻结状态与完整请求，
每个返回在原生 parser/新动作前核对模型身份、完成状态和用量。
一次机会的建议只加入请求副本，不写回原生持久历史。

每条关闭后由独立进程导出原生终态评分的 aggregate，
不把私有测试、答案或数据库内容交给 actor 或分析器。
普通任务失败、步数耗尽或有效预算终止会评分并继续，保留在分母。
模型、用量、身份、守卫、基础设施、评分或原始记录异常会停止后续条目；
全部八条预定记录保留，未启动项不补跑。
Python 守卫和原生 SafetyGuard 是本地集成防护，不是操作系统级隔离。

## 成本与采用口径

分别报告历史逻辑消耗、物理重建和新增 provider 成本。
请求构造次数、实际逻辑发送尝试和获准进入原生循环的响应分别计数。
缺失用量保留未知，同时列出已经确认的部分；美元价格未知，保留 `null`。
cached input 和 reasoning output 是 input/output 的子项，不再加入总 tokens。

API 数在原子 dispatch 边界计量，包含失败及文档调用。
逐 API 保存实际 `response.content` 的字节数/哈希，另存返回值的规范紧凑 JSON 字节数，
两种字节指标分开，均排除认证响应；它们不是 HTTP 流量或模型 tokens。
模型看到的 execute observation 字节另列，不能从聚合 print 输出倒推 API 响应量。
采用行为依据实际 API 调用、分页和公开代码核对；成功评分本身不能证明采用经验。

新增 provider 共 38 次调用、433,002 input + 5,957 output = 438,959 tokens；
cached input 为 344,576，reasoning output 为 0，均已包含在对应总项中。
全部真实响应均提供完整用量，未以合成值填补；美元成本保持 `null`。
新增 38 次 execute、263 次 API；正式运行的物理重建另有 16 次 execute、
56 次文档 API，因此两者合计 54 次 execute、319 次 API。

两个原始前缀的独立历史合计 4 次模型调用、30,975 tokens；四臂逻辑复用扣除
16 次调用、123,900 tokens，含历史的逻辑总 tokens 为 562,859。
历史 usage 不作为本轮新增 provider 费用再次累计；新请求所含历史消息已计入真实 input。
readiness 的重建和评分 smoke 也不混入正式成本。

新增 API 实际响应共 76,776 字节；规范紧凑 JSON 恰为同数，仍单独记账。
两项都完整，包含文档响应并排除认证载荷。
累计模型等待 230.342 秒、actor 续跑 233.862 秒、物理重建 14.901 秒，
均为八条逐条时间之和，不含进程初始化、独立评分等完整实验墙钟。

六个建议臂均在首个续跑请求上验证一次文本交付，无记忆不追加文本。
日志证明本地请求和成功返回的对应关系；上游是否完整处理附加文本仍标为
`provider_exposure=unknown`，不以“交付”代替“采用”。

每个任务/臂只有一次，provider 采样未受 seed 控制，执行时序及缓存可能影响 tokens
子项和耗时。两个目标都已有开发观察，第一题还是同来源场景；不能将这些差异推广为
因果效果或总体迁移能力，也不能用本轮未观察到收益否定其他经验内容的价值。

## 工程验证

相关 episode、study、prefix、protocol、probe、actor、analysis 与调度测试
361 passed、3 skipped；三个跳过项需要额外的原生环境开关。
另有 repository manifest 测试 14 passed，合计 375 passed、3 skipped。
外置实际原生 readiness 的八条重建、首请求与独立评分链路检查全部通过，
正式八条也已在真实环境执行。
冻结后 actor、study、analysis 代码未改；独立只读审计重新以原始记录验证分析，
所得对象与保存的 `analysis.json` 完全相同。
最终文档链接、wheel 内容、冻结身份和工作区检查记录于外置
`delivery-verification.json`，不修改冻结的运行代码或原始产物。

## 命令与原件

独立入口不改旧 study 的 live 调度：

```bash
python scripts/appworld_content_study.py freeze --protocol /path/to/old-plan.json --preflight /path/to/old-preflight.json --out /path/to/fresh-freeze
python scripts/appworld_content_study.py preflight --plan /path/to/fresh-freeze/plan.json --out /path/to/fresh-readiness
python scripts/appworld_content_study.py run --plan /path/to/fresh-freeze/plan.json --readiness /path/to/fresh-readiness/readiness.json --out /path/to/fresh-run
python scripts/appworld_content_study.py analyze --run /path/to/fresh-run
```

凭证从冻结的 key 环境变量取得，也可通过 `--provider-config` 读取模型、wire API、
endpoint 均匹配的本地配置；不写入计划或评分进程。
输出目录必须全新且完整路径避免包含上游禁止的 `memory` 字串。
原件外置于资料根 `appworld-bulk-content-live-20261017/`，包括冻结归档、
`readiness-v1`、`run-v1`、逐调用请求/响应/发送回执、原生日志与独立 aggregate。
`semantic-review.json` 保存公开动作与 ID 关联的人工复核，
`delivery-verification.json` 汇总最终工程检查和产物指纹。
正式分析文件 SHA-256 为
`32840c4e770a0d3ecf0e6dd6bc1d7294b6c9eb38867c5980709d35bf929220fe`，
`run-records.json` 为
`f9160f51fc545c456c35b82c815fa02afc5bfc705a40ce10e14b6077152a4380`。
本轮不使用 FIRE 的 119 条保留记录。
