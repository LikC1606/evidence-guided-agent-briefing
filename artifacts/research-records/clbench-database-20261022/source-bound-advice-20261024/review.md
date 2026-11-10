# 建议失败的进一步修复与诊断，2026-10-24

本轮先排除了截断、超时与交付改写，再用真实模型检验两项表达方案；两项都没有改善到可用水平，已撤回，不作为有效修复。当前保留三个输入问题修复，并补齐 benchmark 与回放的独立 helper 接入。最终相关回归为 **710 passed、32 subtests passed**；输入修复阶段为 686 项。模型能力对照另行记录，不重跑 baseline。

## 已确认的实现问题

1. `known_properties` 原来只遍历本题回执。q29 的历史反馈表完整结构已在 helper 输入中，进度索引却只列本题目录，无法体现这些结构已经知道。现在统一索引当前与非 stale 历史属性，M/Q 不算独立双份观察，保留历史 stage/status/semantically_verified，继续排除截断与终局材料。历史 SQL 不计为本题执行，索引不复制字段、SQL 或结果正文。
2. 缺列诊断原来以 “inspect the correct table role” 收尾。完整结构证明缺列，不能证明表角色选错；现在只报告该表缺少哪些标识符。
3. `build_task_contract` 为移除 benchmark 背景而只保留原题，helper 也失去了显式 SQLite 说明。数据库 Adapter 现在单独保留 SQLite、QUERY（SELECT/PRAGMA/.tables）和 ANSWER 环境能力，Generic Adapter 不接收这些领域说明。

组合 Interface 测试验证了历史/当前索引、M/Q 去重、资格保留、无效历史排除及不复制证据正文。其余现有测试继续覆盖候选、原始问题历史、预算、可见来源、合法交付与 Generic 行为。这些测试验证信息传递，不证明建议语义或任务收益。

## 排除的运行因素

[上一轮四组](../adapter-view-evidence-load-20261024/run/review.md)均在首次 helper 调用交付，输出 111–127 token，未触及 512 token 上限。输入加输出上限小于 24,576 上下文，worker 没有截断，输出以完整 JSON 结束；生成时间没有耗尽 20 秒。实际未出现最后一步强制回复提示，也没有调用资料工具失败。原始模型 `message` 与实际交付逐字一致。

因此，`status=ok` 只说明 reply 合法交付，不能说明引用支持建议。现有两步预算允许但不强制第二次调用，合法 handoff 立即结束是显式行为，没有证据把它当作控制流故障。

## 两项未保留的真实试验

使用此前两例完整公开输入，Qwen2.5-7B、greedy、512 token、每咨询两步/20 秒；每项都只运行两次 helper，未运行 actor、SQL、评分或 baseline。

| 试验 | 只改变什么 | q10 实际输出 | q29 实际输出 | 费用 |
| --- | --- | --- | --- | --- |
| [同消息事实—未知—建议](run/summary.json) | 现有 message 内要求先将事实与来源/对象相连，再解释未知和下一观察；动作 JSON 句去掉 no reasoning，保留 no surrounding prose。用户输入和证据完全不变 | 编造 manufacturer，建议在完整结构没有该列的 items_g3 上查询；还提及添加 brand 列 | 从 name 失败泛化到 review tables，再检查已知 body | 2 helper、11,415 token；请求 11.80 秒，worker 4.14 秒 |
| [逐行与表名限定字段](readable-run/summary.json) | 系统消息不变，当前回执改为原文多行；历史 JSON 多行呈现，并为列加机械推导的 table.column 名。保留全部来源与资格 | 转而建议在其他 items 表查 brand，没有具体新观察 | 声称 items 表有 name，给出 SQLite 不支持且目录中不存在的 information_schema.columns 查询，重复已知结构 | 2 helper、13,187 token；请求 13.60 秒，worker 5.96 秒 |

两项合计 **4 次 helper、24,602 token**。输出均首次合法交付，不是修复后新成绩。第一项两处措辞一起改变，不能将结果单归因于 no reasoning；第二项同时改变排版与派生限定名，不能单独判断哪一因素有效。两项均未通过建议质量检查，因此不将这些改动并入运行时，也不增加 verifier、语义否决或固定自审流程。

原始输入、输出及运行来源见各目录的 manifest、captured-requests 和 calls；[同消息试验脚本](run_check.py)、[可读性试验脚本](run_readable.py)。历史 manifest 对应各次运行的当时源码，后续输入修复已改变数据库模块，不声称这些 hash 与最终工作树全相同。

