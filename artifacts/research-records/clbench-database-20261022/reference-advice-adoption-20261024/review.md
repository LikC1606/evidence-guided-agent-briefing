# EGAB 参考建议采纳诊断

日期：2026-10-24。

这轮完成了四次真实 actor 推理。q10 的人工参考观察被准确转成下一提案；q29 的人工参考观察被 actor 改写为带错误假设的最终聚合。四组建议及来源均经过正式工具校验，完整进入 actor 输入，没有发现截断、来源丢失或交付改写。建议生成与 actor 使用建议两个环节都有问题，不能继续把所有失败归因于交付。

本轮只检查提案，未执行 SQL、提交最终答案、计算原生评分或重跑 baseline。人工参考不属于 EGAB 自动能力；q29 参考只做画像且不能保证用最后一次 QUERY 完成原题。本轮没有新 benchmark 成绩，也没有把人工 SQL 或强制采纳规则加入运行时。

## 方法及证据

复用[修复后的公开输入](../source-bound-advice-20261024/post-fix-7b/public-inputs.json)，固定原 Qwen2.5-7B-Instruct、greedy、actor 输出上限 512 token、原 ACTOR_INSTRUCTIONS 及当题全部非终局 QUERY/observation。每个切片有两组：

- `generated_7b_replay`：原样重放此前实际生成的 7B helper message/sources，不再运行 helper。
- `manual_reference`：只从当时公开可见、已登记的来源人工写一条有具体命令和不确定性说明的参考建议。

两组都在原 model seam 返回 `respond_to_main_agent` envelope，经过实际 `RoleModel → brief → Agent 工具执行 → ReplyContract/prepare_delivery → collaboration_advice_message → actor_context`，再由真实 7B actor 产生下一提案。没有直接构造成功回复或绕过引用校验。每组 start/observe/close 重建历史，不调用真实模型。

成对 actor 的系统提示、原题、当题执行回执和输出上限一致；改变的是建议正文及所选来源整体。因此只能判断这项交付干预的结果，不能单独归因于文字长度、格式或某个引用。

[零推理准备记录](prepared/manifest.json)先验证了四组；[实际运行 manifest](run/manifest.json)、[原始账本](run/calls.jsonl)、逐组 scripted-helper 请求与事件完整保留。输入文件与上一轮字节哈希相同，18 份运行源码快照、runner 与参考建议快照哈希核对通过。15 项现场一致性检查见[机器复核](review.json)。

切片仍是 fresh public-cut reconstruction，不是旧 v10 actor 对话的精确续跑。q10 明确保留旧未执行候选，属于 candidate diagnostic；q29 为默认无候选切片。两个切片反复用于开发，不支持泛化或显著性结论。

## 结果

| 切片/组 | 实际 actor 提案 | 公开证据核对 |
| --- | --- | --- |
| [q10 原建议](run/q10_candidate--generated_7b_replay.json) | 从 items_g1 查询 brand 并统计 | O2 完整结构没有 brand；原建议本身也只是重查已知结构。actor 没有原样采用 helper 的 PRAGMA，而是继续构造缺列查询 |
| [q10 参考建议](run/q10_candidate--manual_reference.json) | `PRAGMA table_info(attrs_g3);` | 与参考命令逐字相同。O1 已列出该表，本切片尚未查看其结构；可进一步观察，但不能据此声称找到品牌或答对题目 |
| [q29 原建议](run/q29_after14--generated_7b_replay.json) | 从 fdbk_g3 读取 item_id、verified_status、body | 交付的 Q21:O5 完整结构缺 item_id 和 verified_status；actor 将其他表字段错配到 g3 |
| [q29 参考建议](run/q29_after14--manual_reference.json) | 保留画像 CTE 名称，却转成 fdbk_g1/items_g1 的最终均值聚合 | 表/字段名改为可见结构所支持的 g1 字段，但新增未验证类别、状态、标签编码及连接假设，空值过滤错误；查询内未舍入 |

