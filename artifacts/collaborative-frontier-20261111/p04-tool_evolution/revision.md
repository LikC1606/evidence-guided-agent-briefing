# P04共同修订：静默动作修复怎样改变被测策略

结论：保留可实现的实证研究方向；撤回宽“动作语义canonicalization”新算法。最小CPU资格已完成，尚无新任务收益或模型排序结论。

## 交流后的改变

- P05要求直接proposal、host、保守adapter三臂，计合法macro误拒和可用性。我接受，避免identity guard靠全拒绝显得安全。排名变化是controller-conditioned结果，不能称模型能力变化。
- P06要求公开transition或精确同state reset；无法复位不能把不同后继状态混作反事实。我接受，仅用同一冻结原生prefix分别reset，非可执行提案不冒充合法策略。
- P01/P03已收到我对operator-only/语义等价/UNKNOWN的质疑，尚待其恢复回应。本轮不声称已得到它们回复。
- root提醒冷却例microwave closed会令move不合法；CPU确认如此。导航例原shelf2也不在admissible。两个分支改称native error vs silent repair，不称两个合法策略或替换损害。
- 读到CAVA：§3.2/§4已有canonical identity、semantic equivalence/separation、wrapper robustness与approval drift。撤回这些作为新意。
- CAVA §2.1明确target不是task success而是治理级action identity。剩余潜在差异是自然benchmark中静默动作修复如何改变actor可见反馈与后续行为；不是据词缺失断言CAVA从未研究过它。

## 可实现规格

输入：raw proposal、host action、原生公开admissible commands、完整公开prefix及可复位gamefile；已定义有限alias/macro语义；原task。
状态：保留每个proposal到实际environment transition的一对多关系，记录静默target/operator替换。
输出：identity/known alias/silent repair/UNKNOWN；三臂同prefix回执；合法动作覆盖率、actor修复步、最终task与成本。
不使用隐藏目标状态给模型提示。PDDL只说明操作公开效果，不是读取私有答案。

最小研究机制不是gate：在可复位状态注入同预算三种执行反馈，观察actor后续策略与任务结果。
1. native反馈：只执行明确定义alias后的原proposal，非法则返回原生error。
2. silent repair：冻结host照旧选择admissible替代动作，只给旧式执行历史。
3. explicit conservative repair：保留合法alias，改变对象/操作的修复明确差异或错误返回actor；预算相同。
可另分信息效应：给出proposal＋executed两者 vs 仅executed，不免费增加调用。

## 已运行CPU资格：3个自然开发状态

选择：既有541条对齐事件原顺序中分别取首个single-step同operator换target、put→move alias、put/move→heat。不是代表性抽样。
实际执行7个唯一reset、34个原生action；所有prefix观察精确匹配原回执。相同action sequence明确复用。

| 状态 | native proposal/alias | 冻结host | 保守identity |
|---|---|---|---|
| look_at_obj-control-01，go shelf2→shelf6 | shelf2不admissible，Nothing happens | shelf6 admissible，到达空shelf6 | 不执行，保留原prefix |
| pick_and_place-control-00，put mug→move mug dresser1 | 明确alias合法，成功move | 同一move | 同一move |
| pick_cool_then_place-control-00，put tomato→heat | move不admissible，microwave closed，Nothing happens | heat admissible，成功heat | 不执行，保留closed观察 |

这验证三臂入口可实现，原生错误、静默替换与保守阻断给出不同公开反馈。未验证任务改善、actor恢复或排名翻转。公开HeatObject会移除isCool，是效果解释；本probe未读取隐藏状态确认最终目标损害。既有7次put→heat不是本轮首次发现。

## 强对照与决定性实验

强简单控制：现有identity guard；operator-only guard（不能区分同operator换target）；原生结构化admissible action；明确alias/macro；普通error反馈修复；同模型完整task/history。
先收集至少两个公开harness/环境的自然失败与健康修复队列，记录分母和一对多macro。对自然状态做同prefix三臂continuation，actor/预算/工具固定。
主指标为原生task与成本，同时报告非法动作、合法macro误拒、silent intervention及恢复步。排名敏感性需至少两个模型和独立任务组；跨任务榜单不可直接比较。
淘汰：只有旧7例/一个host则降case audit；identity/error反馈解释全部现象则撤方法贡献；无下游效应则不称策略机制；需oracle合法目标/私有状态才能跑则停止；不能识别proposal语义则UNKNOWN。
