# SWE 镜像初态诊断

2026-10-18。承接 [原生合成预检](swe-native-preflight-20261018.md)，
仅诊断原定首个 `pydantic__pydantic-9134` 镜像，不替换来源或续跑旧四镜像检查。
目标是区分 origin 缺失、工作树权限变化、内容漂移和结构变化，
并核定原生 mini 的初始化与补丁提取机制。

**诊断已完成：origin 确实不存在；两个 tracked 常规文件存在内容变化，
不是权限变化。默认 mini 不会自动恢复初态，旧内容门禁继续为 false。**
研究侧未取得变更文件名或正文，造成这些变化的具体构建步骤仍未知。

## 实际结果

仅使用原定 digest `abef2d85c3302abbcb924a4c16d32c3b4614dda8eee9ed29b95eb7ebb7805011`。
本地 manifest/config、顺序 layer diff IDs 和运行配置均与冻结元数据相符。
HEAD 为公共 base `b900fe2c74853aeefa153b87170ffc27a6240b48`；
tracked 状态仍为原来的 30 bytes，哈希也精确复现，探针前后均不变。

| 检查 | 实测 |
| --- | --- |
| origin | `absent`，get-url 返回 2，配置 URL 和 remote 数均为 0 |
| tracked | 两项均为未暂存 ` M`，模式均保持 `100644 → 100644` |
| 内容 | 两个 Git 规范化 blob 均与 HEAD 不同；分别为 +95/-3、+1/-0 行 |
| 忽略 filemode | 状态仍为相同的 30 bytes，quiet diff 返回 1 |
| 暂存区与结构 | index 等于 HEAD，无增删、重命名或类型变化 |
| untracked | 0 |

origin 缺失与作者通用构建机制相容，不能单凭它判定仓库错配；
但不能据此免除内容漂移。只读探针没有执行 reset、安装或修复。
其余三个镜像仍未尝试，原四镜像检查的失败及未尝试分母不改写。

## 源码核查

固定 grader commit `e440817248cf29bee71ca9ab3c3a762177ab8f7c`
的通用构建代码在 hard reset 后主动执行 `git remote remove origin`。
因此，强制要求 origin 存在的旧判据可能拒绝作者预期的镜像。
这条源码机制不能单独证明某个实际镜像的构建历史。

ReasoningBank commit `ed80611788292ea739f1effd31f16c53823b8a0d`
中的 mini runner 仅在 `run.env_startup_command` 配置存在时执行启动命令；
默认 SWE YAML 没有该配置。DockerEnvironment 自身也没有 reset。
不能用 OpenHands 的初始化行为替代该入口的实际机制。
该 runner 还会按实例覆盖配置中的镜像，后续适配必须明确绑定原 digest。
冻结 registry config 没有 entrypoint，本轮实际运行配置匹配该 config；
因此不能借用镜像 entrypoint 解释为“原生启动会自动 reset”。

原 SWE 提交命令为完成 marker 加 `git add -A`、`git diff --cached`，
提取器没有扣除初态差异。初态变化若保留到提交时，可能进入最终补丁；
提交 marker 仍不等于有效补丁或正确完成。

## 探针与执行边界

探针只输出 HEAD、匿名路径哈希、状态和模式元数据、origin 分类、
行数统计和内容相等性布尔值，不输出路径、URL、源码、blob 标识或 diff 正文。
对常规文件使用无 `-w` 的 Git `hash-object`，
比较经 Git 属性规范化的工作树内容和 HEAD blob，不能称作原始字节相等。
先拒绝外部 clean/process filters 和路径符号链接，禁用 hooks、fsmonitor、
外部 diff 和 textconv；不运行项目导入、安装、测试或评分。

容器固定为只读根、无网络、无挂载、1 CPU、512 MiB 和 64 PIDs，
移除 capabilities 并启用 no-new-privileges。
内部 45 秒 alarm 与客户端 60 秒 attach 阈值分开核账，
客户端超时不构成 daemon 运行时长或下载取消的证明。
磁盘沿用 12 GiB reserve 采样和压缩量估计，不声称已知解压上界。
仅清理本轮新建的确切镜像和 owned 容器，不 prune 或处理既有对象。

