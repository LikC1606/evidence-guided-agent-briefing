# MemUAQ 发布版 baseline 复现

按用户要求，回到作者发布版的 baseline 流程，除模型及接入配置外沿用原设置。此次运行独立于此前的开发、时间诊断和自检实验，尚未完成全量运行，不能报告完整 baseline 分数。

| 项目 | 本轮设置 |
|---|---|
| 发布版本 | `16521ff8e00e3980417de4346dd76ab27a13194c`；启动前上游 tracked 文件无修改 |
| Baseline | No-memory、Human Hint、AWM |
| 数据 | 上游原始 KUQ、UAQFact JSON，保留顺序、标签和重复条目 |
| AWM 构建 | 各自原始 200 条训练记录，分别在线构建两份记忆库 |
| 测试 | 每数据集、每 baseline 原始 400 条；合计 2,400 个测试 episode |
| Agent | 原 WikiReactAgent，原提示、Search/Lookup/Finish、10 步与原强制终答 |
| 记忆 | 原训练成功判断、原工作流提取、原检索实现、top-2；不使用开发阶段的 24 条训练记忆 |
| 评测 | 原 `judge_row`、Acc、AR、`JS = 0.7 × Acc + 0.3 × AR`；保留原标签与评分行为 |
| Agent 模型 | `deepseek`，原模型配置的 temperature=0、max_tokens=4096 |
| Judge 模型 | `deepseek`，原裁判配置的 temperature=0、max_tokens=1024 |
| Embedding 模型 | 本地 `Qwen3-Embedding-0.6B`，替代原 8B；维持作者 embedding 客户端与检索流程 |
| SDK 配置 | 原 timeout=120 秒、max_retries=5；保留原错误及回退行为 |
| 接入 | `http://47.114.62.223/v1`；Wikipedia 使用 `http://127.0.0.1:17897` 及研究 User-Agent |
| Run | 原 seed=1，独立输出目录 |

本轮 agent 和裁判均采用用户允许的 DeepSeek；不沿用此前 GLM 的复杂证据审计。裁判调用内容为作者的原始拒答/澄清评分提示。模型替换意味着此次是发布版 baseline 的流程复现，不保证数值等于论文中另一模型的结果。

六份配置由作者的 `main/{no_memory,human_hint,awm}.example.yaml` 派生，仅修改模型引用、所选数据集引用以及实验名称和输出位置。准备阶段核对解析后的 agent、environment、memory、evaluation 与原配置完全一致，确认原始训练/测试条数为 200/400。

实际执行直接调用上游 `runner.build_memory`、`runner.evaluate`、`runner.judge`。外层只记录请求、响应、逐题轨迹和进度，不改变模型消息、输出、记忆选择或评分，也不增加自检、重新标注或拒答过滤。上游最终产生原生 `trajectories.jsonl`、`judgments.jsonl`、`metrics.json`。全部运行后才能填入正式结果表。

四个独立进程并行处理任务；两份 AWM 先从各自训练集构建，两个无记忆评测同时开始，Human Hint 随空闲槽位启动。监督进程与 embedding 服务独立于交互会话运行。已开始但未完成的任务不会自动整组重跑，避免重复付费调用；失败请求和原生错误会保留。

- [冻结配置及输入、源码哈希](../artifacts/memuaq-extension-20261011/baseline-release-20261012/manifest.json)
- [六份配置](../artifacts/memuaq-extension-20261011/baseline-release-20261012/configs/)
- [运行目录及逐任务状态](../artifacts/memuaq-extension-20261011/baseline-release-20261012/jobs/)
- [原生流程启动与记录脚本](../scripts/run_memuaq_release_baselines.py)

每个任务目录的 `progress.json` 记录当前阶段和 agent 轨迹条数，`stages.json` 指向完成的原生阶段；`completed.json` 指向全量正式指标，`failed.json` 保留失败阶段与异常。训练记录完成成功判断与记忆更新后的条数另存于 `latest-memory-checkpoint.json` 的 `processed`；agent 轨迹已完成不代表这两个后续步骤也已完成。400 道测试完整结束并经过原裁判后，才将该任务记为完成。

Wikipedia 代理偶发 SSL EOF 导致两份 AWM 在训练第 18/15 条中断，已提交的保存点分别为 17/14 条、8/10 个记忆项。恢复使用独立的 [恢复脚本](../scripts/recover_memuaq_release_baselines.py) 和 [恢复清单](../artifacts/memuaq-extension-20261011/baseline-release-20261012/recovery/manifest.json)，保留原清单、失败输出和所有原任务目录。只为连接异常增加最多五次相同 GET 请求重试，每次新建连接，间隔为 1/2/4/8 秒；HTTP 状态、内容和模型协议错误仍沿用原处理。

AWM 恢复完整保存点（包括记忆 UUID、向量和元数据），通过原 `runner.build_memory` 顺序处理剩余训练记录，再与保存的前缀轨迹合并为原 200 条。原本仍在运行的四组测试完成后，原 `runner.evaluate` 按序号及完整题目身份复用已成功的轨迹，仅重做连接失败或缺失的题；不按答案正确与否重选。评分仍为原 `runner.judge`，已完成的相同题目、预测和标签的裁判结果也可复用。恢复并行最多四个进程；与旧任务交接时总计最多六个。原收集进程已停止，embedding 服务保留到恢复评分全部成功后再关闭。正式汇总同时覆盖原任务与恢复任务，不把旧失败日志当作最终完成结果。
