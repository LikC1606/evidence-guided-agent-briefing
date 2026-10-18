# TicToc：相关规则与其余技能材料的冻结对照

2026-10-09，首次模型调用前冻结。接续缓存、Word、对话图三个案例；本轮不修改旧评分、旧提示或旧轨迹。

## 问题和范围

同一真实事务trace上，相关协议/版本规则、其余背景流程，以及整包材料，分别能否改善不必要abort的精确识别？此前“规范显式化×技能”的因素不能在此可靠分离，故不沿用该因果命名。

固定SkillsBench commit `9a1f4dd5f7659f75707435da3ce854b6e48321d1`，任务 `tictoc-unnecessary-abort-detection`。原trace包含597,560条write、23,677条abort，19,316个abort事务，评分目标3,216个事务。一个trace是一个任务；两次重复不算两个独立任务。研究者在选择材料前已读oracle与评分器，须披露该选择偏差。

## 干预

所有组获得同一原任务、两文件各前两行预览、完整原trace和相同Python执行能力。无输出答案、参考代码、评分文件、从oracle新写的精确判定式或任务澄清。

| 组 | 提供的先验 |
| --- | --- |
| A | 无材料。 |
| B | 任务列出的三个技能的全部SKILL.md与全部20个引用文档，原文内联。称为完整文档包，不称完整原生技能环境。 |
| C | 原文抽取：`representative-protocols.md`中的完整TicToc节，加`object-version-history.md`、`timestamp-and-ordering-fields.md`、`validation-and-abort-records.md`全文。 |
| D | B去掉C的这些原文段落，其余原文全部保留。路由和其他背景仍可能含TicToc提示，不能称为完全无相关知识。 |

C由字段语义、版本有效区间与abort解释三个需求选取；未根据本轮模型结果选择。四组任务说明一致。内联材料不是模型自行检索；B/C/D的长度不同，也没有等长安慰剂，因此材料内容与阅读长度无法完全分离。C包含知识和推理方法，不能称“纯规范”。D也不是“纯流程”。完整文档包涉及多个并发协议，可能产生干扰，但不预设其损害。

## 运行和停止

每组2次，共8条独立会话轨迹。使用Random(20261011)在每个重复内随机四组次序，冻结manifest和所有prompt的sha256后才调用。使用现有47服务和配置模型 `gpt-6.1-sol`、Responses streaming、low reasoning、最多6144输出tokens。每轨迹最多3轮完整程序生成；仅运行错误或输出无法读取可反馈修复，正常运行后立即评分，不反馈正确性，不重试错误答案。所有组均为缩减的生成→执行→运行错误修复harness，不是BenchFlow原生agent复现。

同一镜像、无网络、只读trace、1GiB内存、64进程、90秒/程序；host不支持CPUquota，四组均不设置。参考程序在此资源下3.3秒完成，峰值约243MiB。生成程序只在容器执行；独立可信参考和上游可信评分脚本可读答案，模型容器不可读。

每逻辑请求仅允许无文本、无output且明确`gateway_concurrency_limit`失败时20秒后重发相同payload，最多额外2次。每次响应独立留存，成功不重发；其他服务失败停止并保留，服务错误不记作任务错误。超出预定8条不加样本、不换模型、不调prompt。

## 审计和指标

调用前须满足：原oracle输出精确等于上游expected；独立的按access顺序扫描算法输出也相同；独立hard/necessary-soft集合与原生评分器一致。原生pytest三项检查格式，`test.sh`随后调用实质`score_outputs.py`，不能只读pytest就断言无实质评分。

主指标为完整集合精确相等；辅助报告TP/FP/FN、precision/recall，以及hard/necessary-soft/non-abort误报。逐项调用未修改的原生格式测试、同源分类和policy-ladder函数，另列其阶梯reward，不将其当连续能力量。该过程复用完整实质评分逻辑，但没有运行test.sh的联网pip与CTRF包装。

后续只做观察后错误定位，标记为诊断，不修复输出后计入成功，不从同trace切片制造独立样本，不把gold标签加进材料。目标只识别本任务上哪些公开材料改变策略与精确结果，不证明真实系统的反事实可提交性，也不证明跨任务规律或论文创新。

## 交付

保存source下载记录、trace审计、原文材料拆分、冻结manifest、preflight、每次请求payload/SSE/响应/生成代码/执行日志/评分和8条汇总。结束后写结果与对EGAB的有限启示，无增益同样报告。
