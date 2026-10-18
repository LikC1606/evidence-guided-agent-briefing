# 下一环境选择与 OS 来源发现准备

2026-10-17。下一项最小研究选择 MemRL 所用的 LifelongAgentBench **OSInteraction**：
先用正常强模型发现自然操作缺口，再判断是否值得构建和比较经验。
本页记录准备阶段的数据核验、八条固定来源和原生合成容器预检；
该阶段正式 actor、可信初始化与评分隔离尚未完成，原准备合同保持 `ready_for_live=false`。
**后续已完成接入并启动一次正式尝试，结果见[OS 来源执行与预算故障](os-source-discovery-20261017.md)。**
该批首题因 framing 预留不足在动作前停止，1 次请求、5,149 tokens，余七条未启动；
v2 修复与合成验证独立保存，没有重跑、任务评分或经验收益结果。
[AppWorld 人工内容筛选暂停裁决](appworld-existing-trajectory-audit-20261017.md)继续有效。
随后[修复后的独立批次](os-source-discovery-v2-20261017.md)完成八题评分，6 条 correct、2 条 incorrect；
上述“没有重跑、任务评分”只描述首次停止批次与修复阶段，不代表后续状态。

## 选择依据

本轮核读已下载的一手论文与固定版本代码，比较多步行动、公开恢复、成功反馈和本地资源。
选择依据是当前可验证性，不是预先认定 OS 比其他环境更容易得到正结果。

| 候选 | 已核验事实 | 本轮决定 |
| --- | --- | --- |
| OSInteraction / MemRL | 500 条数据、本地 350/150 分割及原生 Bash 多步接口齐备；论文附录 H 给出配置编辑、幂等追加等 near-miss 案例 | 优先准备；作者选例不能替代当前模型的自然缺口 |
| ALFWorld / ExpeL、MemRL | 有正式环境成功信号；ExpeL 的 134 条清单不含游戏资产，两个已查 venv 缺依赖；MemRL 的 `mode=test` 仍进入训练循环 | 保留备选；不直接运行原训练入口作为冻结评估 |
| SWE / ReasoningBank | 确有 SWE-Bench 与 mini-SWE-agent 实现；batch 每题读取按模型名共享的 bank，并在之后 judge、提炼和追加 | 保留备选；本地任务、镜像、独立评分链路尚未核验，须另做 source-only 和完整成本适配 |
| BigCodeBench / MemRL | 本地有数据和 split 清单；已读 runner 是单次生成后终态判定 | 可用于代码经验研究，当前优先解决多步操作与恢复 |

MemRL 正文附录 E.3 将 OS、DB、BCB 限定为 seed 42 的随机分割；ALFWorld 迁移是已知类型的新实例。
附录 E.4 同时讨论过弱模型的反馈稀疏与强模型的 ceiling。
因此本轮不把随机 split 包装成跨模板外推，也不为制造失败降低模型、删减文档或限制合法 Bash 命令。
环境切换是否带来可测空间仍是未知项。

固定源码：MemRL `c1b322ca43de36ddf64c6712f89d0095bfc35ce0`，
ExpeL `e41ec9a24823e7b560c561ab191441b56d9bcefc`，
ReasoningBank `ed80611788292ea739f1effd31f16c53823b8a0d`。
MemRL 根许可证为 MIT；vendored LifelongAgentBench 中未发现独立许可证文件，未据此推定其全部数据的独立许可。
下载仓库保持原样，本轮源码副本、依赖和数据未作为发布包分发。

## 固定来源与保留集

准备器只从可信 JSON 中访问 ID、公开 instruction 与身份元数据；
原文件整体经过字节哈希和 JSON 解析，但没有检查、导出或执行真实初始化、答案和评分脚本值。
actor 清单的每条任务严格只有 `sample_index`、`instruction`、`instruction_sha256`。

| 原件 | 条数 | SHA-256 |
| --- | ---: | --- |
| `data/llb/os_interaction_data.json` | 500 | `06790c2137ef7765df198bb7e14617ce79f6c5fa1c092f6df39f6f6b7abd21c7` |
| `data/llb/os_interaction_train.json` | 350 | `d33513493856e6cdce2377a951a48a42686463eee1c92acb9d6b0a0320601e62` |
| `data/llb/os_interaction_val.json` | 150 | `1804781d7e768e74cc9f9038fcdfcf373ff34d4edc668382d6d18cbf74f856d6` |

350 与 150 的 ID 无交集、合并覆盖 full，公开身份与 full 对应项一致。
组内及组间规范化 instruction 哈希、上游 raw identity 均无重复；raw identity 本身不是密码学证明。
保留集 instruction 只在准备器内用于重复核验，没有导出给 actor，也未执行保留任务。

预先固定盐 `egab-os-source-discovery-v1|20261017|`，
按 `SHA256(salt + sample_index)` 升序取 train 前八条，不按结果或难度筛选：

`462 → 265 → 203 → 5 → 152 → 141 → 278 → 294`

它们覆盖用户组权限、文件行数、按修改时间备份、后台日志与配置编辑。
265/294 同属行数任务，462/5/152 共享部分用户组操作；**八个 ID 不等于八个独立场景或机制**。
当前无自然轨迹，也未建立语义分组或跨模板隔离。

`os-source-public.json` 实际文件 SHA-256 为
`836542c1bbe0996bf77b5187197c1c325c242c2fb14a26efd0c5225120c16afe`，已绑定进合同。
准备器固定上游 commit 和三个原件哈希；`--check` 重算后核对三个产物的完整字节，包含排版变化。