合成 Git 检查保留三版记录：首版 28 项中 6 项失败；
第二版 49 项中二进制 chmod 分类失败；最终 53 项全部通过。
修正了 rename NUL 顺序、空路径边界、staged mode 和二进制统计误判。
最终 37 项使用新建实际 Git 仓库，932 次 Git 调用，无 Docker 或网络。
独立模拟容器生命周期检查 9 项通过，覆盖未知 create/start、清理故障和异主对象。

首次实际入口在拉取前停止，pull/start 均为零：Docker 的确切缺失报错
省略了 `docker.io/`，严格解析未识别。原五条只读命令和失败回执原样保存；
另一次只读 inspect 及原日志哈希重算确认了该兼容问题。
恢复入口位于独立目录，只增加这一个等价引用写法，
再次绑定原文件、首次失败证据、新测试和独立审查，累计 pull/start 上限仍各为一。
恢复的 6 项解析与 9 项生命周期测试共 15 项通过，
原探针逐字复用，真实恢复执行完成。

两次入口累计一次 pull、一个实际只读元数据容器；拉取约 326 秒。
326 次空间采样的最低可用空间为 43,082,289,152 bytes，未触及冻结阈值。
容器退出码为 0、未 OOM；owned 容器及本轮新 digest 已删除并回读确认不存在。
既有对象未删除，Docker 内部 HTTP 请求、重试及实际传输字节仍未知。
已保存的两个入口、pull 与兼容复核合计核到 26 条 CLI 调用；
这个数不代表完整会话中所有前置只读检查。

## 证据与后续

外置产物位于本地研究根目录的 `swe-image-state-diagnostics-20261018/`。
`research.md` 和 `.deep-research/` 保存固定源码快照与逐字证据；
`probe-tests-v1/` 至 `probe-tests-v3/` 保留全部测试分母；
`execution-v1/` 保留首次停止回执，`recovery-v2/` 保存恢复协议与独立产物。
`audit_diagnosis.py` 独立复算两次入口、全部测试分母、匿名内容分类、
实际 create/start/remove 和清理顺序；`diagnosis-audit.json` 已通过并重算一致。
它要求常规文件 raw 路径被 numstat 覆盖；若结论为 mode-only，
还要求所有 raw 内容相等性为 true，且 tracked/raw/numstat 路径集合相同。
审计逐哈希确认旧阶段封存的 700 个文件未变。
成功 inspect 的原始 JSON 未保存，实际身份和挂载检查仍依赖冻结执行器回执，
不能称为独立重验了全部 Docker 原始响应。

本地研究账的三个必答问题分别回答 origin 状态、tracked 差异类别和 mini 机制。
回答类别不等于解释具体构建原因，也不等于真实运行准备完成。
最终工程检查由外置 `verify_delivery.py` 保存到独占的版本化回执目录。

旧阶段及全部历史失败记录保持原样。150 条 OS 和 119 条 FIRE 保留记录未使用。
没有真实模型请求、真实来源任务尝试或任务评分，`ready_for_live=false`，
本轮不构成经验收益或迁移证据，未提交推送。

下一步先另冻原生初始化协议：通过 mini 已有 startup hook 显式恢复公共 base，
验证恢复后的环境仍可用、零任务动作时补丁为空，并保持原提示和补丁提取行为。
先用合成仓库证明初始化不会把预置修改计入 agent 修复，
再按新合同核验真实固定镜像；本轮尚未实施或验证这一方案。
新的身份规则应允许已绑定 digest/config/base 的预期无 origin 状态，
内容漂移和未知状态仍须拒绝，不能追改旧 gate。
此后才补齐其余镜像、真实 provider 预算和可信评分隔离，
运行固定四来源 NO_MEMORY；原来源门槛、目标隔离与同信息对照要求维持。
