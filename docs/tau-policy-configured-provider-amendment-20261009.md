# 八题筛选的配置通道补充协议

本批次首次实验请求前固定。保留原 paired-screen 的 manifest、协议和所有失败记录；原 glm-flash 未产生实验回答。新目录 paired-screen-configured-provider 独立保存，不把改通道视为原失败请求重试。

已核验本地 47 provider：wire_api=responses，requires_openai_auth=true；auth.json 的凭据分组模型列表为 gpt-5.6-sol、gpt-6-astra、gpt-6.1-sol，不支持 glm-flash。环境 WESTLAKEHPC_API_KEY 的 GLM/DeepSeek 请求返回 upstream_error。使用 auth.json、配置中的 gpt-6.1-sol 和 Responses 流式请求已得到 completed/OK。官方文档搜索和两个官方页面获取均尝试过，页面返回403；通道可用性依据实际响应，不声称从无法读取的官方文档确认。

新批次使用当前配置的 base_url、model、auth.json，reasoning effort=low、stream=true、store=false、4096 output token 上限、一次尝试、90秒网络超时与180秒整体上限。不得记录凭据值。所有 SSE 原始事件在最多2MB内保存，必须见 response.completed 后才作有效响应；中断、失败、截断标记保存，不能无声重新发送。

题目、三组定义、300英文单词上限、客户、状态响应、ask/inspect/recommend/diagnose格式和局部判分沿用原冻结输入。这个批次是同一配置模型的内部配对比较，不能当作glm-flash复现或跨模型收益。仍只看产品标签与已解决前提，不声称验证推荐解释的完整正确性。

执行顺序改为先跑8题full，若局部process_success不足5题，保存结果并停止筛选，不生成摘要。通过后生成每题的普通/结构摘要（最多16请求），再运行压缩组（最多48 agent请求）；包含full最多72 agent请求、16生成请求，总实验预算88。启动复用本轮已完成的一次configured stream readiness（不再次调用），含该检查总89。异常停止全批；不使用其他模型替代失败格子。

所有请求和结果落盘。完成三组以后，人工核对自然摘要中是否遗漏条件关系；只在“不同政策族至少两例full成功/普通摘要失败，相关遗漏能复核，结构组恢复且无等量新增失败”时才扩大。若信号不足则停止这个主张。token分别报告压缩生成和agent执行，不只报告较短输入；一次预生成不能无依据当作免费成本。
