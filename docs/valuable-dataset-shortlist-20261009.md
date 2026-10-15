# 适合低成本先验研究的数据集

推荐优先使用 **BIRD Mini-Dev 的 SQLite 任务**；如果只求最快完成金融数值对照，
使用 **FinQA 的多步子集**。DABstep 继续作为候选，但本轮未获取其任务和答案，
不把它当作就绪方案。此次只获取公开资料和有限资产，没有调用模型或安装框架。

Penguins 的六个条件全部正确，表明那组简单、公式明确的题缺少区分度。下一批
优先寻找字段含义、代码值、分母、单位和业务规则等实际信息需求；题目复杂或
数据规模大本身不能证明先验会有效。下述适用性是设计判断，尚无新模型效果。

| 数据集 | 实际核验的内容 | 适合研究的先验 | 最小执行方式 | 当前限制 |
|---|---|---|---|---|
| BIRD Mini-Dev SQLite | 官方历史包含 500 条记录、11 个库，498 条有非空 evidence。题目有 question、evidence、SQL、difficulty；已获取 student_club 的 48 条任务、数据库和 8 份字段说明。 | 数据字典、代码值含义、业务状态、聚合口径；可以把可复用字段说明与随题 SQL 提示分别分析。 | 模型输出 SQL，用 Python sqlite3 只读执行；参考 SQL 留在评价端，不需要数据库服务器或新 agent 框架。 | 本地是官方 2024-06-20 包，最新 HF canonical 版未获取；旧包存在重复 ID 和题意/答案问题，不能原样作为正式实验。 |
| FinQA 开发集 | 已下载并解析 883 道题，来自 299 个不同报告页面；883 道均有问题、计算程序和执行答案。360 道至少两步，73 道至少三步。 | 金融公式、单位换算、分母和报告注释；适合比较公式卡与材料定位提示。 | 提供原始表格、前后文本和问题；生成计算程序，按执行值评分。可用少量 Python 代码适配，不需要训练官方模型。 | 较老的公开语料，当前模型可能已经熟悉；更多计算步骤不保证存在先验收益。官方完整 scorer 依赖 numpy/tqdm/sympy，不能声称原生评测零依赖。 |
| DABstep | 此前调研确认有金融分析题及公开 developer 答案；本轮访问 HF 文件清单超时，未下载题目或数据。 | 支付业务规则、时期范围、指标口径和多文件文档。 | 获取 developer bundle 后再核验任务和评分。 | 当前资产未就绪，多文件分析也比 SQLite/FinQA 更复杂，暂不优先。 |

BIRD 比 Penguins 更适合当前问题的具体原因是存在不由数字计算本身提供的语义。
例如 financial 的第 117 题询问“正常还清贷款的金额占比”，evidence 说明 `status='A'`
代表合同结束且无问题，并给出金额占比口径；第 93 题说明 `A11` 是平均薪资、`A3`
是地区。可以分别研究代码含义、字段含义和分母公式的作用。这里的语义需求来自
现成任务，而不是自行制造错误历史报告。

已获取的 student_club 数据字典也提供可复用规则：`budget.amount` 是预算额，
`budget.spent` 是实际支出，`remaining=amount-spent`，金额单位为美元。它还说明
Closed、Open、Planning 对数值是否继续变化的含义。这些材料可以用于当前题及
同库其他题；比直接附上本题的 SQL 片段更接近先验知识的研究对象。

但 **官方 evidence 不是天然无泄漏的可迁移先验**：一些条目直接给出 WHERE、
SUM、DIVIDE 等 SQL 条件或算式。原样附加 evidence 只能作为官方辅助材料条件，
不能把其收益全部归因于通用业务知识。首轮可比较“共同 schema + 无附加材料”与
“共同 schema + 官方数据字典”；之后再单独加入随题 evidence，检查答案提示的作用。
不从参考 SQL 反推先验卡，也不删掉完整用户目标来制造信息缺口。

这次发现的实际质量问题已经记录在审计文件中：旧包 500 条记录只有 498 个唯一
question_id；financial 的 137、138 各出现两次。student_club 的 1322 题问会议数量，
参考 SQL 却用 EXCEPT 排除 Meeting 并返回事件名称，明显与题意不符。该题应先排除
并核对 canonical 版本，不能把遵循题意的模型输出算错，也不改写原始 gold 掩盖差异。
字段说明中的 Budget.csv 使用 CP1252，其余七份可按 UTF-8 读取；原文件及 hash 保留。

BIRD 当前官方 EX 实现比较预测结果与参考结果的集合，不直接比较 SQL 字符串，
也不保留结果的顺序和重复次数。最小试验先选明确的计数、金额或比例端点，并人工
核验题意与 gold；涉及排序、重复行或歧义的题暂不纳入。FinQA 输入则只保留表格、
正文和问题，不能向模型暴露 `qa.program`、`qa.exe_ans`、gold_inds 或带答案的检索字段。

若下一步开始运行，建议先用 BIRD 中 8 道已核验的业务题比较无附加材料与数据字典，
共 16 次请求，使用同一模型和同一执行预算。这是建议的筛查规模，不是已冻结或已跑
的实验。若基线仍全对，继续增加同类题的收益很低；不要声称数据集已解决天花板问题。

本地记录：

- [BIRD 资产和质量审计](../artifacts/dataset-scout-20261009/bird-audit.json)
- [BIRD 已获取的 SQLite 数据库](../artifacts/dataset-scout-20261009/bird-legacy/student_club.sqlite)
- [BIRD 48 道任务](../artifacts/dataset-scout-20261009/bird-legacy/student_club_tasks.json)
- [FinQA 结构与题目审计](../artifacts/dataset-scout-20261009/finqa-audit.json)
- [来源、范围和引用清单](../artifacts/dataset-scout-20261009/evidence-index.json)

本轮为 Light Search，围绕“先验提供什么真实信息”和“能否低成本本地判分”两项需求，
成功读取 7 个核心直接来源；已经足以选择下一批任务，停止继续扩大名单。BIRD 最新
HF 版和 DABstep 本地资产仍未核验；这些缺口未用搜索摘要代替。核心来源如下：

- [BIRD 官方 README](https://api.github.com/repos/bird-bench/mini_dev/contents/README.md)：任务字段、数据字典、canonical 版本说明。
- [BIRD 官网](https://bird-bench.github.io/)：只读前 220000 字节，覆盖 Mini-Dev 链接和外部知识示例。
- [BIRD 官方历史包](https://bird-bench.oss-cn-beijing.aliyuncs.com/minidev.zip)：通过 HTTP Range 获取目录和选定资产，核验长度与 CRC32。
- [BIRD 当前 EX scorer](https://api.github.com/repos/bird-bench/mini_dev/contents/evaluation/evaluation_ex.py?ref=main)：实际集合比较实现，未执行下载代码。
- [FinQA 官方 README](https://raw.githubusercontent.com/czyssrs/FinQA/main/README.md)：公开/私有答案边界及数据格式。
- [FinQA 开发集](https://api.github.com/repos/czyssrs/FinQA/contents/dataset/dev.json)：原始 883 条记录，通过 raw media type 读取。
- [FinQA 官方 scorer](https://api.github.com/repos/czyssrs/FinQA/contents/code/evaluate/evaluate.py)：执行答案和参考程序评分实现，未执行下载代码。
