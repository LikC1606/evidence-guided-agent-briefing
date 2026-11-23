# EGAB 当前研究状态

2026-11-23 下一轮选定 [ToolHop：检查 Agent 是否用对先前的工具返回值](../research/decisions/0018-test-evidence-use-on-toolhop.md)。计划在官方全部 995 道题上比较原版 Free Agent 和同一 Agent 加 EGAB 的表现，同时看最终回答，以及后续调用是否使用了先前拿到的值。该评测尚未启动。

2026-11-23 **Qwen2.5-7B-Instruct（BF16）** 已完成 AutomationBench 的 600 道公开原题。原版 API Agent 与加入 EGAB 顾问的版本均为 **0/600** 道整题通过。两组只用物理 GPU 0；1,200 个终态全部经过官方评分器复核。此前 4B 和已停止的 27B 均未计入。[完整结果](../paper/results/automationbench-7b-adviser-20261123.md) · [实验设置](../research/automationbench-adviser-evaluation.md)

2026-11-23 早期的 Qwen3.5-4B 控制器集成测试中，官方 Simple 练习集 7 道题通过 **3/7 → 6/7**，14 份终态评分全部复算一致。该数字仅描述旧控制器和练习题。[原协议、轨迹和运行交接](../research/automationbench-official-baseline.md)

2026-11-23 较早的开发实验用项目自写的 Agent 循环，在 AutomationBench v1.0.6 的 600 道公开原题上比较重设计前后。新版在执行过程中补查接口、回读已有证据，并在部分写入前读取目标。两版均用 Qwen3.5-4B 和物理 GPU 0。整题通过 **7/600 → 8/600**，配对差值 **+0.17 个百分点**，95% 区间 **[−1.00, +1.33]**。平均部分得分 **8.45% → 9.70%**，每题工具事件 **31.66 → 38.75**。已复算新版全部 600 份原生评分。整题通过率的提升在本次评测中仍不确定。[机制、轨迹和复算交接](../research/automationbench-evidence-agent.md)

2026-11-22 核验了用户提出的八套 Agent 评测。AutomationBench v1.0.6 的 **600 道公开计分题**和 **200 道 Simple 练习题**均在 CPU 上成功初始化并运行原生评分，断言异常为 0。手动走通了一道练习题的模拟邮件读取、CRM 更新和读回，整题评分从 0 变为 1。本轮模型调用为 0。建议优先用这套公开评测比较证据反馈和同预算的普通复核，保留 AgentDojo 两轮基线作为历史结果。[选型与预检记录](../research/evidence-feedback-benchmarks.md)

2026-11-22 筛选更轻量的交互评测，并在物理 GPU 0 上完成 AgentDojo v1.2.2 的两轮完整基线。Qwen3.5-4B 使用原调用接口通过 **45/97**，使用结构化 JSON 接口通过 **43/97**。有工具结果的题从 81 增至 96，模型调用从 411 增至 840。结构化组 54 道失败题中有 43 道拿到工具结果且没有记录工具执行错误。两轮覆盖全部四套任务，已核对 194 份原生评分。[候选比较与基线](../research/evidence-feedback-benchmarks.md)

