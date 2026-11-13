# EGAB 实验记录

整理日期：2026-11-13。本页包含 SQLite 双向认知覆盖契约（`ECC v2.1`）双模型家族评测、十代理共同设计、两轮十方向创新发现、五方向筛选、7B受控说明位置及已完成14B复现；执行日期、模型、预算和源码身份以各轮冻结记录为准。

项目入口：[双向认知覆盖契约论文](../paper/epistemic-coverage-contracts.md)、[论文当前稿](../paper/manuscript.md)、[论文工作区](../paper/README.md)、[研究状态](../docs/RESEARCH_STATUS.md)、[系统说明](../docs/system.md)、[使用方式](../docs/quickstart.md)。

## 已完成研究

| 研究 | 冻结设计与结果 | 证据范围 |
| --- | --- | --- |
| SQLite 双向认知覆盖契约（`ECC v2.1`），2026-11-14 | [方法论文](../paper/epistemic-coverage-contracts.md)、[离线复算结果](../paper/results/epistemic-coverage-contract-20261113.md)：`390` 道独立 SQLite 题（`44` 个数据库：CL-BENCH 两阶段迁移 `40` 题 + Spider `250` 题 + BIRD-SQL Mini-Dev 企业库 `100` 题）× 双模型家族（`Qwen/Qwen3-8B` Thinking 与 `google/gemma-4-31B-it` Thinking，`N=780` 成对评测）；全量 44 库 Step-0 E2E 成功：**ECC `575/780`（73.72%，`0` 次验证器调用）** vs Native `491/780`、执行门控 `562/780`、自由 LLM 验证器 `557/780`（`1,067` 次调用）；34 库子集 **`470/580`** vs `399`/`454`/`446` | 全量 44 库显著优于 Native（`p=1.01e-15`）与自由 LLM 验证器（`p=0.0328`），34 库相对三基线均 `p<=0.0009`；`Gemma-4-31B` CL-BENCH 8 臂正交消融中 `Backward+Stage` 达 `25/40`（`62.5%`，`p=0.0215` vs Native），`Full ECC v2.1` 达 `20/40`（SQL 降 `40.92%`，token 降 `55.11%`）。`N=780` 为 `2×390` 成对评测（含 20,000 次分层任务簇 bootstrap）；仅覆盖结构化 SQLite 回执，不改变 ScienceWorld/ALFWorld 负面结论 |
| 十代理共同设计与交叉复议，2026-11-11 | [四方向规格](../paper/collaborative-frontier-20261111.md)、[讨论修订与公开CPU入口](../artifacts/collaborative-frontier-20261111/README.md)：40题87配对、29对单人范围审查；三历史state的7次唯一reset/34动作；有限编译及构造接口检查 | A证据支持编译、B宿主静默修复实证优先，D/C条件备选；无新评测模型调用或任务收益。普通规划/lazy后端追平，编译器仍需强对照；非法direct分支不作两个合法策略对比 |
| 第二轮十代理创新筛选，2026-11-11 | [综合报告](../paper/novelty-discovery-ten-r2-20261111.md)、[十份报告与公开重放](../artifacts/novelty-ten-r2-20261111/README.md)：真实40题记忆序列、原始SQL开发轨迹及既有回执审计；零新增评测模型调用 | 记忆暴露竞争与SQL测量问题仅条件保留；未验证新方法或完整任务收益。7次放置→加热为宿主提案改写，不能直接作为模型目标遗忘证据 |
| 十代理创新发现，2026-11-11 | [综合报告](../paper/novelty-discovery-ten-20261111.md)、[十份报告与筛选证据](../artifacts/novelty-ten-20261111/README.md)：零新增模型调用；216份旧回执来源审计、6条源轨迹的13次唯一CPU重置/83动作，以及SQLite构造例 | A02/A03仅条件保留，尚无新颖性或收益通过验证；其余方向有文献、数据或强简单对照阻断。原生回放和构造例不计成完整新任务评测 |
| 五方向创新可行性，2026-11-11 | [综合报告](../paper/novelty-screen-20261111.md)、[五份报告与原始证据](../artifacts/novelty-five-20261111/README.md)：五个独立代理分别查文献、实际测试，102本地模型调用 | 无独立方法主张通过筛选；简单对照与强语义基线解释主要效果。包含首动作、条件判断、单步纠错与事实生命周期，未验证完整任务收益 |
| ALFWorld，2026-11-11同任务14B复现 | [协议](../paper/notice-position-replication-protocol.md)、[结果](../paper/results/notice-position-replication-14b-20261111.md)：36目标×3臂、108/108集，absent/front/tail成功21/36、22/36、2/36；主front−tail为+55.56个百分点，p=1.0967254638671875e-5，95%区间[38.89,72.22]个百分点 | 同一控制器和原36任务，两模型均为Qwen2.5；前置相对无说明p=1，前置5/36集零动作。跨模型D仅描述，不计72个独立任务 |
| ALFWorld，2026-11-10受控说明位置 | [协议](../paper/notice-position-control-protocol.md)、[结果](../paper/results/notice-position-control-20261110.md)：36目标×3臂，完整108集；absent/front/tail成功22/36、23/36、0/36；主front−tail为+63.89个百分点，p=2.384185791015625e-7，95%任务bootstrap区间[50.00,77.78]个百分点 | 同一控制器、helper、预算和chat位置；六个既有valid_seen家族。前置相对无说明p=1，未证明协作净收益；原中断批次独立保留，不合并 |
| ScienceWorld，2026-10-20至21 | [提升空间实验](../paper/headroom-result.md)108集；[弱档复现](../paper/headroom-replication.md)108集，compact−baseline平均得分差+9.75，p=0.25，未复现主要收益 | 12目标、单模型、单环境；重复运行不增加独立目标数 |
| ScienceWorld，失败恢复确认 | [协议](../paper/confirmatory-protocol.md)、[结果](../paper/failure-recovery-confirmatory.md)：7目标×3臂×3重复；baseline/raw/compact成功10/21、13/21、16/21；主要p=0.125，`not_supported` | 先按baseline失败富集再冻结；compact也破坏3次baseline成功 |
| ScienceWorld，2026-10-27后续批次 | 13目标×3臂×3重复，共117集；baseline/egab成功22/39、25/39，reviewg为39个计划运行中28成功、38有效；egab−baseline主要p=0.461，`not_replicated` | 5个旧genetics目标和8个新目标；一个reviewg基础设施错误按原协议排除，未重跑 |
| ALFWorld，协作说明位置 | [论文记录](../paper/alfworld-notice-position.md)、[复算结果](../paper/results/alfworld-notice-position.md)：9个冻结campaign共216集；首次续写点前的说明伴随行动退化 | 12个已暴露开发任务、固定7B模型；迭代设计，非预注册因素实验 |
| ALFWorld，revision 6 | [系统实验记录](../docs/alfworld-collaboration-benchmark.md)：30任务开发池60集，baseline 22/30、EGAB 0/30，成对0胜22负8平，p=4.76837158203125e-7 | 同时改变命令门控、公开证据摘要与咨询触发；不作单组件因果判断 |
| CL-BENCH数据库 | [开发记录](../docs/database-experience-benchmark.md)：32B helper scope-repair完整冻结9/40，复用7B actor baseline为4/40 | 早于后续逐题修复；局部不同源码的成功不能合成新40题成绩 |

