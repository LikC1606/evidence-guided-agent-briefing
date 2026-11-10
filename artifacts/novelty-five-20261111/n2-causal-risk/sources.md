# N2 原始文献与创新边界

2026-11-11，定向三篇原文核查。E=已读原文或执行输出直接支持；I=据此推断；?=未测试。成功读取均为 full_text，完整提取快照和 SHA256 见 `raw/source-metadata.json` 与 `.deep-research/sources/`。没有据搜索空结果宣称首创。

| 原始来源 | 已读定位与事实（E） | 对 N2 的限制（I） |
| --- | --- | --- |
| [Causal Memory Policy: Making Memory Utility Identifiable by Intervening on Retrieval](https://arxiv.org/html/2610.02070v1) | §3，正文缓存第363行起：预留检索上下文槽位，按已知倾向概率随机暴露记忆，保证 positivity；用 self-normalized inverse-propensity weighting 估计效用，区分设计与估计器贡献。 | “随机给记忆以估计因果价值”“按记忆效用筛选”已有直接先例；换成在线 advice 不能独立构成方法创新。 |
| [Selective Critique for Cost-Aware LLM Agents in Long-Horizon Decision Making](https://arxiv.org/html/2610.07335v1) | §3 gate 及 §4.1，正文第287–309行：定义 `VoI(z)=E[Δ|z]`，最优调用规则为 `E[Δ|z]>c`；以动作 entropy/top-2 margin 近似。 | “预期净收益超过成本才反馈”已有明确公式与实现，不能当 N2 的贡献。 |
| [The Intervention Paradox: Accurate Failure Prediction in Agents Does Not Imply Effective Failure Prevention](https://arxiv.org/html/2602.03338) | §1、Figure 1：同任务 baseline/intervention 的2×2表定义 failure p、recovery r、disruption d；给部署阈值 `p*=d/(r+d)`；提出50任务 pilot。§3按 task 划分训练/验证/测试，并校准 failure predictor。 | “同时看救回与破坏”“准确失败预测不保证干预收益”“用小pilot决定干预”均直接重叠。其独立整集成败表同样不应被 EGAB 直接解释为同轨迹个体因果标签。 |

据三篇原文已足以否决宽泛方法新意，本轮没有继续堆文献。未独立复现以上论文效果，未系统穷尽所有 causal policy / principal-stratification 文献。

有条件保留的更窄问题（?）：同一公开 checkpoint、同一历史/剩余预算/建议正文下随机暴露，估计可部署的 outcome 分布差异及不确定性，再在新任务评估保守干预。该实验设计能减少目前 notice study 的识别混淆，但设计正确本身不构成新算法；仍须证明比 SAG 廉价 gate、固定频率和一次性建议有额外净效益。

进一步统计限制（I）：对随机生成的 actor，即使 checkpoint 重置可以得到各臂成功概率，通常也不能不加假设就识别个体级联合潜在结果 `P(Y1=1,Y0=0)` 与 `P(Y1=0,Y0=1)`。按相同 seed 配对会定义一种人为耦合；不能自动等同真实个体救回/破坏。报告应使用明确的分布效应、耦合约定或部分识别界。
