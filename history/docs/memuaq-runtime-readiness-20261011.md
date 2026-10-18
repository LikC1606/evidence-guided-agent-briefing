# MemUAQ 运行条件记录

2026-10-11。本轮沿用[论文扩展协议](memuaq-evidence-extension-protocol-20261011.md)，没有新增远程聊天生成、真实训练轨迹或测试 episode。

## 已完成

- 原仓库自带的离线 smoke 流程执行成功。它使用 scripted client 和离线测试环境，只证明代码流程能运行，生成的指标不是研究结果。
- 在已有 `.conda/envs/air-p100` 中找到 PyTorch、Transformers、OpenAI SDK，无需新安装依赖。先前将虚拟环境 Python 解析到基础解释器的检查遗漏了环境包，现已用环境原路径纠正。
- 本地缓存的 `Qwen3-Embedding-0.6B` 能在 CPU 上生成有效的 1024 维、L2 归一化向量。固定权重版本为 `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3`。
- 新增[本地 embedding 服务](../scripts/serve_memuaq_embedding.py)，兼容 OpenAI 的 float／base64 embedding 输出。**使用 MemUAQ 原始 `OpenAICompatibleClient.embed` 实际取得两条有效向量**，不需要修改作者客户端。
- 在[配置目录](../artifacts/memuaq-extension-20261011/runtime-configs/)准备 KUQ／UAQFact × No-memory／Human Hint／AWM 共六份配置，使用原仓库加载器逐份验证。真实密钥仅引用 `WESTLAKEHPC_API_KEY`，未写入配置。

[运行检查记录](../artifacts/memuaq-extension-20261011/runtime-readiness.json)包含客户端验证、向量维度、服务代码哈希与离线检查路径；[初次 embedding 检查](../artifacts/memuaq-extension-20261011/embedding-check.json)另存依赖版本及权重信息。

## 设置差异须保留

根据用户最新指定，当前开发配置使用 `deepseek` 作为 agent 和记忆提取模型、`glm` 作为评价裁判，均走已配置的 `http://47.114.62.223/v1`。接口公布的可用名称是 `glm`，没有 `glml`。各组固定温度 0、输出上限 4096、SDK 重试 0。此前配置使用 flash 别名，但尚未进行真实聊天调用；本次更换没有混合实验结果。原论文的模型与裁判不同。AWM 训练中的成功判定仍按上游代码使用 acting agent 的模型，不能把训练判定和最终评价裁判混为一谈。

本地 embedding 是 Qwen3 的 **0.6B** 版本，论文示例是 **8B**。开发阶段明确记录这一替换，不能报告为原论文分数复现。服务采用左 padding、last-token pooling、L2 归一化、最大长度 1024，不额外添加 query instruction。向量有限且归一化只验证接口与数值有效，不证明记忆检索质量；正式比较前仍需审查检索出的工作流。

六份配置复用固定的 24 条 KUQ 训练输入及两组各 24 条测试输入，AWM 指向同一份待构造的 `frozen-kuq-awm.json`。**记忆库尚未生成。** 配置可加载并不等于测试可运行。

## 当前阻塞

47 地址的模型列表可访问，公布的六项均为聊天模型。embedding 依赖已通过本地服务解决。

Wikipedia 的原 API、移动域名和网页入口请求超时；官方 Wikimedia 搜索与页面接口也超时。原配置中的 58887 代理没有监听，另一个 18080 服务不支持 HTTPS CONNECT。当前 18081 代理对 Wikipedia 返回 CONNECT 200，但后续请求仍得不到有效 API 内容：**通道建立不等于取得证据。** [部分传输探测原始记录](../artifacts/memuaq-extension-20261011/transport-probes.json)和[此前可用性记录](../artifacts/memuaq-extension-20261011/availability-check.json)保留。

没有用检索摘要、替代网页、模型记忆或假环境填补这个缺口，也没有让工具异常成为“不可回答”的标注或拒答案例。没有启动付费训练或测试。临时 embedding 服务在客户端验证成功后退出，退出码为 137，原因尚未核实；它目前没有运行。已验证接口兼容和一次实际推理，持续运行稳定性仍待确认。

## 恢复执行的入口

先在同一运行环境取得原 `WikipediaClient.page` 与 `search` 的有效真实响应，再进行真实模型门槛检查；需保留原请求／回复，并将空内容、输出截断和工具异常单列，不能沿用原 agent 的文本 fallback 将交付故障解释为行为结果。

从项目根目录启动 embedding 服务：

```bash
../.conda/envs/air-p100/bin/python scripts/serve_memuaq_embedding.py
```

服务运行且 Wikipedia 恢复后，可用原生 CLI 构造已固定的 KUQ 记忆库：

```bash
PYTHONPATH=artifacts/memuaq-extension-20261011/upstream/src \
  ../.conda/envs/air-p100/bin/python -m memuaq memory build \
  --config artifacts/memuaq-extension-20261011/runtime-configs/experiments/kuq-awm.yaml
```

这条命令会产生真实模型调用，目前没有执行。不能直接启动三组大批比较：先确认模型在原生文本 ReAct 格式下正常交付、能完成真实工具交互，然后记录冻结记忆库的实际内容及来源，再运行三组比较。

后续用户要求实测模型，已完成[两次真实接口与协议测试](memuaq-model-test-20261011.md)：DeepSeek 的 ReAct 动作和 GLM 的裁判 JSON 均通过原解析器，共 877 tokens。请求 `glm` 时服务返回 `glm-flash`；实际模型字段需保留。原 Wikipedia 页面与搜索仍超时，真实工具交互尚未完成。

## 2026-10-12：Wikipedia 访问已验证

用户指出应使用 `127.0.0.1:17897`。此前测试继承的环境代理为 `127.0.0.1:18081`，因此此前的超时结论不适用于新代理。17897 配合默认 requests User-Agent 时页面和搜索均返回 403；改用明确的研究客户端 User-Agent 后，用未修改的 `WikipediaClient` 和注入的 HTTP Session 成功读取 `Venus` 正文（60,428 字符），并搜索到 `Venus`、`Venus in fiction`。后续任务使用这个代理及 User-Agent，不改全局环境。没有新增模型调用，embedding 服务持续运行能力仍待核实。[实际客户端验证记录](../artifacts/memuaq-extension-20261011/wikipedia-proxy17897-20261012-tn1rmcaa/verified-client.json)保留。
