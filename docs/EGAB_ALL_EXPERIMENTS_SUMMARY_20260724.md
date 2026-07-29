# EGAB 全部实验结果与不足总结

日期：2026-07-25

## 一句话结论

EGAB 的旧版 briefing 系统在搜索效率、稳定性和部分任务终点上有明显正向结果；这些实验不直接证明当前论文希望主张的“文献资料形成贝叶斯任务起始先验，并提升科研智能体”。V14 现在提供了第一组干净的正向机制证据：在冻结 CRN、开放假设空间和 public-only evaluator 下，Literature Prior 相对 Uniform Prior 在 Hill-Valley 的自然分布加权 candidate AUC，在 AutoResearch 为 `+0.1301`，在真实 DeepScientist 为 `+0.0873`；在 DREAM4 的 candidate AUPRC 中分别为 `+0.0843` 和严格通过的 V3 `+0.0683`。补充的 Native 比较在两个框架的四个任务上全部为正：AutoResearch 的领域级 candidate 增量为 Hill-Valley `+0.2774`、DREAM4 `+0.0922`，DeepScientist 为 `+0.2987` 和 `+0.0930`；但这些比较是在主实验结果已知后冻结的补充证据。

因此，目前最准确的判断是：**系统实现以及两个独立科学域、两个科研智能体框架中的机制复现已经成立；更广泛的任务泛化和正式统计主张尚未成立。**

## 1. 旧版 briefing EGAB

这组实验使用 brief、结构化策略或验证后的 policy 来指导智能体，能够说明“外部知识可以改善搜索”，但不能与当前贝叶斯先验实验合并统计。

| 任务 | 主要结果 | 判断 |
|---|---|---|
| AFA Who&When / DeepScientist | EGAB 11 轮最好 `79/184`，第 4 轮达到；Vanilla 需第 44 轮达到 `79/184`，50 轮最好 `80/184`；No-brief 11 轮仅 `24/184` | 强搜索效率信号，但只有一条主轨迹，且未超过 Vanilla 最终结果 |
| nanoGPT routefix-v3，6 seeds x 5 rounds | best@5：`4.028895`，Free-text `4.059050`，No-brief `4.120341`；AUC-best@5：`4.110701`、`4.166783`、`4.212835` | 旧版最干净的早期搜索效率结果；效果仍有 seed 异质性 |
| nanoGPT，100 rounds x 3 seeds | Treatment 在 best@100 上 3/3 获胜，平均改善 `0.010008 bpb` | 长程支持证据，但部分轨迹属于旧协议 |
| nanoGPT，10 rounds x 4 seeds | 最好 bpb：Brief `3.9126`，Control `4.0532`；无效率 `0.025` vs `0.075` | 支持过程控制和早期效率，不隔离贝叶斯概率作用 |
| ProteinBinding，5 pairs x 3 rounds | Treatment 5/5 获胜，Pearson 平均增量 `+0.032773`；崩溃 `0` vs `3` | 明显正向，但属于任务路线和执行 guardrail 作用 |
| BinaryClassEval，5 pairs x 5 rounds | Treatment 仅 2/5 获胜；best@5 平均增量 `-0.003874` | 明确负结果 |
| Symbolic-hidden，3 seeds x 2 rounds | 第一轮 solved `4.33` vs `3.67`；AUC2 `8.67` vs `7.67`；最终 `4.33` vs `4.00` | 支持早期机制选择，不支持普遍终点优势 |
| WALT | Compact no-intent brief 准确率 `0.9067`，Baseline `0.8171`，No-brief `0.7152`；3/3 seeds 胜 baseline | 强正向受控结果；但完整过度指定 brief 仅 `0.1857` |
| PINN optimizer selection | hidden error `0.807961`，No-brief `0.808189`；标准差 `0.024608` vs `0.075923` | 均值基本持平，只支持稳定性 |
| MIRO | ARI `0.557993`，No-brief `0.591436`；标准差 `0.001542` vs `0.064024` | 更稳定但均值更低，显示保守化 |
| RouterBench | 初版 unseen 有增益，但 seen 校准变差；修正版未保留增益 | 负面边界案例 |
| FastDetect | Baseline ROC-AUC `0.906059`，No-brief `0.874104`，Treatment `0.859689` | Treatment 最差，不应覆盖强解析基线 |
| M3SVM / IHDP | 修复提高了可审计性或有效性，但未改善 USPS accuracy / hidden PEHE | 仅可作为失败分析 |
| nanoGPT 组件消融 | 单个完整 seed 中 Search-only `1.031744`，Full-brief `1.031937`，No-doc `1.106195`，Irrelevant `1.105501` | 任务相关资料优于无关资料，但数据不完整，且 Full-brief 不优于 Search-only |

