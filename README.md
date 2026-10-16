# EGAB：历史探索与实验工具

**研究索引更新：2026-10-16。FIRE／历史经验方向正在审查经验的证据质量，尚未验证 EGAB 在该方向的准确率提升。**
已有工作包含多轮先验材料、证据使用与 agent 任务探索；这些记录尚不足以建立通用的 agent 改进结论。
本仓库保留实现、研究报告和部分可回查证据；各方向结论以对应实验的对照和证据边界为准。

## 项目入口

- [研究状态与历史索引](docs/RESEARCH_STATUS.md)：当前状态、历史方向和清理边界。
- [FIRE 候选经验审计](docs/fire-action-knowledge-audit-20261016.md)：6 条既有轨迹、17 条经验的逐条判断。
- [历史经验研究设计](docs/egab-action-knowledge-research-20261016.md)：文献依据、实现范围和验证门槛。
- [操作经验组件](docs/operation-memory.md)：来源绑定、条件选择与交付记录；提供无模型的合成演示，尚无性能提升结论。
- [操作经验比较](docs/operation-study.md)：冻结同一经验的五臂比较、外部宿主接入及成本/正确性报告；目前仍无任务收益证据。
- [AppWorld 五臂结果](docs/appworld-study-20261016.md)：两场景 10 次真实运行全部通过；已确认经验交付，尚未观察到相对强提醒的明确额外收益。
- [AppWorld 原生基线](docs/appworld-baseline-20261016.md)：此前两条真实无记忆基线与独立评分、实际成本记录。
- [论文历史目录](paper/README.md)：旧稿、分析与生成产物。
- [历史工具与路径清单](docs/repository-map.md)：定位已有实现。

既有设计稿、主张账本和实验计划均按历史材料阅读；其中的“当前主线”与“下一步”不再代表当前计划。

## 保留的工具

Python 包、`egab` CLI 和 [SKILL.md](SKILL.md) 保留既有接口。
它们可用于历史复现，工具完整性不等于研究效果得到验证。

```bash
python -m pip install -e .
egab doctor
egab self-test
```

操作说明见[历史 quickstart](docs/quickstart.md)、[CLI 参考](docs/cli-reference.md)和[历史协作交接](docs/collaborator-handoff.md)。
旧 route-policy 实验的 `NO_BRIEF`、`FREE_TEXT_BRIEF`、`VERIFIED_POLICY_BRIEF` 仅为历史 arm 名称。
既有工具的发布检查命令为 `make release-check`。

## 历史资料

轻量结果和本轮审计依赖的选定证据随仓库保存；其余 `artifacts/`、大型数组和下载数据保留在本地。
论文草稿、分析与图表保存在 `paper/`。
研究文档和实验脚本原位保留，以维持历史引用与复现路径。

早期实现入口包括[项目启动报告](docs/project-initiation-report.md)、[证据到策略编译器](docs/evidence-to-policy-compiler.md)和[T3 实验记录](docs/experiments/t3-gpt55-strict/README.md)。
清理前的长版项目与论文入口已保存至 [docs/archive/20261011-reset/](docs/archive/20261011-reset/)。

Licensed under Apache-2.0.