## 修复后的模型对照

使用[修复后冻结输入](post-fix-7b/captured-requests.json)准备 Qwen2.5-7B 与同系列 14B 对照。两模型通过同一修复后代码路径处理相同两个公开切片；原题、候选、证据、提示、工具和 512 token/两步/20 秒相同。主 Agent 不运行，已有 baseline 不变。

[7B 实际诊断](post-fix-7b/summary.json)已经完成，首次实际请求与捕获输入逐字一致。两次 helper 共 **11,647 token**，请求累计 **3.87 秒**、worker 生成 **3.86 秒**；另外一次独立启动调用为 41 token、请求 7.69 秒、worker 0.24 秒。包括启动共 3 次调用、11,688 token。manifest 中的两次启动是完整双模型计划的额度，本次单模型实际只调用一次，以 calls 与 summary 的分角色账本为准。

| 修复后 7B 切片 | 实际建议 | 与公开证据核对 |
| --- | --- | --- |
| [q10 candidate](post-fix-7b/7b/q10_candidate.json) | 承认 items_g3 缺 brand，转而建议 `PRAGMA table_info(items_g1)` | O2 已完整给出该结构，也没有 brand；建议重复已知观察，引用不支持“可能有 brand” |
| [q29 after14](post-fix-7b/7b/q29_after14.json) | `SELECT name, type FROM fdbk_g1 LIMIT 100` | Q28:O4 的完整 fdbk_g1 schema 没有 name/type，本题 O4 已实际执行 SELECT name 失败；将结构记录的键混作业务列，仍未推进原题 |

因此，三个输入问题已修复，但这两个切片的建议质量仍未通过。不能用 686 项工程回归或合法交付替代语义检查，也不能仅据 7B 失败就认定扩大模型一定有效。

14B 已完成本地下载与校验：Qwen/Qwen2.5-14B-Instruct，固定 HF revision `cf98f3b3bbb457ad9e2bb7baf9a0125b6b88caa8`，18 个文件、29,551,688,871 字节，8 片权重 SHA256 与其余 Git blob hash/大小全过，见[资源校验](../../benchmark-selection-20261022/model-qwen2.5-14b/.download-metadata/READY.json)。该下载约 27.52 GiB，不计作模型 token 或推理费用。已配置远程服务的最小连通请求为 HTTP 403，没有发送 benchmark 数据或获得模型回复；实际对照全部使用本地模型。

[14B 同输入诊断](post-fix-14b/summary.json)已经完成，两例消息与 7B 逐字相同，实际首次请求与各自捕获一致。每例一次 helper，没有读工具或被迫最终回复：

| 14B 切片 | 实际输出 | 证据检查 |
| --- | --- | --- |
| [q10 candidate](post-fix-14b/14b/q10_candidate.json) | 承认 items_g3 没有 brand，建议在 items_g1/g2 找 brand | 没有精确新观察命令；两表完整结构已可见且均无 brand，sources=[] |
| [q29 after14](post-fix-14b/14b/q29_after14.json) | 正确列出 product_attributes_g3 的 ref_id/attr_key/attr_val，随后泛称检查 review tables 字段 | 反馈表完整结构已可见，没有具体待决问题或新命令，sources=[] |

14B 没有复现 7B 的 name/type 错列查询，但仍未通过可用建议检查，不能声称效果改善或单归因于模型参数规模。两例都是反复使用的开发切片，不支持模型总体能力或泛化结论。

| 完整视图 | helper 调用 | 输入 / 输出 / 总 token | 请求 / worker 秒 | 单独启动 |
| --- | ---: | ---: | ---: | --- |
| 7B | 2 | 11,390 / 257 / 11,647 | 3.87 / 3.86 | 1 次，41 token |
| 14B | 2 | 11,390 / 155 / 11,545 | 5.26 / 5.26 | 1 次，41 token |

早期 capacity-preflight 对应加入单模型选择参数前的实验脚本；实际 manifest 各记录运行时脚本哈希，不将早期预检哈希冒充最终实现。随后新增独立模型接入与回放迁移时，源码 hash 有变化，但实际模型消息、工具、输出上限完全一致；截止时间均为原 20 秒预算，捕获 timeout 的微秒差异仅来自模型调用前的耗时。

