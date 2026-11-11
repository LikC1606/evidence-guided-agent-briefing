# Need Map

Deliverable: 判定异步 helper 协作是否有超出普通并行/critical path 与陈旧状态撤销的可辩护研究方向。
Target: 主 agent 继续执行、helper 建议延迟到达的算法与实证；优先 2025–2026 原始论文。
Constraints: 主仓只读；只写本 lane；无新模型/GPU/付费 API；同信息、全成本基线；10–15 分钟。

1. Need: 已有方法如何调度在飞行中的推理、消费晚到结果、取消任务？ -> 排除普通异步工程 -> 原始方法/代码 -> 具体 join、interrupt、reuse、cancel 机制。
2. Need: 自然任务中何种迟到结果仍有用，或何种损失不被状态检查解释？ -> 决定具体 pivot -> 原始结果/失败 trace -> 同任务迟到作用或明确 limitation。
3. Need: 一个可被公平比较推翻的最小改进是什么？ -> 形成候选或否决 -> 方法设置和本地既有日志 -> 同信息、同总算力的强简单基线与停止规则。
