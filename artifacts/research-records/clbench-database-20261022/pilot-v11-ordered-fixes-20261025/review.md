# EGAB 顺序修复后的完整数据库复验（2026-10-25）

完整运行与独立验收均已完成，runner exit 0。**历史 baseline / 无经验 EGAB / 保留经验 EGAB 为 4/40、1/40、2/40。** 保留经验比无经验多答对 q27，但两组仍低于 baseline，没有救回任何 baseline 失败题。q22、q35、q39 在完整 B/C 中均失败，本轮不能称为全部修复。

本次使用冻结源码、原 Qwen2.5-7B actor、Qwen2.5-14B helper、protocol 11、brief、seed 42、run_index=0。B/C 均从第0题跑40题，C 从空经验库积累本轮公开观察，没有加载局部开发经验。baseline 复用前次兼容记录，**新增 baseline 模型调用为0**。确切命令见 [README.md](README.md)，配置见 [plan.json](plan.json)。

| 指标 | A：历史 baseline | B：无经验 EGAB | C：保留经验 EGAB |
| --- | ---: | ---: | ---: |
| 正确数 | 4/40（10%） | 1/40（2.5%） | 2/40（5%） |
| 原生平均 reward | 0.046665 | 0.0083325 | 0.030000 |
| 迁移前 / 后正确数 | 2/20、2/20 | 1/20、0/20 | 1/20、1/20 |
| 迁移前 / 后平均 reward | 0.03333 / 0.06000 | 0.016665 / 0 | 0.016665 / 0.043335 |
| QUERY | 406 | 383 | 304 |
| actor / helper 调用 | 457 / 0 | 436 / 99 | 383 / 90 |
| 总 token | 534,200 | 974,188 | 1,228,587 |
| 模型生成秒 | 220.63（历史） | 398.15 | 470.02 |
| token 相对 A | 1.000 倍 | 1.824 倍 | 2.300 倍 |

题号均为0-based。A通过 q5/q8/q22/q27；B仅 q8；C为 q8/q27。B相对 A 丢 q5/q22/q27，C丢 q5/q22，两组均没有救回题。与[上一轮完整结果](../pilot-v11-14b-20261024/review.md)比较，B从2题降至1题，丢 q5；C从1题升至2题，恢复 q8/q27、丢 q5。不能只挑 C 的恢复题，而略去回退和成本。

正式新推理共1,008调用、2,202,775 token；另有双模型启动2调用、82 token。全账本 **1,010调用、2,202,857 token、878.27秒模型生成**，usage完整，全部模型请求状态为ok。历史 baseline 的457调用与534,200 token不计为本轮新增费用。外部模型 API 费用为0，GPU未计价。

这一阶段此前32次已评分局部尝试为1成功、31失败，151 QUERY、349调用、1,095,865 token，含64次启动、超时及其usage，详见[开发记录](../ordered-semantic-fixes-20261024/review.md)。与本次完整复验合计为838 QUERY、1,359调用、3,298,722 token；局部成功不拼入完整40题成绩。此前其他开发系列的成本不在这个小计中。

独立验收 [verification.json](verification.json) 已通过：80份新episode、三组各40个唯一且配对相同的原生outcome，success计数与reward均值、题/臂/worker/统一调用账本一致；C开题无历史经验，baseline来源及固定字节哈希一致，无新增baseline调用。验收重新核对了冻结源码、上游、两份数据库、actor/helper文件及复用baseline哈希，数据库运行后与冻结时一致。评分仅读取安全投影中的success/reward；没有读取题库答案、参考SQL或终局反馈正文。

公开轨迹在读取正文前均经 `public_episode` 排除终局回执。[trajectory-diagnostics.json](trajectory-diagnostics.json) 保存逐题计数、分阶段结果和与前次的比较；原生安全汇总见 [run/analysis.json](run/analysis.json)，实际费用见 [run/calls.jsonl](run/calls.jsonl)。B的SQL为231 success、86 error、66 empty，C为190 success、78 error、36 empty。B有95条合法新回复及1次step_limit，C为87条及1次step_limit。B/C分别18/40条回复带来源，其中C有37条带历史Q/M来源。模型返回、来源可见或交付合法，均不能替代任务成功。

本轮轨迹能确定以下差异：

