# SWE 公共资源核验

2026-10-18。承接 [SWE 来源准备](swe-source-preparation-20261017.md)，
本轮取得真实公共输入、固定四条来源并核到对应镜像元数据与作者锁定评分接口。
**资源身份与离线格式已推进，完整 SWE 执行链路尚未验证，`ready_for_live=false`。**
没有模型请求、真实来源尝试或评分调用，尚无经验收益结论。

## 固定数据与真实选择

`E`：官方数据集元数据及不可变文件树共同指向 `SWE-Gym/SWE-Gym`，
revision `bb94ed9e39bbeb96a7fcbfb533b80f25a7fd59cb`，`default/train` 共 2,438 条。
单个 Parquet 声明大小为 43,644,473 bytes。
读取器逐个绑定 resolver 的 repo commit/LFS 身份和 Range 响应对象 ETag，
核对精确区间、长度与未编码传输；不接受服务器返回全文件的 200 响应。

`E`：可信上游进程按列读取 `repo`、`instance_id`、`problem_statement`、`base_commit`，
从三个 row group 获取十二个公共列 chunk，并读取文件 magic/footer，
正文合计 2,311,894 bytes；未全量下载 Parquet，也未复算全文件 SHA-256。
声明的 LFS hash、实际公共响应 chunk hash 和输出 hash 分别保留，不能混称。

`E`：footer 含文件 schema，也可能含非公开列统计，因此只在可信投影进程内解析，
不保存或展示；没有将它作为 agent 上下文，也没有解码 hints、参考修复、
隐藏评分测试或结果标签列。显式关闭预取和 pandas 索引补列，
受限文件接口拒绝读取未批准的字节区间。
这是可审查的可信进程与输出隔离，不能声称该进程从未接触任何非公开字节。

`E`：原准备器和盐 `egab-swe-source-only-20261017-v1` 保持不变。
完整 2,438 条、11 个仓库经保守传递分组后为 2,136 组，固定选中：

| 来源 | 公共 base commit |
| --- | --- |
| `pydantic__pydantic-9134` | `b900fe2c74853aeefa153b87170ffc27a6240b48` |
| `pydantic__pydantic-6283` | `a29286609e79c79b2ecd71bc7272eea43ed9fccd` |
| `project-monai__monai-4642` | `99b9dd7cf0667113e56f0dd90d40699115048d59` |
| `project-monai__monai-855` | `ba3d34d5c29dea5a0d19e524ee4176cebb992a71` |

未换盐、重排输入或替换来源。未来目标排除记录覆盖全部检查过的候选，
不限于四条选中来源；机械分组仍不能证明语义、fork 或轨迹家族独立。
准备器原输出的未验证标志继续保留；本轮独立投影回执记录已验证的来源事实，
不通过手改旧准备器标志提升 live 状态。

## 环境与独立评分

`E`：公开 OpenHands fork commit `e644a2ca45c3623b27a7e6c169e3d479f0a87fbc`
锁定 `swebench==2.0.13`，对应 SWE-Gym fork commit
`e440817248cf29bee71ca9ab3c3a762177ab8f7c`，与访问时 fork head 不同。
本轮按锁定版本核查通用接口，不混用当前 head。

`E`：按该 OpenHands 版本的 namespace 和 `__` → `_s_` 规则，
四个选中来源的 Docker Hub `latest` 元数据均成功返回；
已逐个记录 digest、`linux/amd64` 和声明大小，没有获取 layer/config 或拉取 SWE 镜像。
镜像元数据不能证明容器中实际代码等于公共 `base_commit`。
OpenHands 远程引用与本地 grader 的 image key 不同，复用策略尚待原生验证。

