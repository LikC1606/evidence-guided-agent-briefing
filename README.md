# EGAB：历史探索与实验工具

**研究索引更新：2026-10-17。FIRE／历史经验方向正在审查经验的证据质量，尚未验证 EGAB 在该方向的准确率提升。**
已有工作包含多轮先验材料、证据使用与 agent 任务探索；这些记录尚不足以建立通用的 agent 改进结论。
本仓库保留实现、研究报告和部分可回查证据；各方向结论以对应实验的对照和证据边界为准。

## 项目入口

- [研究状态与历史索引](docs/RESEARCH_STATUS.md)：当前状态、历史方向和清理边界。
- [FIRE 候选经验审计](docs/fire-action-knowledge-audit-20261016.md)：6 条既有轨迹、17 条经验的逐条判断。
- [历史经验研究设计](docs/egab-action-knowledge-research-20261016.md)：文献依据、实现范围和验证门槛。
- [操作经验组件](docs/operation-memory.md)：来源绑定、条件选择与交付记录；提供无模型的合成演示，尚无性能提升结论。
- [操作经验比较](docs/operation-study.md)：冻结同一经验的五臂比较、外部宿主接入及成本/正确性报告；目前仍无任务收益证据。
- [AppWorld 五臂结果](docs/appworld-study-20261016.md)：两场景 10 次真实运行全部通过；已确认经验交付，尚未观察到相对强提醒的明确额外收益。
- [AppWorld 相同前缀结果](docs/appworld-prefix-study-20261016.md)：固定消息、环境状态与剩余预算后，10 条续跑全部通过；经验仍未带来相对无记忆的新增正确完成或调用/API 节省。
- [AppWorld 新候选筛选](docs/appworld-candidate-screen-20261016.md)：覆盖 30 个公开 train 场景，两个源场景观察到分页中删除会遗漏。
- [候选的自然基线结果](docs/appworld-candidate-baselines-20261016.md)：四个预选变体全部通过；自然模型已正确先收集后修改，按预先门槛停止该分页候选的收益比较，保留批量状态读取的另一个效率假设。
- [批量状态读取诊断](docs/appworld-bulk-state-20261017.md)：零模型验证状态/目标等价；AND 子操作总 API 相比按需逐对象从 50 降至 22，响应增加 8,500 字节，尚未验证模型或经验收益。
- [批量候选的目标基线](docs/appworld-bulk-target-baselines-20261017.md)：两题完整无记忆运行均通过；一题自然已使用批量，另一题的同状态读取 API 从 22 降至 10、返回增加 1,516 字节，仅保留条件性效率机会。
- [四臂内容协议与预检](docs/appworld-content-protocol-20261017.md)：冻结无记忆、通用提醒、同信息文档策略与来源经验；八组合原生离线预检通过。
- [四臂内容正式结果](docs/appworld-content-study-20261017.md)：八条真实续跑与独立评分全部通过；第一题四臂均未采用建议的批量查询，第二题四臂均已采用。来源经验合计调用/API 与无记忆相同、tokens 多 154，尚无经验独有收益。
- [新机制的四条自然基线](docs/appworld-next-candidate-screen-20261017.md)：歌曲极值、转账聚合与最新请求退款均通过；22 次模型调用、82 次 API、260,641 tokens，保留一次已恢复的沙箱错误。未发现预选机制缺口，按既定条件结束本批比较。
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
