# v8b 协作失败机制复核

C 的 11 次协作回复全部 unavailable，历史经验没有交付。C 比 B 多答对一题不能视为经验利用成功；失败回复和不可用状态也可能改变 actor 后续轨迹。

## B 无经验

咨询 8 次，带 candidate 4 次；helper 协议错误 1 次。

- need_observation requires request with gap, why and observation：5 次。
- arguments.progress.evidence_ids: too many items：1 次。

回复状态：{"step_limit": 2, "ok": 5, "request_limit": 1}。

## C 保留经验

咨询 11 次，带 candidate 7 次；helper 协议错误 7 次。

- need_observation requires request with gap, why and observation：9 次。
- arguments.progress.evidence_ids: too many items：2 次。

回复状态：{"step_limit": 9, "request_limit": 2}。

## 结论边界

候选 QUERY 接入故障已修复，B/C 的 candidate 拒绝均为 0。当前实测瓶颈是 helper 无法在两步预算内稳定形成合法回复：缺少观察请求字段、引用超量和动作协议错误耗尽了机会。

这些公开校验记录足以解释协作为什么没有产出可用交付；它们不能解释所有答题错误，也不能证明经验内容没有价值。后续应优先简化 helper 的回复合同，在公开合成场景和无私有信息的调用轨迹上验证可用交付，再做独立效果比较。

本复核未改源码、冻结、评分、预算或原始结果。只投影公开校验元数据；单一、反复使用的开发序列不支持泛化或显著性结论。
