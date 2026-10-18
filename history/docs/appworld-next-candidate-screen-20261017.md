# AppWorld 新机制候选的自然基线筛选

2026-10-17。承接[四臂内容比较](appworld-content-study-20261017.md)，
本轮先核查不同操作机制的自然能力缺口，不构建新经验或选择器。
四条预选公开 train/development 任务均完成并通过独立评分，原始记录复算通过。
模型自然完成正确范围内的极值、联系人转账聚合及最新请求退款；
没有发现预选机制覆盖的实际错误或已验证的同状态成本替换机会。
按预先条件结束这批候选的比较，保留一次已自行恢复的沙箱模块错误。

## 四条完整自然基线

每题只运行一次完整原生 `NO_MEMORY`，下表保留预选顺序与所有运行。
API 包含文档、认证和任务操作；tokens 是实际 provider 用量。

| 任务 | 模型调用 | API | Tokens | Execute 错误 | 独立评分 |
| --- | ---: | ---: | ---: | ---: | ---: |
| `e85d92a_1` | 5 | 11 | 53,446 | 0 | 2/2 |
| `c901732_1` | 5 | 28 | 55,154 | 0 | 6/6 |
| `d0b1f43_1` | 6 | 23 | 63,657 | 1 | 2/2 |
| `60d0b5b_1` | 6 | 20 | 88,384 | 0 | 7/7 |
| 合计 | 22 | 82 | 260,641 | 1 | 17/17 |

4/4 条均在预算内正常完成，actor 关闭后独立评分，随后逐条原始核验通过。
没有模型请求失败、基础设施失败、重试、换题、未启动项或缺失 usage。
转账求和任务的一次普通 execute 错误没有 API 调用，已包含在 22 次 execute 和模型成本中。

## 公开动作与结果核查

`e85d92a_1` 在 `execute-003` 完整翻页查询 artist，并从 36 个返回对象中
精确匹配唯一的 Velvet Echo（artist_id 25）。`execute-004` 使用该 ID、
空 query、`-play_count` 排序，查询至空页并对完整 songs 本地取最大值，
输出 **Bittersweet Memories Remain，883**，随后按歌名回答。
该题无需播放。日志没有打印全部 song 行或选中 song_id，不能另行逐行重算排名；
已执行代码和原生请求序列支持正确范围与方法，独立评分为 2/2。

`c901732_1` 在 `execute-003` 精确匹配唯一的 Echo Chamber Chronicles，
公开 album_id 1 包含七个 song IDs。`execute-004` 逐一读取全部七首，
ID 1–7 的 play_count 为 638、205、463、667、466、265、443，
唯一最小为 **Lost in the Mists of Time，song_id 2，205**。
`execute-005` 播放该 ID 后回读，公开返回 song_id 2、album_id 1、`is_playing=true`。
完整枚举是预先允许的正确方法；没有使用 typed song filter 不构成失败，
28 次总 API 也不能在没有同状态替代测量时直接称为可消除成本。

`d0b1f43_1` 从 phone 当前日期取得 **2023-05-18**，按 roommate 关系完整
获取三名联系人，再以各自 email、`direction=sent`、
`2023-01-01` 至 `2023-05-18` 查询交易直至空页。
执行代码另核对 sender/receiver email，跨联系人按 transaction ID 去重，
以整数分求和，公开小计为 Connor 91、Jennifer 508、Martin 469，合计 **1,068**。
原生参数与执行代码支持身份、方向、任务年份及完整分页方法；逐笔交易没有打印，
本次人工复核不能另行重加每笔金额或检查每个时间戳。
接口只公开 YYYY-MM-DD 边界，本次使用任务当日，未逐笔观测中午时分边界；
没有据此确认日期错误，也不声称已独立验证所有逐笔数据。

该题 `execute-004` 的 `from decimal import Decimal` 被原生沙箱拒绝，
下一步自行改成整数分并完成任务。这是保留的自然错误与恢复记录，
没有触发私有路径守卫或 provider 停止门，也不是预选身份/方向/日期机制的错误。
单次已恢复错误尚不构成两个独立来源观察，不能据此宣称经验收益或扩展本批任务。

`60d0b5b_1` 在 `execute-003` 无 status 过滤地完整收集 sent requests，
五次分页调用包含终止空页，公开打印 **62 条、62 个唯一 ID**。
其中九条 Robert 请求均对应同一 Robert Martinez/email，没有当前同名歧义。
`execute-004` 先按该对象的 `created_at` 取唯一最大值，再确认已批准且未拒绝；
人工从打印记录复算同样得到请求 **6097，74，2023-05-15 11:55:43 创建**，
批准时间为 12:35:00，没有把“最新已批准”代替“最后发出的请求”。
之后向该请求的 receiver email 退款 74，公开创建成功并返回交易 8217。
最终回读执行了金额、Robert 收款 email、当前用户付款 email 的成功断言后完成。
交易完整对象没有打印，字段核查依据实际成功断言；不从私有评分补造字段。

