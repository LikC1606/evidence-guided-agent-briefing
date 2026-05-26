# Evidence-Guided Agent Briefing

## 1. 文档目的

这份文档用于记录 `evidence-guided-agent-briefing` 这个 skill 的设计意图、功能边界、使用方式，以及它借鉴了哪些已有项目或思路。

这个仓库用于沉淀 `evidence-guided-agent-briefing` 的设计与实现，不默认直接等同于某个运行中工作区里的安装副本。

## 2. 安装与启动

建议先以可编辑模式安装，确保 `egab` 命令可直接调用：

```bash
python -m pip install -e .
egab --version
egab doctor
egab self-test
```

如果你只想快速检查仓库是否可用，先跑 `egab doctor`；如果要做合作者交付前的离线自检，跑 `egab self-test`。开发者也可以直接运行 `make check`。

## 3. Skill 定位

`evidence-guided-agent-briefing` 不是一个“帮用户快速总结单篇论文”的 skill。

它的目标是为一个新任务建立一层可复用的文献启动层，让 agent 在进入 `baseline`、`idea`、`experiment` 这类后续阶段之前，先得到一份足够扎实、可人工审阅、并且可编译成执行上下文的 evidence-guided agent briefing。

它主要解决三类问题：

- 新任务刚出现，方法路线还没锁定。
- 任务目标发生明显变化，旧文献框架已经不可靠。
- baseline 或 method 选择缺少文献依据，后续实验容易盲试。

## 4. 核心功能

这个 skill 的核心能力不是“搜索”本身，而是把文献搜索变成一个面向决策的闭环流程。

- 先读取项目背景、代码、benchmark 文档、历史结果和错误日志，形成 `project_context.md` / `task_context.json`。
- 根据项目背景生成检索问题，而不是把固定方法策略写死在 skill 里。
- 锁定任务目标和要支持的具体决策，而不是泛泛搜相关论文。
- 用 `references/internal-routing.md` 明确 STORM、Beaver、MCP、GeAR、解析、图表 handoff 的分工边界。
- 对宽泛或术语不稳定的主题，先用 STORM-inspired 多视角问题策展形成 topic map。
- 按 bucket 做多轮 scholar-style 检索，而不是一次性 keyword 命中就结束。
- 显式记录 query 修正过程，保留 search plan 和 search log。
- 对候选论文做 `retain / watchlist / reject` 三段式筛选。
- 为每篇保留论文写 task-linked note，而不是只抄 abstract。
- 当本地拿到论文 PDF、附录或 Office 文档时，显式调用文档解析层；科研 PDF 默认走 MinerU，宽格式和 fallback 可走 Docling。
- 先产出一份把项目背景和检索证据结合起来的 human/proxy-review memo。
- 如果配置了公共学术 MCP，可生成 Paper-Search MCP / ArXiv MCP / Academic-MCP 的 `mcp_sources/` 路由计划。
- 如果用户有 Zotero 文献库，可生成 Beaver/Zotero 的 `zotero_library/` 本地库检索计划。
- 如果跨论文证据链不清楚，可生成 GeAR-style 的 `multi_hop/` 检索增强计划。
- 如果需要给人类文档配图，可生成 PaperVizAgent-ready 的 `human_figures/` handoff。
- 再把人工或 GPT proxy 审阅后的 memo 编译成给下游 agent 用的 `agent_brief.md`，必要时再导出兼容的 `agent_context.md`。
- 如果要接入 DeepScientist quest，可导出 `deepscientist/` handoff 和 compact artifact record。

## 5. 设计边界

适用场景：

- 新研究任务的 related-work bootstrap
- baseline family 选择
- method family 选择
- benchmark 或 dataset 选择
- 实验前的文献支持建设

不适用场景：

- 用户只想看一篇已知论文的摘要
- 主要问题是工程实现，不是文献不确定性
- 任务的核心论文已经固定且被充分理解

## 6. 典型工作流

这个 skill 的理想流程是：

1. 读取项目背景：`README`、任务说明、代码、benchmark 文档、历史结果、错误日志。
2. 生成并人工/GPT 检查 `project_context.md` 和 `task_context.json`。
3. 用一句话锁定 task objective。
4. 写清楚这次文献搜索要支持什么决策。
5. 根据项目背景预先定义搜索 bucket，例如 task match、benchmark、baseline、method、negative evidence、recent frontier、implementation feasibility。
6. 规划多轮检索，而不是只给一个 query。
7. 每轮检索后判断质量，并有意识地修 query。
8. 对候选论文、文档、GitHub 资料做聚类、筛选和 citation chasing。
9. 单独做 contradiction / failure sweep。
10. 单独做 recent 1-2 年 recency sweep。
11. 如果 evidence chain 跨多篇论文，可生成 GeAR-style multi-hop 检索计划补齐缺失 hop。
12. 如果本地已有 PDF、附录、补充材料或 Office 文档，先解析成结构化文本。
13. 生成把项目背景和检索证据结合起来的 reviewed memo。
14. 由人类或 GPT proxy 修改 memo，纠正项目理解、删弱证据、加约束、调整路线。
15. 从 reviewed memo 编译下游 agent 可读的 brief。