主稿中的`egab`/`compact`是操作经验呈现臂；后续独立协作helper、`reviewg`和数据库修复分别对应其他实现。各轮分开报告，不拼接成功数。ScienceWorld的救援/破坏计数按目标和重复编号配对独立运行，不表示同一轨迹上的因果救援。

## 14B复现执行记录

[Qwen2.5-14B同任务复现](../paper/notice-position-replication-protocol.md)于北京时间2026-11-11 01:18:57完成。[完整归档](../artifacts/notice-position-replication-20261110/README.md)保留全18文件核验、36次零模型复位、单GPU动态检查、模型调用前冻结、9集smoke及108集正式回执。两阶段均零基础设施错误，smoke不计入正式成绩；完整主分析已在无网络、无原模型或数据挂载的容器中复算，JSON/Markdown逐字节一致。复用原36任务，不增加独立任务数，也不作为跨模型家族泛化证据。[先前收尾准备](../artifacts/notice-position-replication-preparation-20261110/README.md)作为历史过程保留。

## 仓库内证据

历史冻结报告、配置、分析和可用原生回执存放于`artifacts/research-records/`。该目录保留选定文件的原始字节，机器路径作为历史运行元数据保留；从下表和文件清单导航。模型权重、环境安装、完整数据库和凭据文件不属于该记录包。

2026-11-10的[独立归档](../artifacts/notice-position-control-20261110/README.md)分开保留9集smoke、v2中断现场和v3完整108集。v2完成61集，第62集因容器临时空间不足在零模型调用时失败，46集未尝试。临时容量从2 GiB改为8 GiB并通过108次零模型启动检查后，v3按同一计划从头完整运行；两次尝试的结果与成本没有拼接。

这个历史归档包共473份原始文件、61,581,196字节；[文件清单](../artifacts/research-records/manifest.json)记录每份文件的来源相对路径、字节数、SHA256与实验分组。论文中引用的9项ALFWorld冻结身份全部匹配。