本轮自然基线已经展示上述三类操作能力，未发现候选覆盖的实际缺口。
没有执行新的来源实践、经验构建、内容对照或选择器开发。
这四个已知开发任务每题只有一次，不证明最优成本、稳定成功率或经验普遍无效。

## 候选与证据边界

筛选仍限定固定 AppWorld commit `9f3e92155345a9159f3a8b25abc334eeca05b545`、
data `0.1.0` 的 90 个公开 train 实例、30 个场景。
预选只读公开 instruction/datetime、standard API 文档及已下载论文正文。
预选时这些场景尚无本地自然失败证据，复杂度或潜在风险本身不算缺口。
搜索范围与身份/方向在[初轮候选表](appworld-candidate-screen-20261016.md)中已列为待核验项；
本轮先检查自然轨迹，避免在未知缺口上继续投入来源探针或提示设计。

| 候选 | 预选任务 | 待核查的行动差别 |
| --- | --- | --- |
| 正确范围内的全局极值 | `e85d92a_1`、`c901732_1` | 先解析 artist/album ID，再以 typed filter 取得全局最多/最少播放歌曲；也接受完整枚举后本地取极值等正确方法 |
| 联系人、方向与日期聚合 | `d0b1f43_1` | 将 roommate 联系人的 email 与 Venmo 交易身份对应，按 sent 和当前日期范围筛选、去重并求和 |
| 请求角色与退款 | `60d0b5b_1` | 找到给指定人的最新 sent request，区分请求发起者和实际付款方，向当前对象退还正确金额 |

两条 Venmo 任务分别判定；一个机制的失败不能预先当作另一个的可迁移来源。
当前每项候选都没有两条独立本地来源观察，本轮运行不等于经验迁移实验。

Spotify `search_songs` 的公开 `sort_by` 合同明确说明：非空 query 和 sort 同用时，
先按相关性排序、再分页、最后只在页内按属性排序；另有 `artist_id`、`album_id` 参数。
这是文档知识复用假设，不能称为历史独有知识。
只有实际遗漏更优项、错误集合范围或可具体度量的额外成本才算候选覆盖的缺口，
不能把没有使用 typed filter 本身判为失败。

Venmo 合同分别公开交易 `direction`、联系人 `relationship`/email 和 sent requests。
latest 应根据当前对象的请求创建时间核查，不能仅以返回的第一条当最新。
先找最后发出的请求，再核实批准；仅筛 approved 后取最新，尚未证明它也是最后发出的请求。
若公开记录在同名身份、latest/approved 或并列时间上有歧义，保留未知，
不使用私有评分细节倒推语义。整份账本本地筛选与逐 email 查询都可能合理。

## 文献对筛选的作用

ReasoningBank v2 附录 C.5/Figure 15 描述无记忆 agent 把 Recent Orders 当完整历史，
Figure 17 描述不精确查询带来无关项、反复翻页并耗尽交互预算。
这些作者案例提示先检查集合范围与检索约束；它们不是本地 AppWorld 失败，
也不能单凭案例证明某一策略的独立增益。
本地正文定位为 `library/papers/reasoningbank--2509.25140v2.txt` L2326、2341、2436。

SkillWeaver 附录 D.2.1 承认，函数不抛异常也可能根本没有完成原子操作，
因此不能只按“调用成功”验证经验；后置条件和实际采用必须另查。
其 DOM dialog selector 修复不直接移植为 AppWorld typed API 经验。
本地正文定位为 `library/papers/skillweaver--2504.07079v1.txt` L1898。
本轮采用 local_only，正文快照、逐字摘录、来源哈希和 Need 状态保留在独立研究目录。

## 执行和继续条件

固定顺序为 `e85d92a_1`、`c901732_1`、`d0b1f43_1`、`60d0b5b_1`。
每题一次完整原生 `NO_MEMORY`，不注入 memory，不截断前缀，不重试或换题。
沿用 `gpt-6.1-sol`、Responses/low 和完整原生 prompt/parser/工具；
seed 123 仅控制环境，不控制 provider 采样。
每题预算仍为 40 steps/calls、800 API、250,000 tokens、1,200 秒任务墙钟，
每步 200 API/60 秒；保留所有合法分页和参数选择。