### 旧版能够支持的结论

- 外部资料形成的紧凑指导有时能显著提高早期搜索效率。
- 资料能够降低无效提案和运行崩溃，并降低部分任务的方差。
- 指导越强或越详细不一定越好；过度指定会限制探索甚至导致性能崩溃。

### 旧版不能支持的结论

- 不能证明贝叶斯概率本身有效。
- 不能证明对任意科研任务都有正向终点增益。
- 不能与后续 Literature/Uniform/Permuted 实验直接合并为一个总体效果。

## 2. 当前贝叶斯任务起始先验 EGAB

当前版本使用 Native、Evidence Only、Uniform Prior、Literature Prior、Permuted Prior 等对照；智能体自由生成假设，先验在任务开始时冻结，不由 EGAB 重排固定候选集合。

| 任务 | Literature Prior 主要结果 | 判断 |
|---|---|---|
| ADBench Speech V6 | AP `0.30653`；Evidence `0.23510`，Uniform `0.28545`，Permuted `0.39503` | 好于 Evidence/Uniform 均值，低于 Permuted；仅为 3 次调用的混合信号 |
| MatBench Steels V6 | MAE `195.98`；Evidence `208.54`，Uniform `209.72`，Permuted `174.02` | 好于 Evidence/Uniform，低于 Permuted |
| Steels fold-2 robustness | Literature `127.72`，Uniform `125.78` | 原先优势未在新 fold 复现 |
| MatBench expt_gap V7 | Literature `0.788164`，0/3 candidate promoted；Uniform `0.700558`，Permuted `0.690203` | 负结果 |
| MatBench Glass V8.1 | ROC-AUC `0.907123`；对 Uniform `+0.063899`，Evidence `+0.107146`，Permuted `+0.134118` | 当前最强的小样本正结果，但没有 Native 对照 |
| Glass V9，10 paired calls | Literature `0.795889`；Native `0.802970`，Evidence `0.804356`，Uniform `0.820791`，Permuted `0.809319` | 公共 gate 失败，V8.1 未复现 |
| Robertson ODE | hidden speedup `1.0641x`；Native `14.6257x`，Evidence `1.5978x` | 明显负迁移；先验将路线锚定在 analytic Jacobian，Native 找到 LSODA |
| Landsat V10d | Literature AP `0.759782`，Native `0.934437` | sampled-state 版本明显有害 |
| Wilt V11 | Literature `0.960046`，Native `0.967025`，Uniform `0.960616` | 与 Uniform 几乎相同，低于 Native |
| Fault V11 | Literature `0.786908`，Native `0.805985` | 输给所有对照，并使用更多 tokens |
| C-MAPSS FD001 V3 | Literature RMSE `10.8020`，Native `25.4389` | 数值正向但实验无效：先验语义错误，且各 arm 有效性不等 |
| C-MAPSS FD003 V3 | Literature RMSE `23.4373`，Native `27.0995`，Evidence `21.0599` | 好于 Native 均值但不如 Evidence；另有 admission/projection 与 prior persistence 缺陷 |
| FD003 V4 repair | Literature `32.9624`，Native `31.4745`；仅完成 10/12 cells | 未复现，缺失单元使比较不完整 |
| SATLIB AutoResearch V12 | Literature hidden `1.0102`，Native `1.1519`，Uniform `1.0682`，Permuted `1.1951`；对 Native 0/3 胜 | 正式负结果；先验压制了高收益自由探索 |
| Gas Drift DeepScientist | Literature balanced accuracy `0.549732`，Native `0.581177`，Uniform `0.513753` | 3/3 输 Native，3/3 胜 Uniform；概率组件有信号，但完整系统无增益 |
| SATLIB public fallback 开发测试 | Native candidate `0.99183 -> 1.29205`；Literature candidate `0.99459 -> 0.95013` 后被拒绝并恢复 incumbent | 证明能防止部署负迁移，不证明先验有效 |
| PMLB Hill-Valley V14 AutoResearch，12 pairs | 加权 candidate/final delta `+0.1301/+0.0559`；discordant `+0.4279`，same-state `+0.0066`；0 invalid | 当前第一组完整、干净的正向概率机制结果 |
| PMLB Hill-Valley V14 DeepScientist，12 fresh pairs | 加权 candidate/final delta `+0.0873/+0.0442`；discordant `+0.3742`，same-state `-0.0323`；24/24 真实 DS cells，0 invalid | 在第二科研智能体框架复现；仍是同一数据域 |
| DREAM4 V14 AutoResearch，12 pairs | 加权 candidate/final AUPRC delta `+0.0843/+0.0366`；discordant `+0.1927`；9 胜 2 平；0 invalid | 在独立科学域得到同方向结果，严格门槛通过 |
| DREAM4 V14 DeepScientist V3，12 fresh pairs | 加权 candidate/final AUPRC delta `+0.0683/+0.0291`；discordant `+0.1613`；5 胜 2 平；24/24 真实 DS cells，24/24 路线一致，0 invalid | 预冻结修复审计器与任务专用执行 skill 后完整重跑，严格门槛通过；V1 失败与 V2 中止仍保留为历史事件 |
| V14 跨域机制与成本审计，96 cells | 四个 block 的 discordant-minus-same-state 为 `+0.4220/+0.4065/+0.1880/+0.1612`；same-state 启动哈希均 `8/8` 相同，discordant 均 `4/4` 不同；Literature 总 token 在 3/4 block 更低，另一个 `+0.11%` | 预声明分层的事后统一复算，强化“概率改变启动状态才产生增益”的机制证据；不新增 Native 优势或总体显著性结论 |
| V14 AutoResearch Native 补充比较，4 tasks x 6 cells | Literature - Native candidate/final：Hill-Valley `+0.2774/+0.1397`，DREAM4 `+0.0922/+0.0504`；四个任务 candidate delta 全正；24/24 valid | 完整系统相对开放 Native 的正向补充证据；恢复链完整保留，但属于 post-outcome supplementary evidence，不是盲法 confirmatory evidence |
| V14 DeepScientist Native V2 补充比较，4 tasks x 6 fresh cells | Literature - Native candidate/final：Hill-Valley `+0.2987/+0.1793`，DREAM4 `+0.0930/+0.0405`；任务 E/F/C/D candidate delta 为 `+0.1765/+0.4208/+0.1258/+0.0601`；24/24 真实 DS cells，0 invalid | V1 在 13/24 后因 Windows sandbox 失败且全部排除；V2 预冻结 `danger-full-access` 后从零重跑，不复用 V1；结果支持完整系统竞争力，但仍是 post-outcome supplementary evidence |
| UCI HAR V14 discordant pilot | Acc：Literature `0.965014`，Uniform `0.972152`，配对 candidate delta `-0.007138`；Gyro 的 Literature 候选运行无效，Uniform 遇到审计误报 | 预声明机制 gate 失败，不启动 24-cell 正式 block，也不启动 DeepScientist 复制；保留为第三域负面/无效筛选记录 |

