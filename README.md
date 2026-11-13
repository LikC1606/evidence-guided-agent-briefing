# EGAB · Evidence-Guided Agent Briefing

EGAB 研究工具使用 Agent 如何利用外部协作和过程经验改善决策。系统实现为独立的协作 Agent：读取主 Agent 提供的公开观察与资料，按需回答问题、提出检查建议，并保留来源和调用记录；主 Agent 负责规划、执行环境动作与最终提交。

**当前阶段：研究原型，更新至 2026-11-14。** 系统已有 Python 与 JSONL 接口、预算控制、来源回读、数据库经验组件、零 LLM 调用的 SQLite **双向认知覆盖契约（`ECC v2.1`）** 运行时门控及实验分析工具。独立 LLM 协作 helper 与过程经验路线当前尚未验证可推广的任务表现提升（净收益）；ALFWorld 的说明位置效应已在两个指定模型上复现；面向结构化 SQLite 工具回执的零模型调用门控 `ECC v2.1` 已在 `390` 道独立 SQLite 题目（`44` 个数据库：CL-BENCH、Spider 与 BIRD-SQL Mini-Dev；`Qwen3-8B` 与 `Gemma-4-31B` Thinking 双模型家族共 `780` 次成对评测及 8 臂正交消融）上完成冻结评测。

| 想了解什么 | 入口 |
| --- | --- |
| 接入已有 Agent | [快速开始](docs/quickstart.md) · [系统说明](docs/system.md) · [认知覆盖契约（ECC）](docs/epistemic-coverage-contracts.md) · [CLI 参考](docs/cli-reference.md) |
| 阅读论文 | [双向认知覆盖契约论文](paper/epistemic-coverage-contracts.md) · [过程经验主稿](paper/manuscript.md) · [论文工作区](paper/README.md) · [研究主张与结论](paper/claim.md) |
| 查看实验和原始证据 | [实验记录总览](experiments/README.md) · [研究状态](docs/RESEARCH_STATUS.md) · [早期研究设计](docs/egab-action-knowledge-research-20261016.md) |
| 查看创新筛选 | [共同设计与交叉复议](paper/collaborative-frontier-20261111.md) · [第二轮筛选](paper/novelty-discovery-ten-r2-20261111.md) |
| 修改代码 | [仓库地图](docs/repository-map.md) · [贡献说明](CONTRIBUTING.md) · [变更记录](CHANGELOG.md) |

## 系统如何工作

```mermaid
flowchart LR
    Task[任务] --> Actor[主 Agent]
    Actor -->|执行动作| Env[工具与环境]
    Env -->|实际回执| Actor
    Actor -->|公开观察与求助| Helper[EGAB]
    Helper -->|读取| Evidence[资料与受支持的经验]
    Helper -->|建议与来源| Actor
    Actor --> Result[最终提交]
```

EGAB 自己运行模型与资料工具循环。默认提供本会话公开证据的回读和有界算术；配置资料目录后增加只读文件工具。主 Agent 的环境工具不会自动传给 EGAB，建议是否执行由主 Agent 决定。

| 接口 | 用途 |
| --- | --- |
| `start()` / `close()` | 建立、结束任务会话；不调用模型 |
| `observe()` | 被动记录已执行动作与公开观察；不调用模型、不自动验证建议 |
| `chat()` | 主 Agent 按需求助，返回建议及来源 |
| `brief()` | 在下一动作前拉取可选建议；无需介入时返回 `None` |
| `as_tool()` | 将求助接口作为 `ask_egab` 注册到已有工具列表 |
| `report()` | 查看调用、交付和预算记录 |

一次任务内的咨询共享调用预算和截止时间。默认最多30次模型调用、每次咨询最多6轮内部决策、会话限时60秒；可通过 `CollaborationConfig` 调整。来源可见、实际交付、主动引用与主 Agent 是否采用分别记录，引用存在不代表建议语义正确。

数据库环境 `clbench-database` 支持从公开结构、格式、类别样本和声明关系中维护窄经验；环境修订变化会使旧事实失效。通用 JSON 环境尚不支持自动经验归纳。具体条件与兼容比较接口见[系统说明](docs/system.md)、[操作经验](docs/operation-memory.md)和[比较协议](docs/operation-study.md)。

## 快速开始

需要 **Python 3.10+**。核心协作接口使用 Python 标准库；开发测试依赖单独安装。以下命令从仓库根目录执行：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
egab doctor
egab self-test
```

先运行不调用外部模型服务的合成演示，输出到新的临时目录：

```bash
egab_demo_root=$(mktemp -d)
egab coverage-contract demo --out "$egab_demo_root/ecc"
egab operation-memory demo --out "$egab_demo_root/memory"
egab operation-study demo --out "$egab_demo_root/study"
```

演示用于检查来源绑定、条件选择和比较流程，不是任务效果实验。MinerU / Docling 属于可选的旧论文解析流程，基本协作接入无需安装；相关配置另见[解析安装说明](INSTALL.md)。

### Python 接入

配置已有的 OpenAI-compatible 模型服务，将 `local-model` 换成实际模型名。服务需要认证时再设置 `EGAB_API_KEY`；项目没有默认付费服务地址。

```bash
export EGAB_BASE_URL=http://127.0.0.1:8000/v1
export EGAB_MODEL=local-model
# export EGAB_API_KEY=your-api-key
```

```python
from egab import CollaborationConfig, EGAB, OpenAICompatibleModel

