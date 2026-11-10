# EGAB 顺序修复后完整数据库 benchmark（2026-10-25）

完整 B/C 复验及独立验收已结束：baseline / B / C 为4/40、1/40、2/40，仍未超过baseline；新增baseline调用0。结果与费用见 [review.md](review.md) 和 [verification.json](verification.json)，原生安全汇总见 [run/analysis.json](run/analysis.json)，逐题公开统计见 [trajectory-diagnostics.json](trajectory-diagnostics.json)。

本次冻结 q22 → q35 → q39 开发后的生产源码，运行 CL-BENCH Database Exploration。protocol 11、brief 模式、run_index=0、seed=42。B（每题丢弃经验）和 C（跨题保留经验）各从原生第0题运行40题；每个 run/arm 新建空经验库，C 不载入单题开发或历史运行经验。

actor 为原 Qwen2.5-7B-Instruct，helper 为 Qwen2.5-14B-Instruct（revision `cf98f3b3bbb457ad9e2bb7baf9a0125b6b88caa8`），上下文均为24576 token。本次继续14B配置以比较代码变化。B/C 仅启用公开证据 query guard，`semantic_assistance=false`，未启用入口控制臂；actor 自行执行 QUERY 和提交 ANSWER。

预算保持15 QUERY、24 actor调用、3 helper请求/6调用、每请求2步/20秒、512输出token及240秒任务期限。baseline 复用 `../pilot-v11-14b-20261024`，计划及结果固定在本目录 `baseline/`；runner 直接读取兼容的历史结果，新增 baseline 模型调用为0，历史费用单列。

复现使用冻结的 `source/scripts/benchmark_database.py`、离线 Docker 镜像 `sha256:fc56161ee42a011aeee78b65d0a81b6683c7d04402fd40503d14d4d6c98f07cb`、既有 `.runtime2` 和 GPU 0。actor/helper 均在 GPU 0、`--network none` 下运行；实际 worker 命令保存在 [run/launch.json](run/launch.json)。

```bash
/home/lzh/egab-core-research-20261016/clbench-database-20261022/.eval-runtime/bin/python -B \
  /home/lzh/egab-core-research-20261016/clbench-database-20261022/pilot-v11-ordered-fixes-20261025/source/scripts/benchmark_database.py run \
  --campaign /home/lzh/egab-core-research-20261016/clbench-database-20261022/pilot-v11-ordered-fixes-20261025 \
  --image sha256:fc56161ee42a011aeee78b65d0a81b6683c7d04402fd40503d14d4d6c98f07cb \
  --runtime /home/lzh/egab-core-research-20261016/benchmark-selection-20261022/.runtime2 \
  --gpu 0
```

以上记录本次启动入口；runner 排他创建 `run/`，已有运行不会被覆盖。冻结配置与输入哈希见 [plan.json](plan.json)，实际调用记录见 [run/calls.jsonl](run/calls.jsonl)。

启动前 `verify_snapshot` 校验冻结源码、上游、两份数据库、actor/helper 权重及复用 baseline 的哈希。数据库校验对象为冻结 `upstream/data/database_exploration/` 下的 `products.db` 和 `products_drifted.db`；runner 结束时没有再次调用该函数。结束后独立执行 `verify_full_run.py`，重新核对以上哈希、80份episode、评分与账本，结果为 `verified=true`，见 [verification.json](verification.json)。

这是已用于开发的固定40题序列。局部尝试及全部失败费用保留在 [开发记录](../ordered-semantic-fixes-20261024/review.md)，局部结果不与本轮完整成绩拼接。
