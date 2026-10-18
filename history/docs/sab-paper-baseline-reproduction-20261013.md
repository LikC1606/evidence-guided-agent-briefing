# ScienceAgentBench 原论文 Self-Debug baseline 复现

先复现论文 baseline，暂停新增 EGAB 方法实验。当前作业为 `125337`，固定在 `nv-h100-022`，请求 12 个 CPU 核、64 GB 内存，GPU 为 0。目标是原版全部 102 题，有／无原始专家知识两组，每组每题三次独立运行，共 612 条轨迹；之后用原官方评分报告 best-of-three SR、VER。原版数据已完整下载并检查，controller 依赖安装及原模块导入检查、eval 的 pip-tools 安装均已通过，当前正在复制各独立 eval 环境，还没有 baseline 成绩。

已取回论文时期的源码快照 `c576a6b90cfb30dd3e08f4217db3078c656d6537`。其中 `agent.py`、`run_infer.py`、`run_eval.py` 与当前官方源码逐字节相同。推理调用原作者的 `run_infer.main()`、`format_task_dict()` 和 `ScienceAgent` 方法，保留动态安装、执行错误反馈、代码不变提前停止、最多十次修复及正确保存输出即停止的规则。

| 项目 | 本次设置 |
|---|---|
| 模型 | 已配置 47 服务的 `deepseek`，替换论文模型 |
| 输入 | 原始 validation CSV 的 102 题、原始专家知识、原始目录树与预览 |
| 数据和评测附件 | 原论文链接对应的 `benchmark.zip`，没有改用 verified 附件 |
| 采样与预算 | temperature 0.2、top_p 0.95、每次 2,000 completion token、context cutoff 28,000 |
| 重复 | 每条件每题 3 次，按原作者的顺序处理全部题目 |
| self-debug 环境 | 干净 Python 3.10 conda 环境，初始只有 pip/setuptools/wheel 与 pip-tools |
| 动态安装 | 原版 pipreqs → pip-compile（含原 fallback）→ pip-sync，保持启用 |
| 附加先验 | 没有 API 摘录、角色卡、schema 补充或生成检查 |
| 对照选择 | 不按参考程序能否通过筛题，不排除之前困难或失败的任务 |

原 README 的下载地址把账号写为 `chen_8336_buckeyemail_osu_edu`，直接访问返回 404；更新为迁移后的 `chen_8336_osu_edu` 并保留原公开文件 token 后，取回 `benchmark.zip`。附件为 1,769,547,882 字节，ZIP 目录含 1,053 项。它与 verified 附件的实质文件差异包括 Pucci 测试数据、珊瑚／海绵和森林砍伐的 gold 结果与程序，另有字节码和系统文件差异。因此原版和 verified 不能混用来对照论文数值。原始 CSV 与 verified 另有九题题面不同；本次使用原始 CSV。

准备脚本下载完整原版附件和原作者 harness 指定版本的 Miniconda，创建原始 Python 3.10 controller 环境和干净 eval 环境。六个独立运行各保留自己的 eval 环境，在各自 102 题之间按原安装机制更新，避免不同条件和重复之间互相覆盖依赖。包版本列表会保存；作者动态安装没有固定科学依赖版本，本次不能声称恢复了未公开的 2024 历史依赖快照。

官方固定依赖 `litellm==1.52.8` 在 PyPI 上返回 404，因此从上游 `v1.52.8` 对应的固定提交 `89678ace00ba82ee855d2f7d23e3aeb500f79e12` 构建安装同版本，保留原 `requirements.txt`。源码压缩包 SHA-256、来源和安装后版本会保存，并检查原 `agent`、`run_infer` 能否导入。长工作区路径下 Conda 使用 `env python` 启动，准备和容器执行的 PATH 均优先使用 Miniconda 自身解释器。

原评分依赖间接要求 PyTorch，当前 pip 选择的发行版为 2.14.1。本次安装官方同发行版 `2.14.1+cpu` wheel，记录下载地址及 SHA-256，并检查没有 CUDA 后端，避免 CPU 复现环境下载整套 CUDA 库。该包在 controller 环境中，不会预装到候选的干净 eval 环境。

为遵守节点及工作区约束，subprocess 命令在容器中执行；原 `install()`、`step()` 和控制循环均直接调用。命令参数、退出码、完整 stdout/stderr 留存，容器自身日志与科学命令输出分别保存，避免将容器警告加入错误反馈。候选可经现有代理访问公共网络，只有任务数据和当前运行工作区可见，模型密钥、gold 和评分器不挂载给候选。容器系统预装包不属于命名的干净 conda eval 环境。

在任何目标模型生成前，作业用不调用模型的运行探针实际走一次原 `step()` 的安装与执行链路，验证 Python 3.10、未预装 NumPy、pipreqs／pip-compile／pip-sync 均执行，并独立检查模型服务连通。该探针不算 benchmark 题目或论文轨迹。

官方评分是生成之后必须完成的独立阶段。不能把输出存在、原生循环停止或 612 条生成完成当作 SR。论文 Claude Self-Debug 的 best-of-three SR 为无知识 32.4%、有知识 34.3%；换成 DeepSeek 后不预期复现相同数值，也不把差异称作 EGAB 收益。CodeBERTScore、服务实际美元价格和原可视化 judge 的兼容性仍须处理，不能在它们未完成时声称复现了 Table 3 的全部指标。native cost 为接口兼容使用零占位，不能报告为实际成本；实际服务 token 使用另行保存。

此前 verified 准备作业 `125260` 已在任何模型调用之前取消，下载片段和原协议单独保留，不进入 baseline 结果。

材料与状态：

- [当前冻结协议](../artifacts/sab-paper-reproduction-20261013/protocol.json)、[当前作业](../artifacts/sab-paper-reproduction-20261013/submission.json)。
- [原始标注与源码来源](../artifacts/sab-paper-reproduction-20261013/source-provenance.json)、[找回的原附件目录证明](../artifacts/sab-paper-reproduction-20261013/original-migrated-archive-probe.json)。
- [环境和数据准备脚本](../scripts/prepare_sab_paper_baseline.py)、[原生 baseline 调用入口](../scripts/run_sab_paper_baseline.py)、[022 作业脚本](../scripts/sab_paper_baseline_022.sbatch)。

进度在 `artifacts/sab-paper-reproduction-20261013/preparation-progress.json`、`runs/<condition>/<repeat>/progress.json` 和 `slurm-125337.log`。模型请求、响应、最终程序和原生命令记录在各运行的 `tasks/<id>/`；生成汇总单独标记 `scoring_complete=false`，直到官方评测真正完成。
