# AppWorld 四臂内容协议与原生离线预检

2026-10-17。承接[批量候选的目标自然基线](appworld-bulk-target-baselines-20261017.md)，
新增显式 v2 开发协议，冻结两个任务、四臂及每条的纯文档前缀。
八个组合的原生离线预检均通过：重放 16 次历史 execute、56 次文档 API，
构造并截停 8 个真实格式的续跑请求，零 provider 调用、零新增任务动作、零评分。
**这验证了可比的协议和请求构造，没有测量 agent 或经验收益。**

## 四臂与归因

| 实验臂 | 首次续跑输入增量 | 完整增量 UTF-8 字节 |
| --- | --- | ---: |
| `NO_MEMORY` | 空；仍消耗同位置的一次机会 | 0 |
| `GENERIC_REMINDER` | 匹配长度的通用核验提醒，不含具体接口策略 | 1,212 |
| `DOC_STRATEGY` | 文档策略来源标签及共享正文 | 1,210 |
| `SOURCE_EXPERIENCE` | 历史公开 API 诊断来源标签及共享正文 | 1,220 |

两策略的正文逐字相同，共 1,147 字节；通用提醒正文 1,153 字节。
两策略仅来源 wrapper 不同，经验标签多 10 字节，实际输入 allowance 据此记账。
它们与无记忆/通用提醒的比较检验这份具体操作建议，
两策略之间只检验来源标签与 framing，不能识别历史独有内容的收益。
即使经验臂胜出，也不能据此宣称自动历史学习、一般迁移或选择器有效。

正文建议在大量有效歌曲需要 liked 状态时，评估完整 liked 列表及按 ID 求成员关系；
要求同一账户、稳定状态、从第零页直到成功空页，错误或未完成扫描不能推出不存在。
它只替代 liked 字段，review、个人评分及其他详情仍需各自来源。
少量目标、大 liked 集合、状态变化或额外详情需求可能使缓存的逐对象查询更合适；
API 少不意味着模型 tokens 更低或任务更成功。

正文不含目标 ID、数量、评分结果、动作答案或预期节省值。
六句各自绑定精确 JSON pointer/value，共 33 处；
依据来自[来源诊断](appworld-bulk-state-20261017.md)的公开合同及实际只读操作。
完整分页与稳定性是适用前提，规模成本是条件推断，不伪装成 API 的额外保证。
源诊断是人工编写的公开 API 探针，不是模型自动提炼的历史经验。

## 前缀与预算

两个任务都选 `before_call=3`，只重放前两次真实模型响应及其文档 execute。
冻结只读取这些原始请求/响应/计时、前两条行动及第三次请求，
不读取第三次响应、后续动作、最终数据库或评分。
前缀请求、响应等还对照上一轮已封存的 baseline audit 哈希；
行动内容由不可变请求/响应、静态文档 API 序列和原生历史严格约束。
尚未登录、读取业务库存或修改业务状态。

| 任务 | 角色 | 历史 calls / execute / API | 历史 tokens | 剩余 calls / execute / API | 剩余 tokens |
| --- | --- | --- | ---: | --- | ---: |
| `692c77d_2` | 仅此题允许同来源场景的开发例外 | 2 / 2 / 7 | 15,256 | 38 / 38 / 793 | 234,744 |
| `aa8502b_2` | 已自然使用批量方法的阴性回归 | 2 / 2 / 7 | 15,719 | 38 / 38 / 793 | 234,281 |

原配置没有 memory 字段，v2 明确记录 `bare_baseline_config_without_memory`，
绑定原计划 `dbea8782a11d86b27577bad265bc8dd6a9063901cd85ebebd2ddd2b1691cf31b`，
不补造旧配置，也不套用旧 playlist gate。
严格 v1 文档 capsule 与重放器继续复用，旧协议与旧拒绝条件没有修改。

