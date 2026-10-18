# TicToc：材料收益来自哪里，精确通过又遗漏了什么

2026-10-09。完成一个真实trace上的四组×两次对照，共8条模型轨迹。**无材料两次都误报1,060个事务；完整文档包、相关段落、其余文档三组均两次精确正确。错误定位指向多条记录的事务级聚合，而非不会推导单条读版本的有效区间。相关段落并非必要材料，完整通过也不等于恢复了完整判定策略。**

## 冻结结果

固定SkillsBench快照 `9a1f4dd5f7659f75707435da3ce854b6e48321d1` 的 `tictoc-unnecessary-abort-detection`。输入597,560条write、23,677条abort，涉及19,316个abort事务，其中3,968个有多条abort记录。原生答案为3,216个事务；原oracle、独立按access顺序扫描算法和原生评分分类三者一致。使用已配置47服务，响应模型均为 `gpt-6.1-sol`。

| 组 | 材料 | 精确成功 | 每次TP / FP / FN | precision / recall | 原生阶梯reward |
| --- | --- | --- | --- | --- | --- |
| A | 原任务，无材料 | 0/2 | 3216 / 1060 / 0 | 75.21% / 100% | 0.10、0.10 |
| B | 三个SKILL.md和全部20个引用文档 | 2/2 | 3216 / 0 / 0 | 100% / 100% | 1.00、1.00 |
| C | TicToc原文节和三个相关引用文档 | 2/2 | 3216 / 0 / 0 | 100% / 100% | 1.00、1.00 |
| D | B删除C段落后的其余原文 | 2/2 | 3216 / 0 / 0 | 100% / 100% | 1.00、1.00 |

各组同一任务、数据、预览、工具和预算，每个重复内随机次序。8条均首轮程序正常运行，无运行错误修复、正确性反馈或服务重试。所有输出均通过原生三项格式检查；主结果使用完整答案集合，另复用原生实质评分函数。未调用test.sh的pip/CTRF包装，不称官方BenchFlow完整复现。

## 1,060个误报有可复核的机制解释

两条A程序都推导了“旧版本在第一次替换写的时间戳之前仍可用”，并查看历史写，而不只是比较当前WTS。因此不能将失败归为完全缺少TicToc领域知识。

它们的共同问题是：**只要某条abort记录满足可接受条件，就把该txn加入输出。** 同一事务其他记录中的必要abort没有否决它。六条材料组程序则显式维护safe/unsafe集合，或对同txn的所有记录做AND；任一必要abort即排除整个txn。

独立诊断按原始数据重算“任一记录可接受就收录”的变体，得到4,276个事务，与两条A输出集合完全相同。多出的1,060个分为775个hard-abort事务与285个necessary-soft事务。只加hard否决仍误报285个，只加necessary-soft否决仍误报775个；两类否决都保留才得到3,216个。这是观察后的零模型调用诊断，未修改程序、输出或冻结分数。

例如事务`1000000000181`的一条记录为hard，另一条看似可接受；`1000000000960`的一条记录存在恰好在commit_ts的阻断写，另一条看似可接受。A均错误收录。完整原始字段与阻断写证据保存在[机制审计](../artifacts/specification-skill-tictoc-20261009/post-run-mechanism-audit.json)。

**本轮观察到材料组共同避免了事务级聚合错误，但没有识别是哪句话导致该变化。** D仍含事务、读集、版本、TicToc等相关线索，不是无领域知识的纯流程；B/C/D长度不同，也没有等长安慰剂。不能据此宣称“只有目标协议知识有效”或“通用workflow足够”。

## 更少材料取得相同结果，但不能把它解释成最优检索

| 组 | 两次input tokens | 两次output tokens | 总tokens |
| --- | --- | --- | --- |
| A | 1,470 | 2,005 | 3,475 |
| B | 31,236 | 1,446 | 32,682 |
| C | 5,042 | 1,689 | 6,731 |
| D | 27,813 | 1,595 | 29,408 |

C相对B减少83.9%的输入tokens、79.4%的总tokens，观察成功数相同。这是两个重复的描述性成本结果，不是统计等效或自动检索性能。C由研究者在读过评分器后、模型调用前选定，只抽取公开原文，未加入参考代码、gold IDs或从oracle另写判定式。选择偏差须保留。