helper = EGAB(
    OpenAICompatibleModel.from_env(),
    config=CollaborationConfig(max_model_calls=30, max_requests=6),
)

with helper.start("协助检查分页接口", environment_id="api") as session:
    session.observe(
        action="读取接口响应",
        observation={"items": [], "has_next": False},
    )
    reply = session.chat("这个响应能证明没有下一页吗？")
    print(reply.message, reply.sources)
```

`chat()` 会调用配置的模型。可用 `EGAB(model, knowledge="./knowledge")` 接入已有资料目录；主循环接入 `brief()`、跨任务经验和工具注册的例子见[快速开始](docs/quickstart.md)。

### 其他进程接入

```bash
egab collaborate --max-requests 6
```

使用与上面相同的模型配置。向 stdin 逐行写入 JSON，每行得到一行 JSON 响应：

```jsonl
{"op":"start","task":"协助检查分页接口","environment_id":"api"}
{"op":"observe","action":"读取接口响应","observation":{"has_next":false}}
{"op":"chat","question":"这个观察支持什么判断？"}
{"op":"close"}
```

`close` 只结束当前任务，可再次 `start`；EOF 结束进程。可用 `--knowledge` 指定已有资料目录、`--out` 指定新的事件与报告目录。完整协议见[CLI 参考](docs/cli-reference.md)。

## 已完成实验与当前结论

各实验使用各自冻结的模型、代码、预算和任务集。下表提供结果入口，不能将不同版本的单题成功拼成当前系统成绩；主稿的 compact 经验呈现臂与后续独立协作 helper 也分别报告。

| 研究 | 已记录结果 | 能支持的结论 |
| --- | --- | --- |
| [SQLite 双向认知覆盖契约（ECC v2.1）](paper/epistemic-coverage-contracts.md) | `390` 道独立题（`44` 个 SQLite 库：CL-BENCH 2阶段迁移 `40` 题 + Spider `250` 题 + BIRD-SQL Mini-Dev 企业库 `100` 题）× 双模型家族（`Qwen3-8B` / `Gemma-4-31B` Thinking，`N=780` 成对评测）；全量 44 库 E2E 成功：**ECC `575/780`（`73.72%`，`0` 次验证器调用）** vs Native `491/780`、执行门控 `562/780`、自由 LLM 验证器 `557/780`（`1,067` 次调用）；34 库子集 **`470/580`** vs `399`/`454`/`446` | 全量 44 库显著优于 Native（`p=1.01e-15`）与自由 LLM 验证器（`p=0.0328`），34 库相对全部三基线均 `p<=0.0009`；`Gemma-4-31B` CL-BENCH 8 臂正交因子消融中 `Backward+Stage` 达 **`25/40`（`62.5%`，`p=0.0215` vs Native）**，`Full ECC v2.1` 达 `20/40` 且 SQL 降 `40.92%`、token 降 `55.11%`；不改变非关系型环境的协作负面结论 |
| [ALFWorld 7B 受控说明位置](paper/results/notice-position-control-20261110.md) | 同一控制器，36任务×3臂；无说明 / 前置 / 尾置成功 **22/36、23/36、0/36** | 前置优于尾置；前置相对无说明 `p=1`，未建立协作净收益 |
| [ALFWorld 14B 同任务复现](paper/results/notice-position-replication-14b-20261111.md) | 同样36任务、108集；三臂成功 **21/36、22/36、2/36** | 位置效应在同家族第二模型中复现；前置相对无说明仍 `p=1`，且5集零环境动作 |
| [ScienceWorld 失败恢复确认](paper/failure-recovery-confirmatory.md) | 7目标×3臂×3重复；baseline / raw / compact成功 **10/21、13/21、16/21** | 目标级主要检验 `p=0.125`，判定 `not_supported`；compact也破坏3次配对baseline成功 |
| [ScienceWorld 后续13目标](experiments/README.md) | baseline / EGAB成功 **22/39、25/39** | 主要检验 `p=0.461`，未复现任务收益 |
| [ALFWorld revision 6 开发池](docs/alfworld-collaboration-benchmark.md) | 30任务，baseline / EGAB成功 **22/30、0/30** | 该版本明显退化；多项机制同时改变，不能归因于单组件 |
| [CL-BENCH 数据库 scope-repair](docs/database-experience-benchmark.md) | 原7B actor、32B helper完整冻结 **9/40**；复用baseline **4/40** | 是历史冻结的开发结果，早于后续逐题修改；当前源码尚无新的完整40题验收 |

两个位置实验的主要 front−tail 差分别为 **+63.89、+55.56个百分点**。两模型都来自 Qwen2.5，复用相同36任务，不计为72个独立任务，也不代表跨模型家族泛化。各轮的统计方法、失败、费用、冻结身份和可用原生回执见[实验记录总览](experiments/README.md)。

当前论文以过程经验的负面确认结果为主线；说明位置研究单独报告。源码检查、CPU原型和离线复算验证工程行为，不代替完整任务评测。

## 正在筛选与已推进的研究方向

五方向筛选、两轮十代理调研及交叉复议已经完成。其中方向 A（回执覆盖契约）已落地为零 LLM 调用的 [`EpistemicCoverageContract`（`ECC v2.1`）](docs/epistemic-coverage-contracts.md) 并完成双模型家族评测（见[独立论文](paper/epistemic-coverage-contracts.md)与[离线复算账本](paper/results/epistemic-coverage-contract-20261113.md)）；其余方向保持严格门槛筛选：

| 方向 | 待验证问题 | 当前状态与关键门槛 |
| --- | --- | --- |
| A：覆盖契约与证据消费 | 可观察的回执覆盖，能否约束后续全称、否定或跨表关系判断？ | **已在结构化 SQLite 域完成生产实现与 44 库双家族验证**（`ECC v2.1`，`575/780` vs Guard `562/780` / Verifier `557/780`；34 库 `470/580`）；仅适用于可观测关系型回执，外推至自由文本环境仍开放 |
| B：相同动作下的修复披露 | 实际执行同一修复动作时，告知修复是否改变后续行为？ | [TraceGate](https://publikationen.bibliothek.kit.edu/1000195694/185981060)已有证据披露策略；Parser全文仍缺，同动作自由续跑尚未完成 |
| M：环境变化后的经验修订 | 能否用独立执行反例定位失效前提，只修改受影响规则并保留旧有效域？ | [Memento-Skills](https://arxiv.org/html/2603.18743)、[CoEvoSkills](https://arxiv.org/html/2604.01687)已有局部技能修订与验证；SCORE / Dynamics正文仍待核 |

合成关系核验与独立观测作为储备问题，需正面比较 [ProvenanceGuard](https://arxiv.org/pdf/2607.01236v2) 等工作；行动关闭取证机会的方向仍缺合格自然案例。上述候选没有接入当前系统，也没有新增任务收益。

具体方案与资格门槛见[共同设计报告](paper/collaborative-frontier-20261111.md)、[五方向筛选](paper/novelty-screen-20261111.md)和[十代理发现](paper/novelty-discovery-ten-20261111.md)。另有独立交付的扩展文献资料包，含133篇原始PDF和690段可追溯摘录；完整PDF包未纳入源码仓库。

## 项目目录

| 路径 | 内容 |
| --- | --- |
| [`egab.py`](egab.py)、[`scripts/`](scripts/) | Python公共入口、CLI、协作会话、模型客户端、领域adapter、benchmark与分析脚本 |
| [`docs/`](docs/) | 使用方式、系统合同、实验说明和研究状态 |
| [`paper/`](paper/README.md) | 当前论文、预先规定的协议、研究主张、分析代码与结果页 |
| [`experiments/`](experiments/README.md) | 跨实验的配置、结果、成本与证据导航 |
| [`artifacts/`](artifacts/) | 选定冻结输入、报告、原生回执和校验清单；各子目录说明实际保存范围 |
| [`tests/`](tests/)、[`examples/`](examples/) | 回归测试与离线示例 |
| [`configs/`](configs/)、[`schemas/`](schemas/) | 配置、文档链接策略及数据合同 |
| [`history/`](history/README.md) | 旧论文、旧接口、历史计划与快照；复现时按归档说明恢复原布局 |

模块级职责见[仓库地图](docs/repository-map.md)。[SKILL.md](SKILL.md)保留早期实验规划接口，供历史复现。模型权重、完整benchmark环境、数据库及部分大型原始资料不随Git提供；以[实验索引](experiments/README.md)和对应归档清单为准。

## 开发与验证

```bash
python -m pip install -r requirements-dev.txt
make docs       # 检查文档相对链接
make self-test  # 离线预检
make test       # 回归测试
```

`make check` 汇总预检、测试、文档、manifest与发布安全检查；`make release-check` 再检查wheel构建、干净安装与发布文件。历史216集说明位置分析可直接离线复算：

```bash
python paper/analysis/epistemic_coverage_contract.py --check
python paper/analysis/alfworld_notice_position.py \
  --root artifacts/research-records --out paper/results --check
```

7B受控实验和14B复现的离线核对命令见[实验记录](experiments/README.md)。新增模型实验前先冻结配置、预算和评价协议，并分别记录历史成本与新增消耗。

## 许可证

源码采用 [Apache-2.0](LICENSE)。第三方代码、数据与论文以各自许可和使用条件为准。
