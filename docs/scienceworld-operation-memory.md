# ScienceWorld 经验交付优化

2026-10-20。实现位于 [scienceworld_operation_adapter.py](../scripts/scienceworld_operation_adapter.py)，
离线协议覆盖见 [test_scienceworld_operation_adapter.py](../tests/test_scienceworld_operation_adapter.py)。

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

旧实验文件、结果和冻结哈希不作修改。当前验证仅覆盖离线行为及既有经验的文本长度，
未运行新模型实验，尚未证明这次优化能减少解析错误、token 或提高任务成功率。