`E`：锁定 grader 的入口为 `python -m swebench.harness.run_evaluation`。
mini 输出按 ID 索引的 JSON 对象，grader 的 `.json` 分支却期望对象列表；
新增薄适配器输出逐条三字段 JSONL，严格校验字段、类型、内外 ID 和重复键，
禁止覆盖输出或使用 `gold` 特殊路径，保留空 patch 及其失败分母。
合成输入已验证格式往返；真实任务集合完整性、补丁正确性和官方评分仍未测。

`?`：该 grader 的 CLI 没有 dataset revision 参数，后续须由可信 wrapper 绑定实际评分快照，
隔离参考修复、隐藏测试正文和私有日志，只导出允许的结果与基础设施状态。
本轮四列投影不能代替私有评分资源；没有安装或执行真实 grader。
原生公开仓库测试仍应在所有实验臂中正常开放。

## 回执与验证

外置产物位于本地研究根目录 `swe-public-resources-20261017/`，
目录名保留阶段开始日期；最终汇总于北京时间 10 月 18 日。

| 产物 | 用途 |
| --- | --- |
| `public-projection-v1/public-input.json` | 完整四列公共输入，严格白名单 |
| `public-projection-v1/source-selection.json` | 固定四来源、分组及全候选目标排除交接 |
| `public-projection-v1/projection-receipt.json`、`requests.jsonl` | 区间、身份、失败边界和获取账 |
| `environment-readiness.md`、`image-readiness.md` | 锁定接口及四镜像证据，保留未验证项 |
| `prediction_adapter.py`、`adapter-readiness.md` | 原生预测 JSONL 薄适配及边界 |
| `resource-audit.json` | 输出哈希、固定选择复算、版本与请求核账 |
| `resource-verification-final.json` | 合成测试、工程交付检查及历史证据完整性 |

四列输入文件 SHA-256 为
`3795280cbcbe54013f73ff173f09ef6472e3d39e72d03cbce61f2bdfb2f11188`；
四来源选择文件为
`7b1688336c8c5b60944e08776b460db4d94b94aa0f2e4e44f6b0ca01791704ee`。
规范化输入 hash 与文件序列化 hash 分开保存。

本轮投影与预测适配共 35 项合成测试；另做资源复算、仓库清单测试和工程交付检查，
最终状态及绑定文件以外置回执为准。获取后加严了 row-group/file schema 一致性检查，
没有重新获取或更换来源；原请求 chunk 路径已离线核对为恰好四个公共字段，
原获取代码及其预检身份随审计保存。

**执行偏差**：两个分支先后使用 PATH 的 `python3`，实际命中了 Docker 包装器，
误启动 3 + 4 个 `--rm` 临时检查容器。目标目录未挂载，未执行 SWE actor/grader、
模型或真实任务；失败命令与退出记录保留，后续固定绝对解释器路径。
七个容器均已退出，只读核验无遗留；不能把本轮总容器启动数写为零。
SWE 容器启动和 SWE 镜像拉取仍为零。

已知公共 HTTP 请求账与依赖安装、包装器内部未知请求数分开记录；
联网 GET 不等于模型调用，未知计数不记为零。
旧来源准备、OS 七批 2,054 文件、原生预检 896 文件及 OS 48 绑定证据继续核验。
150 条 OS 和 119 条 FIRE 保留任务未使用，本轮未提交推送。

## 下一个执行门槛

先核镜像实际 base commit 与环境，再做原生 mini NO_MEMORY actor/provider 和可信 grader
的合成预检，覆盖提交、空 patch、失败/超时、终态/usage、预算和 owned cleanup。
此后另冻四来源的模型、token/framing、请求、命令、墙钟与成本合同，才开始真实来源尝试。
原生 250 steps/3 美元不能直接作为当前模型预算。

原来源门槛维持：固定四条全新 NO_MEMORY，全部结果及成本入分母；
至少两个状态组且覆盖两个仓库，支持超出原生提示与公开文档的同类条件诊断知识。
不成立即结束该候选。成立后才冻结经验、准备独立目标和同信息文档对照，
本轮资源核验不构成自然缺口、迁移或经验收益证据。
