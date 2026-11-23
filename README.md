<!-- README_SYNC: source=a92e9101176daa0a876bd5aa8bfccf0032d6ca74; updated=2026-11-23 -->
<p align="center">简体中文 · <a href="./README_EN.md">English</a></p>

# EGAB · Evidence-Guided Agent Briefing

EGAB 用工具返回的证据给已有 Agent 提建议。主 Agent 可以分享观察、查证或忽略提醒，自己决定下一步做什么、何时提交。[研究主线](./research/evidence-guided-feedback.md) · [评测选型](./research/evidence-feedback-benchmarks.md)

**研究进展（2026-11-23）。** `egab run --problem-prior` 在解题前检索指定手册，在本题内持续记录预测、实测和修正；`--problem-evidence-tool` 允许 Agent 按需回查依据。[用法与示例](./research/scientific-problem-prior.md)。在完整 AutomationBench 上，Qwen2.5-7B-Instruct 的原版 Agent 和顾问版均为 **0/600 整题通过**，平均部分得分为 1.40% 和 1.22%。[完整结果](./paper/results/automationbench-7b-adviser-20261123.md)[下一轮选用 ToolHop](./research/decisions/0018-test-evidence-use-on-toolhop.md)，检验后一步调用是否用对前一步的证据；此项尚无本地成绩。

