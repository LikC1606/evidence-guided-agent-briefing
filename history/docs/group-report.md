# Evidence-Guided Agent Briefing Skill 组会摘要

## 1. 目标

`evidence-guided-agent-briefing` 是一个面向 DeepScientist 的文献启动模块，目标不是摘要论文，而是为后续 `baseline` 和 `experiment` 提供可执行的文献上下文。

它主要解决四件事：

- 做比普通关键词搜索更深的任务级文献检索
- 用 STORM-inspired 多视角问题策展改善早期 topic framing，并编译为初始 search plan
- 对本地全文材料显式调用 MinerU / Docling，生成可深读的结构化解析层
- 先生成给人看的文献简报
- 再把人工审阅结果编译成给 agent 用的上下文

## 2. 核心机制

这个 skill 的流程很简单：

1. 围绕任务做 scholar-style 检索  
覆盖 task match、benchmark、baseline、method、recent papers、limitations / contradictions。

2. 解析 retained paper 的本地全文  
如果有 PDF、附录、Office、HTML、LaTeX、CSV、XML 或音视频材料，使用 MinerU / Docling 生成 `source_docs/` 和 `parsed_docs/`，再据此写 `paper_notes/`。

3. 生成人类文档  
输出 `literature_review_brief.md`，让研究者可以修改路线、优先级和风险判断。

4. 编译 agent 文档  
根据人工修改后的 brief 和 `human_review_decisions.md`，生成 `agent_context.md`。

## 3. 关键产物

- `source_docs/`：保存本地原始全文材料
- `parsed_docs/`：保存 MinerU / Docling Markdown / JSON / layout 输出
- `paper_notes/`：基于解析结果和原文核验后的单篇论文笔记
- `literature_review_brief.md`：给人看
- `human_review_decisions.md`：记录人工判断
- `agent_context.md`：给 agent 用
- `literature_status.md`：给前端推断当前状态

## 4. SVDA 案例

在 `ctge5/SVDA` 上，这个 skill 最终收敛到四个关键文献簇：

- `FULCRA / Schwartz value-space supervision`
- `19-value sentence-level detection`
- `ValueEval benchmark transfer`
- `value-conditioned generation / steering`

人工审阅后，agent 文档进一步明确为：

- Track 1 先做单标签 dominant-value baseline
- Track 2 先做 prompt / SFT，再做 reranking
- `ConVA` 放到第二波
- 增加一次 cross-lingual / 中文迁移 sanity check

样例产物建议在具体任务仓库中保存，典型包括：

- `literature_review_brief.md`
- `agent_context.md`
- `literature_status.md`

## 5. 价值

这个 skill 的价值在于：

- 把“搜论文”变成“支持实验决策的文献准备”
- 支持人类判断进入 agent 工作流
- 给后续阶段提供结构化、可执行的上下文
- 能兼容 DeepScientist 当前的 artifact-first 架构

## 6. 当前状态

目前已经完成：

- skill 规范
- artifact schema
- MinerU / Docling 解析层接入和真实 PDF smoke test
- 前端集成设计
- `SVDA` 样例闭环

还没有完成：

- DeepScientist 前端代码接入
- parser artifact 在前端中的证据链展示
- 系统化效果评测

## 7. 下一步

- 接入 DeepScientist 前端，打通 parser parsed docs、Review 和 Compile 流程
- 用多个真实任务验证 `agent_context.md` 是否能稳定提升后续 baseline / experiment 效果
