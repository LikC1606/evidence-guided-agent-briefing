# v11 咨询准备改造后的公开切片检查

日期：2026-10-23。以下为人工检查，不是原生评分或成功率。

正式调用与回放共用配置、预算快照、advice 序列化及 actor_context；默认不传历史 candidate。固定 Qwen2.5-7B、greedy、512 token，helper 每次最多两步、20 秒，整题六次调用、三次咨询。每个切片从此前公开 QUERY 回执重建经验，使用新的预算和截止时刻；不恢复旧 ASK、建议、非法动作、已消耗调用或已讨论状态。因此不能把它称为 v10 会话的精确续跑。

两个输出目录的 18 份源码哈希均与本次实现匹配，详见各目录 inspection.json。所有 next action 均未执行，没有原生评分、完整 benchmark 或 baseline 重跑。

| 模式 | helper / actor 调用 | 总 token | 请求耗时（含启动） | worker 生成耗时 |
| --- | ---: | ---: | ---: | ---: |
| 三个正式配置公开切片 | 1 / 3 | 14,322 | 11.83 秒 | 4.15 秒 |
| 独立 q10 candidate diagnostic | 1 / 1 | 6,159 | 8.90 秒 | 1.75 秒 |

主实验记录为 [summary.json](summary.json)、[calls.jsonl](calls.jsonl)、[inspection.json](inspection.json)。独立候选诊断为 [summary.json](../brief-v11-prepared-candidate-20261023/summary.json) 和 [逐调用记录](../brief-v11-prepared-candidate-20261023/calls.jsonl)。两次新 helper 请求均只提供 calculate 和 respond_to_main_agent；零回读调用，正文来源标题无重复。

| 切片 | 真实输出与人工判断 |
| --- | --- |
| q10，7 QUERY，无 candidate | 没有候选矛盾，当前 COUNT 成功，检索的新 fdbk_g1 资料与任务/最近查询无精确关联，因此 brief 静默，零 helper。actor 提议重新按 main_cat 统计 items_g1，没有推进 brand。静默减少无关咨询，不能证明任务推进。 |
| q29，14 QUERY | 当前目标明确为 O14 的 `ERROR: no such column: name`，关联 product_attributes_g3 的 Q27:O3。helper 一次直接交付，却把该局部错误泛化为所有表都没有 name；建议检查某表 body，未给精确查询。它引用六个来源并交付依赖，status=ok 只证明合法交付。actor 提议用 vrf=0/1 替代文本 verified_status，仍使用 items_g1 不存在的 item_id，遗漏一位小数舍入和空字符串排除，并猜测类别/状态编码。 |
| q29，15 QUERY | 查询预算为零，brief 静默；actor 提议 ANSWER -2.0，未执行或评分。 |
| q10，独立候选诊断 | 历史 candidate 含 `SELECT brand FROM items_g3 ...`。输入已指出完整 schema 不含 brand、来源 O4，并要求改变已被反驳的假设。helper 引用 O4 正确说没有 brand，接着又建议执行该查询“确认缺列并得到答案”；actor 继续提议 SELECT brand。这是同条建议的推理矛盾，不是来源未展示或缺少引用。 |

改造消除了这两次咨询中可见来源的冗余回读，并减少输入正文重复。原有第二轮用了三步/60 秒且传入旧 candidate，本轮的默认调用合同和输入均已改变；不能把调用/token 差值归因为单一改动，也不能报告原生收益。

剩余问题集中在建议内容与任务关联：q29 聚焦最新但偏离任务的局部错误后，模型仍未把已知结构转成有区分力的动作；q10 明示矛盾后依然同时断言缺列并推荐原失败方案。原题、字段类型、明确目标和来源都已可见，合法交付仍不等于有用建议。当前证据不足以确认原因是模型能力、提示或目标选择中的哪一项，也不足以证明经验净收益。
