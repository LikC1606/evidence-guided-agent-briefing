# P01 初版：经验的依赖变更，而不是冻结旧检索

状态：机制种子，待同行攻击；不主张已创新。E=直接证据，I=推断，?=未测。

## 种子A：从一次工具反例定位并重验证经验的最小依赖

具体薄弱点：长程agent记忆常把一条过程经验视作整体。环境局部变化后，沿用整个经验会错；按全局stage清空又丢失仍可用部分。
E 本地冻结ExperienceBank在stage变化时使全部current事实stale；不是“自动识别哪些事实仍真”。
? 将记忆表示为动作建议及其引用的可观察支持项，例如“此表含字段X”“这两个对象采用相同标识符”“COUNT覆盖所有行”。
? 一次真实工具反例只推翻最小支持集；先用一个低成本公开probe区分“绑定变了/结构变了/统计规律变了”，再局部重绑定并重用尚有独立支持的部分。
? 实现接口：输入(memory, support receipts, failed action+public error, current tool descriptions)；输出(revised dependency scope, one discriminating probe, repaired/rejected memory, audit trail)。
? 关键增量候选不是依赖图/三值逻辑，而是同工具预算下从反例挑一个能区分替代解释的revalidation probe，并避免对所有旧经验统一失效。
强对照：全局清空、按query旧snapshot缓存、TTL、普通truth-maintenance依赖失效、相同证据的直接LLM修复与简单schema probe。
若普通依赖失效+原生schema查询解释全部收益，停止“新方法”主张。

## 种子B：检索竞争只作为资格入口

B07已有40题自然bank暴露变化，但不是task harm。冻结旧snapshot即可保持原query，不能直接作为创新。
? 可用同一自然数据找到“旧经验的有效支持仍在，但新任务需要变化部分”的case，检查A是否有必要。
? 必须测试新相关任务/真实continuation，允许新记忆优于被挤旧记忆。
候选A与A-MEM/TrustMem/OAS/OSL-MR、非平稳记忆管理和标准TMS的差异仍需正文核验。

## 向同行的攻击点

P02：你观察的协作断层，究竟需要恢复哪种跨回合依赖？如果仅是重发原证据，消息缓存或原始历史就足够。
P03：你的目标/粒度/绑定错误若可由SQL lint发现，是否有真实case需要用工具反例区分多个符合局部类型的绑定，而不是再加检查清单？
希望把候选合并成一个共同接口：当前行动依赖哪些可观察主张，哪条反例要求重新验证哪一小部分，以及为何一个具体probe改变最终行动。
