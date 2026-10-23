# ScienceWorld 经验交付优化

2026-10-20。实现位于 [scienceworld_operation_adapter.py](../scripts/scienceworld_operation_adapter.py)，
离线协议覆盖见 [test_scienceworld_operation_adapter.py](../tests/test_scienceworld_operation_adapter.py)。

本文的“EGAB”是旧实验中采用操作经验的臂标签，具体指下述经验呈现与交付配置。
本适配器的“当前反馈”来自原生执行回执，不调用模型生成决策复查。系统与组件的统一边界见[系统说明](system.md)。

## 修改依据

已有 DeepSeek 三臂开发批次中，baseline、raw、EGAB 成功数分别为 5/6、6/6、6/6。
EGAB 使用 570 步和 5,416,925 token，raw 使用 412 步和 3,743,467 token；
两者成功数相同，EGAB token 高 44.70%。这批任务已看过，不再作为独立确认数据。

实际记录中，EGAB 有 61 次原生解析拒绝或歧义，其中 49 次集中在遗传任务。
该任务第 58、60、62 等步收到要求输入数字的消歧反馈，下一步却重发原命令；
第 75 步发送 `0` 后环境才确认移动种子。旧交付方式每轮追加整条经验，
每一步还重复同一句参数绑定。这些记录不证明经验导致了错误，但支持先优化交付。

同批固定轨迹还出现长串导航重复：n01 第 13–38 步往返 bathroom / kitchen，
第 39–44 步往返 hallway / kitchen；n03 则有 outside / greenhouse 的往返。
n03 使用了 `go outside` 这样的原生别名，只检查 `go to ...` 会漏掉主要重复。
相同移动回执不能证明房间内状态没变，或任务没有进展。

n01 第 62 步 `activate stove` 返回设备损坏消息，原模型随后已经转去取锅、离开厨房。
这说明需要区分“有文本返回”与“交互可恢复”，不证明模型反复激活设备或经验造成错误。

## 当前行为

- `compact` 共享完全相同的参数绑定；多步工具完全相同且全文严格更短时，也共享工具标签。
  保留所有步骤、适用条件、完成检查和退出条件。
  对已有 6 条来源经验，交付文本从 2,436/2,968/2,894/2,792/2,764/3,378 字符
  降至 1,750/2,101/2,027/1,925/1,897/2,330 字符，减少 28.2%–31.4%。
  字符数包含历史经验提示头；这不是 tokenizer 测量或总调用成本预测。
- 使用当前原生观察识别 `Ambiguous request:`、`Unknown action.`、
  `No known action matches that input.` 和明确的数字选择错误。
  出现这些反馈后暂停追加经验，把宿主原 prompt 完整交给模型处理。
  n06 遗传任务第 58 步返回编号选项，第 59 步重发原命令后收到 `Unknown action.`；
  为避免最新拒绝观察覆盖仍有效的选项，若紧接着重试原命令或数字选择无效，
  下一轮会同时呈现原歧义回执、被拒动作与观察，以及相关来源事件 ID，
  并要求模型按环境给出的整数标签作答。运行时不替模型选项；后续实际动作成功时清除此恢复状态。
- 对 `scienceworld.step` 的 `activate`、`turn on`、`deactivate`、`turn off` 命令，
  整条返回匹配 `The <name> appears broken, and can't be activated or deactivated.`
  或 `The <name> is not something that can be activated.` 时，也暂停并呈现原始动作和观察。
  这两个完整模板来自 ScienceWorld 1.3.0 的 `ActionActivate.scala`；不匹配普通描述中的否定词，
  `look`、数字消歧、其他工具及 `already activated/deactivated` 不参加设备约束检测。
  `native_action_constraint` 单独记录该事实，`native_parser_feedback` 继续仅表示解析反馈。
  设备损坏分支原生返回的布尔值为 `true`；此处不推断原生执行失败、任务失败或世界状态不变。
