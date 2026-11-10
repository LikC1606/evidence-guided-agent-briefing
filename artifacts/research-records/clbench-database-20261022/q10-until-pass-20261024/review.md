# q10 单题优化结果（2026-10-24）

指定开发题已经取得原生通过。首次通过为 attempt-03；修复本轮新增排名标签格式后，最终代码的 attempt-04 再次得到 **success=true、reward=0.5333**，答案为 **Fender**。两次真实执行的模型输入、输出、行动及 token 完全相同。这是同一开发题的确定性复核，不是两道独立测试题的成功率。

原题：**What brand is associated with the most musical instrument products?**

题目为 canonical q10（0-based，第11题），公开 question_id=17。从零 QUERY、零 actor 调用开始，最终7次 QUERY，8次 actor 调用（含 ANSWER），3次 helper 调用。公开 O7 的实际分组计数返回 `Fender | 243`；O8 提交同一标签，原生评分通过。

## 固定输入与原生评分

- actor 保持原 Qwen2.5-7B-Instruct、greedy、512输出token、最多24次调用。
- helper 使用已获准的 Qwen2.5-14B-Instruct，固定 revision `cf98f3b3bbb457ad9e2bb7baf9a0125b6b88caa8`；不是原7B helper的通过结果，也没有将14B设为全局默认。
- 查询预算15次，原生结果最多50行、查询10秒；helper最多3请求/6调用、每请求两步/20秒/512输出token；响应60秒、任务240秒。没有增加预算。
- 仅运行 C（egab_experience），经验从 Q0–Q9 非终局公开 QUERY 回执重建，不重放旧q10回执、建议或终局反馈。没有重跑baseline。
- runner 沿用原计划协议修订字段10，显式切换 `assistance_mode=brief`；主Agent系统提示及 QUERY/ANSWER 语法保持原样。不是历史v10 chat会话的精确续跑。
- 原生 `build_canonical_run_state()`、`select_run_instances([10])` 选题，核对公开question ID，实际 `task.step` 执行SQL及ANSWER；宿主仅投影 `instance_outcome.success/reward`。
- 终局正文及metadata不读取或保存，进入EGAB前替换成 `Terminal feedback withheld.`。模型没有接收参考答案、参考SQL、私有映射或终局判分内容。

## 逐次尝试

| 尝试 | helper | 代码与实际断点 | 原生成功 / reward | QUERY | actor/helper/启动 | 总token |
| --- | --- | --- | --- | ---: | ---: | ---: |
| attempt-00 | 7B | 修复前；反复猜键、列及范围，提交Brand Name | false / 0 | 14 | 15/3/1 | 57,506 |
| attempt-01 | 7B | 增排名任务清单及成功结构解释；仍重复找结构、猜范围，提交None | false / 0 | 12 | 14/3/1 | 54,674 |
| attempt-02 | 14B | 同上代码，仅换helper；把另一数据集的排名AT-A-GLANCE提交 | false / 0 | 4 | 5/1/2 | 9,931 |
| attempt-03 | 14B | 完整属性结构触发值级调查；实际转向另一属性表并完成计数 | true / 0.5333 | 7 | 8/3/2 | 33,699 |
| attempt-04 | 14B | 修正排名返回类型应为标签；最终代码原生验证 | true / 0.5333 | 7 | 8/3/2 | 33,699 |

所有失败轨迹保留，没有随机重跑至成功或更换题目。attempt-04是因收尾发现本轮引入的返回类型错误而运行；最终20份生产/回放源码哈希与该通过快照一致。轮次对应的 `run/summary.json`、`run/calls.jsonl` 及公开episode都在各自目录。

## 修改及真正执行的机制

本轮生产差异只涉及 `scripts/database_task_contract.py` 与 `scripts/database_assistance.py`；相对本轮开始快照的准确差异见 [production-fix.patch](production-fix.patch)。此前尚未提交的其他仓库修改保留，不能把它们全计作本轮新增。

