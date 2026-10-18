# SWE 原生合成预检

2026-10-18。承接 [公共资源核验](swe-public-resources-20261018.md)，
本阶段验证原生 NO_MEMORY actor、Responses 流、独立 grader 与固定镜像的实际代码状态。
原生 actor/grader 合成验证已完成，镜像内容检查因首项状态差异停止，`ready_for_live=false`。
没有真实模型请求、真实来源任务尝试或真实任务评分；
合成检查不构成自然缺口、经验迁移或任务收益证据。

## Actor 与 Responses

使用 ReasoningBank commit `ed80611788292ea739f1effd31f16c53823b8a0d`
中的未修改 `DefaultAgent`、原 SWE 提示及解析/观察/提交行为，`selected_memory=None`。
合成测试关闭原生美元上限并设置独立步数限制；作者的 250 steps/3 美元
不能直接当作当前模型预算。仅验证 core 模块，不声称完整 mini distribution
或原生 DockerEnvironment 已验证。

薄 Model 复用 `OSRecordedTransport`，只向原生消息返回 `content`，
usage、终态和预算单独保留。OpenAI SDK `1.109.1` 与 httpx `0.27.2`
实际解析内存中的分块 HTTP/SSE；外部 socket 连接及 subprocess 被测试阻断。
没有用户凭据、dotenv 配置或 memory batch runner。

最终 23 项测试覆盖提示/历史一致性、补丁/空补丁提交、格式与超时恢复、
步数/请求/token/墙钟停止、超预留 usage、模型不符、失败/截断/缺失/错误终态、
未知用量、关闭/读取异常及 HTTP 失败不重试。
最终 24 次内存 HTTP 尝试中 19 次有合成用量、5 次未知，
故意注入的超预算数据不能当作实际 provider tokens。
首次测试因临时目录父目录缺失而出现 18 个 fixture 初始化错误，未发请求；
前版修正后 19 项通过、21 次内存尝试，最终新增测试后另有 24 次，物理累计 45 次。
全部旧记录保留；合成 `cost=0.0` 仅为原生控制字段，美元成本为 `null`。

原生限制也被保留：首行提交 marker 即使命令 returncode 非零仍返回 `Submitted`。
后续必须保存工具退出状态并独立评分，不能将提交当作有效补丁或正确完成。