- 最多缓存 12 次连续且有成功移动回执的 `scienceworld.step` 导航，识别 `go ROOM` 和 `go to ROOM`。
  只检查周期 1–4、完整重复 3 次的尾部序列，要求原始动作和原始观察逐项完全相同。
  触发后暂停历史经验，在当前反馈中列出一轮原始动作/观察、重复次数及全部来源执行事件 ID；
  继续重复时只替换这一个窗口，不累积多条提醒。检测不读取分数或模型自报，也不禁用或改写动作。
  非导航、未确认移动、解析反馈、异常或缺失观察均清空窗口；等待、浇水等不参加检测。
- 工具异常同样暂停；缺失或空观察不解除暂停。后续真实非空观察不含解析反馈、
  未命中设备约束、未触发导航重复，且宿主未明确给出未知或尚未就绪时恢复，
  同时重新检查条件、阶段、工具与剩余预算。
  恢复不表示任务成功，导航重复也不表示任务无进展。
- 宿主 `checks.interaction_ready` 与原生判断共同决定就绪：任一为 `False` 都暂停；
  两者均明确为 `True` 才解除已有暂停；任一为 `None` 且没有 `False` 时保留原状态。
  宿主省略此键时沿用原生判断。宿主单独报告 `False` 且有非空实际观察时，
  当前反馈 `kind` 为 `host_interaction_not_ready`。所有传入检查值先校验，再合并原生字段；
  被覆盖的保留字段也必须是布尔值或 `None`。
- 暂停时将最近一次真实解析反馈、设备约束、宿主未就绪观察或导航重复序列放到请求末尾，作为当前上下文；
  `selection.current_feedback` 单独记录执行事件 ID、内容哈希、字符数和预算结果，不计为历史经验。
  新反馈替换旧反馈，执行异常或缺失观察清除旧选项；模型回复不会更新这一原生观察。
  导航重复的 `kind` 为 `navigation_cycle`，执行检查中的 `repeated_navigation` 为 `true`。
  当前反馈 JSON 使用紧凑格式，保留所有字段、数组顺序和字符串原文，包括选项内的空格及换行。
  独立预算 `max_feedback_chars=4096` 包含标题、JSON 格式和全部选项，超预算整段跳过；设为 `0` 可关闭聚焦。
- 每次请求仅保留最终 prompt 哈希；完整输入交由宿主记录，减少每轮再保留全部历史的内存开销。
  检索分数和同一经验库/格式的呈现文本可复用；每轮仍重检当前适用性和预算，模型收到的文本不变。
- 保留原动作、模型输出和全部实际执行记录；不替模型选数字，不改写命令，不增加模型调用。

## 接入

新宿主直接使用以下 runtime；宿主继续负责原生解析、执行、调用预算和完整请求记录。

```python
from scripts.scienceworld_operation_adapter import ScienceWorldOperationRuntime

runtime = ScienceWorldOperationRuntime(
    bank, task_id=task_id, task_group_id=task_group_id,
    environment_id=environment_id, query=current_goal, split="evaluation",
    sink=save_event, max_feedback_chars=4096,
    detect_navigation_cycles=True,
)
prepared = runtime.prepare(original_prompt, current_host_state)
runtime.submit(prepared["call_id"])
response = model.generate(prepared["prompt"])
action = native_parse(response)
runtime.response(prepared["call_id"], response, proposed_action=action)
observation = native_execute(action)
runtime.action(prepared["call_id"], action, observation)
```

`action` 沿用 `{"tool": "scienceworld.step", "arguments": {"command": command}}`；
`current_host_state` 沿用[操作经验组件](operation-memory.md)的真实宿主状态契约。
执行异常应先用 `runtime.action(..., error_type=type(exc).__name__)` 记录，再交由宿主处理。
模型或原 parser 异常同样沿用组件的异常记录约定，不自动重试。