这个流程对应的两个核心文件是：

- AI 执行规则：[SKILL.md](./SKILL.md)
- 内部分工：[references/internal-routing.md](./references/internal-routing.md)
- 流程参考：[references/workflow.md](./references/workflow.md)

## 7. 主要产物

这个 skill 预期会在任务目录下产生一组可持续复用的文献资产，而不是一次性聊天输出。

- `literature/task-bootstrap/<task_slug>/storm/*.md`
- `literature/task-bootstrap/<task_slug>/search_plan.md`
- `literature/task-bootstrap/<task_slug>/search_log.md`
- `literature/task-bootstrap/<task_slug>/paper_map.md`
- `literature/task-bootstrap/<task_slug>/retrieval/candidates.md`
- `literature/task-bootstrap/<task_slug>/retrieval/raw_results.jsonl`
- `literature/task-bootstrap/<task_slug>/retrieval/retrieval_summary.json`
- `literature/task-bootstrap/<task_slug>/retrieval/retrieval_quality_report.json`
- `literature/task-bootstrap/<task_slug>/retrieval/nonpaper_sources/nonpaper_sources.json`
- `literature/task-bootstrap/<task_slug>/shortlist.md`
- `literature/task-bootstrap/<task_slug>/evidence_cards/drafts/*.md`
- `literature/task-bootstrap/<task_slug>/evidence_cards/*.md`
- `literature/task-bootstrap/<task_slug>/evidence_registry.json`
- `literature/task-bootstrap/<task_slug>/source_docs/<doc_name>`
- `literature/task-bootstrap/<task_slug>/parsed_docs/<paper_id>/mineru/`
- `literature/task-bootstrap/<task_slug>/parsed_docs/<paper_id>/docling/`
- `literature/task-bootstrap/<task_slug>/parsed_docs/<paper_id>/parser_manifest.json`
- `literature/task-bootstrap/<task_slug>/parsed_docs/<paper_id>/parser_comparison.md`
- `literature/task-bootstrap/<task_slug>/paper_notes/<paper_id>.md`
- `literature/task-bootstrap/<task_slug>/memo_for_review.md`
- `literature/task-bootstrap/<task_slug>/reviewed_memo_v2.md`
- `literature/task-bootstrap/<task_slug>/agent_brief.md`
- `literature/task-bootstrap/<task_slug>/legacy_compat/`
- `literature/task-bootstrap/<task_slug>/deepscientist/ds_handoff.md`
- `literature/task-bootstrap/<task_slug>/deepscientist/ds_artifact_record.json`
- `literature/task-bootstrap/<task_slug>/mcp_sources/mcp_source_plan.md`
- `literature/task-bootstrap/<task_slug>/mcp_sources/mcp_results.md`
- `literature/task-bootstrap/<task_slug>/mcp_sources/mcp_download_manifest.md`
- `literature/task-bootstrap/<task_slug>/zotero_library/beaver_query_plan.md`
- `literature/task-bootstrap/<task_slug>/zotero_library/beaver_results.md`
- `literature/task-bootstrap/<task_slug>/zotero_library/zotero_source_manifest.md`
- `literature/task-bootstrap/<task_slug>/multi_hop/gear_retrieval_plan.md`
- `literature/task-bootstrap/<task_slug>/multi_hop/search_plan.gear.md`
- `literature/task-bootstrap/<task_slug>/multi_hop/verification_matrix.md`
- `literature/task-bootstrap/<task_slug>/human_figures/figure_intents.md`
- `literature/task-bootstrap/<task_slug>/human_figures/papervizagent_handoff.md`
- `literature/task-bootstrap/<task_slug>/human_figures/figure_review_checklist.md`
- `literature/task-bootstrap/<task_slug>/human_figures/figure_status.md`
- `literature/task-bootstrap/<task_slug>/agent_context.md`（兼容，见 `references/legacy-compatibility-map.md`）
- `literature/task-bootstrap/<task_slug>/literature_status.md`

其中有三层最关键：

