# AutomationBench：原生 Agent 与 EGAB 顾问的完整对照

检验同一个 Agent 接入 EGAB 后能否完成更多工作流。使用 AutomationBench 原版公开评测集全部 600 题。原版直接使用官方 API 工具；顾问版另外提供开题时的两条以内资料节选、可选的预测登记和证据回查。每题从新的环境和记录起步，顾问不暂扣原生请求，不代为读取或重试。[顾问约定](decisions/0015-egab-advises-the-host-agent.md)

当前[选用 Qwen2.5-7B-Instruct（BF16）](decisions/0017-use-7b-for-current-adviser-run.md)。原版和顾问版都在物理 GPU 0 上从头运行：同一道题使用相同初态、相同权重与 Hermes 工具解析器，温度 0、seed 42、每题最多 50 轮、每轮最多输出 768 token。两组均用 2 倍 YaRN 把模型的 32,768 token 上下文扩展至原定的 65,536。只向顾问提供公开 API 文档和本题获得的证据；本轮没有额外的业务手册。两组在同一端点并发运行，墙钟时间差不用来判定速度增益。

主要指标是同题配对的官方任务成功率之差，报告获益和退步题数、分领域重采样的 95% 区间和精确 McNemar 检验，同时报告 partial credit、调用数和 token。按需回查、预测登记与实际提醒另计；总成功率的差异属于整个顾问系统。

[7B 实时进度](/data/lzh/workspace/outputs/research/egab-automationbench-advisory-qwen25-7b-20261123/status.md) · [实验配置](/data/lzh/workspace/outputs/research/egab-automationbench-advisory-qwen25-7b-20261123/campaign.json) · [600 题清单](/data/lzh/workspace/outputs/research/egab-automationbench-advisory-qwen25-7b-20261123/public/manifest.json) · [工具调用和长输入校验](/data/lzh/workspace/outputs/research/egab-automationbench-advisory-qwen25-7b-20261123/live-tool-check.json)。只有 600 对任务的共 1,200 个终态全部用官方评分器复核后才报告总体差异。

[27B 实验已停止](/data/lzh/workspace/outputs/research/egab-automationbench-advisory-qwen38-27b-20261123/status.md)，留下原版 6 条、顾问版 5 条轨迹，其中 4 题已配对。它们不计入 7B 结果，也不能用于判定哪种参数规模更好。

早期的 [4B 顾问实验](/data/lzh/workspace/outputs/research/egab-automationbench-advisory-full-20261123/README.md)曾复用同权重的原生对照；该实验的轨迹单独保留，不计入本次比较。