2026-11-22 完成工具失败后的反馈对照。完整原版 AppWorld Dev 上，Qwen3.5-4B 的普通提醒与添加回执分别通过 **22/57 与 18/57**。逐题 2 胜 6 负，95% 场景区间为 **[−17.54, 1.75]** 个百分点。审核了 114 份原生评分，36 道题的首次反馈共享工具执行，21 道题完整复用同一轨迹。[结果和复算](../research/evidence-guided-feedback.md#development-comparison-after-a-tool-failure)

2026-11-22 Qwen3.5-4B 完成原版 AppWorld 的下一次读取对照。模型直接选择、按信息量排序、按操作后果排序在 Normal 均通过 **57/168**，在 Challenge 均通过 **75/417**。两套测试的 **585 题**逐题判定一致，按后果排序只改变 1 条读取。35 题有至少两个有效候选，其中 32 题的最高后果分并列。完整 Dev 逐一试过最终候选集的 7 条备选，最佳观测结果仍为 **22/57**。补读模型遗漏的后继页后，Dev 从 **22/57 变为 23/57**，逐题 3 胜 2 负，95% 场景区间覆盖零。共核对 **2,040 份原生评分**，新推理仅用物理 GPU 0。[方法、审计与复算](../research/appworld-next-read.md)

2026-11-22 Qwen3.5-4B 在原版 AppWorld 完成规划失败后的两组实时续跑。恢复规划前的分页回执对话，Normal 从保留失败反馈的 **42/168 升到 59/168**，Challenge 从 **58/417 升到 80/417**。增益分别为 **+10.12** 和 **+5.28** 个百分点，配对 95% 场景区间分别为 **[4.17, 16.67]** 和 **[2.40, 8.63]**。相对归档分页回执，两套测试的区间均包含零。两组共享规划及准备请求，保留其开销，新推理仅用物理 GPU 0。已核对 **1,284 份原生评分**，结果写入论文附录。[实验细节](../research/appworld-executable-action-plans.md#resuming-the-receipt-conversation-after-preparation-fails) · [复算交接](../research/appworld-optimization-handoff.md)

2026-11-22 可执行动作计划完成 Qwen3.5-4B 在原版 AppWorld 的两个完整测试分集。分页回执、直接执行、Actor 重写、独立复核分别通过 Normal 的 **56、42、40、41/168** 和 Challenge 的 **79、52、50、53/417**。直接执行较回执分别下降 **8.33** 和 **6.47** 个百分点，两组配对 95% 场景区间均低于零。两套测试中有 386 道题尝试规划，41 道生成可执行调用。2B 在完整 Dev 尝试两道，均未生成调用。本轮仅用物理 GPU 0，核对 **2,682 份原生评分**，含 699 份归档基线评分。[实验结果](../research/appworld-executable-action-plans.md) · [复算交接](../research/appworld-optimization-handoff.md)

2026-11-22 Qwen3.5-4B 在物理 GPU 0 上完成原版 AppWorld 两套测试集的独立复跑。分页回执对比查询历史，Normal 整题通过 **55/168 → 69/168**，增益 **+8.33 个百分点**（95% 场景区间 **[2.38, 14.29]**）。Challenge 通过 **69/417 → 76/417**，增益 **+1.68 个百分点**（**[−1.68, 5.28]**）。两组使用同一个生成种子，已核验 1,170 份原生评分。[分集审计](../research/appworld-fresh-rollouts.md) · [送审包与交接](../research/appworld-optimization-handoff.md)

2026-11-21 AppWorld 的 `selective-page-receipts` 现默认启用固定账号资料和已确认重复写入拒绝的复用。Qwen3.5-4B 和 9B 用同一组动作恢复轨迹在原版 Normal、Challenge 完成 **1,170 次回放**。实际 API 派发从无缓存的 **39,013 降至 35,586（−8.78%）**，较上一版缓存再少 **1,305 次**。逐题工具观察、原生请求日志、终态数据库和官方评分一致。[分集结果和运行方式](../research/appworld-selective-pages.md#pagination-receipts-with-action-recovery-and-read-reuse) · 论文 PDF（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/acl-default-cache.bPTbnZfS/appworld-pagination-review.pdf`）

2026-11-21 AppWorld Agent 支持在单题内复用两种固定的模拟账号资料读取。用 Qwen3.5-4B 和 9B 在原版 Dev、Normal、Challenge 完成 **1,284 次严格回放**，逐题工具轨迹、终态数据库和通过判定一致。两套完整测试集的实际 API 请求从无缓存的 **40,280 降到 36,057（−10.48%）**，本次新增缓存较上一版多省 **1,302 次（−3.49%）**。9B 的动作恢复与缓存组合在完整 Normal 和 Challenge 共多通过 **15 题**，各分集的 95% 区间均在零之上，两套测试合计少派发 **1,577 次（−7.99%）**。[分集结果与复算](../research/appworld-supervisor-read-reuse.md) · [交接](../research/appworld-optimization-handoff.md)

2026-11-21 AppWorld Agent 增加可选的来源复核。完整官方测试集上，回执让两款 Qwen 在 Normal 各多通过 1 题，在 Challenge 上 4B 持平、9B 多通过 2 题。20 个触发任务实例中，在下一次写入或提交前读到指定来源的实例从 2 个增至 11 个。四个任务通过率差异的区间均包含零。两款模型的 1,284 条固定回复回放逐条保持轨迹、原生请求日志、终态和评分一致，缓存将两套测试集的实际请求从 **40,249 降至 37,305（−7.31%）**。[完整结果与复算](../research/appworld-source-review.md)

2026-11-21 Qwen3.5-4B 与 9B 完成原版 AppWorld 三个分集的配对实验。两组都启用空动作恢复，从同一待执行动作开始实时续跑。给出未读页索引后，Normal 分别从 **49/168 提到 56/168** 和 **80/168 提到 89/168**。Challenge 两款各多完成 7 道，完整场景各少完成 1 个，任务增益区间均包含零。新版运行器将重复写入拒绝复用接入严格回放。**1,284 道回放**逐题核对了轨迹、请求日志、终态数据库和官方通过判定，两套测试集实际派发从 **40,280 降到 37,359（−7.25%）**。[完整结果与复算](../research/appworld-matched-page-review.md)

2026-11-21 新增 AppWorld 运行模式 `selective-page-receipts`。它结合分页回执、空动作恢复及三类读取缓存。Qwen3.5-4B 和 9B 在三个原版分集上完成 **1,284 对回放**，工具观察、终态数据库和官方评分逐题一致。两套测试集的实际请求从 **39,013 降到 36,891（−5.44%）**。[运行方式与完整审计](../research/appworld-selective-pages.md#pagination-receipts-with-action-recovery-and-read-reuse)

2026-11-21 Qwen3.5-9B 的空动作恢复在同一失败前缀后实时续跑。相对重新生成的对照，完整 Normal 的通过数从 **82/168 升至 90/168**，Challenge 从 **131/417 升至 138/417**。配对差值分别为 **+4.76** 和 **+1.68** 个百分点（95% 场景区间分别为 **[1.19, 10.12]** 和 **[0.72, 2.88]**）。[两套配对结果和交接](../research/appworld-action-recovery-handoff.md)

2026-11-21 分页回执 Agent 支持同时复用 API 文档、页面和详情响应。Qwen3.5-4B 和 9B 各完成 AppWorld 三个原版分集，共 **1,284 对回放**。逐题工具观察、原生请求日志、最终数据库和官方评分一致。两套测试集的实际派发从 **38,716 降到 36,713（−5.17%）**，其中 127 次节省来自文档缓存。[结果与复现](../research/appworld-selective-pages.md#combining-app-response-and-api-documentation-reuse)

2026-11-21 Qwen3.5-4B 的读取会话复用完成原版 AppWorld 全量测试。Normal 通过数从 **46/168 降到 39/168**，配对差值 **−4.17 个百分点**（95% 场景区间 **[−8.33, −1.18]**）。Challenge 从 **64/417 增到 72/417**，差值 **+1.92 个百分点**（**[−1.68, +5.52]**）。会话复用保留为可选实验。[完整分集结果](../research/appworld-read-session.md#full-test-results-for-qwen35-4b)

2026-11-21 Guided ReAct 的 API 文档缓存通过 Qwen3.5-2B 和 4B 在 AppWorld 三个完整分集上的 **1,284 对回放**。模型和工具轨迹、原生请求日志、最终数据库和逐题评分一致。两套测试集合计，2B 省下 **2,565 次（21.01%）**原生派发，4B 省下 **116 次（0.81%）**。[文档缓存对照](../research/appworld-api-doc-reuse.md)

2026-11-21 AppWorld Agent 加入可选的重复读取反馈、单次自动续页和五轮示例，超时续跑会校验实际使用的提示。Qwen3.5-2B 的重复读取反馈在 9 道题触发，1 题在下一轮跳出循环。自动续页为 5 道题取回 24 条记录，5 题随后仍执行原动作。两款 Qwen 在原版 Dev 的 57 题上完成三组全新提示对照。2B 三组均通过 **0/57**，7B 在十轮、五轮和无示例组分别通过 **2/57、2/57、1/57**。2B 的五轮组输入 token 减少 **8.3%**，生成 token 增加 **58.6%**，提交从 **16 降到 12**。本轮结果来自 Dev 单种子。[完整结果与复现](../research/appworld-small-model-runtime.md)

2026-11-21 AppWorld 执行器可在重复引用同一个未定义令牌时，通过模拟器原生接口恢复登录并绑定该变量。Qwen3.5-2B 的 21 道触发题中，成功调用对应应用受保护接口的题数从 **1/21 增到 21/21**。在全部 57 道原版 Dev 题上，重复失败从 **943 降到 580** 次，整题通过仍为 **0/57**，API 尝试从 **986 增到 1,515** 次。7B 的必填参数反馈减少了重复 422，但整题通过由 **5/57 降到 4/57**。类型反馈的整题通过数逐题一致。六组实验新增 **342 份原生评分**。[完整结果与复现](../research/appworld-error-shape.md#dev-results)

2026-11-21 Qwen2.5-7B-Instruct 在认证失败后收到原生登录代码，随后能调用该应用受保护接口的题数由 **19/38 增到 35/38**。全部 Dev 输入 token 减少 **35.2%**，API 尝试从 **2,835 降到 2,700** 次，整题均通过 **5/57**，配对一胜一负。[会话恢复对照](../research/appworld-error-recovery.md#session-recovery)

2026-11-21 AppWorld Agent 增加可选的重复失败压缩。两款 Qwen 小模型各在原版 Dev 的 57 题上完成配对评测。相对只加错误提醒，Qwen3.5-2B 的输入 token 减少 **15.4%**，Qwen2.5-7B-Instruct 减少 **1.5%**，两款模型的生成 token 均增加。原生通过判定逐题一致，通过数分别为 **0/57、5/57**。2B 的重复失败从 **991 降到 682** 次，7B 从 **296 降到 237** 次。[结果与复现](../research/appworld-error-recovery.md)

2026-11-21 Qwen2.5-7B-Instruct、Qwen3-4B-Instruct-2507、Gemma 4 E4B IT 和 Ministral 3 8B Instruct 完成原版 AppWorld 的三个完整分集。新增 **10,272 份原生评分**和 **16 组测试集配对对照**，累计覆盖八款小模型。Gemma E4B 在 Challenge 上由分页指令的 **28/417** 升至完整回执的 **37/417**，配对增益 **+2.16 个百分点**（95% 场景区间 **[0.24, 4.08]**）。相对查询历史，本轮四款模型在两套测试集上的八个区间均包含零。Ministral 在 Dev 加回执后补读指定缺页的题数由 **10 增到 24**，整题通过由 **16 降到 13**。各模型使用一个推理种子。[完整结果](../paper/results/appworld-additional-small-models-20261121.md) · [实验协议](../research/appworld-additional-checkpoints.md) · 16 组配对复算数据（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-small-models-20261120.4lj7thQ0/verified-evidence`）

2026-11-20 四个 Qwen 小模型完成原版 AppWorld 的 Dev、Test Normal 和 Test Challenge。四个模型各跑 Guided ReAct、分页指令、查询历史和完整回执，共核对 **10,272 份原生评分**。相对分页指令，Qwen3.5-4B 在 Normal 从 **45/168 升至 60/168**，在 Challenge 从 **63/417 升至 80/417**。相对查询历史，4B 和 9B 在 Normal 的增益分别为 **+8.33** 和 **+5.36** 个百分点。2B 在两套测试集均完成零题。定稿已核对论文表格，软件和证据解包后可复算 24 组配对结果。[模型分集明细](../paper/results/appworld-small-qwen-20261120.md) · 更新后的匿名稿（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/acl-small-qwen.vmq2wl7h/appworld-pagination-review.pdf`） · 复现包（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/acl-small-qwen.vmq2wl7h/appworld-pagination-supplement.zip`）

2026-11-20 AppWorld Agent 的 ACL 2027 匿名稿和两份复现包已归档。独立复算了原版 Normal 和 Challenge 的 8 组配对统计，以及两模型在三个完整分集的 6 组响应复用回放汇总。解包后的软件为两模型分别完成原版 Dev 的 **57/57** 道题回放，评分与调用成本复现了归档结果。匿名稿（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/acl-submission.xlz3jh7q/appworld-pagination-review.pdf`） · 软件包（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/acl-submission.xlz3jh7q/appworld-pagination-software.zip`） · 证据包（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/acl-submission.xlz3jh7q/appworld-pagination-evidence.zip`） · [ARR 表单说明](../paper/acl-appworld/ARR_CHECKLIST.md)

2026-11-20 AppWorld Agent 的主实验策略已支持分页和详情响应复用。Qwen 与 Gemma 在原版 Dev、Test Normal 和 Test Challenge 上回放 **1,284** 个任务实例，逐题工具观察、原生请求日志、终态数据库和通过判定一致。两套测试集实际派发从 **43,546 降至 40,113（−7.88%）**。Gemma 实时运行也通过了原生检查。查询范围提示的两种变体在完整 Dev 上均增加调用，保留为可选对照。[运行与复现](../research/appworld-selective-pages.md#reusing-reads-with-the-explicit-pagination-receipt-policy) · [查询范围对照](../research/appworld-search-scope-review.md)

2026-11-20 AppWorld Agent 增加可选的重复写入拒绝复用。Qwen 和 Gemma 共回放 **1,284** 个原版任务实例，工具输出、请求日志、终态数据库和整题通过判定一致。两模型在 Dev 合计少派发 **336** 次，两套测试集合计少派发 **8** 次。另做了批量写入反馈对照。Qwen 收到汇总回执后减少 234 次 API 尝试，但因误判整批完成少通过 1 题。逐目标记录恢复到 **44/57**，调用数上升。Gemma 各组均为 **45/57**。[实现与完整结果](../research/appworld-batch-write-feedback.md) · [全量回放汇总](../paper/results/appworld-write-reuse-20261120.json)

2026-11-20 Gemma 4 31B IT 完成相同分页指令的全量对照。加入分页回执后，原版 Normal 从 **99/168 增到 107/168**，Challenge 从 **187/417 增到 196/417**。Challenge 的配对增益为 **+2.16 个百分点**，95% 场景区间 **[0.00, 4.56]**，API 尝试增加 **3,249 次（21.2%）**。两套测试集分别核对 504 和 1,251 个原生评分。[跨模型结果与审计](../research/appworld-cross-model.md#replication-against-the-explicit-pagination-instruction)

2026-11-20 AppWorld Agent 新增跨应用身份核对。搜索返回候选但已读页没有精确邮箱匹配时，Agent 会收到核查提醒。Gemma 在完整官方 Dev 上从 **46/57 增到 47/57**。同样的提醒加上结果回执仍通过 **47/57**，API 尝试从 4,318 增到 4,383。两组都只在同一个场景中的两道题触发。[实现、配对结果与复现](../research/appworld-identity-check.md)

2026-11-20 AppWorld 登录恢复在完整官方 Dev 的 57 道原题上完成对照。Gemma 的 16 道触发题中，下一轮登录成功从 **1/16 增到 15/16**，重复登录拒绝从 **6 次降为 0 次**。整题从 **45/57 增到 46/57**，配对 **3 胜 2 负**，API 尝试增加 270 次。[结果与复现](../research/appworld-login-recovery.md)

2026-11-20 AppWorld Agent 增加可选空页复用。同一代码轮内，九个经过核对的接口可根据已返回的短页直接给出后续空页。重放 Dev、Test Normal 和 Test Challenge 的 **642 道原题**，逐题工具观察、原生请求日志和评分一致。两套测试集原生派发从 **19,007 降至 18,972（−0.18%）**，调用额度照常扣减。[实现与结果](../research/appworld-selective-pages.md#reusing-empty-pages-after-a-short-page) · 汇总审计（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/empty-page-tails.GxmA4V2l/aggregate.json`）

2026-11-20 Gemma 4 31B IT 完成原版 AppWorld 两套测试集的三组对照。Guided ReAct、按需计数复核、分页回执复核在 Normal 分别完成 **102、100、105/168**，在 Challenge 分别完成 **184、191、193/417**。Challenge 审计核对 1,251 个原生评分和 312 个共享首复核点。加回执比计数多通过 2 题，提升 **0.48 个百分点**（95% 场景区间 **[−1.92, 2.88]**），跨应用子集同为 **117/261**，多用 **2,512** 次 API 尝试。[跨模型结果](../research/appworld-cross-model.md) · Challenge 审计（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/gemma/heldout-replicas.XqhhEZ/test_challenge/test_challenge-audit.json`）

2026-11-20 AppWorld Agent 在模型拒绝超长输入后保留裁剪位置，后续轮次沿用剩余上下文，恢复和复放从轨迹读取同一裁剪位置。用 Gemma 分词器复算一条触及上下文上限的 Challenge 轨迹，超限重试由 **36 次降至 14 次**，30 轮最终接收的模型输入逐轮一致。用新版执行器重放原版 Dev 的 **57 道题**，逐题工具轨迹、原生评分和调用成本均与旧版一致。补齐任务后可以离线重建三组完整评分并校验续跑前缀。分词复算（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/context-budget-replay.Dzo2Qqei/result.json`） · Dev 原生回放（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/context-runtime-dev.StkVGh4W/audit.json`） · [复现步骤](../paper/acl-appworld/REPRODUCE.md#reproduce-the-other-comparisons)

2026-11-20 用解压后的审稿补充包、官方重新下载的数据和重建引擎，完成 AppWorld 原版 Dev 的四组复跑。通过数为 **30、36、39、42/57**，对应 Guided ReAct、分页指令、查询历史与完整回执。审计核对了 **228 个原生评分**和 27 个共享首复核点。完整回执相对分页指令提高 **10.53** 个百分点，95% 场景区间 **[−5.26, 28.07]**。匿名聚合工具可离线复算两个完整测试集的主对照和逐场景稳健性。完整审计（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/extracted-dev.f2pYar9k/dev-audit.json`） · [复现指南](../paper/acl-appworld/REPRODUCE.md)

2026-11-20 AppWorld Agent 默认复用八种只读详情响应。完整重放 Dev、Test Normal 和 Test Challenge 的 642 道原题，逐轮观察、原生请求日志和评分均一致。相对仅复用分页响应的版本，两套测试集实际派发从 **20,360** 次降到 **19,007** 次，减少 **1,353** 次（**6.65%**）。[实现与结果](../research/appworld-selective-pages.md#reusing-detail-responses) · 全量审计（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/detail-reuse.CNAFjgNu/aggregate.json`）

2026-11-20 AppWorld 执行器补齐旧版轨迹的超时恢复和严格回放。恢复时校对已落盘的轨迹再继续推理，成本评测使用 `--replay-only` 时，缺少匹配回复会停止。在完整 Dev 的 57 道题上，严格回放复现了原生评分与调用成本。Qwen 完整 Test Normal 的指令、查询历史、完整回执分别通过 **115、120、128/168**。仅加入缺失页码净增 **8** 题（95% 场景区间 **[−0.60, 11.31]** 个百分点）。[结果](../paper/results/appworld-agent-pagination-instruction-20261120.md#effect-of-the-successor-index) · [复现指南](../paper/acl-appworld/REPRODUCE.md)

2026-11-20 AppWorld Agent 增加分页复核去重。写入成功且缺页回执没有变化时，可用 `--reuse-page-review` 跳过仅声明完成前的重复复核。642 道原版任务经原生评分，逐题通过判定一致。两套测试集少用 **149** 次模型调用和 **206.95 万**输入 token。[实现与完整结果](../research/appworld-selective-pages.md#reusing-a-pagination-review)

2026-11-20 AppWorld 分页回执与明确分页指令的对照已完成两个原版测试集。两组在同一个待执行动作前暂停，收到同样的分页检查指令。Qwen3.5-27B 加入回执后，Test Normal 从 **115/168** 提高到 **128/168**（+7.74 个百分点，95% 场景区间 [1.79, 14.88]），Test Challenge 从 **204/417** 提高到 **226/417**（+5.28 个百分点，区间 [1.92, 9.11]）。在完整 Dev 上，写入或提交前实际读到原查询缺页的任务从 **1/25** 增至 **11/25**。[完整结果](../paper/results/appworld-agent-pagination-instruction-20261120.md) · [复现指南](../paper/acl-appworld/REPRODUCE.md)

2026-11-20 AppWorld Agent 增加空动作恢复。模型未返回完整 Python 时，运行器保留上一次有效工具结果，并要求重新生成短代码。在 642 道官方任务的配对评测中，空动作从 32 次降到 10 次，任务通过状态逐题一致。两套测试合计少 17 次模型调用和 51 次 API 尝试。该机制已纳入 `selective-pages`。 [实验结果与复跑记录](../research/appworld-empty-actions.md)

2026-11-19 AppWorld Agent 新增 `selective-pages` 运行入口，合用跨页大小的覆盖判断和已读页复用。在全部 642 道官方任务上固定模型输出复跑，逐轮观察、复核决定和原生评分一致；两套测试集的实际 API 请求从 **20,806** 降到 **20,366**，减少 **440** 次（2.11%）。本地 Qwen3.5-27B 实时运行的一道官方 Dev 任务也通过原生评分。写入恢复的两种提示在完整 Dev 上均未救回失败任务，保留为对照。[运行命令与结果](../paper/results/appworld-agent-selective-pages-20261119.md)

2026-11-19 AppWorld Agent 加入跨页大小的覆盖判断。宽页已覆盖缺口时，可以跳过复核；查询作用域不同或中间发生写入时，仍保留缺页提示。两个完整官方测试集逐题通过判定一致，Normal 为 **130/168**、Challenge 为 **228/417**。合计少 **11** 次复核、**13** 次模型调用，API 尝试净增 **1** 次。独立试验的续读工具在完整 Dev 上同为 **42/57**，但请求更多，保留为实验开关。[完整结果与审计](../paper/results/appworld-agent-page-coverage-20261119.md)

2026-11-19 按需分页 Agent 增加已读页面复用。用相同的模型输出重放 AppWorld 完整 Dev、Test Normal 和 Test Challenge，共 642 题，逐轮观察、API 尝试和原生评分与原运行一致。实际派发分别少 **59、121、328** 次，两套测试集合计少 **449** 次（2.16%）。[完整结果](../paper/results/appworld-agent-observed-pages-20261119.md) · [论文稿](../paper/acl-appworld/main.tex)

2026-11-19 按需分页复核在两套原版 AppWorld 测试集上完成四组评测，共 2,340 次原生评分。与同触发的计数对照相比，Normal 从 **113/168** 到 **130/168**（+10.12 个百分点），Challenge 从 **202/417** 到 **228/417**（+6.24 个百分点）。跨应用子集分别从 **51/90** 到 **61/90**、从 **123/261** 到 **138/261**。与使用相同分页回执的固定复核相比，按需版少用 **101、183** 次模型调用，多用 **69、772** 次 API 尝试。论文将选择复核时机与提供缺页信息的效果分别报告。[完整结果](../paper/results/appworld-agent-selective-test-20261119.md) · [论文稿](../paper/acl-appworld/main.tex)

2026-11-19 在完整 AppWorld Dev 上补了回执消融和按需复核。页缺口加请求计数通过 **41/57**，计数对照 **32/57**，仅加写后读取信息 **31/57**。只在看到未读后续页时复核，给分页信息通过 **42/57**，同触发只给计数通过 **31/57**，配对 11 胜 0 负。跨应用子集分别通过 **14/21、10/21**。相比每次都复核分页，按需版少 42 次模型调用、多 37 次原生 API 调用。九组共核对 513 次原生评分，含本轮新增 285 次。该策略在 Dev 上开发与评估。[完整结果](../paper/results/appworld-agent-selective-dev-20261119.md) · [论文稿](../paper/acl-appworld/main.tex)

2026-11-19 在 AppWorld 原版 Dev 完成 228 次原生评分。增强版 ReAct、通用复核、请求计数复核、工具回执复核分别通过 **32、32、32、40 / 57**，跨应用子集分别通过 **11、12、11、14 / 21**。工具回执指出未核查的后续页和写入后尚无读取记录的应用。相对通用复核，回执复核 9 胜 1 负，多用 44 次模型调用和 63 次 API 请求。按场景重采样的 95% 区间为 **[0.00, 31.58] 个百分点**。归档重放还确认，固定应用状态、纠正多余的完成参数可使旧 ReAct 从 17 题变为 34 题。[开发结果和复算](../paper/results/appworld-agent-commit-dev-20261119.md) · [论文稿](../paper/acl-appworld/main.tex)

2026-11-19 完成 AppWorld 两个原版测试集的五组原生评测，共 2,925 个评分。ReAct、通用复核、定向提醒、自动补页、自动补页并复用在 Normal 上分别完成 **56、57、62、62、62 / 168**，在 Challenge 上分别完成 **82、85、84、85、83 / 417**。复用组相对通用复核为 **+2.98 和 −0.48 个百分点**，两个区间都包含零。修正缓存命中的单元预算计数后，两组固定代码重放各省 37 和 235 次原生 API 请求，原生任务成功判定一致。实时生成不同的动作时，复用组在 Challenge 仍比自动补页组多发 73 次请求。[论文稿](../paper/acl-appworld/README.md) · [Normal](../paper/results/appworld-agent-test-normal-20261119.md) · [Challenge](../paper/results/appworld-agent-test-challenge-20261119.md)

2026-11-19 主论文改为 AppWorld 跨应用 Agent。原版开发集 57 题全部完成原生评分。直接执行、通用复核、定向提醒、自动补页、自动补页并复用分别完成 **17、22、22、23、23 题**。固定代码重放覆盖全部 14 条触发轨迹，观察和评分一致，复用将 API 派发从 534 次降到 502 次。正式比较使用原版 Test Normal 168 题和 Test Challenge 417 题。[协议](../research/PROTOCOL.md) · [论文稿](../paper/acl-appworld/README.md) · [开发结果](../paper/results/appworld-agent-dev-20261119.md)

2026-11-19 完成 BIRD 官方开发集全量评测。保留 11 个原库、1,534 道原题和原证据，用官方执行正确率函数计分。同一个 Gemma-4-31B-it 的执行检查、通用复核、ECC 定向复核和独立复核分别为 **65.19%、67.73%、68.06%、69.49%**。定向相对通用赢 7 题、输 2 题，按库检验 `p=0.1875`。独立复核相对定向净增 22 题，多用 1,458 次模型调用和 244 次 SQL 执行。[全量结果](../paper/results/ecc-bird-full-20261119.md) · [ACL 稿](../paper/acl-feedback/main.tex)

2026-11-19 完成 ACL 稿的独立复核与直接改写基线，复用 232 条首答并逐条重放计分。美元转美分后，定向反馈、独立复核和直接改写分别答对 **59/80、36/80、80/80**。类别换码后分别为 **21/36、21/36、36/36**。独立复核修对的 23 道金额题都来自 Gemma。Qwen 在 40 道金额变化题上没有执行新的 SQL。直接改写依赖实验提供的配对金额列和状态字典，变化组额外执行 134、42 条 SQL，无需模型续答。[完整结果与复算](../paper/results/ecc-strong-baselines-20261119.md)

2026-11-18 完成 ACS 职业拆分留出试验。7 道新题、两个模型，自然作答的执行检查、通用复核、定向反馈和直接改写分别答对 **11/14、11/14、13/14、13/14**。规则检出 3 个错答中的 2 个，11 个正确首答均通过。固定错误 SQL 的 8 次续跑中，通用复核修对 4 次，定向反馈与直接改写修对 8 次。直接改写采用检查器重算的计数，无需模型续答。[结果和复算](../paper/results/ecc-occupation-holdout-20261118.md) · [ACL 稿](../paper/acl-feedback/main.tex)

2026-11-18 完成年度区间和职业码覆盖实验。12 道 LOCuST 原题、6 道 ACS PUMS 诊断题各由两个模型作答，执行检查、通用复核和定向反馈分别答对 **21/36、21/36、24/36**。冻结规则检出 15 个错答中的 3 个，21 个正确首答均通过。定向组修对 Qwen 的两道漏末年题和一道职业拆分题。通用组对三题均暂缓。另对 ACS 4520 的标量子查询漏检做续跑，定向组计数由 59 修正到 88。[结果和复算](../paper/results/ecc-domain-coverage-20261118.md) · [ACL 稿](../paper/acl-feedback/main.tex)

2026-11-18 完成官方统计数据试验。12 道 LOCuST 新题用两种模型作答，执行检查、通用复核和定向反馈各命中 **11/24**，字典规则没有触发。Qwen 主动暂缓 9 次。去掉首轮暂缓提示后，它的执行检查组全部作答，正确数仍为 **1/12**。一个错答触发复核，定向组改对分类但仍漏掉一年。对三条曾用于设计规则的错答做续跑，定向组修对两条并暂缓一条。ACS 样本覆盖同一次职业分类变更。[结果和复算](../paper/results/ecc-domain-followup-20261118.md) · [ACL 稿](../paper/acl-feedback/main.tex)

2026-11-18 完成状态码换义对照并写入 ACL 稿。六个新库共 18 道题，状态码互换后三组都答对 **21/36**，未互换时都是 **35/36**。互换后的 15 个执行检查错答中有 14 个沿用旧码并返回非零错数，全部未触发复核。另一个错答触发了复核，两种提示都未纠正。[结果和复算](../paper/results/ecc-code-remapping-20261118.md)

2026-11-18：[下一步机制决策](../research/decisions/0003-test-answer-sensitive-evidence.md)优先验证按答案选证据。[预检](../paper/results/answer-sensitive-evidence-20261118.md)在三个 Spider 库构造 240 个场景，预先给定查询和候选口径。只准查一次时，两种固定顺序各答对 96 项，按答案选字段答对 120 项；准查两次时均答对可由现有证据确定的 144 项，按答案选字段少查 72 次。真实口径漏出候选集合时仍可能误答。本轮没有调用语言模型。

2026-11-18：[复核提示对照](../paper/results/ecc-retry-control-20261118.md)新增 10 个此前未评测的 Spider 库、40 道新题。两种复核共用退回规则和预算上限。美元转美分后，执行检查、通用复核、ECC 定向反馈分别答对 **13/80、38/80、59/80**；定向反馈比通用复核多答对 21 项，按数据库检验 `p=0.015625`，其中 19 项来自 Qwen3-8B。单位不变时均为 **80/80**，两种复核都增加开销。全部 160 个三组配对完成，零基础设施错误。

2026-11-18：[ECC 优先走 ACL 2027（含 Findings）](../research/decisions/0001-target-acl-for-ecc.md)，[主对照优先检验语义迁移](../research/decisions/0002-test-semantic-migrations.md)。新一轮[对照](../paper/results/ecc-semantic-migration-20261118.md)保留同一缓存和执行检查，首次策略反馈不同时才分开续跑。108 个模型配对全部完成。加 ECC 后，BIRD 迁移复评答对数 **29/60→41/60**（六库，数据库级精确检验 `p=0.0625`），美元换美分先导 **9/24→24/24**（两个库），未换单位两组均 **24/24**。三种条件的 SQL 和 token 都上升，尚未检验分区迁移。

此前的[标识符改名对照](../paper/results/ecc-matched-stage-20261118.md)中，缓存加执行检查答对 **195/222**，缓存加 ECC 答对 **190/222**（数据库级 `p=0.125`）。该轮用 ECC 替换执行检查；五个失分有四个在策略反馈出现差异之前轨迹就已分岔。[论文稿](../paper/epistemic-coverage-contracts.md)分开报告各轮结果。

整理更新：2026-11-14；完成方向 A（**双向认知覆盖契约 `ECC v2.1`**）的生产级零 LLM 调用运行时实现与跨双模型家族（`Qwen/Qwen3-8B` Thinking、`google/gemma-4-31B-it` Thinking）`390` 道独立 SQLite 题（`44` 个数据库、`780` 次成对评测及 `Gemma-4-31B` 8 臂对照）实验；同时完整保留两轮十代理筛选、五方向筛选、14B 完整复现及此前 ScienceWorld/ALFWorld 负面确认结论。

论文、冻结实验记录与系统现已统一从[实验记录总览](../experiments/README.md)导航。该索引提供仓库内的结果、配置、分析与可用原生回执，并注明未打包的数据。以下旧开发记录保留当时的配置与结论。

2026-11-14 完成 [SQLite 双向认知覆盖契约（`ECC v2.1`）](../paper/epistemic-coverage-contracts.md)、生产 SDK/CLI（[`scripts/epistemic_coverage_contract.py`](../scripts/epistemic_coverage_contract.py)、[使用说明](epistemic-coverage-contracts.md)）及[可离线复算统计账本](../paper/results/epistemic-coverage-contract-20261113.md)。方法以零额外 LLM 调用维护阶段作用域单调回执证书库（在 `stage_id` 变更或 `NOTICE:` 迁移横幅处自动清空），对 SQLite 工具循环施加前向查询前门控（`F1`–`F3`：拦截重复 SQL、已完备目录的冗余筛选、不存在表/列，消耗 `0` 次环境查询预算）与后向提交前门控（`C1`–`C5`、`C3b`、`C4e`、`C5d`：拦截无数据回执、样本外推总体、未锚定零值、单位/姊妹列未采样与分/美元错配、全称排他误用 `!=` 而缺反连接、未认证分区或 `main_cat` 过度子集过滤）。在 160 条历史 CL-BENCH 轨迹离线资格审计中，`ECC v2.1` 捕获 **133/143（93.01%）** 主动错误提交（`123` 条仍有剩余 SQL 预算），对 `32b_exp` 正确分区通过保持 `0/8` 误拒；在关闭推理的 `Qwen3-8B`（`enable_thinking=False`）对照中记录了主模型 SQL 合成能力上限（Native `1/40`、Guard `4/40`、Verifier `5/40`、`ECC v1` `4/40`）。冻结 `ECC v2.1` 后在 **390 道独立 SQLite 题、44 个数据库**（CL-BENCH 两阶段迁移 `40` 题 + Spider 33库 `250` 题 + BIRD-SQL Mini-Dev 10个企业库 `100` 题）与两个推理模型家族（`Qwen/Qwen3-8B` Thinking 及零调参跨家族迁移的 `google/gemma-4-31B-it` Thinking，合计 `N=780` 即 `2×390` 次成对评测）上评测：采用混合协议（CL-BENCH 和 BIRD 从第 0 步跑，Spider 从共享前缀续跑），总计 **ECC `575/780`（73.72%，`0` 次验证器调用）**，显著优于 Native `491/780`（62.95%，`101W/17L`，`p=1.01e-15`，390簇 bootstrap `+10.77 pp` `[+8.33, +13.33]`）与自由 LLM 验证器 `557/780`（71.41%，`1,067` 次额外调用，`41W/23L`，`p=0.0328`，`+2.31 pp` `[+0.38, +4.23]`），并高于执行门控 `562/780`（72.05%，`+1.67 pp`，`p=0.0919`；34 库 CL-BENCH+Spider 子集上 ECC **`470/580`** 同时显著优于全部三基线 `399`/`454`/`446`，`p<=0.0009`）。在 `Gemma-4-31B` CL-BENCH 40题 8 臂对照中，后向门控配阶段证书（`Backward + Stage` `[0,1,1]`）达到全局最高 **`25/40`（`62.5%`，`R=0.3317`，相对 Native `p=0.0215`，token 降 `48.5%`）**，而完整双向 `ECC v2.1`（`[1,1,1]`）达到 **`20/40`** 且实现全局最低环境 SQL（降 **40.92%**，`435→257`）与总 token（降 **55.11%**，`1,375,310→617,430`）；而在预算受限的企业库探索（`Qwen3-8B` BIRD-100）中，ECC 的准确率从 SP `22/100` 变为 E2E **`31/100`（`p=0.0015` vs Native，SQL 较执行门控减少 `23.3%`）**。所有统计指标均可通过 `python paper/analysis/epistemic_coverage_contract.py --check` 仅凭标准库逐字节复算；该结论严格限定于可观测结构化 SQLite 回执环境，不外推或改变 ScienceWorld、ALFWorld 独立协作路线的既有负面结论。

2026-11-11完成[十代理共同设计与复议](../paper/collaborative-frontier-20261111.md)。十位参与者实际交叉质询并修改机制，优先保留A证据支持强度自动编译与B宿主静默修复的行为实证；D合成新增关系、C取证机会消失为备选。[讨论和原型归档](../artifacts/collaborative-frontier-20261111/README.md)保留初稿、修订、早期提出者复议、40题87配对及29对单人诊断审查。原生三state重放完成7次唯一reset/34动作；有限编译和构造接口均有可运行入口，根代理五项公开CPU重放逐字节一致。传统缓存、优化规划和lazy键检查解释了多个后端；同动作披露续跑尚未执行，无新增任务收益。原型未接入生产系统。

2026-11-11第二轮[十代理筛选](../paper/novelty-discovery-ten-r2-20261111.md)与[证据归档](../artifacts/novelty-ten-r2-20261111/README.md)记录了更具体的数据入口。40题真实记忆更新的CPU重放精确复原39/39初始检索；269个相关配对中65个集合变化，58个丢失仍current且未修改的旧事实，尚未证明任务损害。SQL q36原公开schema的4条查询均存在外层字段捕获，后续分母阈值变化使非空比例恒100%；初始缺陷早于timeout，不能据此声称timeout因果或LIMIT抽样偏差。36份7B无说明回执的710次输入均保留原题，7次放置提案被执行为加热；这修正具体案例归因，不是新发现整个改写机制。泛异步、目标记录、纠错训练、弱验证、蒸馏与信用归因都有直接近邻。候选未成为系统功能；本轮零新增评测模型调用，正式成绩不变。

2026-11-11完成[十代理创新发现](../paper/novelty-discovery-ten-20261111.md)，[十份独立报告、原文定位和筛选证据](../artifacts/novelty-ten-20261111/README.md)已归档。反例驱动的经验作用域修订、问题与可回答来源联选仅作为中优先级待测机制；在线取证依赖跨界保留为数据未就绪的实证问题。尚无新方法或任务收益通过验证，也没有把候选写入系统实现。本轮零新增模型调用；216份旧回执的227条交付证据均重复actor已见观察、历史经验关闭。6条自然成功源轨迹共51步，13次唯一CPU重置/83动作的诊断显示，普通状态修改屏障即可修复观察删循环造成的全部3例失败；SQLite小适配也由普通枚举解决。正式成绩与既有确认性结论分别保留。

2026-11-11完成[五个候选创新方向的文献与可行性筛选](../paper/novelty-screen-20261111.md)，五个独立代理共执行102次本地模型调用及各自原生环境探针。[五份报告、冻结输入、代码、模型响应和原生回执](../artifacts/novelty-five-20261111/README.md)已归档并经标准库独立遍历复核。行动恢复被普通action-only指令追平；适用性判断在正常chat模板下由4/12变11/12；复杂纠错不优于简单重复门控且改坏2/6正确完成动作；局部撤销与普通状态更新等价；双风险干预已有直接文献先例。未筛出独立方法创新，不将组件叠加或增加模型规模作为创新替代，也未新建完整任务收益主张。

2026-11-11 01:18:57完成[14B同任务复现](../paper/results/notice-position-replication-14b-20261111.md)：108/108集、零基础设施错误，无说明/前置/尾置成功21/36、22/36、2/36。主front−tail为+55.56个百分点，21胜1负14平，p=1.0967254638671875e-5，95%任务bootstrap区间[38.89,72.22]个百分点。位置效应在同家族第二模型的相同任务复现；前置相对无说明仅+2.78个百分点、p=1，协作净收益未建立，前置5/36集零环境动作也不支持接口安全。

[完整归档](../artifacts/notice-position-replication-20261110/README.md)保留模型调用前冻结、18文件全量核验、与7B初始观察一致的36次零模型复位、9集smoke及108集正式回执。控制器、题序、seed、示例和逐集预算不变，actor/helper一并换为固定版本14B。两阶段成本分开；正式共2,695次调用、6,456,955输入token、52,107生成token。网络隔离容器仅挂载归档后复算JSON/Markdown逐字节一致。

跨模型D=(front−tail)14B−(front−tail)7B为−8.33个百分点，联合任务bootstrap区间[−27.78,11.11]，仅作预先规定的次要描述；不声称规模减弱效应、参数量机制或等效。原36任务不变，不能计72个独立任务，也不是跨模型家族泛化。尚待检验长度匹配中性说明、内容净收益和其他家族；ScienceWorld负面结论不变。

先前收尾归档了[14B复现准备](../artifacts/notice-position-replication-preparation-20261110/README.md)，补上两模型间运行设置一致性检查和合成数据测试。其软件验证与本次复用7B回执的完整分析链路检查均不构成14B模型结果。

2026-11-10完成[受控ALFWorld说明位置实验](../paper/results/notice-position-control-20261110.md)：36个预选目标、六个既有`valid_seen`家族、同一控制器与helper，absent/front/tail分别成功**22/36、23/36、0/36**。预先规定的front−tail差为**+63.89个百分点，23胜0负13平，p=2.384185791015625e-7**，分层任务bootstrap的95%区间为[50.00,77.78]个百分点。尾置组35/36集零环境步骤，产生1,026次ask输出；前置和无说明组全部执行了环境动作。位置效应在该固定设置下得到支持；前置相对无说明仅多1个成功，次要比较p=1，尚未建立协作净收益。

本轮完整证据为v3的108/108集，零基础设施错误。v2在第62集因2 GiB临时目录满而停止，该集零模型调用；61个已完成集、故障回执和46个未尝试单元均明确记录。临时容量改为8 GiB并通过108次零模型启动检查后，按完全相同的计划从头重跑，没有选题、提示或预算调整，也没有复用部分结果。[独立归档](../artifacts/notice-position-control-20261110/README.md)保留smoke、中断、完整确认及各自费用。

论文同步修正了history/demo与能力的混淆、独立重复的救援/破坏解释、重复任务汇总检验、hard ceiling的恢复推论，以及[Decision-Point Review的方法与证据表述](../paper/decision-point-review-corrections.md)。旧冻结数字与473份历史文件未改。已发布提交`e9da1fe`对应的系统完整检查为3,991项测试通过、36项跳过、93个子测试通过，wheel构建及25项干净安装检查通过；这些工程检查不替代任务收益。其他模型家族和中性说明仍可检验位置效应边界，但属于证据扩展，不能单独补足方法创新；后续方向以本次五项筛选及强对照结果为准。

2026-10-27后续ScienceWorld 13目标×3臂×3重复共117集：baseline/egab成功22/39、25/39；reviewg为39个计划运行中28成功、38有效。egab−baseline目标级平均得分差+6.87，p=0.461，判定`not_replicated`。一个reviewg基础设施错误按原协议排除，未重跑；没有将事后筛出的正面子集升级为主结论。

同日ALFWorld revision 6的30任务开发池已完成60集：baseline成功22/30，EGAB为0/30，成对0胜22负8平，exact McNemar p=4.76837158203125e-7。EGAB平均每集35.7次模型调用、92,084.5输入token，baseline分别18.47次、35,349.73。该版本加入命令门控、公开证据摘要与循环再次咨询，仍使用首次续写点前的工具说明；这轮同时改变多项机制，不能单独归因为任何一项。详见[ALFWorld实验记录](alfworld-collaboration-benchmark.md)。

数据库分支的最新完整顺序结果是 [c-only-scope-repair](../artifacts/research-records/clbench-database-20261022/questionwise-20261025/c-only-final-public-ledger.md)：32B helper、原7B actor，EGAB **9/40（22.5%）**、平均 reward **0.1300025**；复用 baseline **4/40（10%）**、平均 reward **0.046665**，新增 baseline 调用为零。这份冻结早于当前逐题修复，不能视为当前源码的验收结果，也不证明每项修复各自有效。

当前继续[逐题原生开发](../artifacts/research-records/clbench-database-20261022/questionwise-20261025/review.md)。q00/q01/q02/q06 有不同开发版本的单题成功，不能拼成同源码总成绩。最新共同冻结 `e8bf446696bde2f41646bdb9b73e6c8ed9b3c8851b1d08160ce7a1017fec4e87` 的 q03 attempt14、q07 attempt03 **均 false/0**，合计609,340 token；两题各用满12次helper，q03还用满24次Actor。冻结前相关回归 **1874 passed、3 skipped**，不能据此声称任务收益。没有新增 baseline 调用。

这轮原生轨迹验证了旧标题误拒已消除、类别结构和取值提前到q07的O6/O7，但协作预算仍耗在重复价格建议、无效类别统计和协议修复。q07的重复计数把尚未解决的类别关系目标替换为通用重复查询目标，helper把等号改成LIKE仍获交付；q03则转成未知review结构、嵌套聚合及猜字段错误链，直到第15次QUERY才完成价格诊断。已保存两题的净化公开轨迹及失败分析，继续修当前目标的连续推进和可确定的SQL语法错误。q06既有成功仍见[attempt05分析](../artifacts/research-records/clbench-database-20261022/questionwise-20261025/q06/attempt-05-32b-condition-encoding/public-review.md)。Actor/QUERY预算不变，helper仍12请求/12调用；最终仍须同源码、从零经验完整顺序40题回归。

2026-10-25 完成[自动咨询证据范围修正及三题复验](../artifacts/research-records/clbench-database-20261022/evidence-supported-brief-20261025/review.md)。最终同源码q5/q22/q27为 **2/3**：恢复q5、保留q27、q22仍失败；上轮完整C对应1/3、历史baseline对应3/3。三题排除启动后token从35,705升至54,655，q27由2 QUERY/1 helper退步到7 QUERY/6 helper。没有新增baseline或完整40题成绩，不能声称整体净收益。

数据库自动brief现在须有新相关正向证据，普通错误/空结果不再单独触发；历史正文及回读范围随目标收窄，保留M→Q依赖和后来真正相关的未讨论历史。显式chat与generic行为保留。q22的新价格样本触发后续咨询确实接通，但14B/32B同源码、同公开输入、相同首次helper消息均仍失败且增费，额外触发与提示已撤回。两模型仍误解字段差异或把整个数据集缩成文本类别子集，建议质量问题未解决。

六次开发运行全部保留，2成功4失败；本地含启动78调用、134,272 token，原始评测文件哈希及费用账本[复核通过](../artifacts/research-records/clbench-database-20261022/evidence-supported-brief-20261025/verification.json)。另一次远程preflight返回403、usage未知，未并入本地已知token。当前相关回归 **990 passed（4.07s）**；测试通过不计作任务收益。

2026-10-25 完成顺序修复后的[完整40题复验](../artifacts/research-records/clbench-database-20261022/pilot-v11-ordered-fixes-20261025/review.md)：原7B actor、14B helper、brief，B/C启用公开证据query guard、关闭semantic assistance；C从空经验开始，baseline复用，新增baseline调用0。baseline/B/C为 **4/40、1/40、2/40**，平均reward为0.046665 / 0.0083325 / 0.03。B仅过q8，C过q8/q27；两组均未救回baseline失败题，q22/q35/q39在完整两组仍失败。80份新episode、三组题序、原生outcome、费用账本、冻结输入与运行后数据库哈希已[独立核对](../artifacts/research-records/clbench-database-20261022/pilot-v11-ordered-fixes-20261025/verification.json)。

相对前次完整4/2/1，B丢q5；C恢复q8/q27但丢q5，不能视为超过baseline。C的q27直接执行两表整表计数建议后通过；B却自行添加猜测过滤并反复得到NULL。q5分别暴露减法方向反转和未验证表身份；q22采样后仍选错价格字段或数据集；q35未建立品牌实体；q39始终未进入active/verified review分组均值测量。来源可见、合法交付和局部诊断通过均不足以保证任务正确，逐题证据见[公开轨迹统计](../artifacts/research-records/clbench-database-20261022/pilot-v11-ordered-fixes-20261025/trajectory-diagnostics.json)。

本次完整新推理含启动共1,010调用、2,202,857 token；C token为历史baseline的2.300倍。此前[顺序开发](../artifacts/research-records/clbench-database-20261022/ordered-semantic-fixes-20261024/review.md)32次已评分尝试仅1成功31失败，全部失败、超时usage及启动均保留；与本次完整复验合计1,359调用、3,298,722 token，没有把局部通过拼入40题成绩。32B helper同源码q35对照及后续q39均失败，尚无换强helper的改善证据。

冻结前相关回归908项通过。完整复验及验收后另修复 `rounding to ... decimal places` 漏过SQL舍入校验的实际问题；会话回归先失败后通过，当前工作仓库相关回归 **909 passed（2.96s）**。该补丁未写入本轮冻结源码，也没有新模型评分，不能改变上述4/1/2。当前仍未验证可推广的任务净收益；历史记录和旧成绩如下保留。

2026-10-24 完成[q27同源码配置消融](../artifacts/research-records/clbench-database-20261022/q27-query-guard-20261024/review.md)：attempt-06关闭semantic、保留guard后，与05全部模型输入、输出、用量及公开QUERY回执相同，仍通过（reward 0.8667，2 QUERY、4 actor、1 helper，含启动10,848 token）。attempt-07再关闭guard也通过（reward 0.8，3 QUERY、4 actor、2 helper，18,906 token）；多执行的错表SQL触发helper重复同一建议。因此该轨迹只支持guard省1次SQL、1次helper及42.6214%的token，未显示新增正确题或semantic额外作用。20份生产源码、15份原生源码、公开历史与预算相同，配置逐项核对；两次新增15次模型调用、29,754 token、5 QUERY，baseline为0。生产源码未改，复用886项与32子测试证据。q27本来已被历史baseline答对，完整40题4/2/1仍不变；[核对记录](../artifacts/research-records/clbench-database-20261022/q27-query-guard-20261024/ablation-verification.json)保留两路成本与解释边界。

2026-10-24 继续检查 q27 actor 收到正确表名后仍生成 `product_attributes` 的轨迹，针对 opt-in public-evidence query guard 与 semantic assistance 完成六次隔离原生尝试。最终 attempt-05 原生 `success=true`、reward `0.8667`、提交 `1.11`；2条SQL、4次 actor、1次 helper，含启动7次模型调用、10,848 token。完整目录拒绝了错误表名但保留了 schema PRAGMA；actor随即采用建议的 `product_attributes_g3` 与 `attrs_g3_legacy` 联合计数。未重跑baseline，完整40题4/2/1不变。前三次 guard+semantic失败和attempt-04误把零类别计数作为答案都已保留。最终相关回归886项与32子测试通过。公开计数支持比值，但current/legacy feed业务身份还未独立验证；见[q27 query guard报告](../artifacts/research-records/clbench-database-20261022/q27-query-guard-20261024/review.md)。

2026-10-24 继续基于公开轨迹优化[q27属性行数调查](../artifacts/research-records/clbench-database-20261022/q27-single-command-20261024/review.md)。同一冻结输入、7B actor、14B helper与预算下，最终attempt-05原生success=true、reward=0.8，3 QUERY后提交1.11；helper由attempt-03/04的3次降为2次，token由26,905降至18,906。数据库Adapter现在在两张候选表的schema都已知时直接建议联合整表计数；并可将简单UNION ALL双表COUNT(*)回执记为两个已测量操作数，随后不再重复咨询。移除与actor自主SQL错误无关的目录建议门禁后，最终相关回归为881项、32子测试通过。

轨迹分析确认本轮q27-single-command系列的attempt-02曾对已知attr_key/attr_val表猜category列两次，之后attempt-03/04/05 actor也曾自行猜错product_attributes，虽helper给出正确名字。单条建议系列曾尝试的建议目录门禁与那些错误无关，已移除。后续独立的q27-query-guard系列启用可选actor QUERY guard后，attempt-05原生通过；两组attempt编号互不相同，六次旧系列和六次新系列均保留。新系列结果只支持这个明确guard干预的单题轨迹，不证明默认模式的SQL错误已普遍解决。候选表feed身份也未独立验证。

轨迹分析确认attempt-02的actor曾对已知attr_key/attr_val表猜category列两次，随后提交未取整长小数；attempt-03/04则由actor自行猜错product_attributes表名一次，尽管helper建议表名正确。后者显示adapter无法约束actor自主选择，曾试加的建议目录门禁与失败无关，已移除。attempt-05仍保留一次actor表名错误；不会宣称SQL错误完全解决。候选表的feed身份也未独立验证；reward通过只表示本题局部原生评分通过。六次开发运行完整保留，共60次模型调用、176,683 token、23 QUERY，baseline调用0。完整40题baseline/B/C仍为4/2/1，无新整体收益结论。

2026-10-24 完成[单条SQL建议修复与q27复验](../artifacts/research-records/clbench-database-20261022/q27-single-command-20261024/review.md)。最终attempt-01原生通过：3 QUERY、4 actor、3 helper，reward=0.8，提交1.11；相对上轮5 QUERY、reward=0.6667，总token从31,843降至26,581。数据库Adapter在交付前检查明确命令块的单语句能力，覆盖独立brief/chat和旧宿主；解析、校验与唯一调查跟踪共用命令抽取，不增加公开字段或调用预算。helper实际将三语句改为单条CTE，actor补ROUND后执行；没有宿主代执行或改写SQL。

首次attempt-00只把脚本变成分步说明，仍用5 QUERY并增加helper成本，已保留。两次共21次模型调用（含4次启动）、66,106 token、8 QUERY，新增baseline 0；最终864项回归及32子测试通过，旧q8的11个公开前缀仍静默，未新增q8原生成绩。helper仍错误描述LIMIT 0能力，也仍声称缺ROUND的建议已取整；feed身份尚未全面核验。这是开发单题效率改善，下面完整40题4/2/1成绩不变。

2026-10-24 完成[q27属性行总体调查修复](../artifacts/research-records/clbench-database-20261022/q27-row-population-20261024/review.md)。最终attempt-07原生通过，success=true、reward=0.6667：5 QUERY、6 actor、3 helper，取得两个候选属性feed的完整行数202543/182566，再由SQL计算1.109423…并提交1.11。原7B actor、14B helper和预算保持原值，新增baseline调用0。修复集中在数据库Adapter：目标随结构、记录、过滤/整表计数推进；比较对象仅按公开词汇和旧版名称标记作为调查候选；保留原题中“各数据集各有一组表”的公开背景，不把它并入本题词法条件。相关回归836项、32子测试通过。

本轮q8仍原生通过，10 QUERY、11 actor、0 helper、reward=0.3333。它实测使用attempt-06；最终属性比较改动后，11个实际公开前缀均继续静默，公开QUERY及actor消息/输出与上一批最终q8一致。本轮八次q27尝试和一次q8共124次调用、329,895 token、73 QUERY，全部保留。中间存在子集比值获容差通过、心算1.10获容差通过及改动后再次失败，未当作完整正确解题；最终提交1.11有公开操作数和SQL计算支持。helper仍会给多语句建议、错误描述LIMIT 0能力，feed身份也缺独立全面核验；只证明开发题恢复，不证明一般建议质量或经验净收益。下面完整40题的4/2/1成绩不变。

2026-10-24 完整负面结果后完成[两项修复及局部原生验证](../artifacts/research-records/clbench-database-20261022/q8-q27-followup-20261024/review.md)：属性数据“lines of product attribute data”按外层行数解析；近期成功查询访问同名表、原题匹配历史类别标签，不再单独触发 helper。相关资料仍可用于明确缺口及显式 chat，公开 Interface 不变。最终相关回归819项、32子测试通过。

原7B actor/14B helper和预算不变，以本轮C的前序公开历史重建经验，q8恢复原生通过（10 QUERY、11 actor、0 helper，reward=0.3333），公开行动与历史baseline相同。q27正确行数清单已送达helper，但后续建议仍把产品表误当属性feed，15 QUERY后原生失败。保留一次迁移资产路径中止及全部失败；合计55次新调用、97,571 token、37 QUERY，零新增baseline。两题局部结果不与旧40题拼接，下面完整4/2/1题成绩不变。

2026-10-24 完成q10优化后[完整v11数据库重跑](../artifacts/research-records/clbench-database-20261022/pilot-v11-14b-20261024/review.md)：原7B actor、14B helper、brief模式，B/C各从头运行40题，C从空经验库积累本轮历史；复用匹配的v10 baseline，新增baseline调用为0。**baseline/B/C答对4/2/1题，平均reward为0.046665 / 0.026665 / 0.005**，两组均未救回新题，C相对B再丢q8。迁移后B/C均为0/20；B/C分别用938,006 / 1,182,271 token，为baseline的1.76 / 2.21倍，当前EGAB仍有明显负收益。

三组各40个唯一原生outcome、80份新episode、题序、成功/reward及调用/token已独立复算；19份生产源码与单题最终版一致，数据库运行后哈希不变。正式推理936次、2,120,277 token，双模型启动另2次/82 token；本轮无模型传输错误，但有大量SQL错误。B为91/92次job合法新交付，另一次delivery_limit；C为94/94，交付不能解释为任务收益。

完整B/C的q10均失败。B在看到实际Brand键后仍猜brand/main_cat并重复错误条件；C的本轮历史使helper建议变化，O3从完整记录抽样转成宽LIKE搜索，后续把键值字典计数及品牌名称过滤当作目标总体。与单题成功的当前查询/预算相同，但实际历史输入不同；尚未做固定历史对照，不能单独归因某条经验。单题原生通过记录保留，不能替代本轮完整结果。原生分析、费用、具体分叉及验证边界见[报告](../artifacts/research-records/clbench-database-20261022/pilot-v11-14b-20261024/review.md)。

2026-10-24 指定单题 q10（第11题，“哪个品牌关联的乐器产品最多”）已从零查询开始取得原生通过：[attempt-03](../artifacts/research-records/clbench-database-20261022/q10-until-pass-20261024/attempt-03/run/summary.json) 为 **success=true、reward=0.5333**；修正本轮新增排名标签被误标为数值的格式问题后，[最终attempt-04](../artifacts/research-records/clbench-database-20261022/q10-until-pass-20261024/attempt-04/run/summary.json)再次通过，行动、答案和token相同。每次7次QUERY、8次actor、3次helper，含双模型启动共13次调用、33,699 token。主Agent保持原Qwen2.5-7B；使用此前获准的14B helper，请求/调用/输出及查询预算不增加，没有重跑baseline。前三次原生尝试均失败，完整保留，没有将切片建议或工程检查计作任务通过。

本轮明确“最多/最少”的分组与被计数实体；完整属性结构到达后可继续调查实际键值，不依赖旧建议提供唯一命令；成功结构接续不再把旧缺列误报成新结果。排名结果可在预算允许时提示核对数据集与计数粒度。成功轨迹实际走过结构→键值采样→空结果纠偏→另一属性表→分组计数→ANSWER，末次公开结果为Fender/243，提交Fender；排名后咨询因三请求已耗尽而没有运行。数据集身份和属性去重仍缺独立核对，helper没有主动引用来源；单题开发通过不证明经验净收益、改动独立因果或整体通过率改善。相关回归为806项、32子测试通过，详细试验及最终验证见[单题记录](../artifacts/research-records/clbench-database-20261022/q10-until-pass-20261024/review.md)。最近完整四臂仍为v10的4/4/3/4题。

2026-10-24 按P0→P3实施[轨迹分析后的顺序改进](../artifacts/research-records/clbench-database-20261022/ordered-improvements-20261024/review.md)：修正q35品牌计数粒度，明确传递median等统计量；q17的32标签及NULL现在保留为有遗漏计数的部分画像。唯一明确命令可接续同阶段成功回执，明确对象优先检索使q39的items_g1结构首选检出；后题可组合结构与受限值观察，迁移后不刷新旧编码。公开Interface保持start/observe/brief/chat/close及五字段交付，observe零模型，主Agent保留动作和提交权。

真实恢复又修复三处缺口：首次brief可使用最后一次成功统计之前尚未讨论的结构；重复字段来源合并并优先新未知项后再限三条；精确标注的普通文本SQL也可形成调查。最终相关回归为 **797 passed、32 subtests passed**。两轮B/C默认/candidate及一次最终B-default真实运行均保留独立快照，没有重跑baseline。最终轨迹已走过自动建议→actor执行PRAGMA→成功回执→investigation_result解释→actor执行采样；helper仍误把完整结构当待确认项，actor最后从品牌列表直接选首行，没有完成“最多”的统计。技术接续生效，建议质量与任务收益仍未通过，不能算新benchmark提升。

三轮共73次实际调用（49 actor、21 helper、3启动）、253,456 token、35次只读SQL，数据库前后哈希一致，未提交原生ANSWER或评分。候选讨论未显示稳定收益；默认与候选的额外咨询和建议变化也不能单独归因。各轮结果、精确轨迹位置、成本及验证边界见[实施报告](../artifacts/research-records/clbench-database-20261022/ordered-improvements-20261024/review.md)。最近完整四臂成绩仍为v10的4/4/3/4题，不用接口测试替代任务收益。

2026-10-24 完成[人工参考建议采纳诊断](../artifacts/research-records/clbench-database-20261022/reference-advice-adoption-20261024/review.md)：两个公开切片各比较原 7B 建议与人工参考，均通过正式回复工具、引用校验及交付，再由固定 7B actor 产生下一提案。q10 参考被准确采用为 `PRAGMA table_info(attrs_g3)`；q29 参考的独立画像被改写为最终聚合，虽改用正确字段，仍自行假定编码/连接，并用 `IN ('true', NULL)` 排除空标签。四组内容及来源完整进入 actor，18 份源码快照与 15 项现场一致性核对通过。共 4 次实际 actor、9,817 token，启动另计 1 次/41 token；4 次 scripted helper 尝试单列，零实际 helper、SQL、评分或 baseline。本轮未改运行源码，未产生新成绩。q29 只剩一次 QUERY、参考画像本身不足以完成题目，偏离可选建议不能单独算协议故障；当前证据同时指向 helper 建议质量和 actor 改写后的语义推理问题。

2026-10-24 继续修复三个可确认的输入问题：进度索引同时定位当前和非 stale 历史结构并保留资格；缺列诊断不再推断表角色错误；数据库 request 明确保留任务清理时遗漏的 SQLite 与 QUERY/ANSWER 环境。另补齐 benchmark 与公开回放的独立 helper 模型配置、权重冻结及双模型统一账本，主 Agent 模型和 baseline 复用合同保持原值。通用 session 与公开五字段回复不增加协议。相关回归为 **710 passed、32 subtests passed**；输入修复阶段为 686 项。

[修复后 7B/14B 同输入对照](../artifacts/research-records/clbench-database-20261022/source-bound-advice-20261024/model-comparison.json)已完成：主 Agent 与 baseline 未运行，两个公开切片的消息、工具和预算一致，各 2 次 helper，分别 11,647 / 11,545 token，启动另计。7B 重查结构或混淆 name/type；14B 改成泛泛找表/字段，仍无具体新观察且 sources=[]。14B 的补充精简视图保留全部证据，但 q10 转用另一张表中不存在的 brand，q29 仍用数值 vrf 代替文本标签；2 次 helper、8,844 token，两项均未并入运行时。此前两项表达试验也均失败，4 次 helper、24,602 token，已撤回。本轮合计 10 次 helper、56,638 token，另计 4 次启动、164 token，没有 actor、SQL、评分或 baseline。截断、超时与交付改写无实际证据，换大模型和精简视图也尚未形成有效建议；没有新 benchmark 收益，详见[本轮记录](../artifacts/research-records/clbench-database-20261022/source-bound-advice-20261024/review.md)。

2026-10-24 按顺序完成 Adapter 领域输入归位、Interface 行为测试替换及完整/精简公开证据对照。`prepare_turn` 负责完整领域 request，通用 session 不再补写数据库提示或第二份原题；brief/chat 的 job 与请求历史统一保留原始问题，避免完整 request 在后续咨询中重复回流。685 项相关测试及 32 个子测试通过。

[两例四组 helper 对照](../artifacts/research-records/clbench-database-20261022/adapter-view-evidence-load-20261024/run/summary.json)共 4 次调用、17,411 token，零 actor、SQL、评分、回读及 baseline。每对系统消息和工具相同，保留正文及来源资格不变，19 份实现/实验脚本哈希核对通过。精简使 q10/q29 输入字符减少 32.98%/43.06%，但四组建议均未通过人工质量检查：q10 完整组编造 items_g4，精简组重复已有目录查询；q29 完整组重复检查已知结构，精简组将反馈表的 body/vrf 错配到属性表，并误用数值标签。人工选择同时改变相关性、输入负担和引用可见范围，不能单独归因于长度，也不证明自动检索或 benchmark 收益。工程实现已修复上述职责与历史问题，建议有效性仍未通过，详见[本轮报告](../../egab-core-research-20261016/clbench-database-20261022/adapter-view-evidence-load-20261024/run/review.md)。

2026-10-23 将咨询目标改为推进原题的一次决策：request 先放原题和主问题，最新错误仅列作障碍；候选矛盾紧邻 JSON 标注替换，要求给出精确命令及信息目的，尾部仅保留 gap 原因和来源索引。684 项相关测试及 32 个子测试通过。[该轮三切片](../artifacts/research-records/clbench-database-20261022/brief-v11-task-decision-fragments-20261023/summary.json)为 1 次 helper、3 次 actor、12,077 token；[独立 q10 候选诊断](../artifacts/research-records/clbench-database-20261022/brief-v11-task-decision-candidate-20261023/summary.json)另用 2 次调用、7,441 token。与上一轮对应 public-inputs 逐字一致，调用配置、helper 系统提示、工具及证据正文不变；18 份源码哈希各自匹配，零回读。q29 的具体 body 查询被 actor 采用为提案，但 helper 仍误称原题需要 name 并重查已知字段；q10 helper 不再推荐原错误查询，actor 却改用不存在的 main_brand。建议质量仍未通过，未执行 SQL、评分或重跑 baseline，详见[该轮检查](../../egab-core-research-20261016/clbench-database-20261022/brief-v11-task-decision-fragments-20261023/review.md)。

2026-10-23 按顺序完成调用对齐、单个咨询目标、证据正文去重与回读选项同步。adapter 以 `prepare_turn` 替代三个分散方法，具体错误或矛盾进入实际 request；历史主动提示要求精确关联。回放默认不带旧候选，B/C 经验开关与正式 host 一致，仍明确是新建公开切片。681 项相关测试及 32 个子测试通过。[正式配置三切片](../artifacts/research-records/clbench-database-20261022/brief-v11-prepared-fragments-20261023/summary.json)只用 1 次 helper、3 次 actor、14,322 token；[独立 q10 候选诊断](../artifacts/research-records/clbench-database-20261022/brief-v11-prepared-candidate-20261023/summary.json)另用 2 次调用、6,159 token。两组均零回读，18 份源码哈希各自匹配。q10 默认静默；候选诊断仍在承认缺 brand 后推荐原错误查询，q29 仍错误泛化缺列、混淆文本标签并生成错误 SQL。没有执行 SQL、评分或重跑 baseline；协议与输入浪费已修复，建议质量及任务收益仍未验证通过，详见[本轮检查](../artifacts/research-records/clbench-database-20261022/brief-v11-prepared-fragments-20261023/review.md)。

2026-10-23 继续修复建议输入：缺失字段/表错误按完整标识符检索，去除当前完整目录覆盖的历史子集；当前回执先于历史资料，原题条件、来源与类型属性及候选结构问题在末尾集中呈现。579 项定向回归通过。[相同三个公开切片再次回放](../artifacts/research-records/clbench-database-20261022/brief-v11-focus-fragments-20261023/summary.json)，q10 改为引用真正缺少 brand 的 O4，q29 不再误说 g3 缺 body，但仍重复回读可见证据，未给出具体可执行的下一步。actor 仍查询缺失 brand，或混淆 vrf/文本标签并猜测 active 列；零预算仍静默。共 9 次调用、57,596 token，比首轮多 52.41%，没有新任务收益证据，没有重跑 baseline 或执行 SQL。

2026-10-23 顺序实施结构化检索、当前任务进展摘要和动作前 `brief()`；数据库新冻结默认 protocol 11，actor 不再追加 ASK_EGAB 提示。静默输入与 baseline 一致，observe 保持零模型，chat/brief 共用预算与来源。[三个真实公开切片回放](../artifacts/research-records/clbench-database-20261022/brief-v11-fragments-20261023/summary.json)共 7 次调用、37,791 token，没有重跑 baseline 或执行 SQL。q10 不再重做 COUNT，但仍重复检查缺失 brand；q29 仍忽略已知字段、遗漏条件并引用矛盾结构；零查询余额正确静默。入口和预算行为通过不等于建议有效，当前仍无新 benchmark 收益证据，细节见[数据库实验](database-experience-benchmark.md)。

2026-10-23 已完成交付去重、adapter 检索接线和 v10 四臂真实测试。`pilot-v10` 的 baseline、无经验 EGAB、保留经验 EGAB、空帮助各40题答对4/4/3/4题，原生平均 reward 为0.046665 / 0.0416675 / 0.0416675 / 0.0416675，仍无任务净收益。160题完整、题序、评分及调用/token账本已[独立复算](../artifacts/research-records/clbench-database-20261022/v10-comparison.md)。合法交付与任务效果分别核验：

1. 普通 `chat` 的 helper 回复只填 `message/sources`；提示、schema 和带完整工具外层的修复示例同源。问题直接写入正文，不再要求进度或观察请求表单。旧 `ask/reply_to/response_to` 握手由独立兼容 adapter 保留，和 chat 共享任务预算、截止时间及来源登记。
2. 成功的资料工具结果按稳定 T 编号登记。长 T 来源只按模型实际可见节选进入本轮引用和交付，原公开来源保留以供显式回读；T 标为资料工具来源，不冒充历史经验。来源可见、主动引用、实际交付和主 Agent 采用仍分开记录。
3. 历史 v10 的入口控制与 B/C 使用相同系统提示和 ASK 动作，返回五字段空帮助，不创建 EGAB 或使用经验，仍计 actor 调用。新默认为 v11 brief 模式；`--assistance-mode chat` 保留 v9/v10。分析保留控制相对 baseline、B/C 相对控制的逐题结果和成本。ALFWorld 使用 `collaboration_interface_revision=4`：说明前移到续写点、恢复有界自动 check-in；rev3 的零主动求助与负成本结论保持冻结。
4. 经验检索准备由领域 adapter 的 `prepare_experience(...)` 统一负责；relevance、stale_limit、char_budget、fact_limit 省略诊断及容量退役数独立保存在 report/event，不挤占 snapshot。通用 adapter 不自动归纳经验。主 Agent 使用 start/observe/brief/chat/close，环境执行与最终提交由主 Agent 决定。

v10 的 B/C 分别 7/7、6/6 次咨询形成合法交付，没有交付超限、helper协议错误或回复工具拒绝。C实际引用15个唯一历史来源，产生18次引用和23次依赖正文交付事件；B/C相对空帮助仍没有reward改善，token分别多5.62%和6.92%。来源交付不能证明语义正确、采纳或收益。同一开发40题已反复使用，不作heldout或显著性结论。

后续迭代复用配置一致的已有baseline：`freeze --baseline-from` 固定历史结果、来源计划和哈希，run跳过baseline会话与推理，analysis分开报告历史成本和新增调用。本轮冻结早于该调度功能，未回写已完成结果。相关[合并回归](../../egab-core-research-20261016/clbench-database-20261022/v10-baseline-reuse-regression.log)为669项测试及32个子测试通过；补测旧计划兼容和合同修订拒绝后，复用专项35项通过。全仓既有失败未在本次处理，历史数字与验证边界见[数据库实验记录](database-experience-benchmark.md)。

v9b 冻结前通过594项相关测试及32个子测试，见[回归日志](../../egab-core-research-20261016/clbench-database-20261022/v9b-regression.log)；Python3.10[干净安装25/25](../../egab-core-research-20261016/clbench-database-20261022/v9b-wheel-install.json)及[wheel构建152项必需文件](../artifacts/research-records/clbench-database-20261022/v9b-wheel-build.json)通过，[18项冻结源码hash](../artifacts/research-records/clbench-database-20261022/v9b-source-match.json)与当时工作树一致。这些记录不代表本轮验证。真实模型的[公开合成预检 r5](../artifacts/research-records/clbench-database-20261022/preflight/v9-reply-contract-r5/summary.json)早于末次长T投影修复，为9/9合法交付且含预期引用，但两个预期资料工具仅一个实际执行，计算场景没有执行 calculate；它不证明末次修复后的真实模型行为、语义正确或任务收益。

历史完整数据库结果 `pilot-v9b`：A/B/C平均reward为0.046665 / 0.0416675 / 0.0416675，总token为534,170 / 805,538 / 897,415。B/C相对A均救回0题、丢失1题，token分别为1.51/1.68倍；C与B逐题成功相同、reward相同，成本多11.41%。baseline的公开outcome、QUERY、调用和token与v8b一致。原生评分、题序及完整费用复算通过，见[完整比较](../artifacts/research-records/clbench-database-20261022/v9b-comparison.md)。

v9b的B/C分别7/12与5/7次咨询形成合法新交付；B另有5次request_limit，C另有2次delivery_limit。C的4条合法回复包含9次历史来源引用，展开为10次历史正文交付事件；关系经验唯一事实可见/交付/引用为6/3/3，类别和格式仍为0。B/C均无动作协议错误或缺必需回复字段错误，schema错误分别1/2次，均为sources超量。交付链路已实际通行，但不能由此证明建议语义、主Agent采用或经验净收益。见[公开机制复核](../artifacts/research-records/clbench-database-20261022/v9b-mechanism-review.md)。该40题开发序列已反复使用，不作泛化或显著性结论。

`pilot-v9` 只完成冻结及合成预检，发现长T投影问题后未启动真实benchmark推理；修复后全新 `pilot-v9b` 先通过[冻结源码原生120题合成预检](../artifacts/research-records/clbench-database-20261022/preflight/v9b-explicit-chat-check/summary.json)，再从头完成真实三臂120题，未拼接旧A。[可比性记录](../artifacts/research-records/clbench-database-20261022/v9b-comparability.json)确认与v8b保持相同上游、模型、预算和actor提示。当前用法见[系统说明](system.md)，完整现场见[数据库实验记录](database-experience-benchmark.md)。

历史v8b为A/B/C答对4/3/4题，平均reward为0.046665 / 0.0416675 / 0.045000，token为534,170 / 825,050 / 899,154。C相对A为1.68倍成本，救回1题、丢失1题，尚无净收益。C比B多答对1题，但11次协作回复全部unavailable，历史关系经验可见5条、引用和交付均为0，不能作为经验利用成功的证据。该冻结的公开校验记录显示C有9次缺少观察请求字段、2次引用超量及7次动作协议错误，helper在两步预算内未能形成合法交付。原生评分、配对题序和全部费用复算通过，baseline公开outcome与v7一致。见[历史完整比较](../artifacts/research-records/clbench-database-20261022/v8b-comparison.md)和[机制复核](../artifacts/research-records/clbench-database-20261022/v8b-mechanism-review.md)。

v8b前的历史工程验证为525项测试、32个子测试及25项Python3.10干净安装检查通过，wheel的150项必需文件齐全；这些检查不替代当前v9的安装与构建验证。首个 `pilot-v8` 因候选 QUERY 被工具 schema 拒绝而中止，现场保留；修复后v8b从头完成真实三臂120题，未复用中止轨迹。历史冻结和成绩均不改写。

此前按 codebase-design 的方案实施 v7：EGAB 实例负责公开结构化经验的生命周期、环境修订失效、每次求助的动态检索、证据物化及协作预算；宿主保留执行与提交权。观察请求使用明确编号回传，同一协作 job 沿用原截止时间；收到回执与模型给出有证据结论分开记录。模型可见、已交付、主动引用、是否采纳分开报告，不能由交付推断收益。

v7 数据库 adapter 默认按需求助：支持主 Agent 显式 ASK_EGAB，以及可配置的实际错误/空结果触发；取消固定开题咨询、强制终答检查和终检预算预留。原失败查询 guard 独立开关且默认关闭。protocol ≤ 6 兼容路径和已有冻结、负面结果保留；冻结前新协议通过518项相关回归及32个子测试、原生120题合成预检，wheel148项必需内容齐全。全仓检查为2298项通过、32项跳过、93个子测试通过，23项既有失败仍在，未声称全仓全绿。独立 pilot-v7 已完整结束，原生结果及费用复算通过，结果如下；v6c及更早负面结果继续保留。实现约定见[系统说明](system.md)。

历史完整 `pilot-v7` 为 baseline 4/40、按需无经验2/40、按需有经验2/40，原生平均reward为0.046665 / 0.031665 / 0.020000，总token为534,240 / 1,589,018 / 3,631,809；C相对A为6.80倍、相对B为2.29倍，仍无收益。B/C的28/15个观察请求全部没有显式关联回执；C有7条关系经验进入可见与交付、2条被引用，类别与格式仍为0。经验曝光改善没有转化为答题改善，不能把结构修复当成能力。见[完整比较](../artifacts/research-records/clbench-database-20261022/v7-comparison.md)。

v7运行后已修复两处明确控制流问题：等待观察时重复ask返回原request和waiting_observation，不再抛出被宿主误报为Invalid action的异常，也不重建job、续期或花模型调用；自动错误/空结果咨询在会话预算耗尽后停止追加。数据库回复明确提示response_to编号，仍不把普通回执自动当作请求答案。修复后522项相关回归及32子测试、独立原生120题合成预检通过；尚未完整重跑真实模型，不声称观察闭环或原生成绩已改善。

历史完整 `pilot-v6c` 三臂120题已正常结束：baseline 4/40、EGAB 无经验0/40、保留经验0/40，平均reward为0.046665/0/0；总token为534,233 / 1,981,448 / 2,739,439。保留经验组成本为baseline的5.13倍，没有任务表现收益。原生评分/费用复算、协作、合同、语义边界及43,310项记忆检查均通过，但这些只证明实现一致性。关系经验新增26条，仅2次到helper、0次被引用或交给actor；类别画像与日期格式未取得。细节见[数据库实验记录](database-experience-benchmark.md)。

本轮已修复追问误拦、进度字段SQL/缺列矛盾漏检、工具读取耗尽回复预算、关系经验检索未交付和重复拒绝循环。v6c运行后公开复核仍发现裸表名“Identified relevant tables … for electronics”绕过类别核验，当前工作树已修复；真实两次公开断言的修复前后重放通过，441项相关回归及32子测试、公开原生120道合成预检通过。完整v6c成绩属于这一末次补丁之前的冻结，该补丁已进入v7冻结，但协议同时改变；v7成绩不能单独归因于它，也不能宣称全部语义错误已消除。

补丁前项目依赖环境全仓2255项通过、32项跳过、93个子测试通过，23项失败与v5/v6集合一致；集中于既有history缺失、系统ensurepip和旧Yelp隔离测试，不声称全仓全绿。首个v6在A40/B12后因生成错误中断，公开请求在新worker重放成功，原根因未知；仅增加脱敏定位日志。独立v6b完整为4/0/1，v6c为4/0/0，各自冻结和失败证据均保留，不拼接或回写历史成绩。

此前完成 [CL-BENCH Database Exploration 三组开发测试](database-experience-benchmark.md)：本地固定 Qwen2.5-7B，`run_index=0`，三组各 40 题、原生迁移前后各 20 题，主 Agent 每题重置。v4 baseline 正确 4/40、平均 reward 0.046665；EGAB 无经验为 2/40、0.0333325；EGAB 保留经验为 0/40、0。总 token 分别为 534,205、1,152,830、1,207,401。baseline 与 v2 路径和成绩一致；经验组仍无收益，且 C 相对 B 的正确数少 2。单序列不作显著性结论。

经验保留、历史来源、当前回执命名空间、终止反馈隔离、失败 SQL guard 和上下文证据去重已经修复，并由 344 项测试、32 个子测试和 120 道原生合成题验证。v4 C 仍为 0/40：公开轨迹中的错误是把存在性/类别/日期假设当成已验证 schema，不能靠协议修复自动解决。v4 独立审计 47 组通过、7 项证据限制、无失败；冻结 `pilot-v2`、`pilot-v3` 输入与全部失败记录保留，未用新策略改写历史成绩。

EGAB 定位为独立协作 Agent，通过 `EGAB(...).start(...)` 或 `egab collaborate` 配合已有 baseline 主 Agent。它自己运行模型与资料工具，提供信息、建议或追问；主 Agent 保留规划、环境工具执行和最终提交权。不需要手工串联经验构建、审计、选择。代码与交互协议见[系统说明](system.md)，接入方式见[快速开始](quickstart.md)。

`observe` 回传公开反馈而不调用模型，`chat` 按需求助（保留旧 `ask` 握手），`ask_egab` 可以接入主 Agent 现有工具接口。默认仅可读指定资料目录，未指定时不开放文件工具。多轮求助和追问共享会话调用预算与已知用量计数，失败返回 `unavailable`，主 Agent 可以继续。

上一轮直接文件读写与命令执行闭环属于通用内部工具循环验证，`egab run` 保留为调试入口。它不代表协作 Agent 获得主环境控制权，也没有产生 benchmark 成绩。

此前协作接口的定向回归为 137 项及 32 个子测试通过，覆盖协作公开回执与引用、命令身份、多轮追问、资料只读和共享预算。此前 Python 3.10 干净环境中的 23 项安装检查通过；在仓库外通过本地合成模型服务完成 stdio 追问与回答，验证报告和资料未变；当时 wheel 所需 140 项文件齐全。这些属于旧实现验证；全仓发布检查仍受既有历史归档文件缺失和旧链接问题影响。

此前完成 [ALFWorld v11 开发对照](alfworld-collaboration-benchmark.md)：相同 12 个已使用的 `valid_seen` 任务、24 集，两组均用本地固定 Qwen2.5-7B，原 ReAct 与 EGAB 都为 9/12，逐任务全平。五个任务共七次自动求助、八次协作生成；公开证据有稳定引用，主 Agent 原始提案不再混入执行历史，回复后拒绝改变命令身份的归一化。独立审计 3,228 条检查通过。EGAB 每集输入 40,340.75 token，比 baseline 多 10.60%，比 v7 少 4.24%；整体成功率尚无提高。盘子进度判断改善但仍未放置，灯光任务仍误读已发现物体，鸡蛋任务出现两次超量引用错误。早期 1/12、8/12、v7 的 9/12 以及 v8–v11 smoke 各自保留冻结记录；不拼接成绩。该轮没有历史经验库或在线训练，也不作独立确认集结论。

后续比较应使用原 baseline 与 baseline + EGAB，保持原环境、主工具与评分相同，将 EGAB 的额外调用、token 和延迟计入完整成本。外置 `reviewg` 和 ALFWorld 独立复查属于旧实验；6/12 不能移作当前协作系统成绩。

当前问题是：历史经验能否在相同当前信息和工具预算下，改善 agent 的动作选择与任务表现？
先检查经验是否包含有来源、可迁移的操作知识，再比较任务正确性和实际成本。
目前尚未建立经验可推广的平均任务收益；weak 档三次重复复现未达到预注册判据（p=0.25）。
按 baseline 结果条件统计，四轮 headroom 实验曾显示紧凑经验救回 14/15、只弄坏 2/56；
据此提出的"失败救援"主张在 2026-10-21 的预注册失败富集检验中未获确认
（7 目标 × 3 臂 × 3 重复，紧凑 16/21 vs baseline 10/21，目标级 p=0.125，
救援 9/11 但出现 3 次模型错误破坏，判定 not_supported）。
上述救援与破坏按目标和重复编号对齐独立运行，不是同一实现轨迹的因果对照。
论文结论因此为负面：描述性方向仍在，机制与"紧凑更安全"未获确认；
成本结论限定为该复现批次中紧凑呈现比 raw 使用更少在线 token。见[主张记录](../paper/claim.md)。

## 既有研究记录

以下研究与数字对应各自冻结的旧实验配置，不是当前协作 Agent 的测试结果。

已按四到六周完整会议论文目标建立[论文工作区](../paper/README.md)，
包含引言工作稿、四臂实验协议与八条既有开发续跑的可追溯复算。
新主实验拟研究来源经验的内容价值、迁移边界与完整成本；该轮 AppWorld 四臂尚未运行。
主问题在 2026-10-20 改为 headroom 依赖：[ScienceWorld 108 集](../paper/headroom-result.md)
已完成；2026-10-21 完成 weak 档三次重复的
[复现实验](../paper/headroom-replication.md)（108 集）。
预注册主结局未复现（egab−baseline +9.75，3/9/0，k=3，p=0.25，
判定 not_replicated）；同一经验下紧凑呈现优于 raw 呈现的 +15.06（6/6/0，p=0.031）复现。
复现中的 baseline headroom 为 11.7，原实验为 27.4。
据此曾把主张从"平均增益依赖 headroom"改为"经验是失败救援干预"：
四轮 headroom 实验 71 个有效配对中，紧凑经验救回 14/15 个 baseline 失败，
在 56 个 baseline 成功中弄坏 2 个（均为预算终止）；raw 为 6/15 与 7/56。
2026-10-21 用 12 个新变体做 baseline 筛选（36 集，保留 7 个至少失败一次的目标），
再跑 7 目标 × 3 臂 × 3 重复（63 集）确认：紧凑 16/21、raw 13/21、baseline 10/21；
紧凑救援 9/11 但破坏 3/10（均为模型错误），目标级 p=0.125、一个目标反转，
预注册判定 not_supported；raw 救援 8/11、破坏 5/10。
结论改为负面：按目标和重复编号配对的描述性救援方向保留，失败救援机制与"紧凑更安全"均未获确认。
证据、可反驳条件与结果见[主张记录](../paper/claim.md)与
[确认结果](../paper/failure-recovery-confirmatory.md)；确认集按"baseline 会失败"预先筛选，
而不是继续跑已饱和的目标。
来源／开发抽样顺序已记录；[首轮开发配置](../paper/pilot.md)已实现：
3 个来源任务、4 个开发任务、四组各重复 2 次，共 32 次目标运行。
结构轨迹经验提取、固定词项检索、原生四组入口和总预算检查已接通；
这一受控改编会丢失部分来源上下文，不能当作完整 ReasoningBank 复现。
已核对作者代码并补充[方法对照与离线来源准备](../paper/reasoningbank-parity.md)：
保留任务、实际执行代码和公开反馈，准备模型 judge，再按成功／失败分支提取；
定向遮蔽凭据并校验来源哈希，不读取私有评分。
该链路尚未接入付费调用或四组目标运行；语义检索、持续注入和新计划仍待完成。
费用上限与价格依据尚未给定，真实来源采集和目标模型调用均未启动，新颖性也未确立。
旧人工候选筛选的停止裁决继续有效；已看过的任务不重新作为确认集。

## 已知结果

- ALFWorld 决策复查：12 个 `valid_seen` 开发任务、36 集完成。无反馈 ReAct 与 SAG 冻结推理策略均为 9/12，即时复查独立适配为 6/12；主对照 exact McNemar p=0.375。原始 `egab_review` 只是历史臂 ID，没有额外 EGAB 来源经验干预，不能将 6/12 归为整个 EGAB 系统的成绩。细节见[实验记录与命名修正](alfworld-review-pilot.md)。
- ScienceWorld：headroom 108 集完成（weak/mid/strong 各 36 集）；weak 档三次重复复现另跑 108 集，0 基础设施错误。预注册主结局 egab−baseline +9.75（3 胜 9 平 0 负，k=3，精确 p=0.25）判定 not_replicated；egab−raw +15.06（6/6/0，p=0.031）复现。复现后的 baseline headroom 为 11.7，原单次实验为 27.4，原 weak 估计被偏低的 baseline 抽样抬高。
- AppWorld：五臂、相同前缀与内容比较均完成；已确认经验交付，尚未观察到相对强提醒或无记忆的明确额外收益。后续候选的自然基线已能正确处理预选机制，相关批次按原条件停止。
- OS：来源 294 完成格式诊断和模型恢复；同类缺口仍只有一个来源组，经验比较门槛未满足。流中断、重复来源和未知用量保留原记录。
- SWE：来源侧准备与部分固定镜像初始化预检完成；MONAI 4642 已通过环境与空提交检查。855 尚未拉取或启动，也未执行真实模型、来源任务或评分。清理后本地空间已超过旧磁盘门槛；继续执行仍需独立冻结预算和评分隔离，`ready_for_live=false`。
- FIRE：经验来源与适用条件已审计，尚未验证准确率提升。

当前主入口是 EGAB 协作会话。高级兼容能力包括[操作经验](operation-memory.md)、[五臂比较](operation-study.md)、
[AppWorld 接口](appworld-episode.md)和 [OS 接口](os-interaction-episode.md)。
研究依据见[经验研究设计](egab-action-knowledge-research-20261016.md)。

## 证据与历史

- [SWE MONAI 恢复记录](../history/docs/swe-monai-recovery-20261018.md)
- [AppWorld 内容比较结果](../history/docs/appworld-content-study-20261017.md)
- [AppWorld 自然基线与停止结果](../history/docs/appworld-next-candidate-screen-20261017.md)
- [OS 来源恢复](../history/docs/os-source-recovery-20261017.md)与[阶段收尾](../history/docs/os48-technical-rebuild-20261017.md)
- [FIRE 来源审计](../history/docs/fire-action-knowledge-audit-20261016.md)
- [完整阶段状态原文](../history/snapshots/docs/RESEARCH_STATUS.md)
- [历史总索引](../history/README.md)

旧报告中的“下一步”表示当时计划。归档不修改实验结论、原始结果或冻结哈希。
先前论文工作稿、实验设计、既有结果复算和来源提取记录继续保留。
原生回归使用旧任务、临时环境与固定响应，不计为新的经验收益实验；内部工具循环和协作接口的本地验证也不产生 benchmark 收益结论。
