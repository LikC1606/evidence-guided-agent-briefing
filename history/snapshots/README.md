# EGAB：历史探索与实验工具

**研究索引更新：2026-10-18。历史经验方向正在审查经验的证据质量，尚未验证 EGAB 在该方向的准确率提升。**
已有工作包含多轮先验材料、证据使用与 agent 任务探索；这些记录尚不足以建立通用的 agent 改进结论。
本仓库保留实现、研究报告和部分可回查证据；各方向结论以对应实验的对照和证据边界为准。

## 项目入口

- [研究状态与历史索引](docs/RESEARCH_STATUS.md)：当前状态、历史方向和清理边界。
- [SWE MONAI 恢复](docs/swe-monai-recovery-20261018.md)：4642 的初始化、前后环境 smoke 和原生空提交通过；新增宿主 venv 与依赖预检，失败记录保留。855 的拉取门槛尚缺约 2.58 GB 可用空间，未启动；没有真实任务、模型或评分。
- [SWE 剩余镜像预检](docs/swe-remaining-initialization-20261018.md)：Pydantic 6283 的初始化、环境和空补丁通过；MONAI 4642 拉取达到 30 分钟上限，855 未启动。70 项合成检查与回执审计通过，批次执行未通过，daemon 传输完成状态未知。
- [SWE 显式原生初始化](docs/swe-native-initialization-20261018.md)：首个固定镜像恢复公共 base 后，环境 smoke 通过，原提交路径返回空补丁、最终 Git 干净；62 项合成检查及离线审计通过，容器和新镜像已清理，未运行真实任务或模型。
- [SWE 镜像初态诊断](docs/swe-image-state-diagnostics-20261018.md)：确认 origin 缺失及两个文件的真实内容漂移；默认 mini 不重置且可能把初态改动带入补丁。53 项 Git 测试与 15 项恢复测试通过，一次只读容器已清理，未运行真实来源或模型。
- [SWE 原生合成预检](docs/swe-native-preflight-20261018.md)：23 项 actor/SDK 测试与六个原生 grader 合成容器完成验证；首个固定镜像 HEAD 正确，但工作区/origin 检查未通过，按合同停止，未运行真实来源或模型。
- [SWE 公共资源核验](docs/swe-public-resources-20261018.md)：取得固定 revision 的 2,438 条四列公共投影，按原规则选出 Pydantic/MONAI 四条来源，核到四个镜像 digest 和作者锁定 grader，完成预测 JSONL 合成适配；尚未执行 SWE 任务或评分，仍待原生预检。
- [SWE 经验来源准备](docs/swe-source-preparation-20261017.md)：转向代码排障中的条件诊断知识；实现公共字段白名单、保守分组和固定四来源选择，合成样例不是真实来源。数据、镜像、独立 grader 与当前 provider 适配尚未就绪，未运行新模型或任务。
- [OS 48 单次技术重建](docs/os48-technical-rebuild-20261017.md)：当前引擎 17 类原生预检和 127 项控制器模拟测试通过；48 从新初态完整无记忆完成，评分 correct，3 次请求、15,851 tokens。属于重复来源，旧 unknown 不改写，未形成第二个同类缺口或经验收益。
- [OS 响应流诊断](docs/os-provider-stream-diagnostics-20261017.md)：修正错误事件后继续读流和终态关闭异常漏记用量两个边界；156 项离线测试和 74 项探针模拟测试通过，旧六批证据不变。单次真实合成响应完整结束，但少了固定输出要求的句号，探针判失败且未补发；消耗 4,233 tokens，未恢复旧任务或测量经验收益。
- [OS 第二来源审计与中断](docs/os-independent-source-audit-20261017.md)：350 条公开指令盲审后固定四题，三条 correct、一条因上游流中断未评分；9 次请求、已知新增 40,551 tokens，完整成本未知。71 项测试通过，尚无第二个同类缺口来源。
- [OS 294 来源侧模型恢复](docs/os-source-recovery-20261017.md)：原动作重放仍失败；仅给固定失败反馈后，模型自行修复并通过评分。新增 2 次请求、10,479 tokens；105 项测试及两项独立预检通过，尚未测经验迁移收益。
- [OS 294 格式配对诊断](docs/os-294-format-diagnostics-20261017.md)：修正缺目录验证器后，同初态多行报告 `incorrect`、总数单行 `correct`；146 项测试与两类初态预检通过。仅支持新配对中的表示干预，未测模型恢复或经验收益。
- [上一批 OS 公开诊断与停批](docs/os-public-diagnostics-20261017.md)：203 公开条件成立但评分差异未解释；294 因验证器过严在原动作前停批，该批格式对照未测。保留停止记录及 114 项离线修正测试原件。
- [OS 修复后固定来源发现](docs/os-source-discovery-v2-20261017.md)：八题完成原生评分，6 条 correct、2 条 incorrect；新增 17 次请求、87,325 tokens。公开轨迹尚未建立重复缺口及恢复，保留失败诊断线索。
- [OS 来源执行与预算故障](docs/os-source-discovery-20261017.md)：已接通隔离执行与评分；首条真实响应因 framing 预留不足停止，1 次请求、5,149 tokens，零动作／评分，余七条未启动。v2 修复通过 15 类合成核验，尚无任务表现或经验收益结果。
- [OS 固定来源准备](docs/experience-next-direction-20261017.md)：数据、八条固定来源、保留边界与首次原生合成预检；执行接口见 [OS 单任务说明](docs/os-interaction-episode.md)。
- [AppWorld 既有轨迹回查](docs/appworld-existing-trajectory-audit-20261017.md)：固定 41 条尝试、12 个任务／9 个场景，仅发现一次自行恢复的显式执行错误。未建立重复自然缺口证据，暂停当前人工内容筛选；经验的一般效用仍待验证。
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