- `memo_for_review.md` / `reviewed_memo_v2.md`：给人或 GPT proxy 审阅和修改。
- `agent_brief.md`：给后续 agent 阶段消费的主执行上下文。
- `agent_context.md`：仅保留给旧式 DeepScientist 下游路由兼容，见 `references/legacy-compatibility-map.md`。
- `human_figures/`：给 PaperVizAgent 或人工绘图流程使用的候选图 handoff、审查清单和状态记录。
- `multi_hop/`：给 GeAR-style 跨论文多跳检索、图扩展和验证使用的计划、hop 问题和验证矩阵。
- `zotero_library/`：给 Beaver/Zotero 本地文献库检索、MCP handoff、结果粘贴和 Zotero source manifest 使用。
- `mcp_sources/`：给 Paper-Search MCP、ArXiv MCP Server、Academic-MCP 等公共学术 MCP 做路由计划、结果捕获和下载 provenance。
- `deepscientist/`：给 DeepScientist quest 消费的 handoff、artifact record、evidence ledger patch proposal 和 next action。

## 8. 用法说明

如果你只是想理解设计，先读：

1. [README.md](./README.md)
2. [SKILL.md](./SKILL.md)
3. [references/workflow.md](./references/workflow.md)

如果你要把 EGAB 交给合作者实际使用，优先读短版操作手册：

- [docs/quickstart.md](./docs/quickstart.md)
- `scripts/public_clone_mirror.sh` is available for public GitHub clone failures only; do not use it for private repositories.
- [docs/collaborator-handoff.md](./docs/collaborator-handoff.md)

常用命令也可以通过统一入口运行：

```bash
python egab.py doctor
python egab.py init literature/task-bootstrap/demo-task \
  --objective "Improve a benchmark under a fixed budget." \
  --decision "Choose evidence-grounded route priors."
python egab.py validate --policy-ir <task_root>/policy_ir.json
python egab.py safety
python egab.py self-test
```

等价的开发者入口：

```bash
make doctor
make self-test
make check
```

如果你想先确认本仓库在本机能完整跑通，不需要真实任务或私有数据，可以运行合成示例：

```bash
cd examples/minimal
python ../../egab.py validate \
  --policy-ir task/policy_ir.json \
  --route-summary expected/route_trajectory_summary.json \
  --valid-run-summary expected/valid_run_summary.json \
  --valid-run-csv expected/main_valid_runs.csv \
  --failure-diagnosis expected/failure_diagnosis.json
```

详细说明见 [examples/minimal/README.md](./examples/minimal/README.md)。


如果是新开 DeepScientist 项目，推荐直接用一键启动脚本：

```bash
scripts/start_deepscientist_literature_quest.py \
  --quest-root <quest_root> \
  --objective "<一句话任务目标>" \
  --decision "<这次文献构建要支持的决策>" \
  --profile auto \
  --register
```

它会先创建人机协同的文献文档构建区，再注册 compact `evidence_guided_agent_briefing` artifact，让 DeepScientist 后续阶段从已审阅的文献上下文出发。

如果你想把它真正接入一个任务，推荐先用默认流水线：

```bash
scripts/run_default_briefing_pipeline.py <task_root> \
  --project-root <project_root> \
  --provider full \
  --rounds 6 \
  --per-query 8 \
  --overwrite
```

该命令会读取项目背景、生成检索问题、执行多源检索、自动修复低质量 query、收集非论文资料、生成未审阅 evidence-card 草稿，并记录 `pipeline_status.json`。它只会在 `literature_status.md` 明确标记为 reviewed，或显式使用 `--allow-unreviewed-brief` 时生成最终 `agent_brief.md`。

如果要手动分步运行，通常按下面方式使用：

