# SWE 剩余固定镜像初始化预检

2026-10-18。承接[首个镜像的显式初始化](swe-native-initialization-20261018.md)，
在新冻结合同下依次检查此前未尝试的三个固定镜像；不重跑 Pydantic 9134。
本轮验证初始化、基本环境和零编辑提交，不运行真实来源任务、模型或评分。
后续恢复结果见 [MONAI 镜像恢复](swe-monai-recovery-20261018.md)；下文保留本批次原状态。

## 执行结果

**批次按合同停止：Pydantic 6283 通过；MONAI 4642 拉取超时，855 未启动。**
70 项合成检查和离线回执审计通过，`execution_passed=false`。
这没有完成其余三镜像的全部初始化验证，`ready_for_live=false`。

| 固定来源 | 执行状态 | 初始 tracked 字节 / 文件数 | 恢复前后 smoke | 原生补丁 | 清理 |
| --- | --- | --- | --- | --- | --- |
| `pydantic__pydantic-6283` | 通过 | 30 / 2 | 均通过 | 0 bytes | 容器及新增确切镜像已删除回读 |
| `project-monai__monai-4642` | 拉取超时停止 | 未测 | 未测 | 未测 | 无容器；daemon 传输完成未知 |
| `project-monai__monai-855` | 未启动 | 未测 | 未测 | 未测 | 无本轮对象 |

Pydantic 6283 的 manifest/config、有序 layers 和运行配置绑定通过，
HEAD 始终为公共 base，origin 为预期 absent。
startup 重新匹配本轮初态与改动内容聚合指纹，再恢复公共 base；
原提交命令退出 0、返回 Submitted 和标准空内容摘要，最终工作树及 index 干净。
一次拉取约 311 秒，311 次采样的最低可用空间为 50,102,378,496 bytes。
该项 25 条 wrapper Docker 命令及一条 pull，共 26 条已核 CLI 调用。

MONAI 4642 的本次 pull 达到 1,800 秒上限，客户端退出 143，
`stop_reason=pull_wall_clock_exhausted`。1,801 次采样的最低可用空间为
46,487,064,576 bytes，未触及 reserve；停止原因为墙钟上限。
其最大压缩层为 4,998,512,774 bytes，停止前未记录下载完成。
完整镜像身份、Git 初态、公开 API 和空补丁均未测，不推断这些检查会失败或通过。

停止后的四次观察均未见确切 digest，本次查询没有匹配的完成事件；
这不能证明 daemon 取消或完成，`daemon_transfer_completion_verified=false`。
按合同保留可能仍在传输的内容，不尝试 image rm。
该项没有创建或启动容器，owned 容器列表为空；MONAI 855 没有执行目录，未拉取或启动。

正式批次共两次 pull、一个启动容器，30 条 wrapper Docker 命令及
7 条 pull/helper CLI，共 37 条已核 CLI 调用，无重试、替换或继续余项。
这不包括准备阶段的一次只读 Docker info 观察，也不代表 Docker 内部 HTTP 请求数。
Pydantic 的临时容器和新增确切镜像引用已清理回读；
不能将本轮概括为全部资源均已清理，因为 MONAI 传输状态仍未知。

## 固定输入

镜像身份继承此前已冻结的四来源合同和公开 registry 原件，按原顺序执行。

| 来源 | 公共 base commit | Manifest SHA-256 |
| --- | --- | --- |
| Pydantic 6283 | `a29286609e79c79b2ecd71bc7272eea43ed9fccd` | `7ddf3102f76c8d212da706eb4aed63f72af60775635b8595e9c88fa4c12b857f` |
| MONAI 4642 | `99b9dd7cf0667113e56f0dd90d40699115048d59` | `e44095797b789b0c7b592a18a41f14fd4950f560a58be9983bc0249369218716` |
| MONAI 855 | `ba3d34d5c29dea5a0d19e524ee4176cebb992a71` | `9286fcfafc160534f37b40cc8a7838e0af84ebb4e2bd3bfa74f201b907462f62` |

这三个镜像此前没有运行时初态记录，不能套用 9134 的旧状态哈希。
每个新容器在导入项目之前独立捕获匿名 Git 状态和改动文件内容聚合指纹，
HEAD 必须等于各自 base，无 origin、staged 或 untracked，
仅允许普通 `100644` 文件的内容变化。startup 再次逐项匹配本次捕获结果。
旧实现继续拒绝外部 Git filter/diff、稀疏检出和可隐藏改动的索引标记。
原始路径、文件内容和 diff 不向研究侧输出。

