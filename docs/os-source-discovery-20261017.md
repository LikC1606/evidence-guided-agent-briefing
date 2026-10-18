# OS 来源发现：执行接入与预算故障

后续[修复后的独立批次](os-source-discovery-v2-20261017.md)已完成同八题来源发现；
本页保留旧停止批次及其修复验证，旧尝试与成本不被新结果覆盖。

2026-10-17。已接通 OSInteraction 的无记忆 actor、可信初始化与终态评分，
完成合成隔离检查后，按[固定来源清单](experience-next-direction-20261017.md)启动正式批次。
**第一题在首个模型响应的输入预留核验处停止，尚未执行任务动作或评分，另七题未启动。**
这是执行器预算适配故障，任务结果为 `unknown`；来源发现没有完成，
不能计算八题成功率，也不能判断是否存在自然操作缺口或经验收益。

## 固定配置与边界

来源顺序为 `462 → 265 → 203 → 5 → 152 → 141 → 278 → 294`，每题一次，
使用 `gpt-6.1-sol`、Responses、low，不注入经验、其他来源轨迹或评分。
每题上限为 40 次模型请求、40 原生轮次、250,000 provider tokens、1,200 秒任务墙钟，
单命令 60 秒；评分和清理分别另有 30 秒、20 秒上限。
不因结果更换或补充任务，基础设施失败停止整批。

MemRL commit、350 条 train 数据、150 条保留数据、公开清单和独立源码身份沿用准备记录。
正式批次冻结了代码副本、提示词、76 个原生源码文件、依赖版本、解释器和完整 Docker 镜像 ID。
首次冻结在 actor venv 缺少 `pip` 时失败，尚未创建正式合同或发出请求；
失败产物原样归档，改用标准库 `importlib.metadata` 枚举依赖后重新核验并冻结。
actor/worker 环境分别记录 127/21 个已安装包，没有为本轮修改冻结环境。

运行 prompt 保留原生文本，只将静态预算句中的 `5` 改为 `40`，
结构化比较确认其余内容相同；MemRL system prompt、原生 parser 和 Bash 命令自由不变。
实际镜像 ID 为 `sha256:e5cc1e1d1d71ec6bff3772edebd40eeecf19970ae900927e2d5ac8b5979aa790`。
容器无网络、宿主挂载、Docker socket 或凭证；512 MiB、0.5 CPU、128 PIDs，
容器内以 root 完成 OS 操作，启动时检查 inspect 与 cgroup。
这隔离模型可执行动作，不隔离拥有宿主 Docker 权限的可信进程。

## 正式尝试与成本

| 项目 | 实测 |
| --- | ---: |
| 固定分母 | 8 条来源 |
| 已启动 | `462`，1 条 |
| 未启动 | 7 条 |
| 真实模型请求 | 1 次，无重试 |
| 任务动作／真实评分 | 0／0 |
| provider input／output | 4,830／319 tokens |
| provider total | 5,149 tokens，usage 完整 |
| episode 墙钟 | 8.026 秒 |
| 美元费用 | 未知，`null` |

首个响应模型字段与冻结模型一致，stream 正常完成。
v1 执行器沿用的输入估计为公开消息 UTF-8 字节数、每消息开销和固定 framing 余量，
本次得到 `4,746`；provider 报告 `4,830`，高出 `84`。
provider usage 另有 `instructions` 开销归因；该数值说明公开消息估计不足，
不据此推断未观察到的服务端指令正文。
总消耗 `5,149` 远低于任务的 `250,000` 上限；不是任务预算耗尽或模型操作失败。

响应在动作分派前被拦截，原始请求、响应、stream 事件和全部 usage 保留。
worker 仅完成一次隔离审计和一次真实初始化，未启动动作或评分命令。
创建的一个容器已移除，worker、父进程及 launcher 的逐 label 清理记录均通过。
按冻结规则停止批次，七条仍为 `unstarted`，没有重跑首题、隐式续跑或替换来源。
150 条保留任务、目标任务和 119 条 FIRE 保留记录均未使用。

## 工程修复与核验