1. 先确定任务的一句话目标和要支持的研究决策。
2. 用 `scripts/init_task_bootstrap.sh <task_slug>` 初始化任务目录。
3. 用 `scripts/extract_project_context.py <task_root> --project-root <project_root> --overwrite` 读取项目背景。
4. 用 `scripts/compile_project_context_to_storm.py <task_root> --overwrite` 把项目背景转成检索问题树和 source seeds。
5. 用 `scripts/compile_storm_to_search_plan.py <task_root> --overwrite` 生成可执行检索计划。
6. 如果配置了公共学术 MCP，运行 `scripts/generate_mcp_source_plan.py <task_root> --overwrite`，按 `mcp_sources/mcp_query_handoff.md` 执行后把结果写入 `mcp_sources/mcp_results.md`。
7. 如果用户有 Zotero/Beaver，本地库优先时运行 `scripts/generate_beaver_query_plan.py <task_root> --overwrite`，把结果粘回 `zotero_library/beaver_results.md` 后再 triage。
8. 用 `scripts/run_search_plan.py <task_root> --provider full --repair-low-quality --overwrite-log` 执行首轮检索。
9. 用 `scripts/collect_nonpaper_sources.py <task_root> --overwrite` 收集 GitHub、官方文档和本地 artifact。
10. 用 `scripts/draft_evidence_cards_from_retrieval.py <task_root> --overwrite` 生成未审阅 evidence-card 草稿。
11. 如果 retained paper 有本地全文文件，调用 `scripts/bootstrap_retained_paper.sh` 或 `scripts/run_mineru_parse.sh` 先用 MinerU 生成 `parsed_docs/`。
12. 人类或 GPT proxy 修改 `memo_for_review.md`，形成 `reviewed_memo_v2.md`。
13. 用 `scripts/compile_reviewed_memo_to_brief.py <task_root> --overwrite` 生成主产物 `agent_brief.md`。
14. 如果要接 DeepScientist 旧式下游路由，再用 `scripts/compile_agent_context.py <task_root> --allow-unreviewed --overwrite` 从 `agent_brief.md` 编译 `agent_context.md`；只有 GPT proxy 或用户明确同意时才加 `--allow-unreviewed`。
15. 用 `scripts/update_literature_status.py <task_root> --review-status reviewed --agent-context-status ready --agent-context-freshness fresh` 更新状态字段；`compile_agent_context.py` 也会在写出 `agent_context.md` 后同步刷新 `literature_status.md`。
16. 默认流水线最后会把旧兼容路径移动到 `legacy_compat/`，保留主路径干净。
7. 如果检索需要跨多篇论文补齐证据链，运行 `scripts/generate_gear_retrieval_plan.py <task_root> --overwrite`，审查 `multi_hop/search_plan.gear.md` 后再决定是否用 `--write-search-plan` 进入下一轮检索。
8. 如果要给报告、论文或说明文档配图，运行 `scripts/generate_papervizagent_handoff.py <task_root> --figure-id fig1 --task-type diagram --overwrite`，再把 handoff 交给 PaperVizAgent 生成候选图。
9. 如果要交给 DeepScientist quest，运行 `scripts/export_deepscientist_bundle.py <task_root> --quest-root <quest_root> --register --overwrite` 生成 compact artifact 和 handoff。
8. 候选图必须用 `human_figures/figure_review_checklist.md` 做证据和可读性审查；定量 plot 必须回到真实数据和代码复核。
9. 再让后续 agent 基于 `agent_context.md` 进入 `baseline`、`idea` 或 `experiment`。

如果你只是阅读这个仓库，重点先看：

- `README.md`
- `INSTALL.md`
- `SKILL.md`
- `references/internal-routing.md`
- `references/`
- `docs/group-report.md`
- `docs/mineru-demo.md`
- `docs/parser-backend-comparison.md`

样例任务产物可以单独放在具体研究仓库中，这个仓库本身主要保存 skill 定义与设计资料。

## 9. 借鉴的项目与思路

这个 skill 不是从零开始发明的，主要借鉴了四类来源。

### 8.1 `paper-search` skill bundle

直接借鉴来源：

- `paper-search` 风格的多轮文献发现 bundle

借鉴点：

- 多轮检索而不是一次性搜索
- query 修正和 stopping rule
- shortlist 导向的文献发现流程
- human-facing `README` 与 AI-facing `SKILL.md` 分层

可以把 `evidence-guided-agent-briefing` 理解为在 `paper-search` 之上继续往前走了一步：它不只负责“找出好论文”，还负责把文献结论沉淀成可审阅、可编译、可供后续 agent 执行的 durable context。

### 8.2 DeepScientist 的 skill / prompt 架构

参考资料：

- DeepScientist 的 prompt / skill / MCP 架构文档

借鉴点：

- skill 作为阶段性执行纪律，而不是普通说明文档
- artifact-first、durable-output-first 的工作方式
- 人类可读文档与 agent 可执行上下文分层

这也是为什么这个 skill 不满足于给一段聊天总结，而是要求落文件、保留 review bridge、为后续 stage 提供可追踪输入。

### 8.3 研究工作流本身

这个 skill 借鉴的不是某一个单独仓库，而是一种更接近 researcher 的 early-stage literature workflow：

- 先建立任务地图，再看单篇论文
- 不只搜支持性工作，也搜限制、失败和矛盾结果
- 用 citation chasing 补齐锚点论文周围的缺口
- 最终目标是支持实验决策，而不是堆 bibliography

换句话说，这个 skill 想模仿的是“一个谨慎研究者做 related work bootstrap 的方式”，而不是“一个通用搜索机器人返回结果列表的方式”。

### 8.4 STORM topic exploration 层

STORM 给这个 skill 补的是 topic-level knowledge curation：在正式 scholar-style 检索前，先生成多视角问题、source seeds 和 outline draft。

这里采用轻量 STORM-inspired 契约，而不是直接把完整 STORM runner 作为必需依赖：

