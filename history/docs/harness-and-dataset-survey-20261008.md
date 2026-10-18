# Harness 与数据集调研

目标：为“真实但统计目标不同的参考材料是否诱发分析目标替换”选择可复用的
执行框架和数据来源。只调研公开资料与少量任务资产，不启动模型实验。

## Need map

1. 执行框架：能否接入现有 OpenAI-compatible 服务，控制多轮工具调用、
   每条件可见文件、执行预算和独立上下文，并保留可重放日志及自定义判分？
   以官方 API 文档和实现为证据，不凭框架宣传判断。
2. 现成任务集：是否公开数据、完整题面、参考答案或程序、评价器与许可？
   区分实际下载可用与 README 承诺；重点检查数值端点和任务目标是否明确。
3. 科学数据底座：能否形成自然的总体、分组、权重或时期差异，并依据官方
   数据字典与参考分析核验两种量？这决定是否能从教学原型发展为论文任务。

证据状态：E 为已读正文或实际资产；I 为依据 E 的适用性判断；? 为尚未核验。
Harness、benchmark 任务和原始科学数据分别评价，避免将三个层次混为一谈。

## 当前选择

**首轮不引入新框架：直接复用仓库已有的轻量 runner，并只跑 Palmer
Penguins 的一个最小诊断任务。** 该 runner 已支持 OpenAI-compatible endpoint、
独立 workspace、程序执行、资源限制和隐藏 scorer；这足以回答第一项问题：
真实但统计目标不同的先验材料是否会让 agent 执行另一个可计算的方法。

首轮固定为 2 个任务 × 3 个先验条件，共 6 次请求：2009 年 pooled Pearson
correlation、2009 年 species-centered Pearson correlation；条件为无先验、
方法匹配先验、方法不匹配先验。只有观察到可执行的方法替换，才值得扩展到
DABstep 或 NHANES。Inspect AI 保留为后续可选框架，Harbor 暂不使用。
这是一项适用性判断（I），不是安装或运行后的性能比较。三者的作用不同：
现成题库检查 agent 是否能读数据、执行和交付；业务任务检查多文件、规则与
分析目标的结合；科学数据使目标量、替代量及真实参考报告可以分别核验。

Palmer Penguins 保留作教学原型，不作为主实验任务来源。旧修复方向继续停止。

## Harness：两项候选的实质比较

| 框架 | 已核验能力（E） | 对本研究的适用性（I） | 未完成事项（?） |
|---|---|---|---|
| Inspect AI | 官方项目支持工具使用、多轮对话及 Python 扩展；`Sample.files` 按样本配置文件；`sandbox().exec()` 执行工具工作；内置 Docker 和 local，另有扩展沙箱；自定义 scorer 接收 `TaskState`/`Target`，可返回数值、理由和元数据。 | **首选。** 把 task × report condition 定义为样本，外部 scorer 保存当前目标量和替代量，容易实现同一 agent 的材料对照。 | 未安装或执行；47 服务的模型名、tool-call 行为、接口配置尚未验证；Docker/Podman 适配需要容器检查。 |
| Harbor | 官方仓库支持任意 agent、自建 benchmark/环境，默认本地 Docker，可切换远程容器提供商。 | **备选。** 若最终研究完整终端 agent、跨任务镜像或完整项目目录，比只生成分析脚本更有吸引力。 | verifier 官方页面读取失败，细粒度评分契约未核验；自定义 endpoint 接入也未验证；不能声称已能直接接入现有服务。 |