1. **保留排名目标。** 明确 what/which 分组对象、most/fewest、被计数实体及方向；品牌名是排名后的标签，不能由样本首行替代。排除 most expensive / most recent 等不同度量。排名标签使用label返回类型，避免误报数值格式。
2. **成功结构之后继续调查值。** 唯一明确命令匹配到完整结构时，说明该结构已经获得，旧缺列错误不会使其重新未知。下一步问题转为实际键、值及所覆盖总体。
3. **泛泛建议之后也可接续。** 新的完整属性结构本身可以触发值级属性调查，不再要求旧建议给出唯一命令。仍复用未讨论观察游标，同一状态不会因普通成功查询重复咨询。
4. **排名后的信息缺口提示。** 成功 COUNT/GROUP BY/ORDER BY 可在预算允许时提示核对数据集身份、计数粒度及连接/属性重复。只提供可选讨论，不否决主Agent动作或认证语义。

attempt-03/04实际执行的链路如下：

| 公开观察 | EGAB交付或主Agent后续动作 |
| --- | --- |
| O1目录 | 首次helper建议查看attrs_g1结构，actor在O2执行 |
| O2完整attrs_g1结构 | 新增property_investigation触发，helper转向实际键值；actor在O3采样 |
| O3键值样本 | 观察到实际Brand键、办公相关记录；actor尝试attrs_g1与items_g3的ID范围 |
| O4空结果 | 第三次helper建议检查attrs_g3；actor在O5执行PRAGMA |
| O5/O6结构及品牌值 | actor用实际字段查询attrs_g3，并获得品牌样本 |
| O7分组计数 | 返回Fender/243；actor在O8提交Fender，原生评分通过 |

三次建议都是自然语言、`sources=[]`。可确认建议交付后出现相应动作，不能仅据此量化因果或经验收益。成功轨迹中三请求已经用尽，**排名后的核查没有调用helper**；不能将该提示或唯一命令调查接续说成本次成功原因。

## 证据边界

实际答案有公开聚合支持，本次不是直接猜品牌名后碰中。独立只读核对确认canonical选题、原生step评分、终局隔离及聚合→ANSWER一致。

仍不能认证整条语义链：历史公开Q1:O8有乐器标题及Musical Instruments样本，但它们未进入本次actor/helper上下文；本次主要检索到结构和声明键。O6的品牌样本提供乐器相关线索，尚无独立证据完成整表身份、覆盖率及属性去重验证。O7的243是该SQL实际行计数，不额外认定为已独立核验的唯一产品数。

因此只记录“针对指定q10修改后，最终代码原生评测通过”。本题多次用于开发，不能作为heldout、总体benchmark提升或14B/helper/经验某项独立因果证据；最近完整四臂成绩仍为v10的4/4/3/4题。

## 验证与成本

- 最终相关回归：[regression-final.log](regression-final.log)，**806 passed、32 subtests passed**。覆盖协作、调查、属性、任务合同、数据库host/回放、模型路由、经验及文档；不声称全仓全绿。
- 最终排名格式修改的定向合同测试为36项通过；随后已包含在上述最终回归中。
- [wheel-build.json](wheel-build.json)：status=ok，153项必需文件齐全，792个归档项，无意外history文件。临时wheel在构建检查后清理。
- `git diff --check`通过。
- [verification.json](verification.json)：20份源码的冻结/运行/当前工作树哈希一致，15份原生源码哈希一致，runner一致；评测输入只做不透明哈希核对，运行后未改变。attempt-03/04的13次实际调用逐项模型输入、输出、角色及max_tokens完全一致。
- 最终attempt-04含启动13次实际模型调用、33,699 token、模型生成20.75秒；episode10.27秒。外部模型API费用0，GPU费用未计价；生成秒含启动，不与episode时长混用。
- 全部五次尝试合计 **71次模型调用**（50 actor、13 helper、8启动）、**44次QUERY、189,509 token、93.03秒模型生成**；外部模型API费用0，GPU费用未计价。前三次失败成本计入，未运行baseline。

最终结果：[attempt-04/run/summary.json](attempt-04/run/summary.json)。
最终公开轨迹：[attempt-04/run/egab_experience--run-0--q-10.json](attempt-04/run/egab_experience--run-0--q-10.json)。
复现命令与原生runner说明：[README.md](README.md)。