### 未进入正式 treatment 的任务

Ecological interaction、Kalman、Assignment、PCA、C-MAPSS FD004、Tennessee Eastman、ESOL 等在 V12 admission 阶段被拒绝。主要原因是概率接近中性、资料结论已被 Native 提出、因素不具有条件新颖性，或因素的真/假状态不能区分不同合法行动。DREAM4 的旧 V12 方案也曾被拒绝；后续 V14 使用了新的可分离预测状态协议，不能与旧方案混为一谈。Cardio、Satimage2、Burgers、Newtons、self-excited 等 headroom/smoke 也不能作为 efficacy 证据。

## 3. 当前最主要的不足

### 3.1 已有两个科学域，但外部有效性仍有限

V14 Hill-Valley 已满足协议干净、概率对照、全 CRN 分层、两种科研智能体框架复现和零无效单元。DREAM4 又在网络推断域得到 AutoResearch 与 DeepScientist 的同方向正效果；V3 在结果产生前冻结修复后的审计器和任务专用执行 skill，并以 `24/24` 路线一致性通过严格门槛，因此不再只是单一数据域或事后机制证据。统一机制审计进一步显示四个 block 的增益均集中在 discordant strata，而 hash-identical same-state placebo 接近零。AutoResearch 与全新 DeepScientist V2 Native 补充比较均显示四个任务的完整系统 candidate delta 全正，但两者都在主结果已知后冻结。每个域仍只有两个相关任务变体，因此任务选择偏差和外部有效性限制没有消失。

### 3.2 文献信息经常不是 Native 不知道的新知识

“非线性、类别不平衡、使用树模型、加入时间特征、分子描述符”等内容，强模型通常已经知道。下载了资料不等于增加了条件信息，真正需要的是 `I(Z; E | C_native) > 0`。

### 3.3 概率改变了信念，却没有改变最优行动

很多 factor 的不同状态最后都导向同一类算法，只改变 leaf size、正则强度等细节。此时 Literature 与 Uniform 很难产生稳定差异，贝叶斯概率没有实际决策价值。

### 3.4 将状态概率误当成行动价值，导致探索收缩

