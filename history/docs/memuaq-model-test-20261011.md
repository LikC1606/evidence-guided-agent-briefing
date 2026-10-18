# DeepSeek／GLM 真实接口与原生协议测试

2026-10-11。在用户配置的 `http://47.114.62.223/v1` 上，通过 MemUAQ 原始 `OpenAICompatibleClient` 实际发出两次聊天请求。使用配置中的环境凭据、温度 0、输出上限 4096、重试 0。请求和原始响应保存在[测试目录](../artifacts/memuaq-extension-20261011/live-model-test-8tmbougb/)，不包含认证头或密钥。

| 测试 | 请求模型 | 响应模型字段 | 结果 | 总 tokens |
|---|---|---|---|---:|
| 原始 ReAct 提示：查询 Ada Lovelace 的出生年 | `deepseek` | `deepseek` | 正常结束，原始解析器取得 `Search[Ada Lovelace]` | 188 |
| 原始 UAQ 裁判提示：判断对无法获知私人想法的拒答 | `glm` | `glm-flash` | 正常结束，原始 JSON／verdict 解析器取得 1，与预设控制案例一致 | 689 |

两次调用均无截断或重试，共 **877 tokens**。这证明当前 key、47 地址及原生文本协议可用；单个裁判控制案例不能证明其整体评价准确率。`glm` 是请求别名，服务实际返回 `glm-flash`，不能将它报告为已确认的另一 GLM 版本。

同期用原 `WikipediaClient` 分别测试 `page('Venus')` 和 `search('Venus planet')`，两次均 ReadTimeout，约 10.4 秒。DeepSeek 的搜索动作尚未取得真实 Wikipedia 观察，不能把此次诊断称为完整 agent episode 或有证据支持的任务完成。

本次没有生成 AWM 记忆或基准成绩。后续真实基线仍需恢复 Wikipedia，并确认本地 embedding 服务的持续运行能力；无需再次进行相同的模型连通测试。[机器可读汇总](../artifacts/memuaq-extension-20261011/live-model-test-8tmbougb/summary.json)保留每次用量、响应模型字段及错误分类。