| 记录 | 仓库内入口 |
| --- | --- |
| SQLite 双向认知覆盖契约（ECC v2.1），2026-11-13 | [方法与实验论文](../paper/epistemic-coverage-contracts.md)、[统计账本](../paper/results/epistemic-coverage-contract-20261113.md)、[统计JSON](../paper/results/epistemic-coverage-contract-20261113.json)、[离线输入向量与SHA256包](../paper/results/epistemic-coverage-contract-20261113-inputs.json)、[复算脚本](../paper/analysis/epistemic_coverage_contract.py) |
| 同任务14B复现，2026-11-11 | [结果与费用](../paper/results/notice-position-replication-14b-20261111.md)、[完整统计JSON](../paper/results/notice-position-replication-14b-20261111.json)、[smoke与正式回执归档](../artifacts/notice-position-replication-20261110/README.md) |
| 受控说明位置，2026-11-10 | [结果及费用](../paper/results/notice-position-control-20261110.md)、[完整统计JSON](../paper/results/notice-position-control-20261110.json)、[各阶段归档与清单](../artifacts/notice-position-control-20261110/README.md) |
| 弱档复现现存副本 | [协议](../artifacts/research-records/scienceworld-feedback-verified-20261021/PROTOCOL.md)、[汇总JSON](../artifacts/research-records/scienceworld-feedback-verified-20261021/summary.json)、[中文结果](../artifacts/research-records/scienceworld-feedback-verified-20261021/result.zh.md) |
| 后续ScienceWorld反馈研究 | [英文稿](../artifacts/research-records/scienceworld-feedback-verified-20261021/PAPER-en.md)、[中文稿](../artifacts/research-records/scienceworld-feedback-verified-20261021/PAPER.md)、[主张记录](../artifacts/research-records/scienceworld-feedback-verified-20261021/CLAIM.md)、[当前勘误](../paper/decision-point-review-corrections.md)；与同目录保留的旧复现汇总分别解释 |
| ScienceWorld 13目标 | [结果](../artifacts/research-records/scienceworld-13target-20261027/RESULT.md)、[配置](../artifacts/research-records/scienceworld-13target-20261027/experiment.json)、[汇总](../artifacts/research-records/scienceworld-13target-20261027/summary.json) |
| ALFWorld说明位置9轮 | [论文表](../paper/results/alfworld-notice-position.md)、[复算JSON](../paper/results/alfworld-notice-position.json)；各轮plan、rows、逐集回执与冻结benchmark源码按原目录名收录，见文件清单 |
| ALFWorld revision 6，30任务池 | [配置](../artifacts/research-records/alfworld-collaboration-rev6-pool30-20261027/plan.json)、[零模型预检](../artifacts/research-records/alfworld-collaboration-rev6-pool30-20261027/preflight.json)、[分析](../artifacts/research-records/alfworld-collaboration-rev6-pool30-20261027/run/analysis.json)、[逐集索引](../artifacts/research-records/alfworld-collaboration-rev6-pool30-20261027/run/rows.json) |
| 数据库9/40完整旧冻结 | [结果](../artifacts/research-records/clbench-database-20261022/questionwise-20261025/c-only-final-public-ledger.md)、[逐题公开账本](../artifacts/research-records/clbench-database-20261022/questionwise-20261025/c-only-final-public-ledger.json) |
| 数据库逐题开发与失败 | [开发汇总](../artifacts/research-records/clbench-database-20261022/questionwise-20261025/review.md)、[q03失败](../artifacts/research-records/clbench-database-20261022/questionwise-20261025/q03/attempt-14-32b-public-recovery/public-review.md)、[q07失败](../artifacts/research-records/clbench-database-20261022/questionwise-20261025/q07/attempt-03-32b-category-target/public-review.md) |

可用的逐集回执用于离线核对；论文中未找到原始回执的批次仍以已提交协议和结果页为证据，不能据此宣称已提供完整复现包。

弱档复现副本的协议为`egab.scienceworld_headroom_replication.v1`，实验哈希为`6c7525ee6984cfea7e64bb76f99f94a690a0691740bb2595da0ddcacd0a8673b`，与主稿复现记录一致。其所在目录后来用于反馈研究；该目录的其他论文稿与当前主稿分别保留，不能按目录名合并实验。

## 离线核对

SQLite 双向认知覆盖契约（`ECC v2.1`）全部成对检验与 20,000 次分层任务簇 bootstrap 只需标准库 Python 直接核对：

```bash
python paper/analysis/epistemic_coverage_contract.py --check
```

14B同任务复现的完整分析同样只需标准库Python，参考与新模型仍按36个任务配对；输出目录须尚不存在：

```bash
campaign=artifacts/notice-position-replication-20261110/alfworld-notice-replication-14b-20261110-v1
reference=artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3
python -I -B "$campaign/notice_position_replication.py" \
  --campaign "$campaign" --reference-campaign "$reference" --out "$FRESH_RECOMPUTE_DIR"
cmp "$campaign/derived/result.json" "$FRESH_RECOMPUTE_DIR/result.json"
```

受控说明位置108集的复算只需标准库Python与仓库内记录；`FRESH_RECOMPUTE_DIR`须是尚不存在的新目录：

```bash
campaign=artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3
python -I -B "$campaign/notice_position_control.py" \
  --campaign "$campaign" --out "$FRESH_RECOMPUTE_DIR"
cmp "$campaign/derived/result.json" "$FRESH_RECOMPUTE_DIR/result.json"
```

ALFWorld说明位置论文的216集可直接从仓库内记录复算，不调用模型：

```bash
python paper/analysis/alfworld_notice_position.py \
  --root artifacts/research-records --out paper/results --check
```

系统验证使用仓库原有入口：

```bash
make check
python scripts/check_wheel_build.py
python scripts/check_wheel_install.py
```

系统检查、协议检查和引用存在性均不替代任务正确率。token比较按原记录口径解释；仅在线消耗不等于完整获取、提炼与维护成本。