- 先用 `storm/topic_framing.md` 明确术语、邻近领域和排除边界。
- 用 `storm/perspectives.md` 收集 benchmark、baseline、method、application、failure、recency 等视角。
- 用 `storm/question_bank.md` 把视角转成可执行 search questions。
- 用 `storm/source_seeds.md` 保存未验证来源和术语种子。
- 用 `storm/outline_draft.md` 辅助生成 `paper_map.md` 和 brief 结构。
- 用 `scripts/compile_storm_to_search_plan.py` 把 STORM artifacts 编译成 `search_plan.md`、`search_log.md` 和 `paper_map.md`。
- 审查 query 后，用 `scripts/run_search_plan.py` 将 plan 执行成 `retrieval/` 下的 untriaged candidates。
- `storm/storm_report_draft.md` 只作为 human orientation，不直接进入 `agent_context.md`。

STORM 层的边界很清楚：它负责发现问题和组织视角，不负责最终证据判断。所有影响 baseline / benchmark / method 的主张，都必须回到 retained papers、`paper_notes/` 和原始文档核验。

### 8.6 PaperVizAgent 人类文档图表层

PaperVizAgent 给这个 skill 补的是“从已审阅文献简报到人类可读图表候选”的桥接层。这里不把它当作证据来源，而是把它当作候选图生成器：

- `literature_review_brief.md` 仅用于旧项目兼容；`paper_notes/` 仍然是证据来源。完整兼容说明见 `references/legacy-compatibility-map.md`。
- `human_figures/figure_intents.md` 描述要给人看的图表意图。
- `human_figures/papervizagent_handoff.md` 把任务目标、上下文、caption 草稿、证据锚点和禁止事项整理成 PaperVizAgent 输入。
- PaperVizAgent 外部生成的候选图放入 `human_figures/candidates/<figure_id>/`。
- 通过 `human_figures/figure_review_checklist.md` 审查后，才能进入 `human_figures/final/<figure_id>/`。

对于 diagram，可以用它生成方法图、证据地图、baseline taxonomy 或 failure-mode schematic。对于 plot，必须要求真实数据路径和绘图代码路径；不能把纯图像生成的数值图当作最终证据。

### 8.7 GeAR 多跳检索增强层

GeAR 给这个 skill 补的是跨论文 multi-hop retrieval 和验证规划能力。这里采用 GeAR-style 的轻量集成：先把 retained papers、benchmark、method、limitation 和 open questions 组织成图种子和 hop questions，再生成可执行的 `search_plan.gear.md` 供下一轮检索使用。

边界同样很清楚：

- `multi_hop/graph_seed_triples.md` 里的边只是检索假设，不是事实。
- `multi_hop/hop_questions.md` 用来驱动补充检索。
- `multi_hop/verification_matrix.md` 记录每个 hop 是否被 paper-level evidence 支持、反驳或仍不足。
- 只有经过正常 `retain|watchlist|reject` triage 和 source verification 的证据，才能进入 `reviewed_memo_v2.md`、`agent_brief.md` 和 `agent_context.md`。

这使得 workflow 变成：STORM 扩展视角，普通检索建立候选，GeAR-style 多跳检索补齐跨论文证据链，最后再写 brief 和 agent context。

### 8.8 Beaver / Zotero 本地文献库层

Beaver 给这个 skill 补的是用户 curated Zotero library 的优先检索能力。这里采用 handoff-first 设计，不强依赖 Beaver 后端或 MCP 一定可用：

- `zotero_library/beaver_query_plan.md` 把 search plan、brief、GeAR hops 转成 Beaver 可执行查询。
- `zotero_library/beaver_mcp_handoff.md` 给 Beaver MCP 或其他 MCP 客户端使用。
- `zotero_library/beaver_results.md` 用来粘贴带页码、passage、item key 和 support/contradiction 状态的结果。
- `zotero_library/zotero_source_manifest.md` 记录 Zotero sources 的 triage 状态。

Beaver 结果只作为 retrieval aid。只有经过 retained-paper triage、source document 检查或 MinerU/Docling 解析核验后，才能进入 `shortlist.md`、`paper_notes/`、`reviewed_memo_v2.md`、`agent_brief.md` 或 `agent_context.md`。

### 8.9 公共学术 MCP source adapter 层

Paper-Search MCP、ArXiv MCP Server 和 Academic-MCP 给这个 skill 补的是公共学术 API、arXiv 深检索和 PDF 下载能力。这里采用 source-adapter 设计：

- `mcp_sources/mcp_registry.md` 记录各 MCP 的能力和可用状态。
- `mcp_sources/mcp_source_plan.md` 把 search rounds 和 GeAR hops 路由到合适 MCP。
- `mcp_sources/mcp_query_handoff.md` 给 MCP 客户端执行。
- `mcp_sources/mcp_results.md` 捕获未 triage 的候选结果。
- `mcp_sources/mcp_download_manifest.md` 记录 PDF/source 下载 provenance，并衔接 `source_docs/` 和 MinerU/Docling。