每轮传入由宿主状态和历史生成的原始 prompt；经验由 runtime 当轮选择和追加。
旧 ScienceWorld 宿主读取的 `initial_selection` 接口继续保留，`retained_brief` 始终为空，
以免旁路保留上轮经验。新运行应直接传入此类，并在新配置中将 EGAB 格式设为 `compact`；
不要再套旧的首轮选择 wrapper。`raw` 也可传入同一类并显式设 `format="raw"`，
以便后续控制两臂使用同一交付策略。

若要区分经验增益与反馈聚焦的作用，baseline 也应共享相同的当前反馈。
可将 `build_bank({"schema": DRAFT_SCHEMA, "items": []}, source_root)` 构建的空 bank
交给此 runtime：不注入历史经验，但保留同样的反馈处理；另一种对照是所有臂统一设 `max_feedback_chars=0`。
导航检测也应在各臂统一设置；`detect_navigation_cycles=False` 同时关闭检测、导航暂停和导航反馈，
保留解析、设备约束和宿主就绪判断。`max_feedback_chars=0` 只关闭反馈文本，不关闭暂停，因此不等价于关闭导航检测。
仅比较带聚焦的 EGAB 与未带聚焦的 baseline，只能评价整套系统的变化。

## 后续真实开发诊断

反馈和 compact 交付的三任务 DeepSeek 批次已完成：baseline、raw、EGAB 成功数分别为
2/3、1/3、2/3，平均分为 73.00、41.67、80.33；总调用为 82、299、358，
累计 token 为 421,673、2,569,031、3,276,798。不能据此认为 EGAB 更省预算。

遗传任务三臂都因单次 reasoning 达到 8,192 输出 token、未返回动作而终止，
不是总调用或总 token 耗尽。在第 18 个实际动作处 EGAB 与 baseline 均为 19 分，
第 39 个实际动作处 EGAB 与 raw 均为 25 分。最终 41/19/25 分并非相同行动数的比较。

轨迹还暴露了共同宿主的问题：历史只包含动作直接回执，免费 `look` 和背包观察
只保留当前快照。沸腾任务 EGAB 第 11 步已见厨房通往 hallway 的出口，
但稍后 outside 的 prompt 不再有这项历史观察；第 192 步才打开该出口。
遗传任务第 33 步已见亲本的 `medium blue flower`，后续 prompt 中也消失了。
这些遗漏不能证明是重复行动的全部原因，但必须先修正再讨论经验增益。

[scienceworld_history.py](../scripts/scienceworld_history.py) 提供共同历史渲染器：
按时间保留每个位置首次 `look` 原文与后续逐行变化，背包同理；完全未变时省略，
变化表示更长时保存完整原文。保留旧记录、重复行和原文空白，不推断世界状态、
选择动作或读取隐藏字段。宿主另外继续提供最新完整公共快照。
该修复同时供 baseline 和经验臂使用，不属于 EGAB 独有的经验改进。

后续四 episode 使用两个已看过的任务作为开发诊断，各跑 baseline 与 EGAB。
两臂统一保留公共观察历史；模型、训练示范、经验库与上限沿用上一完整批次。
报告同时列出相同调用数、累计 token 上限下的分数。这些任务已检查，
前后单次运行的差异不能当作总体效果或独立确认结果。

最初尝试的 `thinking=disabled` 请求仍被服务报告为 83 个 reasoning token，
配置探测在 1 次调用、2,023 token、未执行动作时停止。该配置与故障记录保留，
V2 使用此前已验证的 thinking-enabled 配置，不重用故障记录冒充有效运行。

旧实验文件、结果和冻结哈希不作修改。新实验位于本机
外部研究目录 `scienceworld-public-history-v2-20261020/`。

### 公共历史修复后的结果

四个 DeepSeek episode 已全部完成，模型和单 episode 上限与上一完整批次一致。
两项任务的 baseline / EGAB 初始公共状态和训练示范哈希分别相同，
所有调用都有完整用量和相同的 `deepseek-flash` 返回身份。

