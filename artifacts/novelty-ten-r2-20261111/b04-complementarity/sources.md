# B04 原始来源与实际阅读范围

E表示已读正文；下载全文不表示通读。均于2026-11-11读取，正文hash/snapshot/页码保存在本lane `.deep-research/sources/`。

1. **The Interaction Tax: When Communication Erases Diversity in Multi-Agent Teams**，arXiv:2608.23541v1。
URL：https://arxiv.org/html/2608.23541v1 （reader实际从同版本PDF提取）。
实际读：§3–5，p2–4；补充材料工作流和代码入口；未逐表复核整个附录。
定位：保存文本L136–153（单agent与多agent配置），L340–418（可修复性及局限）。
决定性原句：“they do not directly test which lower-bandwidth information channel is best.”
另一原句：“No configuration achieves positive aggregate MEG”。
范围：11个verifier-scored优化任务，主实验5seed；这不是普遍否定多agent。
重叠：独立提案、多样性塌缩、批评修复性、强单agent基线均已有。
差别：固定同一actor前缀的净修复及同训练单agent对照，本轮所读未见直接识别；不宣称全文不存在。

2. **Peacemaker or Troublemaker: How Sycophancy Shapes Multi-Agent Debate**，arXiv:2509.23055v1。
URL：https://arxiv.org/abs/2509.23055v1。
实际读：§3.1–3.3、§4、§5.1及Table1，p3–6；persona实验读开头，未核验全部附录prompt。
定位：L214–240（DCR/NAR定义），L361–483（同/异模型结果与相关性）。
原句：“Disagreement collapse occurs when the system fails to progress from positive disagreement to positive agreement during the debate.”
原句：“we parameterize each agent’s behavior using system prompts”。
范围：CommonsenseQA与MMLU Pro；DCR含持续分歧；sycophancy相关性不是全部错误的因果识别。
重叠：保留分歧、混合persona、正确答案被放弃均已有；不是训练条件互补新证据。

3. **Training Language Models to Self-Correct via Reinforcement Learning (SCoRe)**。
URL：https://arxiv.org/abs/2409.12917 （此次读取未版本化URL，提取正文日期2024-10-7；不猜版本号）。
实际读：§1、§4主要失败分析、§5.1–5.2及Table1，p2、p6–10；未通读全部评测/附录。
定位：L268–317（基础模型转移），L546–658（两阶段训练与奖励）；hash `de55fede209f87e95393ffef757675ae942ea6db8752b6c635ee64a6d0e011cc`。
原句：“assigns a heavy negative penalty to transitions that change a correct response to incorrect in the second attempt.”
原句：“a distribution mismatch between mistakes made by the data-collection policy and the model’s own responses”。
重叠：自己生成纠错数据、在线更新、解耦错误分布、错误→正确奖励及改坏惩罚已有。
差别：它是单model自纠，构成必须打过的强对照，不能因改叫helper而取得增量。

4. **MAPoRL: Multi-Agent Post-Co-Training for Collaborative Large Language Models with Reinforcement Learning**，arXiv:2502.18439v1。
URL：https://arxiv.org/html/2502.18439v1。
实际读：§4.1–4.3、§5.1–5.4的设置与奖励分析，p5–9；未核验全部理论证明/迁移实验/代码。
定位：L489–527（influence-aware reward），L703–779（自身修订/影响别人奖励），L1025–1143（消融）。
原句：“This reward not only considers the verifier’s score for the current solution ... also incorporates the impact of this solution on the future answers of all agents.”
以上句含省略，完整可核查短摘录：“the impact of this solution on the future answers of all agents.”
原句：“providing useful incorrect answers that lead to better future responses”。
重叠：训练agent纠错、吸收正确意见、正确影响别人、错误但局部有用的意见均已有。
范围：GSM8K/ANLI及指定小模型训练；不以其摘要的co-training增益代替本轮严格同计算验证。

5. **Complementary RL: Towards Efficient Experience-Driven Agent Learning**，arXiv:2603.17621v2，正文版本标注2026-06。
URL：https://arxiv.org/abs/2603.17621v2。
实际读：§2.1–2.3及基础结构，p3–5；未逐项复核后文全部成绩/附录。
定位：L184–208（静态experience失配），L331–364（guided/free分组与组内advantage）。
原句：“assigning a binary reward r(m) ∈{−1, +1} based on the outcome of the trajectory it guided.”
原句：“the actor fails to internalize experience into its own capabilities and instead develops an over-reliance on external guidance.”
重叠：按actor能力持续演化extractor、以actor结果优化经验、避免依赖已有。
差别：跨episode经验提取不是本路同公共前缀的即时helper，但“共同演化”本身不能再称创新。

## 原始代码/数据

https://github.com/SummerAnn/interaction-tax ：Read范围README L82–119、L148–210、结果格式；保存ref `REF-7EE403FFEE3823D5`。
锁定commit `2d989fb83f02ccf272b9eab4fc90c3e1a57af6a2`，由 `git ls-remote HEAD`取得。
https://raw.githubusercontent.com/SummerAnn/interaction-tax/2d989fb83f02ccf272b9eab4fc90c3e1a57af6a2/src/protocols/multi-agent.ts
实际读L225–280：MAgICoRe有序保存初始/后续候选，仅更新更优方案；未执行外部源码。
精确12个结果URL、SHA-256、字节数见 `public-downloads.json`；离线分析见 `probe.py`。
`CONFIGURATIONS.md`读取同模型角色与三单agent机制；此文件初从main取回，commit文件用于主要源码与结果。
GitHub tree API返回403；Knapsack路径返回404。未据此声称仓库整体缺失此任务，未扩展下载。

## 未作为正文证据的线索

RECON两次检索没有取得可辨识的目标方法；一次arXiv检索超时，故不声称不存在。
另读取了process-supervised clinical multiagent论文局部，但它是SOP专家分工，与本题近邻较远，未纳入五篇主对比。
MAPoRL聚合DOI只读到摘要，后已补读上述arXiv原始全文局部；结论依据后者。
