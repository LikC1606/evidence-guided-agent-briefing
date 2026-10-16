# AppWorld 五臂开发比较结果

2026-10-16。已完成两个 train 场景、五个实验臂的 10 次真实模型运行，全部通过独立终态评分。
经验在六个经验臂 episode 中均实际交付一次，但本轮没有观察到经验相对通用强提醒的明确额外收益。
这是两个已知基线结果的开发场景，每臂每题一次，不能据此建立稳定效应、总体成功率或泛化结论。

## 协议与冻结

实现与配置见 [AppWorld study](appworld-study.md)，底层沿用 [原生 episode](appworld-episode.md)。
环境与[历史无记忆基线](appworld-baseline-20261016.md)相同：固定 AppWorld 源码、兼容补丁和数据，
模型为 `gpt-6.1-sol` Responses、`reasoning_effort=low`，环境 seed 为 `123`，不转发 provider seed。
本轮为每个臂重新运行，历史基线原件不进入本轮同期配对，也未被覆盖。

目标是 `692c77d_1`（将播放列表中已点赞歌曲评为 5 星）和 `27e1026_1`（找歌曲、专辑与播放列表库中最早发行的歌曲）。
两题在先前基线中的成功结果已知，选择记录明确标为 development。
唯一预选经验为 `spotify-current-user-playlist-enumeration`，来自 `82e2fac_1`、`e7a10f8_1` 两条手写操作轨迹；
来源的整个原生场景均排除在目标之外。FIRE 的 119 条保留记录未使用。

五臂共用同一经验身份、来源条件和 6,000 字符上限；实际文本为 NO_MEMORY 0、强提醒 277、
raw 4,464、workflow 2,607、rule 2,649 字符，均完整呈现，未做等长处理。
任务意图人工摘录公开 instruction；三份 API 合同须在本次执行中真实观察且匹配，才允许一次机会。
经验仅瞬时追加到原生裁剪后消息的副本，原生历史、prompt、parser 和 solve loop 沿用。

每次上限相同：40 步、40 次模型调用、800 次动作 API、每步 200 次 API、250,000 tokens、
1,200 秒 actor 墙钟、60 秒 execute；单请求最多 4,096 output tokens、120 秒。
transport 无重试、无自动换模型。每个 episode 有新进程、experiment、cache 和初始数据库。
actor 显式关闭 ground truth，关闭环境后才启动独立原生评分，测试内容不反馈 actor。

计划哈希为 `78df5405d29033361a15d859f2b81a8f148997111c1a3d3275110ea93a86f45c`，
冻结 127 个代码文件、74 个公开数据文件和 6 个 provenance 文件，以及依赖版本、任务、表示与顺序。
每个 episode 前后均审计冻结身份；运行后再次审计通过。

## 真实结果

下表为每臂两个任务的合计。每臂的两次运行均通过全部独立测试。

| 实验臂 | 正确完成 | 模型调用 | 动作 API | 输入 tokens | 输出 tokens | 总 tokens | 非空交付 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| NO_MEMORY | 2/2 | 13 | 169 | 140,317 | 1,788 | 142,105 | 0 |
| STRONG_REMINDER | 2/2 | 12 | 158 | 126,341 | 1,613 | 127,954 | 2 |
| RAW_BOUND_EVENTS | 2/2 | 15 | 166 | 167,456 | 1,807 | 169,263 | 2 |
| WORKFLOW | 2/2 | 12 | 155 | 127,683 | 1,668 | 129,351 | 2 |
| RULE | 2/2 | 12 | 158 | 127,700 | 1,689 | 129,389 | 2 |
| 合计 | 10/10 | 64 | 806 | 689,497 | 8,565 | 698,062 | 8 |

逐任务结果如下，避免总量掩盖场景差异：

| 任务 | 实验臂 | 模型调用 | 动作 API | 总 tokens | 独立测试 |
| --- | --- | ---: | ---: | ---: | ---: |
| `692c77d_1` | NO_MEMORY | 7 | 70 | 79,639 | 7/7 |
| `692c77d_1` | STRONG_REMINDER | 6 | 59 | 65,692 | 7/7 |
| `692c77d_1` | RAW_BOUND_EVENTS | 9 | 67 | 105,950 | 7/7 |
| `692c77d_1` | WORKFLOW | 6 | 56 | 66,396 | 7/7 |
| `692c77d_1` | RULE | 6 | 59 | 66,508 | 7/7 |
| `27e1026_1` | NO_MEMORY | 6 | 99 | 62,466 | 2/2 |
| `27e1026_1` | STRONG_REMINDER | 6 | 99 | 62,262 | 2/2 |
| `27e1026_1` | RAW_BOUND_EVENTS | 6 | 99 | 63,313 | 2/2 |
| `27e1026_1` | WORKFLOW | 6 | 99 | 62,955 | 2/2 |
| `27e1026_1` | RULE | 6 | 99 | 62,881 | 2/2 |