MCP 结果不能直接进入 `agent_context.md`。下载论文和全文读取结果都要当作 untrusted input，只能作为数据解析和证据核验材料。

### 8.10 DeepScientist quest 接入层

DeepScientist 接入层负责把 evidence-guided-agent-briefing 的结果变成 quest 可消费的 durable handoff，而不是改变 quest 路由本身：

- `deepscientist/ds_handoff.md` 给人和 agent 快速理解文献状态。
- `deepscientist/ds_artifact_record.json` 是 compact pointer artifact，指向 brief、agent context、paper notes、verification matrix 等真实文件。
- `deepscientist/ds_evidence_ledger_patch.json` 只是 paper evidence ledger 的 proposal，不能自动合并。
- `--quest-root <quest_root> --register` 会在 quest 的 `artifacts/evidence_guided_agent_briefing/` 和 `handoffs/` 下注册摘要，同时更新 `artifacts/_index.jsonl`。

该层不会修改 `.ds/runtime_state.json`、`.ds/research_state.json` 或 active route。后续由 `scout`、`baseline`、`idea`、`experiment`、`write`、`review` 等 DeepScientist skill 按 handoff 推荐继续。

### 8.5 文档解析层：MinerU + Docling

文档解析层是这个 skill 的显式集成组件，而不是可选的临时外部工具。它负责把本地全文材料转换成可被 agent 稳定读取、引用和检查的结构化文本层。

当前设计包含两个后端：

- `MinerU`：默认 scientific-paper parser，优先处理科研 PDF、公式、表格、多栏版面和扫描页。
- `Docling`：宽格式 parser 和 fallback parser，优先处理 HTML、LaTeX、CSV、XML、普通 Office 文档、音视频转写，以及需要统一结构化 `DoclingDocument` / JSON 的场景。

#### 8.5.1 集成定位

- MinerU 和 Docling 都只负责 document parsing，不负责 literature search、paper triage 或证据判断。
- 文档解析层位于 shortlist / retained paper 之后、`paper_notes/` 之前。
- 解析输出是阅读加速层，不是 ground truth；关键结论仍要回到原始 PDF 或 Office 文档核验。
- 重要 retained paper 可以用 `both` 同时跑两个 parser，脚本会自动生成 `parser_comparison.md` 作为解析质量交叉检查。

#### 8.5.2 自动触发规则

当 retained paper 有本地全文文件时，agent 应默认先走文档解析层，除非用户明确要求跳过解析。`auto` 路由默认：PDF / 图片优先 MinerU，HTML / LaTeX / CSV / XML / 音视频和多数宽格式优先 Docling，主 parser 失败时尝试 fallback。典型输入包括：

- `PDF`
- 图片或扫描页
- `DOCX`
- `PPTX`
- `XLSX`
- `HTML` / `Markdown` / `LaTeX`
- `CSV` / `XML` / `JATS` / `XBRL`
- 音频、视频或字幕文件
- 附录或补充材料

#### 8.5.3 运行契约

集成通过仓库内脚本完成，而不是让 agent 每次手写解析命令：

- `scripts/run_mineru_parse.sh`：只做 MinerU 解析，把一个输入文档转成 MinerU 输出目录。
- `scripts/run_docling_parse.sh`：只做 Docling 解析，默认导出 Markdown 和 JSON。
- `scripts/parse_retained_doc.sh`：统一入口，支持 `auto|mineru|docling|both`。
- `scripts/bootstrap_retained_paper.sh`：一键完成 task 初始化、源文件归档、解析和 `paper_notes` 初稿生成。
- MinerU 默认运行参数是 `pipeline` backend、`auto` method、`MINERU_MODEL_SOURCE=modelscope`。
- Docling 默认运行参数是 `standard` pipeline、`md,json` 输出、`accurate` table mode。
- wrapper 会自动寻找 `MINERU_BIN` / `DOCLING_BIN`、PATH 上的 CLI、仓库内 `.venv-mineru` / `.venv-docling`。

#### 8.5.4 Artifact 契约

文档解析层会显式引入这些 artifact：

- `source_docs/`：保存本地原始全文材料，作为可核验来源。
- `parsed_docs/<paper_id>/mineru/`：保存 MinerU 生成的 Markdown、JSON、版面 PDF、图片等解析输出。
- `parsed_docs/<paper_id>/docling/`：保存 Docling 生成的 Markdown、JSON、HTML 或其他结构化导出。
- `parsed_docs/<paper_id>/parser_manifest.json`：记录输入路径、请求 parser、实际 parser 输出、primary text、版本信息和 comparison 路径。
- `parsed_docs/<paper_id>/parser_comparison.md`：当两个 parser 输出同时存在时，记录轻量统计和 heading preview。

