# 旧 C-only 全量：公开原生结果与成本账本

`c-only-population-memory-20261025` 已完成 40/40。本次使用运行启动时冻结源码，不能作为当前修复验收。
原生结果只通过 `public_result_record()` 读取 identity/index/success/reward；未读取终局反馈、答案或私有评分字段。题号按文件名使用 0-based。

| 指标 | 复用 baseline | 旧 EGAB C |
|---|---:|---:|
| native success | 4/40 | 2/40 |
| 平均 native reward | 0.046665 | 0.0333325 |
| QUERY 总数 | 406 | 419 |
| 模型调用 | 457（历史） | 826（Actor 606 / helper 220） |
| tokens | 534,200（历史） | 3,746,463 |
| generation seconds 合计 | 220.634（历史） | 2092.757 |
| baseline 新调用 | 0 | 0 |

C 之外还有 2 次 preflight；本次合计新增 828 次已记录模型调用。usage 完整，C 的调用数、角色分布与 tokens 已与 calls 日志逐字段核对。
baseline provenance 为 reused，cost_is_historical=true；其历史成本不计入本轮新增成本。GPU 费用未记录，不能记为零；generation seconds 是调用耗时之和，不是整个运行墙钟时长。

相对历史 baseline，native success 新增 q04，丢失 q05/q08/q22，保留 q27。q27 的 reward 从 0.5333 变为 0.8。单轮结果不支持稳定收益结论。
native success 与 reward 分别照录，不把 success=true 擅自改写成 reward=1，也不将公开聚合观测当作参考答案。

| q | 原生 instance_id | baseline success/reward | C success/reward | C Actor/helper 调用 | C tokens |
|---:|---|---|---|---:|---:|
| 00 | 1 | false/0.0 | false/0.0 | 12/5 | 60,600 |
| 01 | 5 | false/0.0 | false/0.0 | 12/11 | 149,007 |
| 02 | 3 | false/0.0 | false/0.0 | 12/3 | 44,617 |
| 03 | 12 | false/0.0 | false/0.0 | 11/2 | 34,582 |
| 04 | 4 | false/0.0 | true/0.5333 | 14/9 | 128,558 |
| 05 | 14 | true/0.3333 | false/0.0 | 18/5 | 69,320 |
| 06 | 19 | false/0.0 | false/0.0 | 17/1 | 37,013 |
| 07 | 15 | false/0.0 | false/0.0 | 15/10 | 192,918 |
| 08 | 16 | true/0.3333 | false/0.0 | 17/6 | 102,326 |
| 09 | 6 | false/0.0 | false/0.0 | 12/9 | 137,911 |
| 10 | 17 | false/0.0 | false/0.0 | 17/4 | 77,614 |
| 11 | 10 | false/0.0 | false/0.0 | 12/5 | 72,807 |
| 12 | 13 | false/0.0 | false/0.0 | 12/11 | 165,168 |
| 13 | 20 | false/0.0 | false/0.0 | 18/1 | 36,264 |
| 14 | 7 | false/0.0 | false/0.0 | 19/3 | 58,914 |
| 15 | 11 | false/0.0 | false/0.0 | 16/8 | 94,620 |
| 16 | 18 | false/0.0 | false/0.0 | 19/10 | 237,043 |
| 17 | 9 | false/0.0 | false/0.0 | 18/2 | 41,073 |
| 18 | 2 | false/0.0 | false/0.0 | 22/4 | 109,995 |
| 19 | 8 | false/0.0 | false/0.0 | 18/8 | 127,987 |
| 20 | 114 | false/0.0 | false/0.0 | 14/9 | 153,334 |
| 21 | 119 | false/0.0 | false/0.0 | 14/4 | 52,235 |
| 22 | 103 | true/0.6667 | false/0.0 | 17/1 | 30,063 |
| 23 | 112 | false/0.0 | false/0.0 | 18/10 | 161,752 |
| 24 | 101 | false/0.0 | false/0.0 | 18/1 | 37,123 |
| 25 | 113 | false/0.0 | false/0.0 | 17/6 | 80,688 |
| 26 | 105 | false/0.0 | false/0.0 | 19/1 | 39,157 |
| 27 | 110 | true/0.5333 | true/0.8 | 5/4 | 31,735 |
| 28 | 108 | false/0.0 | false/0.0 | 12/4 | 51,065 |
| 29 | 106 | false/0.0 | false/0.0 | 19/11 | 199,178 |
| 30 | 115 | false/0.0 | false/0.0 | 10/5 | 70,688 |
| 31 | 118 | false/0.0 | false/0.0 | 20/1 | 43,382 |
| 32 | 109 | false/0.0 | false/0.0 | 16/3 | 53,669 |
| 33 | 107 | false/0.0 | false/0.0 | 12/7 | 107,045 |
| 34 | 120 | false/0.0 | false/0.0 | 18/6 | 106,060 |
| 35 | 117 | false/0.0 | false/0.0 | 14/8 | 125,055 |
| 36 | 104 | false/0.0 | false/0.0 | 8/3 | 37,004 |
| 37 | 111 | false/0.0 | false/0.0 | 13/4 | 62,337 |
| 38 | 102 | false/0.0 | false/0.0 | 12/5 | 92,055 |
| 39 | 116 | false/0.0 | false/0.0 | 19/10 | 234,501 |

逐题完整数值、公开结果文件 SHA256、baseline 来源与成本核验保存在 `c-only-final-public-ledger.json`。
本账本不修改原始 result、旧运行或现有逐题实验账本；当前源码验收继续使用后续冻结的逐题尝试。