| 任务 | 臂 | 分数 | 调用 | 累计 token | 停止原因 |
| --- | --- | ---: | ---: | ---: | --- |
| boil / 29 | baseline | 100 | 34 | 141,611 | 成功 |
| boil / 29 | EGAB | 100 | 30 | 124,558 | 成功 |
| genetics / 449 | baseline | 15 | 13 | 141,481 | 单次 reasoning 输出截断 |
| genetics / 449 | EGAB | 34 | 80 | 1,176,629 | 单次 reasoning 输出截断 |

沸腾任务中 EGAB 比本轮 baseline 少 4 次调用、12.04% token；
上一批同任务的 EGAB 为 208 次调用、1,598,331 token，长串导航没有重现。
这是已检查任务上的单次开发结果，不用于总体效果或独立统计推断。

遗传任务的最终 EGAB 请求仍保留两亲本的花型，且有完整当前消歧选项；
历史遗漏已修复，但任务仍未完成。两臂终止请求均 HTTP 200、
`finish_reason=length`、正文为空，8,192 个 completion token 全用于 reasoning。
EGAB 实际执行 79 步，baseline 仅 12 步；在相同前 12 步处是 17 对 15 分。
因此，最终 34 对 15 分混合了行动数量和截断时点，不能宣称是经验收益。

下一项需要排除的共同测量问题是单次输出截断；在解决该问题前不继续扩大确认批次。
新实验同时输出相同调用数和 token 上限下的分数，对未达到上限即失败的运行标为 `n/a`。
本轮有效四 episode 共 157 次调用、1,584,279 token；加上前述中止配置探测，
实际共 158 次调用、1,586,302 token。

### 单次输出预算校准后的结果

两条此前截断的请求各回放一次，只将请求 `max_tokens` 从 8,192 改为 32,768，
HTTP 超时和外部硬截止均为 600 秒。两条均返回可解析动作，共 2 次调用、
34,989 token、0 个环境动作；未重试、未接回旧 episode。
两次实际输出均低于旧上限，校准只支持请求可行性，不能将成功回放归因于增大上限。

随后用上述共同设置、新 JVM 和原经验库，对 genetics / 449 各重新跑一次，
每组仍最多 250 次调用、200 万 token、2,400 秒。

| 指标 | baseline | EGAB |
| --- | ---: | ---: |
| 原生得分 | 100 | 100 |
| 调用 / 执行动作 | 67 / 67 | 70 / 70 |
| 输入 token | 859,833 | 945,497 |
| 输出 token（含 reasoning） | 115,173 | 22,718 |
| 其中 reasoning token | 112,714 | 20,034 |
| 总 token | 975,006 | 968,215 |
| 耗时（秒） | 1,514.407 | 420.126 |

本轮没有截断或超时，baseline 第 40 次请求输出 11,051 token 后正常返回动作，
确实使用了旧上限以外的空间。EGAB 多 3 次调用，总 token 仅少 0.70%；
reasoning token 少约 82.2%，但输入 token 多约 10.0%。两组都成功，
各一次已见开发变体不足以确认稳定收益，推理和时延信号需要在未见变体上复验。

两组在第 30 / 50 / 67 次调用处分别为 23/28/100 与 23/29/33 分。
按累计实际 token 截取的前缀只是本次轨迹的观察结果；transport 发请求前会预留输入、
缩减输出，不能把这些前缀当作以较低总预算独立重跑的结果。

源码和输入冻结哈希、初始公共状态、训练示范和动作模板核对通过，137 次响应
用量完整、模型身份均为 `deepseek-flash`，控制器退出码 0。
新两集共 1,943,221 token；加独立校准为 139 次调用、1,978,210 token。
旧失败记录不替换，新实验位于本机
外部研究目录 `scienceworld-output-budget-v3-20261020/`，
完整解释见其中 `diagnosis.zh.md`；配置 SHA256 为
`42928fbe5461a658e842a420f0ce2b3ba52788ad111312afb9258916ca179f68`。