## 原生路径和资源

复用未修改的既有初始化实现、匿名探针、mini 镜像选择及 startup 原函数。
通过已有 hook 在新临时容器中恢复 tracked 内容，HEAD 不移动。
恢复前后分别用明确的 testbed Python 执行公开 API smoke：
Pydantic 检查 `BaseModel` 整数转换；MONAI 检查 `Compose` 和 `Lambda` 的标量运算。
导入必须来自 checkout，stdout/stderr 在内存重定向，落盘只保留严格 JSON。
这些检查覆盖基本导入和公开 API，不替代项目测试。

原 `DefaultAgent`、SWE 提示及提交命令接收一次静态合成响应。
必须同时满足命令退出零、补丁零字节及最终 Git 干净。
这属于函数级 startup/提交集成，未验证完整 batch CLI 或原 DockerEnvironment 生命周期。

每项最多一次 pull、一个 owned 容器，串行执行，任一失败停止余项。
容器无网络、挂载、端口或 capabilities，限制为 1 CPU、2 GiB memory/swap、
64 PIDs、300 秒 sleep；OMP/OPENBLAS/MKL 线程均为 1，创建后 inspect 校验。
根文件系统为明确恢复操作保持可写，不安装依赖。
Pydantic pull 上限 900 秒，MONAI 各 1800 秒。
沿用 12 GiB 采样 reserve 和 `reserve + 4 × 压缩层字节数` 准入估计，
不声称这是解压上界或 Docker 内部 HTTP 请求数。
只删除当前 token 的 owned 容器和本轮新增的确切镜像引用，保留既有对象；
拉取完成未知时不删可能仍在传输的镜像。

## 验证和证据

最终统一测试 70 项通过：11 项临时 Git、6 项合成包导入、
29 项 fake 生命周期、6 项批次账目、18 项离线审计。
263 次允许的 fixture 子进程，零 Docker、网络、模型或 scorer 调用。
覆盖内容指纹变化、恢复后新编辑保留、非零退出和非空补丁拒绝、
清理写入失败、异主对象保护、未知启动/拉取、余项停止及伪造聚合计数。
结果文件写入失败也先尝试容器清理，两份回执分别尝试保存；
回执缺失的启动次数记为 unknown，审计不把证据可核对解释为执行成功。

首轮工程 venv 缺 Jinja2，48 项中 5 failures、1 error；
第二轮系统 Python 缺 dotenv，48 项中 4 failures、2 errors。
改用既有 actor 隔离环境后第三轮 48 项通过，再补故障回归形成第四轮 70 项。
四轮原始日志和回执全部保留，不安装依赖或改写旧环境。
最终测试和执行入口绑定同一解释器哈希、版本、prefix 和原生依赖版本。

外置产物位于本地研究根目录的 `swe-remaining-initialization-20261018/`：
协议、固定合同、历史哈希、实现、四轮测试、独立审查和执行授权独立保存。
`execution-v1/` 为独占的实际批次入口；未知、失败和未启动项均须保留。
执行前后 8,024 个历史文件逐哈希核对无变化。
`audit-v1.json` 独立复算固定顺序、源码/测试哈希、逐项 pull/start 和 CLI 分母、
首项六条 execute、空补丁及清理回执，确认 `audit_passed=true`、
`execution_passed=false`，并保留第二项的 daemon unknown 和第三项未启动。
一次临时离线检查因使用构造字典的字段顺序而拒绝命令字节比较，
改用正式入口相同的冻结 JSON 读入路径后首项核对通过；两次诊断另存说明，
没有修改冻结实现或追加真实执行。
inspect 原文仅在内存校验，运行配置结论依赖冻结执行器回执。
`verify_delivery.py` 将最终工程检查、日志哈希和文件版本保存到独占版本化目录。

`ready_for_live=false`。没有使用真实问题、参考修复、隐藏测试或标签，
150 条 OS 与 119 条 FIRE 保留记录继续不用；本轮不构成经验收益或迁移证据。
下一步先在独立恢复合同下核对 MONAI 4642 的 daemon/本地镜像状态和空间，
明确失败或未完成内容的处置与新的拉取预算，再继续固定两项 MONAI，不能覆盖本批结果。
其后仍须冻结真实 provider 的请求/token/墙钟预算与未知 usage 规则，
并接通固定 revision 私有数据快照、独立 scorer 进程及允许导出的评分结果。
完成这些准备后，才能另冻四来源 NO_MEMORY；两个仓库的同类条件知识门槛
与后续同信息目标对照仍维持。
