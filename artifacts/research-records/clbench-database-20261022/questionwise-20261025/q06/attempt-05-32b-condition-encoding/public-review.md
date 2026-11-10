# q06 attempt05：条件取值修复已推进到有效原统计

原生结果为 `success=true, reward=0.4`。本轮首次在已确认的 review 工作配对之后，真正观察 `vrf` 的实际值，再按观察值统计。这里只报告原生 success/reward，不将 0.4 描述为满分，也未检查私有评分实现来推断该数值的具体含义。

## 直接证据

本轮 O1–O6 的完整公开 action 和 observation 与 attempt04 相等：同样在 fdbk_g1/items_g2 对照得到双侧 NULL，经 seq45 guard 拒绝及 seq54 修复推动 catalog，然后观察 fdbk_g2 结构及新 pair 的 5 行对照。O6 的 ref_id 侧 key/title 为 5/5 非 NULL，item_id 侧全 NULL；实际内容支持有界工作解释，不能据此认证全表关系。

| 位置 | 行为与证据 |
| --- | --- |
| gap seq81 / helper input seq84 | 已选中 `verification_encoding`，明确 `fdbk_g2.vrf` 为 `encoding_unobserved`，先要求 `SELECT DISTINCT "vrf" FROM "fdbk_g2";`，禁止先编造过滤字面量。 |
| helper reply seq90 / O7 | helper 给出该 DISTINCT，Actor 真正执行，公开返回 `false`、`true`。这一步上一轮没有发生。 |
| helper input seq96 | marker 状态已更新为 `observed_values_available`，依据为完整结构 O5 与实际取值 O7；relation objective 明确保留这些值。 |
| reply seq102 / O8、O9 | helper 依据 O7 使用 `vrf='true'`，分别统计 1-star 和 5-star 的非空 review body 长度，两组均得到非 NULL 均值。未再出现 `'verified'` 猜测过滤与“没有评论”的误判。 |
| seq102 的独立问题 | 同次仍给出两个 Suggested queries，并让 Actor 再做差、舍入；没有把原任务完成为一个下一命令。 |
| validation seq112 / delivery seq115 | O8 后的 helper 建议声称舍入但 SQL 不含 ROUND，被语义检查拒绝；修复未完成，普通咨询交付状态为 call_limit。 |
| answer-check reply seq126 | helper 引用两组公开均值建议 ROUND 表达式，但后面没有新的公开 QUERY。未读取 Actor 最终动作或终止反馈。 |

本轮共有 9 条公开 QUERY，最后两条为各组均值查询；没有公开执行一个同时完成两组均值差及舍入的 SQL。上述可见问题是后续改进方向，不能从未检查的终局推断它们与 reward 的具体关系。

## 下一处改进

最早剩余的交付问题是 seq102：已知结构、工作配对、实际 marker 值都足够，helper 却把一个差值统计拆成两个命令。它既未遵守当前“最多一个下一命令”的契约，又留下额外咨询与手算步骤。随后一次舍入表述被拒绝，进一步消耗了普通咨询额度；最终 answer check 才给舍入表达式。

应让 helper 在条件已观察后，用一个完整 SQL 执行原统计的分组均值差与所需舍入，保留每组各自的均值分母及原非空 body 条件。优先减少这里的步骤，现有轨迹不支持增加预算。seq105 又回到泛化 dataset_representation 长目标；它没有聚焦仅剩的另一组均值/原差值，这也是不必要咨询的来源。

## 成本与冻结

| 指标 | attempt04 | attempt05 |
| --- | ---: | ---: |
| 原生 success / reward | false / 0 | true / 0.4 |
| public QUERY | 8 | 9 |
| 总模型调用（含 2 次 startup） | 23 | 26 |
| helper 调用 | 11 | 11 |
| Actor 调用 | 10 | 13 |
| 总 tokens | 222127 | 255553 |
| 模型 generation seconds | 167.82 | 179.58 |

10 次 helper delivery 中 9 次 ok、1 次 call_limit；两次语义拒绝分别为双 INNER JOIN 与未实际舍入，无 JSON 格式错误或 delivery_limit。最大公开交付为 10158 chars，小于冻结的 12000 上限。

本轮使用 root 已准备的 20 个 source，compact 指纹 `9f0b8a103d31aa40a73e60568204f64c376cb1c254ebf32f0e5f76591c0a03fe`。prepared 与 executed 20 个 source hashes 一致；配置、完整 public inputs、原生代码 hashes、历史文件 hashes 和 evaluator input 描述均与 attempt04 相同。Actor Qwen2.5-7B、helper Qwen2.5-32B 及预算均未改，没有 baseline 重跑，本执行/分析任务没有生产代码修改。

runner exit 0；GPU0 于 2026-10-25 09:12:21 UTC 核验释放，显存 14 MiB、利用率 0%。外部 API 成本为 0，未记录 GPU 单价，无法报告精确 GPU 美元成本。

安全证据为 `public-episode.json`、`condition-encoding-progression.json`、`helper-visible-projection.json`、`helper-replies.json`、`helper-protocol-errors.json`、`helper-tool-errors.json`、`helper-delivery-sizes.json`、`public-gaps.json`、`allowed-summary.json`、`freeze-check.json` 与 `runtime-completion.json`。原始轨迹先经冻结 `public_episode` 导出非终止 QUERY；helper 诊断只投影白名单字段。未读 run.log、混合/Actor calls 原文、Actor 最终动作/答案、终止反馈、参考 SQL/答案或私有评分实现；分析没有新增模型调用或数据库查询。
