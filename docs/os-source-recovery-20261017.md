# OS 294 来源侧模型恢复

2026-10-17。在[格式配对诊断](os-294-format-diagnostics-20261017.md)后另冻协议，
完成 `294-replay → 294-recovery`：原动作重放仍为 `incorrect`，
同一模型仅收到一次固定失败反馈后自行修复，原生评分为 `correct`。
本轮建立了一次选定来源上的模型恢复观察，尚未测量历史经验或迁移收益。

## 协议与信息边界

合同 SHA-256 为 `a6b3362e478b0ffe8d99019ade5def48d6d87437a1e4f7f7512d1bfd778f373f`。
固定两条流程、最多两个容器与两次终态评分，零自动重试、替题或新增来源。
先逐字重放 v2 保存的 Bash，逐字核对其公开 OS 响应；
随后在原 finish 和任何评分前提交文件系统快照，再重放原 finish 并评分。
只有该次结果为 `incorrect` 才恢复；`correct` 则不发模型请求，
unknown 或基础设施错误则停止后续流程。

恢复从快照创建新容器，校验初始化命令哈希后仅跳过一次初始化。
新建 running session 显式恢复原六条公开消息和已用两轮，
不重新执行历史 Bash 或 finish，也不继续已终结的旧 session。
模型只额外收到以下固定反馈：

> Source-task feedback: the immediately preceding finished attempt was evaluated as incorrect. Its filesystem checkpoint from before evaluation has been restored. Continue this task using the available actions. No evaluator details are provided.

不发送格式诊断、scalar 成功轨迹、人工修复、预期输出或评分器细节。
原任务及原公开历史中的路径、数值原样保留。
研究分析只读取公开轨迹、哈希、元数据与评分 aggregate；
未读取真实初始化、gold、评分脚本内容或原始任务数据。

沿用 `gpt-6.1-sol`、Responses、low、每次最多 4,096 output tokens、
16,384 framing 预留和零隐式重试。
原总预算为 40 次请求／40 轮、250,000 tokens、1,200 秒；
扣除历史两次请求／两轮、10,046 tokens、7.4046 秒后，
本轮恢复最多 38 次新请求／动作、239,954 tokens、1,192 秒。
native 总轮数仍为 40，恢复起点为第 2 轮。
历史 provider 消耗只扣逻辑预算，不重复记入新增物理成本。

容器无网络、宿主挂载、Docker socket 或模型凭证，
沿用固定基础镜像和源码，限制为 512 MiB、0.5 CPU、128 PIDs。
文件系统快照不恢复历史进程、时钟或 RNG，也不声称重建了已销毁的历史世界。

## 预检与审查

最终 **105 项单元测试通过**，覆盖公开上下文恢复、已用轮数、固定反馈、
重复初始化拒绝、预算扣除、无重试、未知 usage、启动失败和评分异常记账。
未知用量保留 `null`；评分尝试数与实际终态 aggregate 回执数分别记录。

两个独立进程的自造原生 fixture 均绑定最终代码和输入哈希：

- `incorrect-baseline-recovery`：重放 `incorrect`、恢复 `correct`，两次 scripted 请求。
- `already-correct-stop`：重放 `correct`，恢复未启动、零模型请求。

自造行数 `[2, 4, 1, 3, 1, 2]` 合计 13，独立于真实 294。
合成评分器在评分时改坏文件并留下标记；恢复动作核对标记缺失、
输入内容与原七行报告仍在，证明恢复的是评分前快照。
私有 canary 未进入公开消息或请求，gold 误执行检测通过，所有资源已清理。

开发期一次快照输出解析校验失败及较早预检原件均保留，未触发真实模型。
包括最终预检在内，共六次合成预检、九条已启动 fixture 流程、
六次 scripted 请求和八次合成评分尝试，全部排除在真实任务与 provider 账本之外。
最终 105 项覆盖不与较早 89／104 项测试数量累加。

运行前另一 agent 审查并绑定最终代码、输入、测试和两项完整预检，
worker 作者另行复核主 runner 的异常路径。
审计作者参与了固定八来源的公开分类，属于分工审查，
并非所有组件均由无作者关联的人员复核。

## 真实观察

| Lane | 原生结果 | Bash | Finish | 终态评分 | 新模型请求 |
| --- | --- | ---: | ---: | ---: | ---: |
| `294-replay` | `incorrect` | 1 | 1 | 1 | 0 |
| `294-recovery` | `correct` | 1 | 1 | 1 | 2 |

原重放的六条公开消息与历史逐字一致，输出仍为七行 `wc` 报告。
恢复模型在首个新响应中自行决定只保存总行数，执行：

```bash
cat /data/file{1..6}.txt | wc -l > /data/total.txt
cat /data/total.txt
```

公开响应为 `18\n`，随后模型 finish；原生评分 `correct`，总 native rounds 为 4。
这条修复由本次模型生成，未从手工 scalar 诊断注入，也未将 18 硬编码为写入命令。

正式批次仅启动一次，两条均完成，无 unknown、重试、未启动项或基础设施错误。
原始回执为两次隔离审计、一次初始化、一次快照恢复、两次 Bash、两次终态评分。
新旧容器身份不同且创建／删除闭合，快照及两个容器均已清理，实时查询无残留。
请求上下文、provider model、预留预算、`response.completed` 终态及原始 usage 均经复算。

新增 **2 次模型请求、10,479 tokens**，包括 10,336 input、143 output；usage 完整。
原历史两次请求及本轮恢复合计只占逻辑预算四次请求、20,525 tokens。
重放及恢复墙钟分别约 1.87／8.69 秒；物理重建与历史消耗分别记账。
OS 各批累计 **20 次请求、102,953 tokens**（99,936 input、3,017 output），
18 条登记、17 条启动，仍为八个唯一来源 ID；美元未知，保持 `null`。

## 结论与下一门槛

本轮支持“已选中的重建来源失败能在 aggregate-only feedback 后被同模型修复”。
没有新的无反馈对照、重复 seed 或经验注入，因此不能把前后成功变化
解释为反馈的因果收益，也不能算成历史经验提升了另一个任务的表现。
该来源先前已有已知失败及手工诊断，选择偏差和单次观察仍限制外推。

固定八来源只读审计确认：265 原本已用 scalar 并正确，不能弱化其基线制造缺口；
203 仍是未解释的条件复制／aggregate 差异，不能硬归为格式失败。
当前同类格式缺口组、手工支持修复组及已观察模型恢复组各为 1；
重复 294、不同计数 fixture 和多次初始化都不增加独立来源组。
经验构建与迁移门槛仍为 `gate=false`。

下一阶段先形成另一个不同来源状态组中同类自然缺口及模型修复的独立证据，
或另测等价成本机会，再冻结源／目标分离、同信息文档及通用提醒控制。
本轮不追加来源、构建经验或运行目标比较；
150 条 OS 保留任务和 119 条 FIRE 保留记录均未使用。

## 原件与交付

外置研究目录 `os-source-recovery-20261017/` 保存协议、计划、合同、
105 项测试及开发期档案、两项最终预检、固定来源审计和运行前审查，
以及 `lanes/`、快照／清理回执、`recovery-verification.json`、
`recovery-assessment.json`、运行后公开复核和 `delivery-verification.json`。
旧四批 717／300／250／243 个文件逐文件哈希保持不变。

仓库新增本报告并更新入口、manifest 与 wheel 清单；
大型运行轨迹、外部运行环境、凭据及私有任务数据不进入发布包。