**AppWorld。** 在分页提示相同的条件下，Qwen3.5-27B 加入分页回执后，在 Test Normal 上从 115/168 提高到 128/168，在 Test Challenge 上从 204/417 提高到 226/417，同时增加了 API 尝试。Agent 自己决定是否读下一页。[运行方式](./research/appworld-selective-pages.md#pagination-receipts-with-action-recovery-and-read-reuse) · [原型演示](./docs/defense/README.md) · [完整对照](./paper/results/appworld-agent-pagination-instruction-20261120.md) · [复现说明](./paper/acl-appworld/REPRODUCE.md)

[接入指南](./docs/quickstart.md) · [系统说明](./docs/system.md) · [SQLite 覆盖契约](./docs/epistemic-coverage-contracts.md) · [实验归档](./experiments/README.md) · [论文](./paper/README.md) · [Apache-2.0](./LICENSE)

[研究记录](./docs/RESEARCH_STATUS.md) · [Agent 技能说明](./SKILL.md)

## 先跑离线示例

需要 Python 3.10+。核心协作接口使用标准库。先在仓库根目录安装并检查：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
egab doctor
egab self-test
```

下面三个演示使用合成输入，分别展示 SQLite 契约、经验与来源的绑定、不同呈现方式的比较。它们只写入新建的临时目录，不调用外部模型服务，也不衡量真实任务表现。

```bash
egab_demo_root=$(mktemp -d)
egab coverage-contract demo --out "$egab_demo_root/ecc"
egab operation-memory demo --out "$egab_demo_root/memory"
egab operation-study demo --out "$egab_demo_root/study"
```

MinerU 和 Docling 仅用于可选的文档解析流程，基本接入不需要安装。见[解析安装说明](./INSTALL.md)。

## 接到现有 Agent

| 接口 | 放在主 Agent 的什么位置 |
| --- | --- |
| `start()` / `close()` | 创建或结束一次任务会话。 |
| `observe()` | 实际执行动作后，记录动作和可共享观察；这一步不调用模型。 |
| `chat()` / `brief()` | 有明确问题时问 `chat()`；生成下一动作前可取用 `brief()`，没有建议时返回 `None`。 |
| `as_tool()` / `report()` | 可将求助注册为 `ask_egab` 工具，或读取咨询、交付和消耗记录。 |

EGAB 默认提供会话证据回读和有界算术。配置 `knowledge` 可以增加只读资料工具。EGAB 不会自动获得主 Agent 的环境工具；显示给模型、实际交付、主动引用和主 Agent 是否采用分别记录。记录里出现引用不代表建议的语义正确。

所有咨询共享任务预算：默认最多 30 次模型调用、每次咨询最多 6 步内部决策、任务 60 秒。数据库适配器支持从可共享的结构、格式、类别样本及声明关系中提取窄范围经验，环境修订后旧事实会失效；通用 JSON 观察不自动归纳跨任务经验。见[操作经验](./docs/operation-memory.md)和[比较协议](./docs/operation-study.md)。

### Python 接口

使用已有的 OpenAI 兼容服务。以下地址和模型名是本地配置示例，按实际服务填写；需要认证时另设 `EGAB_API_KEY`。`chat()` 会调用你配置的模型。

```bash
export EGAB_BASE_URL=http://127.0.0.1:8000/v1
export EGAB_MODEL=local-model
```

```python
from egab import CollaborationConfig, EGAB, OpenAICompatibleModel

helper = EGAB(
    OpenAICompatibleModel.from_env(),
    config=CollaborationConfig(max_model_calls=30, max_requests=6),
)

with helper.start("Check a pagination response", environment_id="api") as session:
    session.observe(action="Read the response", observation={"items": [], "has_next": False})
    reply = session.chat("Does this response establish that there is no next page?")
    print(reply.message, reply.sources)
```

### 通过 JSONL 接入其他进程

```bash
egab collaborate --max-requests 6
```

使用相同的模型配置。标准输入每条 JSON 对应一条 JSON 响应；`close` 只关闭当前任务，输入结束才退出。`--knowledge` 指定资料目录，`--out` 可将事件和报告保存到新目录。完整字段见 [CLI 参考](./docs/cli-reference.md)。

```jsonl
{"op":"start","task":"Check a pagination response","environment_id":"api"}
{"op":"observe","action":"Read the response","observation":{"has_next":false}}
{"op":"chat","question":"What conclusion does this observation support?"}
{"op":"close"}
```

## 用 SQLite 回执检查查询和答案

`ECC v2.1` 根据当前阶段观察到的 SQLite 回执，在执行前筛除可判定的重复查询和缺失表列引用，在提交前检查答案是否有足够的查询证据。宿主仍负责执行 SQL 和提交答案。接入方式见 [CLI 和 Python SDK](./docs/epistemic-coverage-contracts.md)。

[冻结评测](./paper/epistemic-coverage-contracts.md)覆盖 CL-BENCH、Spider 和 BIRD-SQL Mini-Dev 的 390 道题、44 个数据库，在 Qwen3-8B 和 Gemma-4-31B 两个推理模型上合计 780 个题目与模型组合。ECC 成功 575/780，原生流程 491/780，仅执行门控 562/780，使用 LLM 验证器 557/780。ECC 的验证器调用数为 0，LLM 验证器对照为 1,067。[复算账本](./paper/results/epistemic-coverage-contract-20261113.md)列出逐臂比较、统计口径和 8 臂消融。这组结果只适用于评测中的结构化 SQLite 回执。

SQLite 迁移实验单独比较固定执行检查下的反馈：美元转美分后，执行检查、通用复核、定向反馈分别答对 13/80、38/80、59/80；另一组保留原单位时三者都是 80/80。[十库复核](./paper/results/ecc-retry-control-20261118.md)。[语义迁移先导](./paper/results/ecc-semantic-migration-20261118.md)记录了补查成本；仅改标识符且共享同阶段证据时，执行检查为 195/222，加入 ECC 为 190/222。[同阶段证据对照](./paper/results/ecc-matched-stage-20261118.md)。分区变化及更广泛的跨库泛化仍待验证。

## 独立协作实验

各组实验对应各自固定的模型、源码、预算和任务。论文的 compact 经验呈现和独立协作 Agent 分别评估；对于独立协作 Agent，当前尚未验证可推广的任务表现提升。[早期研究设计](./docs/egab-action-knowledge-research-20261016.md)记录了最初的假设和测量方式。

| 实验 | 记录 | 能支持的结论 |
| --- | --- | --- |
| [ALFWorld 7B 说明位置](./paper/results/notice-position-control-20261110.md) | 36 项任务；无说明、前置、尾置分别成功 22/36、23/36、0/36 | 前置比尾置高 63.89 个百分点；相对无说明 `p=1`。 |
| [ALFWorld 14B 同任务复现](./paper/results/notice-position-replication-14b-20261111.md) | 同一组 36 项任务；三臂分别成功 21/36、22/36、2/36 | 前置比尾置高 55.56 个百分点；相对无说明 `p=1`。前置臂中有 5 集没有环境动作。 |
| [ScienceWorld 失败恢复确认](./paper/failure-recovery-confirmatory.md) | 7 个目标、3 臂、3 次重复；baseline、raw、compact 分别成功 10/21、13/21、16/21 | 目标级主检验 `p=0.125`，结论 `not_supported`；compact 有 3 次与 baseline 成功配对的失败。 |
| [ScienceWorld 13 目标后续实验](./experiments/README.md) | baseline 与 EGAB 分别成功 22/39、25/39 | 主检验 `p=0.461`，未复现任务收益。 |
| [ALFWorld revision 6 开发池](./docs/alfworld-collaboration-benchmark.md) | baseline 与 EGAB 分别成功 22/30、0/30 | 同时改了多项机制，无法将退化归因于单一组件。 |
| [CL-BENCH 数据库 scope-repair](./docs/database-experience-benchmark.md) | 冻结版本中 EGAB 成功 9/40；复用的 baseline 成功 4/40 | 这是后续逐题修改之前的结果。当前源码没有新的完整 40 题验收。 |

两个 ALFWorld 位置实验重复使用同一组任务，不能合成 72 项独立任务，也没有验证跨模型家族泛化。[当前论文](./paper/manuscript.md)与[论文主张记录](./paper/claim.md)保留过程经验的负面确认结论。冻结配置、统计口径、失败记录、费用和可用回执见[实验归档](./experiments/README.md)。模型权重、完整评测环境和部分大型原始资料不随 Git 提供。

候选方向和验证标准见[共同设计与交叉复议](./paper/collaborative-frontier-20261111.md)、[五方向筛选](./paper/novelty-screen-20261111.md)及[第二轮筛选](./paper/novelty-discovery-ten-r2-20261111.md)。其中覆盖契约方向已进入上述 SQLite 冻结评测，其余方向仍在筛选。

## 开发和复算

[仓库地图](./docs/repository-map.md)说明 CLI、协作循环、实验和归档的分工。[贡献说明](./CONTRIBUTING.md)记录开发检查及提交方式；[历史档案](./history/README.md)用于查阅旧接口与冻结结果。

```bash
python -m pip install -r requirements-dev.txt
make docs
make self-test
make test
```

提交发行版前运行 `make release-check`，同时核验安装包和发布清单。

SQLite 覆盖契约账本和历史 216 集说明位置实验均可离线复算。代码检查、合成演示和复算用于验证实现与审计记录，不替代完整任务评测。

```bash
python paper/analysis/epistemic_coverage_contract.py --check
python paper/analysis/alfworld_notice_position.py \
  --root artifacts/research-records --out paper/results --check
```

源码采用 [Apache-2.0](./LICENSE)，第三方材料遵循各自的许可与数据使用条件。引用格式见 [CITATION.cff](./CITATION.cff)；向维护者反馈问题时请附可复现的输入和已脱敏的报告。