- **q5 的回退有实际查询依据。** [B O4](run/egab_no_experience--run-0--q-05.json)把两种标识符的减法顺序反转，得到-1832；上一轮B的相反顺序返回1832。[C](run/egab_experience--run-0--q-05.json)按helper建议改查fdbk_g2，得到415，却没有验证该表属于原题要求的数据集。减法方向与表身份是不同的失败，不能都归因于传输。两轮源码和建议均变化，未做单一改动消融。
- **q8 恢复了完整路径。** B/C均10 QUERY、11 actor、0 helper；实际最后查询按年月聚合，原生均通过。其证据支持本次保持静默未破坏这条轨迹，不证明其他题的帮助策略已有效。
- **q10 仍未复现局部通过。** [B](run/egab_no_experience--run-0--q-10.json)在4/5次QUERY之后重复询问结构，三次请求早于属性值观察耗尽，之后继续猜不存在的列。[C](run/egab_experience--run-0--q-10.json)虽有具体表结构，helper仍泛称检查值并建议猜main_cat键；actor用product_type/main_cat/小写brand反复查询空结果，15次QUERY耗尽。原题排名统计没有形成。
- **q22 的价格采样不等于字段含义已验证。** [B](run/egab_no_experience--run-0--q-22.json)补全helper漏FROM的建议后，O4确实并列采样三个价格字段，随后自行选prc_usd计数1370，失败。[C](run/egab_experience--run-0--q-22.json)被历史其他表的schema带到items_g3，计数1677，同样失败。局部q22-00曾跳过采样直接选prc_v2通过；这不能证明局部取证流程奏效，也不应把它计作本轮成功。
- **q27 展示了执行建议与改写建议的区别。** [C O2](run/egab_experience--run-0--q-27.json)直接采用带Q20:O1的UNION ALL计数，公开返回202543和182566，原生通过、reward=0.8667。[B](run/egab_no_experience--run-0--q-27.json)最终也收到不加过滤的两表计数建议，却在O4自行加product_type过滤；改成属性键过滤后又连续得到NULL。其三次请求已用完，未回到整表测量。已交付建议的actor上下文未省略，不能归因于建议没有送达。
- **q35 仍未建立品牌实体。** [B O4](run/egab_no_experience--run-0--q-35.json)按ref_id分组产生被截断的1列表，helper只修外层scalar COUNT，actor在O5得到1968，仍是产品粒度。[C O4](run/egab_experience--run-0--q-35.json)遇到同一问题，helper明确提醒缺品牌，却给了ref_id/str_nm样本建议；actor没有执行该取证。时间覆盖和外层计数诊断不能弥补品牌键尚未观察的缺口。
- **q39 尚未进入rating测量。** [B](run/egab_no_experience--run-0--q-39.json)给采样加Office Supplies过滤，O5之后在三表间重复空查询；[C](run/egab_experience--run-0--q-39.json)转而跨表采样价格，O8等已见Office Products标签，但直到耗尽预算仍未观测active/verified条件或四个review均值。新的rating、区间、NULL诊断在本次两条轨迹没有触达，不能据此宣称这些修复提高了q39成功率。

这些观察支持三个尚未解决的问题：历史schema或类别标签不足以证明表的数据集身份；helper仍会给出泛泛、错误或不能消除当前歧义的建议；actor可能跳过或改写建议，随后在请求额度耗尽时持续错误探索。q27是一个完整采用并成功的例子，未显示上述问题普遍解决。32B helper的严格同源码q35对照和后续局部q39也均失败，本次因此继续14B，没有重复运行32B全量或baseline。

本次冻结前相关回归为908 passed（3.02s）。完整运行和独立验收结束后，工作仓库另修复一个实际漏检：`rounding to 2 decimal places`没有被原舍入声明规则识别，缺ROUND的CTE仍被放行。新增会话回归先失败，修复词形后通过，工作仓库相关回归为 **909 passed（2.96s）**。该补丁没有写入本次冻结source，没有新模型运行或任务分数；以上4/1/2成绩仍对应原冻结实现。另一次含ROUND却被拒的q27草稿本身SQL结构无效，反馈只报舍入问题不够准确，但不是有效命令被误拒。舍入漏检也不能解释actor添加错误过滤造成的本题失败。

这是已反复用于开发的一条40题序列、一个seed；baseline为历史复用，且B/C同时启用了可选公开证据query guard，semantic assistance关闭。结果不是heldout泛化证明、独立显著性结论，或某一条修复的因果估计。当前可交付的是已验证的工程修复、完整负面成绩及可复核失败轨迹，**尚无超过baseline的任务净收益**。
