# P04 种子：把宿主动作改写视作可审计的评测干预

E：旧B03已发现7次放置提案被host改为heat，revision6早已有identity guard。因此修这7个错或加operator guard不是创新。
? 领域问题：benchmark harness的动作归一化/补全是否可能改变被评的策略，且跨模型/任务造成不同程度的干预？
? 候选不是又一个guard，而是**给动作适配器做语义差分审计**：在同一可复位状态分别执行native proposal解释与adapter执行，比较任务相关状态效果；将等价别名/宏与操作改变分开。
? 当proposal不是可执行动作时，不能随意造一个“正确执行”分支；只审计有公共操作语义/可解释宏的子集，其余标无法识别。
? 创新潜力是可识别的评测归因与可复算反例集：如果不同harness改变模型排名，则论文主要贡献可以是实证现象和公平评测协议，而非新缩写算法。
最近方法待核验：动作纠错、shielding、translation validation、ActionBench等。
强简单baseline：当前identity/operator guard；使用原生结构化admissible action；原生环境自己的macro执行。
淘汰：若只复现老7例，或所有现象均被operator invariant消除，且没有模型排序/任务效应，则不作为新方法方向。
实现入口：输入(raw proposal, canonicalized action, public state, public effect schema, goal predicates)；输出(identity/known alias/unknown/semantic intervention及差分证据)。先受限公开PDDL，不做通用自然语言证明。