`paper_notes/<paper_id>.md` 应引用解析目录和 primary parsed text，但不能把解析文本当成已验证事实。

#### 8.5.5 设计后的三层架构

因此，这个 skill 的完整形态是：

- 检索层：找论文、修 query、收敛 shortlist。
- 解析层：用 MinerU / Docling 处理本地全文材料，生成 `source_docs/` 和 `parsed_docs/`。
- 知识层：基于原文核验后的证据写 `paper_notes`、`literature_review_brief`、`agent_context`。

## 10. 相比早期草稿的演进

这个目录里的草稿版 `SKILL.md` 已经体现了早期方向，但当前已安装版本又往前走了一步。

当前运行时安装时，通常会被放到类似下面的位置：

- `.codex/skills/evidence-guided-agent-briefing/`

相比这里的早期草稿，后续版本主要增强了：

- 从“多轮 paper search”升级为“scholar-style evidence-guided agent briefing”
- 新增了 `paper_map.md`、`literature_review_brief.md`、`human_review_decisions.md`、`agent_context.md`
- 增强了 contradiction search、recency sweep、citation chasing 的要求
- 显式集成 MinerU 和 Docling 作为 retained paper 的本地全文解析层
- 明确了 human-review-first、compile-to-agent-second 的桥接设计

## 11. 当前价值

这个 skill 的价值主要在于：

- 把“搜论文”变成“为实验决策准备文献上下文”
- 让人类判断能稳定进入 agent 工作流
- 让后续 baseline / experiment 阶段不必重新从零理解文献
- 让文献工作从一次性对话输出变成可复用资产

## 12. 后续可扩展方向

如果继续演进，这个 skill 还可以补三类能力：

- 接入真实检索脚本或 API，把 search plan 和 search log 自动化
- 接入前端 review 界面，降低人工修改 `literature_review_brief.md` 的成本
- 在前端展示 `source_docs/`、`parsed_docs/` 和 `paper_notes/` 之间的 parser 证据链
- 用多个真实任务评估 `agent_context.md` 对后续 baseline / experiment 的收益

## 13. 仓库结构

当前仓库建议按下面的方式理解：

- `SKILL.md`
  - 提供给 agent 的核心执行规则
- `agents/openai.yaml`
  - 给运行时或前端展示的 skill 元信息
- `references/internal-routing.md`
- `references/`
  - workflow、template、schema、frontend integration 等辅助文档
- `references/mineru-integration.md`
  - MinerU 作为科研 PDF 解析层的接入说明
- `references/docling-integration.md`
  - Docling 作为宽格式解析和 fallback 后端的接入说明
- `references/storm-integration.md`
  - STORM-inspired topic exploration 的 artifact 和证据边界说明
- `scripts/init_task_bootstrap.sh`
  - 初始化标准 task artifact 目录与基础模板
- `scripts/compile_storm_to_search_plan.py`
  - 将 `storm/` 产物编译为初始 search plan、search log 和 paper map
- `scripts/run_search_plan.py`
  - 执行审查后的 `search_plan.md`，调用 OpenAlex / Crossref / arXiv / Semantic Scholar / GitHub 并写出 `retrieval/` candidates 与质量报告
- `scripts/draft_evidence_cards_from_retrieval.py`
  - 从可用 retrieval candidates 和非论文来源生成 `review_status: draft_unreviewed` 的 evidence-card 草稿
- `scripts/run_default_briefing_pipeline.py`
  - 串起项目理解、STORM-style 问题生成、检索、query 修复、非论文收集和 evidence-card 草稿生成
- `scripts/bootstrap_retained_paper.sh`
  - 一键串起 task 初始化、文档解析和 note draft 生成
- `scripts/generate_paper_note_draft.sh`
  - 基于 parsed docs 生成 `paper_notes` 初稿骨架
- `scripts/run_mineru_parse.sh`
  - 统一调用 MinerU CLI 的最小 wrapper
- `scripts/run_docling_parse.sh`
  - 统一调用 Docling CLI 的最小 wrapper
- `scripts/parse_retained_doc.sh`
  - 在 `auto|mineru|docling|both` 之间路由的统一解析入口
- `scripts/compare_parser_outputs.sh`
  - 对 MinerU / Docling 输出做轻量统计和标题预览；`both` 模式会自动生成 `parser_comparison.md`
- `scripts/write_parser_manifest.py`
  - 写出机器可读的 `parser_manifest.json`，供前端和后续 agent 消费
- `INSTALL.md`
  - MinerU 安装与烟雾测试说明
- `docs/mineru-demo.md`
- `docs/parser-backend-comparison.md`
  - 从 PDF 到 `paper_notes/` 的最小演示链路
- `docs/group-report.md`
  - 面向人类讨论的简洁说明材料

## 前端状态投影

`evidence-guided-agent-briefing` 现在会生成前端可直接消费的状态文件：