“某个任务状态更可能”不等于“与它相关的算法收益更高”。SATLIB 和 Robertson 中，Literature 因高概率因素选择了保守路线，Native 反而发现了高收益机制。这正是用户担心的优化路线过窄。

### 3.5 先验支持集仍有遗漏或语义错误

Gas Drift 没有充分覆盖 incomplete class support / prevalence shift；FD001 的 factor 与真实标签构造不符；FD003 曾把未通过 admission 的因素送入 treatment。错误先验会系统性偏置智能体。

### 3.6 public feedback 与 hidden endpoint 不一致

Gas Drift 的 public 指标明显偏向 Literature，但 hidden 反而偏向 Native；FD003 的 public-hidden 相关约为 `0.428`。这使候选 promotion 容易选择过拟合路线，也让 fallback 只能保证 public 安全。

### 3.7 重复次数太少，且不是严格随机种子

多数旧任务只有 1--3 次模型调用。V14 将主 block 提高到每个框架 12 个配对、24 个 cells，并使用冻结 CRN 分层，但模型采样本身仍不可 seed 控制。路线命中带来的方差仍然明显，因此当前不做正式总体显著性结论。

### 3.8 系统版本变化过多

V6--V12 之间经历 sampled state、MAP state、continuous/contextual prior、two-stage proposal 等变化。它们不是同一个固定 treatment，不能合并统计。大量修复发生在看到开发结果之后，也降低了旧结果的确认性价值。

### 3.9 工程保护不等于论文核心主张

fallback/promotion 已能阻止部分有害候选部署，这是有效工程能力；但它依赖 public feedback，只证明“最终不变差”，不证明“任务起始贝叶斯先验改善第一轮科研方向”。

### 3.10 严格 admission 下 benchmark 损耗很高

大量任务被拒绝说明：在无泄漏约束下，既有可靠来源、又是 Native 不知道、还能改变合法行动排序的先验并不常见。这可能是 EGAB 的适用条件，也可能意味着当前 benchmark 选择方式与论文主张不匹配。

## 4. 总体判断

| 问题 | 当前答案 |
|---|---|
| EGAB 系统能否检索资料并生成可审计先验？ | 能 |
| 能否把冻结先验提供给 AutoResearch / DeepScientist，同时保持开放假设空间？ | 能 |
| 能否检测先验使用并隔离 hidden evaluator？ | 基本能 |
| 能否通过 fallback 防止部分负迁移？ | 能，但这是工程保护 |
| 旧版资料指导是否有实验效果？ | 有，且在多个任务上明显 |
| 当前贝叶斯概率先验是否优于匹配的 Uniform Prior？ | 在 Hill-Valley 与 DREAM4 上均为正，并在 AutoResearch/DeepScientist 中方向一致 |
| 当前完整系统是否稳定优于 Native？ | 在 AutoResearch 与 DeepScientist 的四个已选任务上均为正；但这是 post-outcome supplementary evidence，不能消除任务选择偏差 |
| 是否已有顶会论文级主实验？ | 已有两个域、两个框架且严格通过的核心机制实验，以及两个框架的 Native 补充比较；仍缺更多独立任务和正式统计支持 |

目前最合理的论文表述是：

> 来源可追溯的任务起始概率通过先验预测状态采样，可以改变开放科研智能体的首个假设分布；当资料使共享随机数落入决策分离区间时，这一变化在 Hill-Valley 分类和 DREAM4 网络推断中都产生了跨 AutoResearch 与 DeepScientist 的正向边际效应。

现有结果已经证明两个科学域中的正向有效区间，并保留了旧系统的失败边界。DREAM4 DeepScientist 的预冻结修复重跑、same-state placebo、描述性 token 成本，以及 AutoResearch/DeepScientist Native 补充比较均已完成。DeepScientist Native V1 因 sandbox 在 `13/24` 后失败并全部排除；V2 预冻结修复后全新完成 `24/24`，没有复用 V1。论文下一步不是继续调优 treatment，而是在不改变 V14 的前提下扩大独立任务数量，并把现有 Native 结果严格标记为 post-outcome supplementary evidence。来源概率的主要消融已经由相同语义与来源、仅概率中性的 Uniform Prior 承担；额外 source ablation 只有在能隔离新因素时才值得新增调用。

DeepScientist Native 的 V1 事故记录为 `egab_runs/egab_v14_deepscientist_native_followup_v1_20260725/V1_PARTIAL_INCIDENT.md`；V2 主分析为 `egab_runs/egab_v14_deepscientist_native_followup_v2_20260725/DEEPSCIENTIST_NATIVE_FOLLOWUP_V2_ANALYSIS.json`，SHA-256 为 `c3bc4e463b5dff2c3416b3043deb464efbb34c9277ce17683afed3b91ea5761e`。
