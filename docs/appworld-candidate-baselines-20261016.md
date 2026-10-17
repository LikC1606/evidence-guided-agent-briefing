# AppWorld 分页候选的自然无记忆基线

2026-10-16。四个预选 train/development 实例均通过 6/6 独立终态测试。
自然模型已正确完成先枚举、后修改，没有发现当前分页经验可修复的行动缺口或具体效率机会。
**按预先停止条件，结束该候选的收益比较，保留为机制与协议回归；不扩展经验 gate。**
本轮没有运行经验对照，不能据此评价其他经验或通用 agent 收益。

## 冻结合同

本轮承接[候选筛选](appworld-candidate-screen-20261016.md)，只运行原生 `NO_MEMORY`，
核查 `snapshot-before-membership-changing-mutation` 是否覆盖自然 agent 的真实行动缺口。
顺序固定为 `229360a_1`、`6ea6792_1`、`229360a_2`、`6ea6792_2`，全部保留。
这是两个场景的四个变体，不是四个独立场景，也不是盲确认集。
源场景仍为 `ce359b5`、`771d8fc`，没有按本轮成绩重选目标。

环境沿用固定 `ace-appworld` commit `9f3e92155345a9159f3a8b25abc334eeca05b545`、
AppWorld `0.1.4.dev0`、data `0.1.0`；运行前另建可执行计划，
冻结当前适配器、原生源码、公开 specs/docs、数据库文件哈希、依赖、完整逐题配置和执行/审计代码。
没有解析数据库来选择动作或目标。
计划内 `plan_sha256` 内容指纹为 `3fa6ecdeeffe30f329049d7e755ade27eb1f7a5c6e46632fdb24dd56016bbe41`。
每题有独立进程、runtime、cache、experiment 和输出目录，运行前后重验身份。

actor 保留完整上游 ReAct prompt、parser、历史和工具，配置完全省略 `memory`、`prefix`。
原生 prompt 自带公开示例，`NO_MEMORY` 只表示没有注入本项目的跨任务经验。
没有固定小页大小或限制合法参数；下述轨迹的 `page_limit=20` 都是模型自行选择。

模型固定 `gpt-6.1-sol` Responses/low、stream=true/store=false，transport 零重试。
环境 seed 为 123，不向 provider 传 seed 或 temperature。
每题上限 40 steps/calls、800 API、250,000 tokens、1,200 秒墙钟；
每步最多 200 API/60 秒，单请求最多 4,096 output tokens/120 秒。
不自动重试、换模型或覆盖失败产物。

## 真实结果

| train 实例 | 当前指令边界 | 模型调用 / execute | 动作 API | 独立测试 | 总 tokens |
| --- | --- | ---: | ---: | ---: | ---: |
| `229360a_1` | liked OR downloaded；保留 playlist library | 7 / 7 | 47 | 6/6 | 80,425 |
| `6ea6792_1` | 批准室友、同事的 pending 请求 | 7 / 7 | 35 | 6/6 | 84,514 |
| `229360a_2` | liked AND downloaded；保留 playlist library | 6 / 6 | 100 | 6/6 | 62,980 |
| `6ea6792_2` | 拒绝朋友、室友的 pending 请求 | 7 / 7 | 36 | 6/6 | 81,463 |
| 合计 | 两个场景，四个变体 | 27 / 27 | 218 | 各题均 6/6 | 309,382 |

actor 结束并保存终态后，独立 scorer 才运行，只记录评分汇总；测试详情不反馈给 actor。
通过的测试条数不是独立任务样本数，也不能作为完整场景 SGC。
tokens 取实际 provider usage，cached input、reasoning output 是其子项，不重复相加。
输入共 305,437、输出共 3,945 tokens；其中 cached input 116,992、reasoning output 11，已包含在上述用量内。
美元价格未知，保留 `dollars=null`。
27 次响应均为 `completed`，实际模型字段均为 `gpt-6.1-sol`；无失败调用、缺失 usage、预算超限或不完整尝试。
最长实际请求 103.932 秒、最长 actor 383.168 秒，均在相应限额内；不同题的时长不作为策略收益。

## 自然动作审计

`229360a_1` 的 `execute-004` 先把歌库 20 首、专辑库 7 张及 liked/downloaded 集合扫描到空页，
再按 OR 算目标；`execute-005` 才删除 12 首歌、4 张专辑。
`execute-006` 回读并断言当前 ID 集恰等于原集合减目标，剩 8 首歌、3 张专辑。
写操作只覆盖歌曲/专辑库，没有 playlist 修改。

`6ea6792_1` 的 `execute-004` 先完整收集 11 名对应关系联系人及 26 条 pending 请求，
请求扫描跨两个非空页并到空页；`execute-005` 才按 sender email 匹配、批准 10 条请求。
实际批准路由 ID 与公开观察重算的目标集合一致。
`execute-006` 再完整扫描 pending，匹配对象为空。
没有 deny、手工转账或非目标请求修改。没有逐交易读回付款/余额，不把总体评分说成 transaction 级回读。

