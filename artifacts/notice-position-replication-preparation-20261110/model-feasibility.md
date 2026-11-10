# EGAB 第二模型复现：现有资产与运行条件只读审计

日期：2026-11-10。范围：EGAB 输出树、已知模型缓存、模型配置/清单、现有 runner 和 GPU 资源快照。没有下载、加载模型、推理、停止服务、检查凭据、修改仓库或改动冻结记录。

## 结论

优先使用已完整缓存的 **Qwen/Qwen2.5-14B-Instruct**，固定 revision `cf98f3b3bbb457ad9e2bb7baf9a0125b6b88caa8`。它适合作为现有 7B 设置的同家族规模/骨干复现；不能称为跨模型家族泛化。32B 缓存也完整，但权重和运行成本更高。所检查的 EGAB 相关目录和模型缓存中未发现另一家族的完整固定版本快照；这一结论不覆盖机器其他项目。

下一步应先建立独立 14B pilot 元数据目录，再完成固定权重全量哈希预检及既有任务功能 smoke。尚未验证 14B 的实际加载、峰值显存或推理速度。GPU 1 的显存余量足够容纳 14B 权重，但检查时算力忙碌，不能作为独占空闲卡报告。

## 已有模型与证据

共同根目录：`/home/lzh/workspace/outputs/research/egab-core-research-20261016/benchmark-selection-20261022`。

| 项目 | Qwen2.5-14B-Instruct | Qwen2.5-32B-Instruct |
|---|---|---|
| Model ID | Qwen/Qwen2.5-14B-Instruct | Qwen/Qwen2.5-32B-Instruct |
| 固定 revision | cf98f3b3bbb457ad9e2bb7baf9a0125b6b88caa8 | 5ede1c97bbab6ce5cda5812749b4c0bdf79b18dd |
| 本地子目录 | model-qwen2.5-14b | model-qwen2.5-32b |
| 权重分片 | 8 | 17 |
| 权重总字节 | 29,540,134,000 | 65,527,841,856 |
| 权重 GiB（字节/2^30） | 27.5114 | 61.0276 |
| 当前文件尺寸 | 全部匹配清单 | 全部匹配清单 |
| 本轮小文件哈希 | 10/10 匹配 | 10/10 匹配 |
| 本轮权重 payload 哈希 | 未重算；采用固定版本历史校验证据 | 未重算；采用固定版本历史校验证据 |

14B 全快照共 18 个文件、29,551,688,871 字节。`download-manifest.json` 保存每片官方 HF LFS SHA256 和历史实际 SHA256，全部一致；非 LFS 文件保存预期 Git blob SHA1 和实际 SHA256。`.download-metadata/READY.json` 标记 verified，18 个文件齐全。`CACHE_STATUS.md` 记录曾完成逐片流式复核。该 READY 文件保留搬迁前的清单绝对路径，当前对应清单位于上述共同根目录下，不能把旧路径当作新运行配置。

- 14B manifest：`model-qwen2.5-14b/download-manifest.json`
- manifest SHA256：`f2953e28148448d8bd384cfadb3656ca28fd0ce8eca2c92e46ba35014b1cf961`
- 官方固定 revision 元数据：`model-qwen2.5-14b/.download-metadata/huggingface-revision-files.json`
- 元数据 SHA256：`f6ba26856c9a21514e0580d563dc6fdf2858af08437e76e53321445766c73a12`
- 32B manifest：`download-qwen32b-range-20261024/verified-manifest.json`
- 32B manifest SHA256：`944c8b42d6fcd9c363ea35de8272a812dfd856f57b85e7bc074624881071b932`

文件级证据：`/tmp/egab-existing-model-check-20261110.json`。本轮新核验覆盖当前尺寸和所有小文件哈希，不应表述为“本轮重新验证了整套权重”。

## 与现有运行时的相容性

已有固定镜像：`vllm/vllm-openai@sha256:fc56161ee42a011aeee78b65d0a81b6683c7d04402fd40503d14d4d6c98f07cb`。既有 `.runtime2` 动态预检记录包含 Python 3.12.13、torch 2.11.0+cu130、Transformers 4.50.1、ALFWorld 0.4.2、TextWorld 1.7.0、accelerate 1.6.0；本轮没有重跑动态预检。

两模型的当前配置都声明 `architectures=["Qwen2ForCausalLM"]`、`model_type="qwen2"`、BF16 权重、最大位置 32768。14B 为 48 层，32B 为 64 层；均为 hidden size 5120、40 个 attention heads、8 个 KV heads。配置中的 `transformers_version=4.43.1` 是保存版本标记，不应直接当作最低版本保证。

现有安装源码已核对：