## 原生合成预检

在不含真实数据的独立源码副本及独立 venv 中，保留原生 prompt、parser、
`reset/interact/complete` 和命令分派；仅适配容器创建、硬超时与清理。
固定缓存基镜像 `ubuntu@sha256:33ceb71981b602c1a7443a53469e4dba065f7503eab3078a2d7a57a2ab987517`，
构建独立 tag，实际镜像 ID 为
`sha256:e5cc1e1d1d71ec6bff3772edebd40eeecf19970ae900927e2d5ac8b5979aa790`。
记录 Python wheel 哈希、依赖锁和镜像内 268 个包的版本；没有覆盖已有镜像或推送镜像。

容器运行时无网络、无宿主挂载或 Docker socket、无特权、无凭证转发；
限制为 512 MiB、0.5 CPU、128 PIDs，设置 no-new-privileges。
每个容器启动前后各一份，共六份 inspect 快照；三个运行态检查另从容器内核验 cgroup、网络及环境白名单。

| 自写可丢弃 fixture | 原生终态 | 核验内容 |
| --- | --- | --- |
| correct | `correct` | 文件跨动作保留；每次独立 `bash -c`，`cd/export` 不跨动作保留 |
| incorrect | `incorrect` | 错误文件内容被合成 evaluator 拒绝 |
| timeout | `unknown` | 两秒超时后杀死并移除整个容器，exec 线程退出；终态无法评分如实保留未知 |

fixture 仅执行一次：10 次原生命令尝试，其中 9 次实际启动；
3 次合成 `complete` 调用，其中仅 2 次实际启动合成评分命令，超时后的调用未启动命令。
另有 3 次运行态隔离审计命令。创建、kill、remove 各 3 次，逐 ID 核对没有残留容器。
这些调用不计作真实 benchmark scorer 或自然错误证据。

依赖 wheel 下载与 apt 镜像构建使用了网络；文献/代码研究仍为 local_only，研究脚本在线请求为零。
已保留的镜像及包清单支持本地身份核验；apt 仓库快照未固定，未来重建不保证相同字节。
预检源码和首次运行原件保留；后续只读 verifier 的一次 `DockerClient` 上下文管理错误及修复另记，未重跑 fixture。
这项预检不复现作者成绩，也未验证真实任务初始化、模型请求、私有评分隔离或预算执行。

## 准备时的接入计划

1. 接入当前 `gpt-6.1-sol`、Responses、low 的无记忆 actor，绑定原生 OS prompt/parser 与完整 Bash 工具；用合成响应核验真实请求构造、usage、异常、零隐式重试及预算边界。
2. 将真实数据保留在可信 worker：actor 只获公开任务、原生观察和合法动作反馈；终态评分单独导出 aggregate，初始化失败不得向 actor 暴露脚本或答案。核验任务结束、超时与异常后的清理。
3. 冻结实现、镜像、公开字段和实际预算后，按上述顺序逐题一次 `NO_MEMORY` 来源发现；150 条保留任务不运行。所有成功、失败、基础设施错误、未知 usage 和未启动项保留，不替换失败任务。

本页准备合同仅提出每题最多 40 次模型请求、40 原生轮次、250,000 provider tokens、1,200 秒任务墙钟及 60 秒命令墙钟。
这些上限尚未由 OS actor 执行器绑定，不是已冻结的正式配置或实测费用。
下载的作者配置为 15 原生轮次；后续不能偷偷缩小预算来制造经验需求。
基础设施失败停止整批，普通任务失败保留后按固定顺序继续；价格或 usage 不明保持未知。

只有至少两个真正不同的来源任务/状态组出现同一可操作缺口及公开支持的恢复，
或有独立测量的等价成本机会，才进入经验准备。
未达门槛就结束这批发现，不追加题目追逐失败。
来源证据和经验冻结后才选择目标，并核查任务族关系；目标不写回来源库。
后续比较仍需共同当前状态及预算、无记忆、匹配提醒、同信息文档与来源经验控制，分别核验交付、采用、任务质量和完整成本。

## 证据位置与范围

外置材料根相对目录为 `experience-next-direction-20261017/`，包含
`need-map.md`、`alfworld-review.md`、`coding-review.md`、`prepare_os_discovery.py`、
三个 `os-*.json` 产物、独立审查及 `os-preflight/` 原件。
预检的 `preflight.json`、`execution-accounting.json`、`native-api-calls.json`、
`container-lifecycle.json`、`container-inspections.json` 和依赖/镜像身份可分别复算；完整大文件仍在本地。

决定性一手定位为：MemRL `2601.03192v2` 附录 E.3、E.4、H；
`memrl/run/llb_rl_runner.py` 的 `_split_dataset` 与单题循环；
vendored `src/tasks/instance/os_interaction/{task,container}.py`；
`memrl/lifelongbench_eval/prompts.py` 的 OS 格式约束；
ALF runner 的 `run()`；ReasoningBank `third_party/src/minisweagent/run/extra/swebench.py` 的 `process_instance`。
deep-research 保存已读快照、逐字摘录及 Need 结论，生成产物是本地准备证据，不是独立性能复现。

本轮没有改动冻结 FIRE/AppWorld 执行模块，没有使用 119 条 FIRE 保留记录，没有提交或推送。
上述下一步为准备阶段计划；执行接入与已停止的正式尝试以[后续记录](os-source-discovery-20261017.md)为准。
当前没有能力缺口、稳定成功率或经验收益结论。