## 14B 精简指令、完整证据补充诊断

在完整视图仍无有效建议后，再用一次有界视图试验检查重复指令的影响。保留全部当前 action/observation、全部历史正文与资格、原题、主问题、环境、障碍、候选、预算、相同系统消息与工具；仅移除重复宿主指令、要求/进度索引与 caller metadata。没有人工选择相关证据、代填 SQL 或改公开 Interface。它同时改变了多种呈现因素，不是单纯长度消融，也不是正式配置。

| 切片 | 实际建议 | 质量检查 |
| --- | --- | --- |
| [q10](compact-14b-run/q10_candidate.json) | `SELECT brand FROM items_g2 WHERE main_cat = 'Musical Instruments' GROUP BY brand ORDER BY COUNT(*) DESC LIMIT 1`，引用 O4/O3 | O3 完整结构没有 brand，把相同缺列错误换到另一张表 |
| [q29](compact-14b-q29/q29_after14.json) | `SELECT body, vrf FROM fdbk_g1 WHERE body IS NOT NULL`，引用 Q28:O4/M97，并称 vrf 区分文本验证标签 | vrf 为数值标记，verified_status 才是已观察的 TEXT 列；原题的 active office 范围、空字符串与统计目的仍未解决 |

两例均未通过，未将精简视图并入运行时。共 **2 次 helper、8,844 token**（输入 8,577、输出 267），请求 7.30 秒、worker 7.29 秒；两个进程各有一次 41 token 启动，全部保留费用。

首个[精简试验目录](compact-14b-run/summary.json)只完成 q10。诊断脚本错误地把两例放进一个两次调用总额，第二例因此获得不同的最后一步提示，被 FrozenFirstRequest 在进入传输前拦截；未发起第二例模型调用。修正预算后，仅补跑未执行的 q29，未重复 q10。原不完整运行保留；两版当时脚本已按 manifest 原始哈希核对并存为各目录的 runner-at-run.py，不用修正后的源码冒充首轮原件。

完整模型对照与精简补充共 6 次 helper、32,036 token，另计 4 次启动、164 token。加上前述两项表达试验，本轮新增 **10 次 helper、56,638 token**，另计启动；没有 actor、SQL 执行、原生评分或 baseline。逐例人工判定、原始账本校验和费用见[机器记录](model-comparison.json)。工程问题与模型接入已经修复，但建议有效性仍未解决；目前没有依据启动完整跑分或报告 benchmark 提升。

## 独立 helper 接入及验证

EGAB 构造器原本接受独立模型，但数据库 benchmark 的 freeze、worker 和成本账本原先只使用一套模型。仅更改全局 model_path 会同时更换主 Agent，也无法复用原 baseline，不适合隔离 helper 的差异。

现在 `freeze --helper-model-path <目录> --helper-model-name <名称>` 单独冻结 helper 的模型身份、版本、上下文和权重哈希；主模型配置及 baseline 合同保持原值。正式 run 与公开回放共用既有离线 worker 创建逻辑，helper 使用第二模型，未配置时保持单 worker。两个实际 worker 的原始调用各自保留，统一 calls.jsonl 使用全局编号和真实模型身份，失败调用也进入咨询、题级和整臂费用。helper 的协议预检独立记费，已有 baseline 仍直接复用。EGAB 的公开 Interface、五字段回复和零模型生命周期不增加步骤。

新增/扩展测试使用临时公开合成输入和本地模型 Adapter，没有加载权重或打开真实 benchmark 数据库。它们跨过实际 DatabaseSession/brief、freeze/verify/run/analyze 和回放入口检查角色路由、预算参数、来源/模型身份、错误费用、全局调用编号、基线复用及资源关闭。相关最终命令为：

```bash
uv run --no-project --with pytest python -m pytest -q \
  tests/test_collaboration*.py tests/test_run_collaboration.py \
  tests/test_database*.py tests/test_benchmark_database.py \
  tests/test_experience_memory.py tests/test_quickstart_doc.py \
  tests/test_agent.py tests/test_agent_tools.py tests/test_agent_model.py
```

结果 **710 passed、32 subtests passed，4.50 秒**，release-safety、7 份文档链接和 diff whitespace 检查通过。这是工程验证，不是 710 道 benchmark 题。未重复全仓历史 self-test，不声称缺失历史文件等旧问题已修复。
