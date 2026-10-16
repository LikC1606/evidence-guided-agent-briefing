# AppWorld 运行与操作来源准备

2026-10-16。隔离 AppWorld 环境、真实工具执行与独立评分已跑通。两条手写训练任务轨迹均通过原生终态测试，并形成一条来源绑定的经验候选。随后完成原生 actor 适配，两条真实模型无记忆基线也通过独立评分，见[基线结果](appworld-baseline-20261016.md)。尚无经验对照或任务表现提升结论。

## 环境与来源

上游固定为 [ace-agent/ace-appworld](https://github.com/ace-agent/ace-appworld/tree/9f3e92155345a9159f3a8b25abc334eeca05b545)，AppWorld `0.1.4.dev0`、Python `3.11.16`。原始下载 checkout 保留不变；安装、补丁、数据和执行均使用独立运行副本。四份源码 bundle 的哈希与大小匹配固定 commit 的 LFS pointer；官方数据 `data-0.1.0.bundle` 下载后冻结哈希。原生安装通过，数据解包 14696 个文件，只读取 train 公共元数据：90 个任务、30 个场景。

最终 `uv pip check` 检查 127 个包兼容。关键固定依赖为 Pydantic `2.10.6`、Click `8.1.8`、Typer `0.12.5`、LiteLLM `1.65.0`、OpenAI `1.109.1` 和 HTTPX `0.27.2`；完整 freeze 位于外置产物。

运行副本有三处最小兼容修改：移除缺失模块导入、删除 base ReAct 未使用的 ground-truth API 读取、runner preflight 显式 `load_ground_truth=False` 并关闭任务。原生 prompt 未修改，仍有其公开示例。禁止网络、GT 文件访问和模型生成的检查验证了实际 registry 构造及初始化；不构成模型解题。AppWorld 全局默认仍会加载 ground truth，后续 actor 必须显式禁用。

## 已执行内容

本节两条程序只依据公开任务说明和执行时可见 API 文档交互编写。来源采集未调用 benchmark actor 模型接口，也未把 compiled solution 或评分细节提供给程序。它们是手写真实操作来源，不能计为模型 agent 成功案例；后续真实模型基线另行报告。

| train 任务 / 场景 | 任务操作 | execute 次数 | 原子 API 次数 | 独立终态测试 |
| --- | --- | ---: | ---: | --- |
| `82e2fac_1` / `82e2fac` | 本人播放列表中的歌曲点赞排名 | 5 | 70 | 2/2 通过 |
| `e7a10f8_1` / `e7a10f8` | 本人最长播放列表时长计算 | 6 | 40 | 2/2 通过 |

每条轨迹在 actor 关闭后由独立进程读取已保存数据库并调用原生 `evaluate_task`，完整测试计数均为 2。私有测试只供评分器使用，输出仅保留汇总，不反馈 actor 或经验库。另有只查文档的初始 probe，独立评分为 1/2、`success=false`，未混入操作来源。

`world.task_completed()` 只反映 supervisor 状态，不能代替上述评分。两个任务最终状态合格不支持完整场景 SGC、模型能力、迁移或经验收益结论。

## 经验候选与检查

保留一条两步工作流：当前 supervisor 身份与 Spotify 凭证认证，再用当前 token 枚举完整 playlist library。每个来源都完整支持这两步，参数来自本轮 API 返回，不复用历史邮箱、密码、token 或实体 ID。完成检查为观察到空页；达到有限上限仍未见空页时保持未完成。

既有 [operation-memory](operation-memory.md) 的 `build/audit` 已通过：2 个来源、1 条候选、bank hash 为 `57804361e6b96b4777842ffa437da06f1ee50c4cbaa8644cece6e3e651798546`。raw/workflow/rule 三种呈现保留同样的依赖和退出条件。raw 只绑定认证与枚举事件，没有绑定最终答案或后续计算；额外原生请求日志没有进入 bank。

该候选仍为 `review_status=unreviewed`、`semantic_verification=not_established`、`target_utility=unmeasured`。来源哈希通过不能证明解释正确或任务收益。两源只有一页非空结果后接空页，较长分页、空库与错误恢复未验证。真/假/未知条件、同来源场景排除和环境不匹配仅用合成宿主状态离线检查，未接入 AppWorld 的真实状态提取。

初始文档 probe 的 `elapsed_seconds` 受 freezegun 改写 `time.monotonic` 影响，无效并保留原件。后续改用 `clock_gettime(CLOCK_MONOTONIC)`；手工采集总时长包含停顿，不能作为模型时延指标。

## 产物与下一步

完整产物外置于研究资料目录下的 `appworld-readiness-20261016/`；下文以 `$APPWORLD_READINESS` 代指该目录：

- `readiness.json`、`report.zh.md`：机器可读摘要、关键哈希与详细说明。
- `downloads.json`、`requirements-frozen.txt`：下载来源与依赖版本。
- `native-no-oracle.patch`、`native-patch-provenance.json`、`native-no-oracle-check.json`：兼容补丁、文件哈希和初始化检查。
- `sources/`、`scoring/`：原始执行、宿主事件与独立评分汇总。
- `operation-drafts.json`、`operation-bank.json`、`operation-bank-audit.json`：经验草稿、绑定库与回查结果。
- `operation-{raw,workflow,rule}.txt`、`operation-offline-checks.json`：三种呈现和离线选择检查。
- `native-episodes-v1/`、`native-episodes-v2/`：原生工程检查、失败请求、冻结配置及两条真实无记忆基线。
- `native-baseline-summary.json`：后续基线的计数、成本、来源与结论边界。

大型数据、原始轨迹和依赖未纳入仓库；本页不是完整复现包。数据再分发条款未独立核验，先保留外置原件。FIRE 的 119 条保留记录未使用。

原生 episode、实际 usage 与小规模无记忆基线现已完成，使用方式见 [appworld-episode](appworld-episode.md)。下一步按场景隔离来源和目标，冻结并实现 AppWorld 五臂内容比较，包括真实状态条件提取与一致预算。当前 [operation-study](operation-study.md) 仍只执行 FIRE 协议，不能直接套用 AppWorld。