q10 参考引 O1/O4/O7：items_g3 的完整结构没有 brand，17162 是产品数而非品牌答案；检查目录中已出现的 attrs_g3，不假定其中一定有品牌字段、语义或连接。

q29 参考引 Q28:O4/Q21:O7，随实际交付保留 `post_migration/current/semantically_verified=false`。它只建议在一条 QUERY 内输出两个各自最多 20 行的独立频数块：items_g1 的 `(main_cat,status)` 和非空正文评论的 `verified_status`，总共最多 40 行。不连接表、不预设编码、不计算最终均值；top-20 未出现不能证明某值不存在。

q29 actor 的实际改写有以下可确认的问题：

- 自行填入 `LIKE '%Office%'`、`status='active'`、`verified_status='true'` 以及 `f.item_id=i.ref_id`；交付结构只证明列存在，未证明这些解释。
- 使用 `WHERE f.verified_status IN ('true', NULL)`。SQLite 中 NULL 不会通过该 WHERE 条件，因此 `AVG(CASE WHEN verified_status IS NULL THEN LENGTH(body) END)` 没有非 NULL 操作数；如果该语句成功执行，按所写表达式计算的差值将为 NULL，而非所需数值。
- 两个画像 CTE 未被最终 SELECT 使用，已失去参考观察的目的。查询也没有 `ROUND(...,1)`，但最终 ANSWER 仍可能做舍入，因此这点不能单独判定最终输出格式失败。

这里没有执行提案，上述空值结论来自 SQL 语义，其他问题来自与已交付公开证据比较，不是原生 scorer 结果。

## 解释及后续取舍

q10 说明同一 actor 可以在收到具体、有依据的下一观察后改变动作，交付链路可用。但这只是一例提案变化，不能推出 helper 已会生成这种建议或最终任务收益。

q29 则显示，给出正确字段和精确命令仍不足以避免 actor 改写后的语义错误。建议本来可选，偏离本身不是协议错误；此外该切片只剩一次 QUERY，参考画像不能完成原题，actor 的任务目标与该参考观察存在张力。这里不能把预算、对话背景、建议措辞及 actor 能力分别归因，也不能据此增加强制执行建议的规则。

本轮不改 actor 提示、baseline、EGAB 公开 Interface 或运行时策略。下一项有效性工作应在查询余额充足的真实路径上检查第一次协作能否提供并采用新的有效观察，分别记录建议依据、动作改写和最终结果；继续在已耗尽预算的同一切片堆提示词，不能证明系统恢复有效。

## 成本及验证范围

| 实际推理 | 调用 | 输入 / 输出 / 总 token | 请求耗时 |
| --- | ---: | ---: | ---: |
| actor | 4 | 9502 / 315 / 9817 | 3.616 秒 |
| 独立启动 | 1 | 36 / 5 / 41 | 9.004 秒 |
| 合计 | 5 | 9538 / 320 / 9858 | 12.619 秒 |

actor worker 内部生成累计 3.612 秒；启动耗时包含模型加载，不与稳态推理混算。四次 scripted helper Adapter 尝试单列，实际 helper 推理为零，不伪造其 token 费用。session report 的 model_calls 是 Adapter 调用次数，实际费用以 worker calls.jsonl 为准；每试验共享诊断预算消耗一次 scripted helper 提交和一次真实 actor 提交。

这轮只新增实验目录和状态文档，没有修改运行源码。上一轮 **710 passed、32 subtests passed** 属于相同运行源码的已有回归，没有在此冒充新增测试或 benchmark 题数。独立准备与真实请求的逐字对齐、完整五字段交付、来源资格、JSON 完成原因、调用费用及源码快照均已核对；四次提案均未执行。

[参考建议](reference-advice.json) · [实验脚本](run_adoption.py) · [运行汇总](run/summary.json) · [机器复核](review.json)