10 个 episode 均为 `scored`、`supervisor_complete`，actor/scorer 均返回 0。
usage 与动作 API 计数完整，无缺失、基础设施失败或超限；本轮没有 unknown 结果，也没有 missing episode。
每条均获得一次门控机会，NO_MEMORY 的两次机会没有文本；强提醒交付两次，经验三臂交付六次。
第一题 raw 在第 4 次模型请求交付，其余非空交付均在第 3 次；后续请求不重复追加。

tokens 来自原始 provider usage，含 cached input，output 包含 reasoning；不是按可见代码长度推算。
第一题 raw 的 1,122 output tokens 中包含 19 reasoning tokens。
美元价格未知，全部 `dollars=null`。actor 秒、模型秒及缓存细节保存在原始产物中；
actor 时长不包含 study 前后审计和独立评分，不据本次网络时延判断稳定加速。

## 如何解释

相对本轮 NO_MEMORY，WORKFLOW 合计少 1 次模型调用、14 次 API、12,754 tokens；
RULE 少 1 次调用、11 次 API、12,716 tokens。但 STRONG_REMINDER 也少 1 次调用、11 次 API、14,151 tokens。
相对强提醒，WORKFLOW 的调用数相同、少 3 次 API、多 1,397 tokens；RULE 调用和 API 数相同、多 1,435 tokens。
这些结果尚不能说明来源经验优于通用核查提醒。

第一题各臂都正确登录当前账号，并以 `page_limit=20` 枚举到空页。
无记忆多出的一轮主要是将现有 reviews 查询与列表枚举拆开，后续还采用不同的 review 核查路径；
工作流臂相对提醒减少的 3 次 API 也不来自 playlist 枚举。
raw 的额外调用包括交付前的文档探索拆分，以及末尾单独完成任务；
未见旧账号、token 或列表 ID 重放，也没有重复执行来源认证/枚举流程。
所以不能把这些差异解释为经验修复了来源工作流，或把 raw 的全部额外成本归因于表示本身。

第二题五臂均为 6 次模型调用、99 次 API，整体路径为认证、读取三个库、按当前 song IDs 查询发行日期和提交答案。
经验臂 tokens 略高，本轮没有新增正确完成的任务。十条实际动作代码均已检查，
未见读取私有答案、调用评分器或绕过 API 直接读本地数据库解题。

这是完整 episode 的人工预选内容比较，各臂交付前的探索前缀已经不同，模型采样不由环境 seed 控制。
独立样本仅两个场景，测试项和五臂重复运行不能增加独立场景数。
本轮支持执行、门控、成本和终态评分已接通，以及这两个开发场景的描述性对照。

## 工程验证

真实环境回归发现并修复两处问题：

- AppWorld SafetyGuard 在 cell 内限制文件写入；文档观察事件改为执行期间排队、恢复后落盘。
- BM25 的无序集合累加造成跨进程浮点末位不同；改为排序累加，保留严格复算。

跨 `PYTHONHASHSEED=0/1/42/123` 的回归先复现旧实现失败，修复后相关 195 项回归通过。
完整 `release-check` 通过：self-test 12/12、pytest 1,140 passed、25 skipped、61 subtests；
文档、manifest、安全、wheel 构建、干净环境安装和发布目录检查均通过。
外置原生 study 回归另有 7 passed，含一题五臂完整 freeze/audit/run/analyze，网络和 actor 私有读取拦截均零触发。
这些 scripted 检查不计入模型性能结果。

## 产物与下一步

原件外置于 `$APPWORLD_READINESS/operation-study-v1/`：

- `selection.json`、`tasks.json`、`config.json`、`plan.json`：运行前选择、输入、预算与冻结身份。
- `run-001/`：执行计划、归档代码、十条 episode 的请求、响应、动作、评分、交付回执和封存哈希。
- `analysis.json`：独立重算的每条结果，以及相对无记忆、强提醒和 raw 的两场景配对。
- `run-001-process.log`：研究执行输出；`launch.py` 只将当前匹配 provider 的凭证放入子进程环境。
- `engineering-verification.json`、`release-check.log`：工程检查索引与完整发布检查输出；
  `final-delivery-check.log` 另记录结果文档更新后的链接、manifest、安全和打包安装检查。
- `scripted-native-study/`、`scripted-analysis.json`、`scripted-native-imports.jsonl`、`scripted-native-guard.py`：移出临时目录保存的原生协议验证。

下一步先冻结相同中间前缀、公开观察和剩余预算，做单次注入的配对诊断，
区分经验内容、通用提醒和不同探索路径的影响；随后再预选新场景检验迁移。
同时检查经验是否覆盖目标中的实际知识缺口，再决定是否增加经验或选择器复杂度。
