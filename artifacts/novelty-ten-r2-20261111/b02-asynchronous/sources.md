# B02 原始来源与实际阅读范围

所有网页检索只用于发现；以下结论来自保存的 PDF 正文窗口和本地实际源码/日志。
抓取全文不代表逐页精读。URL 为成功 read 返回的 citation_url；版本由 PDF 页眉核实。
检索采用 direct 公共渠道；未调用模型、GPU 或付费模型 API。OpenReview 一处只返回浏览器 challenge，不算论文阅读。

## 1. AsyncThink

- 标题：The Era of Agentic Organization: Learning to Organize with Language Models。
- URL：https://arxiv.org/pdf/2510.26658
- 实际 PDF：2510.26658v1，2025-10-30；22 页。
- 读到：§2.1–2.4（p3–4），§3.1–3.2（p4–6），§4.1（p6–7）；开篇摘要只用于背景。
- 决定性原文："At the same time, the organizer continues its own execution"；
  "if the worker is still running, the organizer pauses its decoding process until the worker returns results."
- §2.2：Join 把 worker 结果追加当前 organizer 上下文。§2.1 固定 agent pool 以公平比较。
- §4.1：critical-path latency 是 "a theoretical lower bound on inference time"，抽象掉引擎和硬件。
- 边界：未审代码、未逐页核全部实验/附录；不能据未读内容主张其缺某策略。
- 本地 provenance：REF-66399D962F9251AD；SHA256 `b4b5f70a0cb57a13c6added67a8902c87a906f9ebbfa0c439f0ae53faa496167`。
- 快照：143913b82acf0e7786f95c856e713628d14bc883da6e6c274e6e112764f1c6cb；正文 L157–389 为主要窗口。

## 2. HANDRAISER

- 标题：Learning to Interrupt in Language-based Multi-agent Communication。
- URL：https://arxiv.org/pdf/2604.06452
- 实际 PDF：2604.06452v2，2026-08-14；COLM 2026；23 页。
- 读到：§2.1–2.2（p3–4），§3.1–3.3（p4–5），结论局部；未逐表核验 headline 32.2%。
- 决定性原文："This can reduce the cost of the current round but often leads to more rounds overall or lower task performance."
- 方法：speaker 分 chunk，listener 每 chunk 判断；树 rollout 估计后续整段互动的任务表现与生成 token，训练 Yes/No 中断策略。
- §3.2：正标签要求相对不打断，预期成本下降且任务表现不下降。
- §3.3：生成 token 作为通信延迟 proxy，讨论 cache、同网延迟与 one-token 判断成本。
- 边界：该方法并非主 actor 执行环境动作时的完整异步 helper 研究；不能把未来价值思想当新贡献。
- 本地 provenance：REF-CF801959A137D047；SHA256 `e3e354ba4ac7d66dc540a35fb105a4eb8a488a8a4e65d7d71e65bd6cf8b721f2`。
- 快照：cfc91dc7baad7055c7ad1bbca8cf465d34416cfea9ca212d709da1e03b326b33；正文 L145–435 为主要窗口。

## 3. Speculative Interaction Agents

- 标题：Speculative Interaction Agents: Building Real-Time Agents with Asynchronous I/O and Speculative Tool Calling。
- URL：https://arxiv.org/abs/2605.13360v2
- 实际 PDF：2605.13360v2，2026-05-14；17 页；preprint。
- 读到：§2.1 末尾、§3.1–3.2（p4–6）、§4.2–5.4（p7–9）和结论；未审完整实现/附录数据。
- 决定性原文："we halt the model's generation and inject the updated information"；
  "If there were any tool calls which depended on the output of the cancelled tool call, these are also cancelled."
- §3.2：按同 ID 修改，REMOVE 取消；尚未注入的无效观察丢弃并注入 cancel 消息；提供 current plan hints。
- §3.2：读工具可推测执行，写工具经人工分类后延迟到 commit point；此为已实现机制，不是 future work。
- §5/表1–2：原文报告 1.3–2.2× 延迟提速伴随一定准确率下降；不能写成普遍无损提升。
- §5.2：HotpotQA 实际工具延迟；TinyAgent 用 0.5–1 秒均匀模拟延迟。未读到全面总 token 账单，不能自行补齐。
- 边界：输入主要来自 user/environment，不等于已验证 helper 旧建议的反证再利用。
- 本地 provenance：REF-042591BE81F87337；SHA256 `dade575c4da47907765a5fce2b313defb0cdddbdcbccf48e24d0ef36b11218d9`。
- 快照：30a0cd6c4d00713e8ba516961b4e30f91ed8853ad21ab82e9e06af34b3aa7559；主要正文窗口 L185–405、L450–650。

## 4. AsyncLM（较早但直接的基础近邻）

- 标题：Asynchronous LLM Function Calling。
- URL：https://arxiv.org/abs/2412.07017
- 实际 PDF：2412.07017v1，2024-12-09；14 页；preliminary work。
- 读到：§3.1–3.2（p3–4）正文；摘要/§5.4/§6.2 局部窗口；未核整个评测或 LPT 最优性证明。
- 决定性原文："Any interrupts that occur during a critical section are queued and inserted when the flag is set to true."
- §3.1：函数调用不阻塞 token stream；§3.2：INTR 传回结果、TRAP 等待依赖；生成函数块时禁插中断。
- 因而排队、语法边界、安全暂停本身均不能作为新 helper 调度算法。
- 本地 provenance：REF-BAD11E3FABE67C03；SHA256 `1f44b7c70cbd37d272a50e24b3f2a59934ebeabd74f82aa32fa38402135c146b`。
- 快照：5388a24268230a4e4b0baaa0819f6621e90e5cd2f85252f3aa56921adc49cfc2；主要正文 L305–440。

## 本地原始证据

- 只读主仓：`/home/lzh/workspace/projects/agents/research/egab/scripts/collaboration_agent.py`，L534–643、L777–825。
- 源码 SHA256：`106a068495a7efb1fbfd2303e35a22c5f2354822b0e5aee4e6d48902cc0ec2b4`。
- 两个输入 run 路径、216 个文件的 SHA256、统计口径均在 raw-result.json；由 probe.py 复算。
- 本轮只检查事件交错与同步调用路径，不做 helper 文本正确性标签，不把历史调用作为新实验。
- 初版 probe 的 request_id schema 错误已修正；错误输出明确保留，不作为事实证据。

## 未完成读取与检索边界

- https://openreview.net/pdf?id=B7yFidWcay 实际返回 challenge；未读到对应方法，不能引用其策略。
- 后续公开检索找到 SpecEyes，但没有读正文，不列入方法覆盖。
- 无搜索命中不证明新颖；本轮只覆盖四个最近机制近邻，未声称系统性穷尽异步 agent 文献。