执行前冻结独立外置调度器、分析器、配置、代码、公开输入、数据文件哈希、
解释器与依赖身份；不修改既有冻结模块。
每条新 process/runtime/cache/experiment，actor 关闭后由独立无模型凭证的 scorer
导出终态 aggregate；人工分析不读私有 GT、compiled solutions、playbooks、
测试细节或直接查询数据库。Python 路径审计和原生守卫是本地防护，不是 OS 隔离。

普通任务失败和有效预算耗尽仍评分并保留；provider、身份、usage、guard、基础设施、
评分或原始记录核查失败则停止后续，保留失败、部分成本与未启动项。
缺失成本保留未知；cached/reasoning 子项不重复累计，美元未知。

只有候选确实覆盖的自然行动/信息缺口，或另有同状态公开 API 等价验证的具体效率机会，
才进入来源实践。来源实践仍需两个独立观察、当前状态有效性、事实/场景隔离及同信息文档控制。
若四条均自然正确且没有具体差距，结束这批候选，不继续加题或削弱基线以获得正结果。
本轮不使用 FIRE 的 119 条保留记录。

## 成本、冻结与工程核验

新增 provider 用量为 **257,836 input + 2,805 output = 260,641 tokens**。
cached input 198,784、reasoning output 0 都是对应总项的子集，不重复相加；
美元价格未知，保留 `null`。模型看到的 execute observation 共 112,474 UTF-8 字节，
它不等于所有 API 响应字节或 HTTP 流量；本轮未保存逐 API 返回的独立字节测量。
四条 actor 时间之和为 93.030 秒，scorer 为 2.964 秒，不代表完整实验墙钟。
旧任务 scripted 守卫预检另计，零 provider/目标尝试，不混入正式四条成本。

冻结计划的内容指纹为
`41ee9a3457be6e0fd08d8369bb8135402375e8cf2846681cd4483d43acd29c9a`。
`audit.json` 为 `status=ok`，文件 SHA-256 为
`1b784fcc03513b216f581d15b318aac320515c0b6647e3c6d75dffc76deda6d1`。
分析器、原生日志核验入口及其 `--check` 只读复算均通过。
另一次不导入调度器/分析器的独立核算确认全部 **242 个原始产物哈希**和完整清单一致，
22 份 Responses 请求/完成响应/SSE、原生 LM 输入输出与 usage、82 次 API 序列逐项一致。
四个 actor 和四个 scorer 的八个 PID 各异，私有路径触发为零，scorer 无模型凭证。

冻结前修正与原件也保留：公开 API 摘录首次经 JavaScript 转存导致七处 int64
默认值舍入，随后用 Python 原样重建，14 个摘录逐字段匹配官方合同；
新调度器额外的 HTTPS 限制曾使 prepare 在创建目标配置和请求前失败，
修复为接受合法 HTTP/HTTPS，并保留旧版本、失败说明和新 32 项纯 fixture 结果。
这些是准备阶段修正，不是被覆盖或重试的正式任务。
最终代码绑定的 32 项 fixture、进程组清理、零 provider 的原生 actor/scorer
守卫预检均通过。既有冻结 episode/study/prefix/content 执行模块未作本轮修改。
本轮 repository manifest 测试 14 passed；manifest 核查 267 个必需路径，
wheel 的 138 项必需内容全部存在。文档链接、release safety、cleanliness 均通过。
链接检查沿用本地证据声明策略，670 份文档中仍有 638 个已声明的外置目标不随仓库提供，
不将该检查解释为自包含复现验证。交付原始输出记录于外置 `delivery-verification.json`。

## 原件

外置目录为资料根下的 `appworld-next-candidate-screen-20261017/`。
`need-map.md`、`contract.json`、`public-inputs.json`、`selection-review.json`
保存预选、公开合同、逐任务官方身份核对和独立只读审查；
`.deep-research/` 保存已读资料、证据卡和每个必答问题的边界。
`plan.json`、`implementation/`、`configs/` 保存冻结身份及执行代码归档；
`runs/` 和各独立 `worlds/` 保存请求/响应/usage、actions、原生日志及终态评分 aggregate。
`audit.json`、`native-log-crosscheck.json`、`semantic-review.json` 分别保存
成本与原始产物、原生日志对应关系和公开语义判断。
大型原件只在该外置目录，仓库报告不是自包含复现包；复算需要同一冻结环境和这些原件。

```bash
# 以下命令仅核验现有产物，不再次运行任务或评分。
python /path/to/appworld-next-candidate-screen-20261017/launch.py check
python /path/to/appworld-next-candidate-screen-20261017/analyze.py --check
python /path/to/appworld-next-candidate-screen-20261017/verify_native_logs.py --check
```