续跑墙钟统一新设 1,200 秒，不称为历史剩余墙钟；重建另设 120 秒并单列成本。
保留原非墙钟预算、每次 execute 的 200 API/60 秒和最多 4,096 output tokens。
完整 brief 计入首请求输入的保守 UTF-8 allowance；这不是实际 tokenizer 测量。
八个构造请求均保留完整 4,096 output allowance。
模型配置沿用 `gpt-6.1-sol`、Responses、low、stream=true、store=false；
环境 seed 123，provider 没有受控 seed，不声称确定性采样。

## 原生预检证据

每个组合用独立解释器进程、runtime、cache、HOME 和 experiment。
实际数据树与原基线 manifest 的 realpath 绑定，数据库只用于文件哈希。
实际原生 prompt、parser、历史响应、代码、输出、API 请求序列和 namespace 全部核对；
边界还比较 checkpoint 文件哈希、Python RNG、消息、计数和剩余预算。
同任务四臂的完整边界一致，未把两个不同任务的状态强求相同。

继续调用旧 `RecordedTransport` 构造实际请求和 token allowance，
保存 request、一次 prepare/submit 回执及无发送标记后，在 provider 边界截停。
没有提供新的真实或模拟 assistant 响应，原生持久消息没有被 brief 污染。
每条一次机会；无记忆交付 0 次，其他各交付 1 次到构造的请求，
不把“构造/提交给 transport”写成“provider 已接收”。

最终 `preflight-v2`：8/8 verified，0 failed、0 not-started，约 50.4 秒；
8 captured requests、16 历史 execute、56 重建文档 API、0 新 provider tokens。
网络、私有路径、GT loader 守卫触发均为 0；`load_ground_truth=False`。
守卫属于本地集成防护，不是操作系统级沙箱。
重放的历史 usage 只从原响应读取，不冒充新增 provider 成本。

首版 `preflight-v1` 在第一条环境初始化时失败：
上游将路径中的 `memory` 字符串视为非法，命中了 `no_memory` 输出目录。
该次 0 execute/API/capture/provider，后七条未启动；原计划与失败原件完整保留。
新版本将运行编号改为数字，实验标签仍在 metadata 中，重新冻结后通过。
没有替换任务、修改内容、重试模型请求或覆盖失败。

## 冻结、检查与后续

有效冻结计划为 `frozen-v2-r2/plan.json`，指纹：
`b92cecfb48d421cb3fc9d09322922fb43c96145339791f18fb18ac1366e3000d`。
最终预检内容指纹：
`7e2df59a54ca61ce68928847ba36278e5cd700b787316ae618e0f4f532345cf8`。
绑定 130 code、74 data、31 provenance 文件及解释器/依赖；
代码、来源和完整文本归档，数据只保留身份。
每条前后身份审计及独立只读原件复算通过。

独立入口为 `scripts/appworld_content_protocol.py`，不加入旧 study 的 live 调度：

```bash
python scripts/appworld_content_protocol.py freeze --spec /path/to/spec.json --out /path/to/fresh-freeze
python scripts/appworld_content_protocol.py audit --plan /path/to/fresh-freeze/plan.json
python scripts/appworld_content_protocol.py preflight --plan /path/to/fresh-freeze/plan.json --out /path/to/fresh-preflight
```

运行环境需既有固定 AppWorld 安装和数据；输出路径须全新，避免包含 `memory`。
本地原件外置于资料根目录 `appworld-bulk-content-v2-20261017/`，包括
`spec.json`、`content.json`、两版冻结/预检、逐条原生记录、
`semantic-review.json` 和 `delivery-verification.json`。

下一阶段才实现并运行正式四臂续跑，使用本次边界作为运行前拒绝条件，
保留全部失败、阴性结果、unknown usage 及未启动项，遇基础设施/provider/身份异常停止后续。
需独立评分，并测量具体建议采用、完整成功、实际 API 和 provider tokens；
当前工具尚不提供这个 live runner，也没有新增完整任务比较。
本轮未使用 FIRE 的 119 条保留记录，未提交或推送。