已读取 [OpenAI Docs 流说明](https://developers.openai.com/api/docs/guides/streaming-responses?api-mode=responses)，
支持 typed semantic events 与 completion/error 区分。
完整 reference 获取超过大小限制，`.md` 地址跳转到通用概览；
详细用量边界来自固定 SDK 与本地测试，不能归因于未成功读取的文档。

## 独立 Grader

锁定 fork commit `e440817248cf29bee71ca9ab3c3a762177ab8f7c`，
绑定 20 个未修改通用模块并完整导入包入口，没有加载真实 SWE 数据集。
依赖首次安装超时记录保留，兼容 hash lock 的隔离环境随后完成。
通用合成镜像基于已有 Python digest，只含新建两文件仓库和 git/patch/pytest；
fixture base commit 为 `7b879598af5945e786a96f4dfd7f497d9f7b1d57`。
真实运行原生 `run_instance`、补丁/测试/parser 和 `make_run_report`；
薄 Docker guard 仅收紧镜像/命名、无网络、无挂载及资源限制，不 mock 评分核心。
这是 module-level preflight，不是完整官方 CLI 评分。

首批七条合成记录包含五个实际容器及空补丁、缺失 prediction 两项过滤结果。
原生聚合为 7 条总数、6 条提交、3 条完成、1 条 resolved、2 条 unresolved、
1 条 empty、2 条 error、1 条 incomplete；完整分母保留。
正确修复、错误修复和破坏保留测试的分类符合预期。

**首批超时验证未通过**：slim fixture 缺少独立 `kill` 程序，
超时后触发 Docker APIError，而非作者正常超时分支。
原启动器仅凭 `None` report 判成功，范围过宽；原 `passed=true` 不改写，
另存逐日志 post-audit，将首批整体判定为未完成。
补充协议只允许另建纠正镜像和新增一次独立超时验证，累计最多六个 scorer 容器；
保留首批错误和七条分母，不用新增记录替换失败结果。
补充镜像仅在原合成镜像上增加 procps，Git HEAD 不变；新增一次容器执行耗时约 3.7 秒，
原生日志和 `test_output.txt` 均记录正常超时，补丁应用成功，
无 APIError/缺失程序/评分 report，七个判据全部通过。
累计六个实际 scorer 容器、八条合成记录；原生聚合与补充一条记录分别保留，
不能合并成 SWE benchmark 成绩。全部 scorer 容器及八个临时 alias 均已清理核验。

两次镜像构建的原始日志共标识 11 个中间容器 ID，均无遗留；
这些 `Running in` 行包含元数据步骤，不能当成 11 次实际进程启动，真实 start 总数未知。
构建安装的 HTTP 请求数也未知，与 20 次通用源码 GET、224,438 bytes 分开核账。
完整依赖、故障与证据复核见外置 grader ledger。
最终本地检查为 30 个独特测试方法和 19 项证据复核；
封存清单含 145 个文件和 6 个符号链接，逐项按大小、哈希或链接目标核验。

执行结束后另存清理计划，逐项核对原始构建日志、创建时间、owner、
synthetic 标签、额外 tag 和容器引用，只删除本阶段新增对象。
按依赖逆序以 `image rm --no-prune` 删除两份 fixture 及十份中间镜像，
十二个镜像和两个最终 tag 均已确认不存在，三个阶段 owner 标签下无容器遗留，
原缓存 Python base 保留。清理没有拉取镜像或启动容器；170 条 Docker 命令原件
和独立清理回执留在阶段根目录的 `fixture-image-cleanup/`，不改写 grader 封存件。

## 固定镜像

四来源顺序、base commit、digest 和数据选择保持原样。
四个 manifest 原文 SHA-256 与冻结 digest 相符，四个 config 也与 descriptor 相符，
每个镜像 13 层。总压缩层声明大小 15,781,892,897 bytes，
跨镜像唯一层 13,647,735,433 bytes；不等于实际传输或解压磁盘量。
元数据保留首版 CDN allowlist 停止和第二版成功记录：
19 次 GET、14 次 200、5 次 307，已知响应正文 65,612 bytes。
Docker 自身拉取请求数未知，不当作零。

实际内容检查串行拉取 digest，在无网络、只读、无宿主挂载的 owned 容器中
仅取 HEAD、公开 origin 身份匹配和 tracked/untracked 状态摘要。
支持 Docker 29 manifest image ID 与旧 config ID，同时绑定 RepoDigest、
descriptor、有序 layer diff IDs 和运行配置；不 checkout、reset、替题，
不查看真实参考修复或隐藏评分测试。
空间合同采用压缩量保守估计和 12 GiB 可用空间采样停止阈值。
解压大小未知，采样不能保证无越界；客户端终止不能证明 daemon 取消下载。
失败停整批，不自动重试。18 项镜像边界测试通过。
实际执行在首个 `pydantic__pydantic-9134` 检查后按合同停止。
该镜像 digest/config/layer 身份均相符，HEAD 精确等于公共 base commit，
但 tracked 状态为 30 bytes（摘要 `f28c7a0fcc67b542f99234dae3d19ab1480cdb9baa5c3a267b0fd1739ee0d834`），
untracked 为零，origin 未通过当前公开 URL 匹配规则，故 `content_gate_passed=false`。
未输出变更路径、diff 或原始 origin，原因仍未知；不能据此断言镜像来源错误。
余下三镜像未尝试，没有替换来源或重试。

本阶段真实镜像操作为一次 pull、一个只读元数据容器，真实任务/模型/评分均为零。
容器删除后通过 inspect 和 owner-label 列表确认无遗留，新 digest 也已删除并回读不存在。
执行基线空闲空间为 52,416,905,216 bytes，最终 52,399,079,424 bytes；
17,825,792 bytes 差额不能全部归因于此次镜像，期间还有并行宿主写入。
实际验证为 1/4 HEAD 匹配、0/4 完整内容检查通过、3/4 未尝试。

## 证据与后续

外置产物位于本地研究根目录的 `swe-native-preflight-20261018/`：
`actor/` 保存依赖、薄适配、全部合成请求和分次测试；
`grader/` 保存原始 harness、构建/依赖账、合同、原生结果及 post-audit；
`images/` 保存 registry、边界测试、合同和逐镜像执行/清理记录；
`audit_native_preflight.py` 离线复算并绑定最终清理，不运行任务或容器；
`native-preflight-audit.json` 保存最终审计，先前 pre-cleanup 版本原样保留。

旧公共资源、原来源准备、OS 七批 2,054 文件、原生预检 896 文件及 OS48 86 文件
继续按原绑定核验。上一阶段七个 PATH 包装器误启动容器的历史账不改写。
150 条 OS 和 119 条 FIRE 保留记录未使用，本阶段未提交推送。

研究账中 actor 与 grader 两项已按合成验证范围回答；镜像项维持 `partial`，
阶段以 `incomplete` 停止，未把其余三项或真实运行准备标为完成。
首次交付检查在发布安全步骤发现本报告的机器绝对路径，失败回执保留在
`final-verification/`；现已按仓库惯例改用相对研究目录。
复检由 `verify_delivery.py` 记录到外置 `final-verification-v2/receipt.json`：
固定十项包括最终原生审计、旧证据复核、清理边界单测、仓库清单单测、
仓库清单、文档链接、发布安全、发布清洁度、离线 wheel 构建和 diff 检查。
各项退出状态、日志哈希及最终仓库/阶段文件哈希以该回执为准。

下一步先另冻最小的镜像状态诊断，确定 origin 匹配失败与 tracked 变更的原因，
保留公共 base、来源顺序和旧失败记录，不通过直接 reset 或替题消除差异。
此后仍需完整镜像核验、真实 provider 接通、当前模型明确预算、
可信私有评分数据快照与隔离接口，才能运行固定四来源 NO_MEMORY。
两个不同状态组且覆盖两个仓库的同类条件知识门槛维持；
未成立即停止候选，成立后才准备经验、独立目标和同信息文档对照。