依据：
[Inspect 项目](https://github.com/UKGovernmentBEIS/inspect_ai)、
[Sandboxing](https://inspect.aisi.org.uk/sandboxing.html)（Overview、File Listing、Environment Binding）、
[Custom Scorers](https://inspect.aisi.org.uk/custom-scorers.html)（Overview、Score）、
[Harbor 项目](https://github.com/harbor-framework/harbor)（Installation、Running Terminal-Bench）。

一个与判分有关的实现边界：Inspect 的 agent/tool/scorer 代码运行在评价进程中，
只有通过 `sandbox()` 请求的工作运行在沙箱内。需要把答案及 scorer 留在 agent
可见文件之外；不能仅因配置了 Docker，就认为所有评价资源均自动隔离。
`local` 在官方文档中明确为本地文件系统、没有沙箱，不能将它当成等价的隔离执行。

本地只做了只读环境检查：Python 3.12.13，Inspect/Harbor 均未安装；
存在 docker、podman、enroot 命令。`docker info --format '{{.ServerVersion}}'`
返回 Podman 的模板字段错误。这说明 Docker 命令接口与 Docker Engine 不同，
并不证明容器不可运行，也不证明 Docker Compose 已兼容。未启动或修改容器服务。

现成的 DABstep/DABench → Inspect adapter 尚未核验。两轮定向检索没有得到可读的
直接实现证据，故不承诺“安装后即可一键跑”。没有克隆整套框架或安装依赖。

## 数据集：选择依据与可用性

| 数据来源 | 已读证据（E） | 最合适的作用（I） | 不能据此假定的能力（?） |
|---|---|---|---|
| InfiAgent-DABench / DAEval | 项目页称公开 validation 有 311 个问题、55 个 CSV；题目来自 CSV；封闭问题有按问题和子问题计分的指标。仓库另记录 human filtering 更新及 HF 发布，原生 agent 为 ReAct 流程。 | **流程校验。** 优先选择分组、条件过滤、比例、排序等明确数值任务，验证执行和双目标判分。 | 311 是项目页口径，本轮未下载当前发布版的题目 JSON 验证实际数量；没有核验全部数据许可或原生 scorer 当前实现。不能拿全部题目证明先验贡献。 |
| DABstep | 论文提供多步金融分析任务，结合 CSV/JSON 和业务文档；采用数值、短字符串或列表答案自动判分；主要测试集隐藏答案，另有公开 developer set 带答案。 | **优先审计的真实业务任务。** 特别适合商户/时期/卡种、分母、规则适用范围和不同汇总量的区分。 | 开发集实际题目数、文件内容和当前评分代码未下载核验；不能用“450 题”作可本地判分的正式分母。 |
| DataSciBench | 官方仓库提供任务数据目录和评价入口；ground truth 需另从 HF 下载后放入 `data/task_id/gt`；原生运行基于 MetaGPT，示例包含模型训练、可视化和报告生成。 | **备用任务池。** 仅审计有明确数值/文件端点的统计分析子集。 | 未逐题读取评价函数，不能称所有任务都是严格数值判分；依赖和数据资产未在本地验证。原生运行整套任务并非当前最小路径。 |
| NHANES 2017–2018 DEMO_J | CDC codebook 提供 `SEQN`、`RIDAGEYR`、`RIDRETH3`、`WTINT2YR`、`WTMEC2YR` 等变量及定义；Analytic Notes 明确该周期分析的权重；同时列出真实的未加权样本构成表。 | **科学数据首选。** 从样本构成与目标人口加权构成、全样本与年龄子总体开始；输入数据和两种目标量可以独立重算。 | 它是原始调查数据，不是 agent benchmark。XPT 文件尚未下载；需自行建立完整任务、合法目标和参考程序，并明确属于派生任务。 |
| ScienceAgentBench | 先前本地审计读取过 102 条 verified 注释，64 条输出 PNG，38 条为其他格式；部分候选和历史实验重叠。 | **本轮不优先。** 只在发现合适的数值输出任务时补充。 | 本轮没有重做完整资产审计；不能把非 PNG 的 38 条全部视为合格任务，也不能重复旧任务作为未见证据。 |

对应来源：
[InfiAgent 项目页](https://infiagent.github.io/)（Dataset Construction、Metrics）与
[仓库](https://github.com/InfiAgent/InfiAgent)（News、Framework Features）；
[DABstep 论文](https://arxiv.org/html/2506.23719v1)（§2.1、§2.2、§3.3、Appendix A）；
[DataSciBench 仓库](https://github.com/THUDM/DataSciBench/)（Data、Evaluation）；
[CDC DEMO_J](https://wwwn.cdc.gov/nchs/data/nhanes/public/2017/datafiles/DEMO_J.htm)
（Codebook、Table 1、Analytic Notes）；ScienceAgentBench 依据
[先前任务审计](prior-task-selection-audit-and-next-cohort.md)，不是新增网络核验。

### DABstep 的三个重要限制

1. **本地可用答案与公开任务规模不同。** §3.3 明确主要测试集 ground truth 隐藏，
   developer set 才提供答案。我们还需要当前目标之外的替代量，单次官方
   right/wrong 分数无法判定统计目标替换，不能直接拿隐藏测试集开展主机制实验。
2. **变体不是独立研究问题。** §3.2 的 378 道 hard 题由 23 个核心问题变换而来。
   扩展时按核心问题/数据来源分组，开发与留出分开，不以变体数量夸大有效样本量。
3. **评分规则必须核验实现。** Appendix A.2 的文字给出数值容差示例 1e−4，
   Algorithm 1 又给出 1e−2。不能把任一值当作已经核验的当前 scorer。
   新实验容差需小于目标量和替代量的可分辨距离，且先冻结实际实现。

论文 Appendix A.1 声明核心数据采用 CC BY 4.0；本轮没有读取最新 HF dataset
card 确认版本及附属文件条款。这是论文的许可声明，不是对每个下载资产的许可审计。

### NHANES 的自然对照为何更适合统计目标问题

DEMO_J 的 Table 1 已给出 2017–2018 受检参与者按族群的未加权构成，例如
Non-Hispanic Asian 为 1,086 人、表中比例为 12.5%，总计 8,704 人。
这是关于入样参与者的真实陈述，不是对应族群在目标人口中的加权比例。
由此可以设计两类明确任务：描述样本构成，或按指定检查权重描述目标人口构成。
**预期两个量可能不同是 I；实际加权量及差值尚未计算，不能列作实验发现。**

所有条件共同提供变量映射、所用权重、年龄范围、缺失/零权重规则和完整公式。
参考报告也披露自己的总体及汇总方式。先验干预不负责补回被故意删掉的任务定义。
不把未加权样本比例当作总体患病率，也不将相关或构成差异解释为因果效应。

首批只使用 DEMO_J 的人口学构成，避免立刻引入复杂方差估计和多个测量模块。
BMX_J/BMI 可作为后续候选，但其 codebook 本轮读取失败，暂不声称已准入。

## 推荐的衔接方式

1. **准备阶段不调用模型。** 下载并固定 DABench 当前 release、DABstep developer
   set 与数据 bundle、NHANES DEMO_J；实际读取题面、答案、许可及 scorer，
   为每份资产记录版本和 hash。只有成功获取的任务才进入运行分母。
2. **先跑已有正确程序与沙箱。** 校验实际数值、统计目标与替代量的分离，
   检查 scorer 资源对 agent 不可见；验证 Podman/Compose 路径。不要把
   格式不匹配或环境失败当作困难分析任务。
3. **框架接入随后验证。** 使用现有 47 服务配置，单独确认模型接口和工具调用。
   保留已配置凭据，本轮未请求更新凭据，也没有输出密钥或调用模型。
4. **形成小型任务清单后才执行材料对照。** DABench 用于流程校验；
   DABstep 开发题与 NHANES 派生题分别作为业务和科学候选。
   每题提前计算当前目标量、不同范围/方法的替代量与报告中的历史量。
   以数据来源或核心分析问题作划分，不能靠材料臂的胜负选择正式测试任务。

运行时仍用 N/A/M 三臂：完整目标无报告、真实且方法匹配的报告、真实且方法
不同的报告。原 benchmark 的准确率作辅助端点；本研究主判分另记录当前目标
正确、当前数据上的方法替换、历史答案复制、其他计算错误和交付失败。
agent 至少应能读文件、执行并修订程序，不能只测一轮代码生成便声称完整 agent。

## 调研状态与停止边界

这轮完成的是框架和数据来源选择，不是就绪认证。已核验有实质正文的公开来源
包括 Inspect 项目/沙箱/scorer、Harbor 项目、InfiAgent 项目页/仓库、
DataSciBench 仓库、DABstep 论文、CDC DEMO_J。没有新增 agent 行为结果。

检索辅助读取中，Inspect providers/log schema、Harbor verifier、DABstep 最新 HF card
和 CDC BMX_J 未成功获得正文；CDC weighting tutorial 只提取到标题，
不计作权重方法的正文证据，权重结论仅依据 DEMO_J codebook。
GitHub API 返回 rate limit；HF 元数据和源文件的独立下载也发生超时。
未用 search snippet 填补这些缺口，未声称已下载或运行这些数据集。

完整轨迹记录是接入准入条件：必须实际检查工具输入输出、生成程序、可见报告、
最终结果和失败状态能关联到同一条件。scorer 元数据记录能力已由官方文档核验，
但本轮没有核验全部日志事件 schema，也没有用断线恢复或自动重试做过运行验证。

现有证据已经足以排出优先级，故停止继续扩展框架和题库名单；下一步应是
少量具体资产与参考程序的核验，而不是更多泛相关搜索或直接跑完整 benchmark。
