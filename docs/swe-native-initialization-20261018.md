# SWE 显式原生初始化预检

2026-10-18。承接 [镜像初态诊断](swe-image-state-diagnostics-20261018.md)，
在独立新合同下验证：恢复公共 base 后，预置改动是否会进入提交，运行环境是否仍可用。
来源仍为首个 `pydantic__pydantic-9134`，不替换镜像、来源或公共 base。

**预检已完成：恢复后环境 smoke 通过，原生零编辑提交返回空补丁，最终工作树干净。**
62 项合成检查、独立执行前审查和离线回执审计通过。
本轮一次 pull、一个临时容器，均已清理；旧 gate 不改写，`ready_for_live=false`。

## 实际结果

同一原 digest 的本地 manifest/config、有序 layers 和运行配置均通过绑定。
新容器在导入前精确重现旧 30-byte tracked 匿名状态，
startup 前再次匹配本轮内容聚合指纹；恢复后和最终状态均为零 tracked 字节。

| 检查 | 实测 |
| --- | --- |
| HEAD | 始终为原公共 base，未移动 |
| origin | 始终为预期的 absent |
| 恢复前后环境 | checkout 内 Pydantic 导入与公开整数转换 API 均通过 |
| 原生提交 | 一次静态合成响应，命令返回 0，状态 Submitted |
| 补丁 | 0 bytes，SHA-256 为标准空内容摘要 |
| 最终 Git | 工作树及 index 干净，untracked 为 0 |
| 清理 | owned 容器与本轮新确切镜像均删除并回读无遗留 |

拉取约 332 秒，332 次采样的最低可用空间为 43,002,077,184 bytes，未触及 reserve。
本轮 25 条 wrapper Docker 命令及一条 pull，共 26 条已核 CLI 调用；
它不代表 Docker 内部 HTTP 请求、重试、传输量或实际解压上界。
执行器完成状态为 `initialization_preflight_completed`，无重试或替补。
这验证了首个固定镜像在本次显式初始化下的环境和提交基线，
不解释旧内容漂移的具体构建原因，也未验证其余三个镜像。

## 初始化边界

固定 manifest digest 为 `abef2d85c3302abbcb924a4c16d32c3b4614dda8eee9ed29b95eb7ebb7805011`，
公共 base 为 `b900fe2c74853aeefa153b87170ffc27a6240b48`。
先验证镜像 config、有序 layers 和运行配置，再要求新容器重现旧匿名 Git 初态。
本镜像预期 origin 缺失；这个新规则依赖完整身份绑定，不免除内容检查。

通过固定 mini 的 `env_startup_command` 执行
`git restore --source=<公共 base> --staged --worktree -- .`。
HEAD 必须已等于 base，只恢复新建临时容器的 tracked 内容。
额外文件、暂存改动、结构或模式变化、外部 Git filter/diff、
稀疏检出以及可隐藏变更的索引标记均拒绝；不执行 clean、reset 或安装。
恢复后必须保持 HEAD、无 origin、干净工作树和暂存区、零 untracked。
旧阶段内容 gate 和其余三个未尝试镜像的记录不改写。

旧探针记录内容是否相同及改动行数，没有保存可复核旧文件正文的标识。
因此，另在导入项目之前固定新容器中改动文件的匿名内容聚合指纹，
startup 必须再次匹配，防止环境 smoke 或后续 shell 改变待恢复内容。
它绑定本次容器的前后内容，不证明尚未记录的历史文件逐字相等。

## 原生接口与环境

从未修改的固定 runner 提取两个镜像选择和 startup 原函数，
避开 batch 模块顶层 provider client；同时绑定 `instance.image_name` 与最终镜像。
环境工厂使用本轮 owned 容器边界，沿用 `bash -lc` 执行约定。
这是函数级 startup 集成，不是完整 batch CLI 或原 DockerEnvironment 生命周期验证。

恢复前后分别在新的 execute 调用中使用明确的 testbed Python，
验证 Pydantic 从 checkout 导入，并检查 `BaseModel` 的整数转换公开 API。
不依赖 startup 中的 activate/export 跨 shell 持续生效，禁写 Python bytecode。
这个 smoke 只覆盖基本导入和公开 API，不替代项目测试。

提交采用未修改的 `DefaultAgent`、原 SWE 提示和原提交命令：
完成 marker、`git add -A`、`git diff --cached`。
模型为一次静态合成响应，零 provider 请求、零任务编辑；唯一提交是宿主检查动作。
必须同时满足提交命令返回零、补丁字节数为零、最终 Git 状态干净，
不能仅因返回 `Submitted` 就判通过。

容器无网络、无宿主挂载或端口、移除 capabilities，限制为 1 CPU、512 MiB、
64 PIDs 和 180 秒 sleep 生命周期；根文件系统仅为明确恢复操作保持可写。
startup 内部 45 秒 alarm 与客户端命令超时分开解释，清理依靠实际删除及回读。
拉取沿用 12 GiB 采样 reserve 与压缩量估计，不声称掌握解压上界或 daemon HTTP 请求数。
只清理本轮 owned 容器及新取得的确切镜像，保留既有对象。

## 合成验证与证据

最终统一检查 62 项通过：25 项真实临时 Git 仓库测试，37 项 fake 生命周期测试。
覆盖预置改动恢复后原生空提交、恢复后新改动仍进入补丁、错误初态拒绝、
启动结果未知、清理异常及异主对象保护、严格缺失错误解析、递归匿名输出字段检查。
宿主记录 1,745 次允许的 fixture 子进程调用；没有 Docker、网络、模型或评分调用。

首轮 25 项中一项失败，发现匿名状态不能区分同行数的内容变更，促成聚合指纹。
第二轮两项断言因更早的内容门禁拒绝而失败，随后重绑合成指纹以独立测试索引拒绝。
两轮只保存结果说明，没有保存完整原始日志，不称为完整日志封存。
独立生命周期首轮 35 项中四项暴露未知字段泄漏，修正为递归严格投影；
第二轮 37 项中 21 个 fixture 初始化错误源于验证器路径隔离，修正后 37 项全过。
这些分母、错误及原始独立测试日志均保留，最终 62 项不替换旧记录。

外置产物位于本地研究根目录的 `swe-native-initialization-20261018/`：
协议、来源合同、聚合指纹与恢复实现、合成测试、独立审查和逐哈希授权均独立保存。
`execution-v1/` 保存一次实际入口及清理回执；`audit_preflight.py` 仅验收成功完成的执行，
复算完整 create 参数、digest/config 身份、六条 execute 及匿名输出哈希、CLI 分母和历史文件。
实际 inspect 原文仅在内存校验，未落盘，完整运行配置检查仍依赖冻结执行器回执。
独立审计重算通过，另对前两个阶段 7,959 个既有文件逐哈希复核无变化。
`verify_delivery.py` 将工程检查、日志哈希和最终文件版本保存到独占的版本化回执目录。

本轮不使用真实问题正文、参考修复、隐藏测试或标签，
150 条 OS 和 119 条 FIRE 保留记录继续不用，`ready_for_live=false`。
通过初始化也不构成经验收益或迁移证据。未提交推送。

下一步另冻其余三个固定镜像的身份、初态、环境和空补丁验证，
再补真实 provider 预算及可信评分隔离，才能启动固定四来源 NO_MEMORY。
两个仓库的同类条件知识门槛与同信息目标对照仍维持。
