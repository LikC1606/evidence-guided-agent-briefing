# N4：原始文献与差异边界

本次直接读取四篇作者论文正文，范围是方法与相关失败分析；没有复现其性能数字，也没有把定向阅读当作全球首创检索。

| 已读原文 | 直接证据（E） | 对候选创新的限制（I） |
| --- | --- | --- |
| [CRITIC: Large Language Models Can Self-Correct with Tool-Interactive Critiquing](https://arxiv.org/html/2305.11738)，取得PDF为v4（2024-02-21），§3.2–3.4、§4 | 使用外部工具验证已有输出，再根据含错误定位、可执行建议或可信依据的critique修改。§3.4称critique可“identify errors, offer actionable suggestions, or provide credible groundings”；§4同时比较纠正全部样本与只纠正错误样本的oracle设置。 | “有证据再纠正”“外部验证后给建议”已有直接先例。必须证明证据约束如何可执行、减少哪些错误修改，不能仅增加evidence字段。 |
| [Self-Refine: Iterative Refinement with Self-Feedback](https://arxiv.org/html/2303.17651)，取得PDF为v2（2023-05-25），§2、Algorithm 1 | 反馈需 actionable、specific，明确指出应改输出中的具体短语；原文：“the feedback should identify concrete phrases in the output to change.” 根据反馈迭代修改，并保留先前反馈避免重复。 | 最小、具体的修改建议不是独立新意；不能将“保留其余计划”或“短补丁”直接包装为新的反馈范式。 |
| [SAG: Selective Critique for Cost-Aware LLM Agents in Long-Horizon Decision Making](https://arxiv.org/html/2610.07335v1)，§3.2–3.3 | critic获得决策上下文和admissible actions，返回诊断与建议动作；解析不成合法动作时回退actor top-1动作。原文：“If the critic output cannot be parsed as an admissible action, SAG falls back to the actor’s top-1 action under qt.” | 拟动作复查、合法动作集合与保留原动作回退均已有。N4只能尝试区别于“可解析即接受”的公开反证校验，而不是声称发明动作建议。 |
| [Accurate Failure Prediction in Agents Does Not Imply Effective Failure Prevention](https://arxiv.org/html/2602.03338)，取得PDF为v1，§1、§3、§6–7、附录B | 同时研究recovery/disruption；回退可破坏正确轨迹，导致不必要搜索和连续干预；其失败分析指出单次早期rollback可使agent放弃正确答案并反复换策略。 | “critic会破坏正确动作/过度规划”已有直接研究。新点需是可验证的选择性不修改机制及其超越廉价gate的收益。 |

原文快照均存于 `literature/.deep-research/sources/`：

- CRITIC：REF-4D90EF89DDC3B098，snapshot `b0f4306efa8fdc7acfee9dd0cba01cc27338a5cb62fab947f5f1d22247e1e2aa`，text SHA256 `a1318cf14730cb6ded079027ac7c4799850090cf4f16bb0c68edf12decb0cc1e`。
- Self-Refine：REF-CDE866E8744FB1A5，snapshot `5fbb9fe564a13533512b5c2dc10829a6057d1a8293c18db3a81f1a976b328d0c`，text SHA256 `8c87f58d44dae262b4e7f5a78ee6958b802762d965bcaa809baf80483ec85e42`。
- SAG：REF-F99AA5FB0090CA33，snapshot `6de300ae3b4fb3a90abadd8a9d0245715a92aba74b430a88d0099024d77accbb`，text SHA256 `ca38875e47db321d35afa22d5ee533abd877762c2e6b20df1edf5aa85e66951b`。
- Intervention Paradox：REF-253C0CA3B2247EA6，snapshot `653d2a9e972bce1f763bd7f077f303875269c8f0feee1e19578b6393090bd246`，text SHA256 `bdbe4ce252b3838c314e9d5959b0b2b2fc71a3da2e60dad5589b1adb74f21103`。

判断：宽泛方法主张应放弃。尚可测试的是“根据公开可检查证据保留原动作，且比repeat-only gate更好”的具体机制。当前小测只支持筛选这个假设，不能证明其新颖或任务收益。