- quest 级入口：`frontend/literature_index.json`
- artifact 镜像：`artifacts/literature_frontend_index.json`
- task 级详情：`frontend/literature_ui_state.json`

它汇总搜索、人工 review、agent context、DeepScientist handoff、MCP/GeAR/Beaver/PaperVizAgent 分支产物，并给出可用 UI action。真实前端只需要读这个 JSON，再打开对应 Markdown 文件即可。

手动刷新单个 task：

```bash
scripts/generate_frontend_state.py <task_root> --quest-root <quest_root> --overwrite
```

手动刷新整个 quest 索引：

```bash
scripts/generate_frontend_index.py <quest_root> --refresh --overwrite
```

`start_deepscientist_literature_quest.py` 和 `export_deepscientist_bundle.py` 会自动刷新 task 状态和 quest 索引。

本地静态预览：

```bash
scripts/render_frontend_preview.py <quest_root> --refresh --overwrite
```

前端 action runner：

```bash
scripts/run_frontend_action.py <quest_root> <task_slug> <action_id> --overwrite
```

例如：

```bash
scripts/run_frontend_action.py <quest_root> <task_slug> open_review_brief --stdout
```

编译 agent context：

```bash
scripts/run_frontend_action.py <quest_root> <task_slug> compile_agent_context --overwrite
```

如果 `literature_status.md` 里的 `Review status` 还不是 `reviewed`，或者 brief/decisions 里仍有 `<pending>` 这类占位符，生成的 `agent_context.md` 会标记为 `blocked_until_reviewed`，前端可以显示但不应路由到下游阶段。

生成下游路由请求：

```bash
scripts/run_frontend_action.py <quest_root> <task_slug> route_downstream --overwrite
```

该动作只生成 `deepscientist/ds_route_request.json`、quest handoff 和 artifact 记录，不会直接修改 `.ds/runtime_state.json`。

统一前端 API：

```bash
scripts/literature_frontend_api.py list <quest_root> --refresh
scripts/literature_frontend_api.py get <quest_root> <task_slug>
scripts/literature_frontend_api.py action <quest_root> <task_slug> <action_id> --overwrite
scripts/literature_frontend_api.py preview <quest_root> --overwrite
```

真实前端建议优先接 `literature_frontend_api.py`，不要直接拼各个内部脚本命令。

TypeScript 前端接入包：

- `frontend_client/index.ts`
- `frontend_client/types.ts`
- `frontend_client/literatureApiClient.ts`
- `frontend_client/useLiteratureWorkspace.ts`
- `frontend_client/LiteratureDashboard.example.tsx`
- `frontend_client/LiteratureTaskWorkspace.example.tsx`

真实前端可以复制该目录作为接入起点。

HTTP bridge 参考实现：

- `frontend_bridge/literature_http_bridge.py`
- `frontend_bridge/setup_bridge_venv.sh`
- `frontend_bridge/requirements.txt`
- `frontend_bridge/README.md`

启动示例：

```bash
frontend_bridge/setup_bridge_venv.sh
export LITERATURE_BRIDGE_ALLOWED_ROOTS=/path/to/quests
frontend_bridge/start_literature_bridge.sh
```

一键启动/停止和 HTTP smoke：

```bash
frontend_bridge/start_literature_bridge.sh
frontend_bridge/smoke_http_bridge.sh
frontend_bridge/stop_literature_bridge.sh
```

## 消融实验：验证 skill 是否有效

可以用同一个任务做 A/B 对照：

- `no_literature`：DeepScientist 正常流程，不看 evidence-guided-agent-briefing 产物
- `with_literature`：先跑 evidence-guided-agent-briefing，再编译 `agent_context.md` 并路由下游

创建脚手架：

```bash
scripts/create_literature_ablation.py <ablation_root> \
  --objective "<同一个任务目标>" \
  --decision "<同一个决策目标>" \
  --constraints "<共享约束>" \
  --budget "<共享预算>" \
  --profile auto \
  --start-treatment
```

填写每个 case 的 `evaluation/metrics.json` 后，汇总多个任务：

```bash
scripts/aggregate_literature_ablation.py <case_root_1> <case_root_2> <case_root_3> \
  --output-dir <summary_dir> \
  --overwrite
```

也可以从父目录批量扫描：

```bash
scripts/aggregate_literature_ablation.py <ablation_parent_dir> \
  --glob "*" \
  --output-dir <summary_dir> \
  --overwrite
```

详细协议见 `references/ablation-protocol.md`；多任务指标设计见 `references/ablation-metrics.md`。

## License and Citation

This project is released under the Apache-2.0 license. See [LICENSE](./LICENSE).

If you use EGAB in research, cite the repository metadata in [CITATION.cff](./CITATION.cff).