- `.runtime2/lib/python3.12/site-packages/transformers/models/auto/configuration_auto.py:249` 注册 `qwen2 → Qwen2Config`。
- `.runtime2/lib/python3.12/site-packages/transformers/models/auto/modeling_auto.py:573` 注册 `qwen2 → Qwen2ForCausalLM`。
- `.runtime2/lib/python3.12/site-packages/transformers/models/qwen2/modeling_qwen2.py:374–375` 声明 FlashAttention2 和 SDPA 支持。
- 下载的作者 README 明确提醒 Transformers `<4.37.0` 会发生 `KeyError: qwen2`。

因此，架构、配置映射和 SDPA 的静态相容性有直接证据。实际加载、峰值显存、速度、任务生成仍未测试。当前 EGAB runner 使用 FP16、SDPA、禁用 cuDNN SDP；复现应保留同样的已声明精度与后端，不把模型配置默认 BF16 误写成实际执行 dtype。

## 必需的独立元数据适配

现有 `scripts/benchmark_alfworld.py:275,326` 从 pilot-plan 取 model ID/revision；`:1439–1449` 从 model-path 和 hf-pinned-tree 取本地目录并逐片校验，然后加载模型。旧 pilot 描述的是 7B，不能只把旧 `model-path.txt` 改指 14B，也不能覆写冻结输入。

新的独立 pilot 元数据至少需要：

1. 正确的 14B ID/revision，其他任务与设置保持原样。
2. 只读指向已完成缓存的 model-path。
3. 与当前 runner 格式一致的固定权重树。
4. 只读复用原有 data、prompt、upstream 配置与源码资产。

14B 官方元数据以 `siblings[].rfilename` 和 `lfs.sha256` 表达文件名与哈希，runner 读取 `path` 和 `lfs.oid`；需明确转换并核对，不能直接复制 JSON 充当兼容格式。新运行加载前，应按固定官方哈希重新完整验证权重。

## 资源快照与运行条件

快照时间：`2026-11-10T14:53:35.099747+00:00`（北京时间 2026-11-10 22:53:35）。来源：`/tmp/egab-existing-model-resource-check-20261110.json`。

| GPU | UUID | 总显存 MiB | 已用 MiB | 空闲 MiB | GPU 利用率 |
|---|---|---:|---:|---:|---:|
| 0 | GPU-7bd582d9-e6a8-4633-103b-b7e5febfd59e | 143771 | 129127 | 14030 | 0% |
| 1 | GPU-33381ed8-c897-351a-705f-998bd78f3cab | 143771 | 34031 | 109126 | 100% |

GPU 1 有约 106.57 GiB 显存余量。静态权重尺寸表明 14B 有充足余量，32B 也能放入权重，但 KV cache、activation、实际延迟须由 smoke 确认。GPU 0 的空闲显存不足以满足这套 FP16 14B 权重。GPU 1 有现有忙碌工作负载；不应停止它或把并发条件下的耗时解释为公平效率对照。

已有磁盘检查记录约 55 GB 空闲、使用率 99%。复用并只读挂载现有缓存，避免复制或下载模型。

已完成实验给出的运行约束：直接使用 `/usr/bin/docker`；显式设置 `CUDA_VISIBLE_DEVICES` 与 `NVIDIA_VISIBLE_DEVICES` 为 GPU 1 UUID，并核对容器可见设备。之前仅传 `--gpus device=UUID` 经包装器仍曾暴露两张卡。FastDownward 需要可执行 scratch；2 GiB `/tmp` 在第 62 集容量耗尽，8 GiB tmpfs 已通过 108 次 reset 探针且 v3 完成 108/108。后续应继续使用 8 GiB scratch，不回退到 2 GiB。

## 最小复现建议

- 先做既有 3 个已暴露任务 × absent/front/tail 三臂的功能 smoke；它只用于验证执行完整性、资源与运行速度，不按成功率筛选任务或调参。
- 正式复现继续原 36 任务 × 三臂，共 108 集；actor 与 helper 一并换成 14B，符合当前共享同一模型的 runner。只换 helper 不能替代骨干复现。
- 保持 controller、notice 正文与位置、任务池、顺序、seed、预算与主分析；模型身份采用新固定 revision，新建 campaign ID，保持 8 GiB scratch 与只读模型挂载。
- 新 preflight 完整核验权重；smoke 确认当前共享 GPU 条件下的可用运行时间。共享 GPU 下的 wall-time 效率仅作描述。
- 明确报告“Qwen2.5 家族内规模/骨干复现”。这不是跨家族泛化，也不是新的未暴露任务确认；两个模型复用同一 36 任务，不能计成 72 个独立任务。

本审计只交付可行性判断。没有启动第二模型实验，没有改动冻结记录或仓库。
