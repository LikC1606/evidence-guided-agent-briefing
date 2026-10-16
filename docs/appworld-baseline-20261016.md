# AppWorld 原生无记忆基线结果

2026-10-16。EGAB 已接通 AppWorld 原生 `base_react` actor 和独立终态评分，完成两条真实模型 `NO_MEMORY` 开发基线。两条均通过全部独立测试。当前没有注入历史经验，不能据此判断经验收益或总体成功率。

## 方法与隔离

环境固定为 `ace-agent/ace-appworld` commit `9f3e92155345a9159f3a8b25abc334eeca05b545`、AppWorld `0.1.4.dev0`、官方数据 `0.1.0`、Python `3.11.16`。兼容补丁与手写来源见[运行准备](appworld-readiness-20261016.md)，适配接口见[原生 episode](appworld-episode.md)。

两条任务在模型运行前按公开 train 说明冻结，来自不同场景 `692c77d` 和 `27e1026`，均排除手写来源场景 `82e2fac`、`e7a10f8`。actor 显式 `load_ground_truth=False`，沿用原生 prompt、parser、历史裁剪与 `solve_task`；该 prompt 自带公开示例，因此 `NO_MEMORY` 指未注入跨任务历史经验。actor 关闭并保存数据库后，独立进程调用原生终态测试；测试细节不反馈 actor。未读取 compiled solution 解题，FIRE 的 119 条保留记录未使用。

模型为当前网关配置的 `gpt-6.1-sol`，Responses、`reasoning_effort=low`、`stream=true`、`store=false`，不发送 temperature 或 provider seed。环境 seed 为 `123`。每条上限相同：40 步、40 次模型调用、800 次动作 API、每步 200 次 API、250,000 tokens、1,200 秒墙钟、每次 execute 60 秒；单请求最多 4,096 output tokens、120 秒。transport 无重试，无缓存，不自动更换模型。

## 真实模型结果

| train 任务 | 公开任务操作 | 模型调用 / execute | 动作 API | 独立测试 | 输入 tokens | 输出 tokens | 总 tokens | actor 秒 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `692c77d_1` | 将播放列表中已点赞歌曲评分设为 5 星 | 7 / 7 | 66 | 7/7 通过 | 77,297 | 867 | 78,164 | 84.886 |
| `27e1026_1` | 从歌曲、专辑及播放列表库找发行最早的歌曲 | 6 / 6 | 99 | 2/2 通过 | 61,709 | 733 | 62,442 | 81.661 |
| 合计 | 两个不同 train 场景 | 13 / 13 | 165 | 9/9 测试通过 | 139,006 | 1,600 | 140,606 | 166.547 |

两条 `episode.status=scored`、`task_success=true`，actor 与 scorer 进程均返回 0，环境正常关闭，provider usage 完整，未触及预算。测试数量不是独立任务样本量；这也不是完整场景 SGC。

tokens 取 provider 实际 usage，输出包含 reasoning。动作 API 在 execute 内的 requester dispatch 边界计数，宿主完成状态轮询不计入。actor 时长使用不受 AppWorld freezegun 改写的单调时钟，不包含父进程全部启动及评分时间。美元价格未知，报告为 `null`；原生循环中的零美元占位不表示调用免费。

此前另一次 DeepSeek 请求返回 HTTP 401：1 次请求、0 次 execute、0 次动作 API，`status=incomplete`、`task_success=null`、usage 未知。失败产物单独保存，不作为普通任务答错，也不计入上表的已知 tokens；因此所有尝试的总用量与美元成本均无法完整确定。更换 provider 的原因、配置和任务选择记录已冻结，失败记录未覆盖。

## 工程验证

以下 scripted 轨迹不调用模型，不能作为模型成功率证据：

- 完整来源回放：5 次 execute、70 次 API，独立终态测试 2/2 通过。
- 空代码：记录 1 次 execute 尝试、原生 interaction 为 0，仍正常关闭与保存；独立评分未通过。
- API 上限：原子调用在 3 次处停止。
- `track=False` 并重置原生 tracker：原生 tracked 数为 0，适配器仍记录 3 次并阻止额外模型调用，正常关闭，独立评分未通过。

本轮适配器单元回归 23 项通过；可选真实环境回归 4 项通过，覆盖空代码、API 计数与独立评分，并确认 SIGTERM 被 cell 捕获后仍不能继续 API 或 generate。后者均使用临时目录与 scripted 响应，网络连接尝试为 0。没有外置环境时 4 项明确跳过，运行方式见[原生 episode](appworld-episode.md)。

完整 `release-check` 通过：self-test 12/12，pytest 1,031 项通过、18 项跳过、61 个 subtests 通过，文档链接、248 个必要路径、安全扫描、wheel 构建及干净环境安装、发布目录检查均通过。原生 4 项单独启用外置环境验证，不计入上述 pytest 通过数。执行时将本仓库虚拟环境置于 PATH 首位，避免全局 `python3` 包装器将旧测试转向其他项目：

```bash
PATH="$PWD/.venv/bin:$PATH" make PYTHON=.venv/bin/python release-check
```

## 产物与后续

完整原件外置于 `$APPWORLD_READINESS`，不把大型数据或原始任务轨迹纳入仓库：

- `native-episodes-v2/manifest.json`：运行前任务选择、预算与配置哈希。
- `native-episodes-v2/{task_id}-live/`：实际请求、响应、动作、usage、actor 与独立评分、原生文件哈希。
- 第一条的 `adapter-recovered.py` 与 `adapter-recovery.json`：补记快照机制前的精确源码，哈希匹配其运行前 `implementation.json`；第二条直接保存本次执行的 `adapter.py`。后续修复不改写这两条的代码身份或结果。
- `native-episodes-v1/692c77d_1-live/`：HTTP 401 失败原件。
- `native-baseline-summary.json`：机器可读结果、失败尝试与工程检查索引。
- `native-release-check.log`：完整发布检查输出。

这里只验证两个预选开发任务的原生执行、计量和独立评分，没有建立模型代表性、重复运行稳定性、泛化或经验收益。该适配是可信本地集成，没有操作系统级沙箱；官方文档页面当时被 Security Checkpoint 阻挡，协议依据为已安装 SDK、既有客户端与实际返回。

下一步冻结按场景隔离的目标集合、真实状态条件提取、同一来源经验的五臂内容与共同预算，再实现 AppWorld 比较入口。现有 [operation-study](operation-study.md) 五臂 runner 仍只执行 FIRE 协议。