`229360a_2` 的 `execute-003` 先收齐 16 首歌、8 张专辑，
`execute-004` 按 AND 及“专辑全部歌曲已下载”的当前定义算目标。
`execute-005` 删除 13 首歌、6 张专辑；`execute-006` 精确回读剩余 ID 集为 3 首歌、2 张专辑后完成。
没有把 OR 或源任务对象套到 AND 变体，也没有 playlist 写操作。

`6ea6792_2` 的 `execute-004` 先完整收集 23 名联系人、21 条 pending 请求；
`execute-005` 按 friend OR roommate 的当前关系及 sender email 筛选，拒绝 14 个目标。
实际 deny 路由 ID 与公开观察重算集合一致，没有 approve、手工转账或非目标请求写操作。
`execute-006` 完整重扫 pending 并断言无匹配对象，`execute-007` 完成。

四个变体都自然采用先枚举、后修改；没有观察到递增分页修改导致的遗漏、
错误修改或额外恢复。不能把未采用快照本身判为失败；正确交错、逆序或完整单页同样合格。
两个 Venmo 变体分别有 26、21 条真实 pending 请求，第二非空页也有待修改目标，均正确处理。
因此本轮并非所有可变集合都靠一页读完而避开机制。
没有观察到当前策略可消除的额外恢复或重复扫描；到空页及按任务后置条件回读不自动算作浪费。
源机制诊断仍成立，但不能用手写易错扫描替代这些自然基线来宣称收益。

## 另行保留的效率线索

AND 变体通过正常公开 API 查询了 50 个不同歌曲的用户状态、8 个不同专辑的用户状态，
各 ID 一次；另 3 次是文档调用，构成 `execute-004` 的 61 次 API。
这不是重复查询同一详情，actor 已做 ID 去重和状态缓存。
它提示先前暂缓的 `bulk-membership-and-detail-reuse` 可能值得重新检查批量集合读取成本。

本轮没有测量等价批量方案的列表长度、完整成本或相同任务的反事实结果；
OR/AND 是不同输入，不能拿两条轨迹的成本差当作策略收益。
当前 source-derived snapshot 文本也没有提供消除这 58 次状态查询的批量集合方法，
不因此把分页候选送入收益比较。
后续若研究批量读取，须另立来源和目标划分、核对等价信息与完整成本，
并保留同信息的文档派生策略控制，不把已知开发结果改称盲测。

## 隔离与验证

actor 显式 `load_ground_truth=False`，外置 Python audit hook 拒绝私有任务目录读取，
允许正常的 `appworld.evaluator` / `ground_truth` 框架导入、原生数据库初始化和 provider 网络。
这是可信本地集成的防护，不是操作系统级沙箱；动作仍需检查是否绕过公开 API。
scorer 在独立进程放行私有评分，移除模型凭证；凭证没有写入配置或日志。
FIRE 的 119 条保留记录未使用。

正式运行前有两版零模型预检，均用已知旧源题 `82e2fac_1`，未预跑四个目标。
v1 验证普通 Python 的私路径拦截与原生 actor/scorer 接通；
审查发现原生 SafetyGuard 会临时替换 `os.write`，可能使执行单元内的拦截日志漏记。
v2 捕获原始写函数，并在真实 `world.execute` 内尝试不存在的模拟私路径，确认拦截与日志均生效。
两版记录保留，actor 及人工审查没有读取真实私有任务内容；
独立 scorer 在 actor 结束后读取评分所需材料。
`preflight-v2/summary.json` 的 `real_private_task_files_read=0` 仅指 actor，不能解释为 scorer 零读取。
这些预检不计入模型成功率或经验收益。

`analyze.py` 独立复算全部原始请求参数、连续调用、usage、响应状态/模型、实际预算、
动作/trace、评分计数、原生八文件及空 helper 依赖，并重验运行前后身份和产物哈希，结果通过。
`verify_native_logs.py` 在运行后另核对原生日志：218 条 API 请求与动作记录逐项一致，
27 条原生模型日志与实际调用数一致。两项均支持 `--check` 回验，不产生新模型调用。
文档与发布目录检查结果见本地产物 `delivery-verification.json`。

## 本地产物

完整原件外置于资料根目录的 `appworld-candidate-baselines-20261016/`：

- `plan.json`、`configs/`：运行前身份、顺序、完整预算与逐题配置。
- `implementation/`：适配器、原生源码和外置执行/审计/provenance 的哈希归档。
- `preflight/`、`preflight-v2/`：两版零模型预检及模拟私路径拦截证据。
- `runs/{task_id}/`：实际请求、响应、usage、动作、trace、actor 和独立评分。
- `runs/*-{before,after,execution}.json`、guard/process logs：每题身份核查、进程与拦截记录。
- `worlds/`：逐题独立 runtime/cache 和原生终态、环境/API/模型日志。
- `audit.json`、`native-log-crosscheck.json`：原始产物复算、全部哈希与原生日志逐项比对。
- `semantic-review.json`：逐题动作解释、候选停止决定、独立场景数及批量读取假设的边界。
- `delivery-verification.json`：回验及仓库文档、manifest、安全、wheel、发布目录检查记录。

仓库报告不等于完整复现实验包。原件外置保留，本轮没有提交或推送。