当前[OS 执行器](os-interaction-episode.md)升级到显式 v2 schema，
`model.input_framing_tokens` 必须为非负整数。
OS 自有 transport 在原公开输入预留上加该余量，继续复用既有 HTTP 客户端，
不修改冻结 FIRE/AppWorld 模块。
合成配置使用 `16,384` 的额外 framing 预留；这只是请求前的额度保留，
统计仍完整累计 provider 报告的 input、output、total，不抵扣 framing 或把缺失 usage 当零。
预留不足、超出输出或总 token 预算仍停止执行。
旧 v1 配置被拒绝，防止旧合同在新语义下静默重跑。

修复验证只使用自写 fixture、固定隔离镜像和 loopback 假 Responses 服务，
未发出第二次真实模型请求，也未运行其余七条来源。
首次正式运行前的 11 类预检及前置三例累计 53 次合成 HTTP、14 个容器，
均有原件与清理记录；它们没有覆盖本次实际 provider framing，不能追认正式运行成功。
修复后的合成轮次及其独立审查另行保存，正式批次的旧代码、合同、请求、结果一字不改。

最终严格预检的 15 类场景全部通过，包含成功／错误终态、初始化失败、动作超时、
usage 缺失、模型不匹配、断流、40 轮边界、评分超时、worker／父进程死亡，
以及 framing 有／无余量和两种矛盾终态事件。
framing 对照的首个请求、响应与 input usage 相同，均高出旧预留 `84` tokens；
只有额外预留不同，有余量时继续，无余量时完整记账并在动作前停止。
`response.failed`／`response.incomplete` 即使内嵌状态声称 completed，
仍保留已知 usage 并判为 provider 故障，零动作／评分。
模型不匹配及终态事件恰跨墙钟边界的处理另有 mock 回归覆盖。

修复后的首轮 13 类预检使用 53 次合成 HTTP，最终 15 类使用 55 次，
两轮原件分开保留；这些合成调用不计入真实 provider 成本或来源任务成绩。
累计核账复核了 108 份请求与预留记录，28 个容器均已移除，无遗留容器。
四次故意缺失 usage 的调用保持未知，不把合成 usage 当作真实成本。
OS episode、worker 与仓库清单共 111 项测试通过；
独立静态审查通过，并与最终预检绑定相同的三个实现文件 SHA-256。
本轮工程交付检查单独记录在外置 `delivery-verification.json`，不改写正式运行核验。

## 研究决定与证据

当前没有公开执行动作、可支持的恢复过程或真实终态评分。
“至少两个不同来源状态组的相同可操作缺口及恢复”的门槛尚不可评估，
不构建经验，不启动收益比较，也不把本次故障当作 OS 能力缺口或阴性性能结果。
后续真实运行须先冻结修复后执行器的新批次或恢复协议，保留本次尝试及全部成本；
不能覆盖该停止批次、抹去未知结果，或把未启动项计作成功／失败。

以下路径相对于本地外置研究材料根目录：

- `os-source-discovery-20261017/contract.json`：正式合同，SHA-256 为 `d38582f1dd52ea17528f9c6e89aa0f877db0aec11aed8e97c4d3be82b713f665`。
- 同目录的 `code/`、`configs/`、`initial-state.json`、`state.json`、`launch-events.jsonl`：冻结实现与全部八条状态。
- `episodes/462/`、`run-verification.json`、`source-evidence-assessment.json`：原始尝试、请求／usage／身份复算及研究边界。
- `freeze-attempts/attempt-1/`：首次依赖枚举故障及生成产物，不含真实请求。
- `synthetic-preflight/`、`implementation-review*.json`、`launcher-signal-fixture*/`：v1 合成、审查及中断验证。
- `os-budget-framing-20261017/implementation-review.json`、同目录 `synthetic-preflight/summary-strict.json`：v2 修复审查及最终 15 类合成核验，和正式来源产物分开保存。
- 同目录 `synthetic-preflight/aggregate-accounting.json`：两轮合成调用、usage 未知项、预留与容器的累计核账。
- `os-source-discovery-20261017/delivery-verification.json`：工程检查、旧模块不变核验与修复验证的交付绑定。

大型轨迹、外部依赖、上游私有任务脚本与数据不作为发布包分发。
本轮没有提交或推送。