本轮8次成功请求合计72,296 tokens，无服务失败；累计模型响应耗时219.7秒，程序执行9.7秒。不按未知价格推算金额。预定规模已完成，停止加样本。

## 通过答案集合，也可能没有学到完整规则

按原生策略进行离线规则敏感性分析，发现本trace对若干规则缺乏区分度：

| 改动，其他规则及事务否决保持 | 对本trace最终集合的影响 |
| --- | --- |
| 完全忽略access counter | 仍精确得到3,216个事务 |
| 将写发生在abort前的条件`ats_write < ats_abort`改为`<=` | 仍精确正确；相关时间窗中没有access相等的write/abort对 |
| 将阻断写时间戳上界从`<= commit_ts`改为`< commit_ts` | 多报907个事务 |
| 将下界从`local_wts < new_wts`改为`local_wts <= new_wts` | 漏掉3,213个目标事务 |
| 不查写历史，只保留没有hard记录的事务 | 多报1,253个事务 |

进一步逐行核验：没有soft abort记录会因为加入access过滤而改变其分类。因此access的冗余不只是事务聚合偶然遮蔽。代码审计也观察到，D第二次程序完全没有用access counter，仍精确正确；其他五条成功程序使用的是`<=`，并未实现原生策略的严格`<`。这些不是额外成功样本，而是原六条成功轨迹的局限。

由此不能把6/6通过说成“材料让agent恢复了完整政策”。当前数据检验了版本区间边界和事务级否决，但无法评估材料对严格访问顺序推理的帮助。两个无材料程序也使用`<=`，因此本轮的成功差异不是access规则恢复造成的。

原生expected代表此benchmark定义的判定策略。trace缺少完整读集、写意图与所有验证状态，本轮未独立证明每个被选事务在真实系统中反事实可提交；没有把benchmark标签等同于完整串行化证明。

## 对EGAB的直接启示

相比继续补充协议百科，本轮更值得检验的候选是：**先验是否帮助agent保持“输出实体—证据记录—合并规则”的一致性，尤其是多条证据中的否决关系。** A已具备主要单记录推理，却在事务层合并时失效；这是具体执行错误，不是输出表示偏好。

这个机制尚未被独立干预验证。下一轮若继续，应只比较无材料、简短的实体/证据/否决约束、当前相关段落，并使用独立来源且确实覆盖混合记录和access-sensitive事件的真实trace。不能再增加同trace重复次数来假装外部验证，也不需要先给EGAB增加新模块。

结合前面三个案例，现在得到的是四个不同情形：缓存对task-local算法约定敏感；Word无增益；对话图分差被表示约定混淆；TicToc出现实质聚合错误与材料收益，但存在策略区分度缺口。这支持按实际失败机制分析有效先验，不支持跨任务普遍规律或顶会贡献承诺。

## 复核入口

- [冻结协议](specification-skill-tictoc-protocol-20261009.md)、[manifest与全部prompt哈希](../artifacts/specification-skill-tictoc-20261009/manifest.json)、[调用前preflight](../artifacts/specification-skill-tictoc-20261009/preflight.json)
- [八条汇总](../artifacts/specification-skill-tictoc-20261009/batch-status.json)、[冻结文件与调用完整性](../artifacts/specification-skill-tictoc-20261009/integrity-and-transport-summary.json)
- [无材料第一次程序](../artifacts/specification-skill-tictoc-20261009/runs/r1-A/round-1/work/program.py)、[相关段落第一次程序](../artifacts/specification-skill-tictoc-20261009/runs/r1-C/round-1/work/program.py)、[忽略access仍通过的原轨迹程序](../artifacts/specification-skill-tictoc-20261009/runs/r2-D/round-1/work/program.py)
- [离线规则敏感性](../artifacts/specification-skill-tictoc-20261009/pre-outcome-rule-sensitivity.json)、[聚合机制审计](../artifacts/specification-skill-tictoc-20261009/post-run-mechanism-audit.json)、[机制审计脚本](../scripts/audit_specification_skill_tictoc.py)
- [执行脚本](../scripts/run_specification_skill_tictoc.py)、[原文下载清单](../artifacts/specification-skill-tictoc-20261009/source/download-manifest.json)、[材料拆分](../artifacts/specification-skill-tictoc-20261009/material-split.json)

本轮未修改之前冻结实验、上游源码、评分器或任何生成输出。47个冻结文件最终哈希全部一致。
