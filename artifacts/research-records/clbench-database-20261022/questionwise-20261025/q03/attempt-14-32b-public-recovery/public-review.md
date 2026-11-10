# q03 attempt14：公开轨迹审查

这轮没有减少总体错误链。缺列报错从 5 次降到 4 次，但新增 4 次聚合用法错误和 1 次语法错误；不是缺列恢复已经奏效的证据。

| 公开轨迹指标 | attempt13 | attempt14 |
|---|---:|---:|
| 已执行 QUERY | 11 | 15 |
| SQL 错误 | 5 | 9 |
| 缺列错误 | 5 | 4 |
| 聚合误用 / 语法错误 | 0 / 0 | 4 / 1 |
| 首次当前 electronics 标题样本 | O7 | O7 |
| 当前价格关系测量 | O5 | O15 |
| 实际 review 关联比较 | O9 | 未执行 |
| helper 调用 | 12 | 12 |

最早的新分叉是 O3：主 Agent 去观察 items_g3。helper 随即建议其标题样本，但 O4/O5 先计算未观察 review 结构上的字段，报错后才在 O6 执行样本；样本支持 musical instruments。O7 才回到 electronics。既有窄 gate 要求 SQL 涉及表均有完整结构；本轮 fdbk_g3/fdbk_g2 均未观察完整结构，且 O4/O5 是 qualified 名称。O8–O12 则转为其他错误种类，所以不能把这些未触发称作同一 gate 修复失效。

最早可直接确定阻止的结构错误是 O8：同一 SELECT 表达式里 SUM 嵌套 COUNT/AVG。O9/O11/O12 重复该机制，SQLite 均实际拒绝；当前 assess_query 对四条都返回 blocking=[]，仅给 review 条件未明确的警告。主 Agent 因此连续消耗查询预算。

预算需要区分总额与预留：O7 后累计消耗 10/12 次，另外 2 次预留答案检查，因此常规协作额度已为 0；O8–O14 连续七次执行错误期间没有 helper 请求。O14 才花第 11 次，再给 O7 的同一价格建议；O15 执行价格测量后花第 12 次，已无环境查询。并非 O7 已花光全部 12 次。

| 请求 | 公开切点 | 入口 | 本次调用 | 累计 |
|---|---:|---|---:|---:|
| request-000001 | O0 | brief | 1 | 1 |
| request-000002 | O1 | brief | 1 | 2 |
| request-000003 | O1 | query_rejection | 1 | 3 |
| request-000004 | O2 | brief | 1 | 4 |
| request-000005 | O3 | brief | 2 | 6 |
| request-000006 | O5 | answer_check | 1 | 7 |
| request-000007 | O6 | brief | 1 | 8 |
| request-000008 | O6 | answer_check | 1 | 9 |
| request-000009 | O7 | brief | 1 | 10 |
| request-000010 | O14 | answer_check | 1 | 11 |
| request-000011 | O15 | answer_check | 1 | 12 |

可以直接定位的额外消耗：request5 先给 9 个引用，超过最多 8 个的协议限制，第二次生成仅删一项，花掉一次修复调用；request7 和 request8 在同一 O6、没有新公开观察时，交付完全相同的消息与引用，各花一次。request3/4 与 request9/10 也重复同一建议，但之间存在其他公开观察，不能仅凭重复就断言可安全取消。

11 条实际 helper 交付均通过 domain 验证；一次 sources 超限发生在工具参数验证。公开证据可以证明低信息量重复被接受，没有证明 helper 错误认证了一个数值、数据集或关系。O7 的价格建议本身合理，但直到 O15 才执行；本审查不读取主 Agent 思维，无法从公开 QUERY 单独确定它忽略建议的内部原因。

最小建议：在现有 assess_query 加一个窄的同 SELECT scope、非 window 聚合嵌套 blocking 诊断，复用当前 host query guard。先针对 O8/O9/O11/O12 已出现的 SUM 包含 COUNT/AVG，避免把通用 SQL parser 引入这次修复。不同 SELECT scope 的两阶段 GROUP BY，以及合法 SUM(COUNT(*)) OVER () 必须放行；用实际 host 路径和一次性内存 SQLite 验证。不增加模型、查询或答案检查预算。

它可确定改变这四条非法 SQL 的执行行为，不能单凭本分析声称题目会通过；review 结构、关联和主 Agent 采用仍需同预算原生复测。

本次审查源码与冻结版本一致：False；指纹 `e8bf446696bde2f41646bdb9b73e6c8ed9b3c8851b1d08160ce7a1017fec4e87`。contract 诊断源码仍与冻结版本一致；其他生产文件正由主 Agent 并行修改，因此整套源码指纹已变化。新增模型调用、DB 连接、SQL 执行均为 0，本次审查未修改生产源码；未读原生 raw、Actor、终局、评分或 reference。完整逐请求费用与证据哈希见 public-review.json。

修复随后已按授权实施：`assess_query` 新增 `nested_aggregate_scope`，只识别本轮已有的非 window SUM 内 COUNT/AVG/SUM，跨 SELECT 或 window 情形保守放行。独立文件 17 项通过，7 个相关文件合计 199 项通过，diff check 通过。四条真实失败 SQL 均先在一次性内存 SQLite 复现错误，再经真实 host guard 在执行前拒绝；保留原 12 次调用及 15 条查询预算，不需要新增 helper 调用。合法子查询、CTE 和 window SQL 均实际执行通过。以上原轨迹统计及 `blocking=[]` 描述属于修复前的冻结版本；新实现尚未做原生 benchmark 复测。
