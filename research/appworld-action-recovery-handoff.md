# AppWorld 小 Qwen 动作恢复交接

截至 2026-11-21 16:48（北京时间），普通恢复、代码预填、原生登录助手和 9B 重新生成的对照均已完成。9B 对比同服务重新生成的对照，在完整 Test Normal 和 Test Challenge 分别多通过 8 道和 7 道。

本轮比较同一分页回执 Agent 在收到无法执行的模型回复时，能否恢复执行并通过官方评分。各组使用原版 AppWorld 0.1.0 任务，原生引擎 0.1.3.post1，种子 42，最多 30 次模型调用、每轮 1,536 个输出 token，单题 800 次 API 尝试和单元格 200 次原生调用。恢复组与原存档共用首次不可执行回复，再从下一轮实时生成。表中的任务差异区间来自 10,000 次配对场景重采样。仓库为 EGAB `main`，检视时 `HEAD` 为 `e97507d`，实验实现和本交接位于本地工作区。运行版本以各归档的 `frozen.sha256` 和 `run.json` 为准。

| Checkpoint | 完整分割 | 原存档 → 普通恢复 | 任务胜 / 负 | 任务差异 95% 区间，百分点 | 无法执行的回复 | 场景通过 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Qwen3.5-4B | Dev | 22/57 → 23/57 | 1 / 0 | [0.00, 5.26] | 24 → 6 | 5/19 → 5/19 |
| Qwen3.5-4B | Test Normal | 60/168 → 61/168 | 2 / 1 | [−1.19, 2.38] | 136 → 11 | 11/56 → 13/56 |
| Qwen3.5-4B | Test Challenge | 80/417 → 84/417 | 5 / 1 | [−0.24, 2.16] | 113 → 42 | 8/139 → 9/139 |
| Qwen3.5-9B | Dev | 26/57 → 28/57 | 3 / 1 | [−3.51, 10.53] | 121 → 12 | 5/19 → 6/19 |
| Qwen3.5-9B | Test Normal | 82/168 → 90/168 | 8 / 0 | [1.19, 10.12] | 237 → 31 | 13/56 → 16/56 |
| Qwen3.5-9B | Test Challenge | 130/417 → 138/417 | 8 / 0 | [0.72, 3.60] | 215 → 37 | 21/139 → 26/139 |

普通恢复六次与预填两次均记录退出码 `0`，八份冻结审计复算后与归档逐字节一致。预填只在完整 Dev 上测试，4B 和 9B 分别通过 23/57 和 28/57，逐题通过标记与普通恢复相同。4B 普通恢复的 6 条不可执行回复在预填后变为 4 条，9B 两臂均为 12 条。 [机制与原研究记录](appworld-empty-actions.md)

9B 同服务重新生成的两组对照均记录退出码 `0`。配对审计确认，两个分割各自共用首次不可执行回复的前缀，后续均实时生成。数字按重新生成的对照 → 恢复组列出。

| 完整分割 | 任务通过 | 任务胜 / 负 | 任务差异 95% 区间，百分点 | 无法执行的回复 | 触发后再次返回代码的任务 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Test Normal | 82/168 → 90/168 | 8 / 0 | [1.19, 10.12] | 238 → 31 | 11/22 → 22/22 |
| Test Challenge | 131/417 → 138/417 | 7 / 0 | [0.72, 2.88] | 206 → 37 | 14/24 → 24/24 |

Normal 和 Challenge 的场景通过分别为 13/56 → 16/56、21/139 → 26/139。模型调用分别为 3,059 → 2,912、9,298 → 9,174，API 尝试分别为 5,293 → 5,411、14,606 → 14,449。Challenge 在 16:48 收齐最后一道任务的官方评分，配对结果以完整审计为准。

4B 原生登录助手使用两次全新 Dev 运行，双臂均退出 `0`。逐题复核了 114 份官方评分及轨迹计数。开启助手后通过数为 24/57 → 23/57（6 胜 7 负，95% 区间 [−10.53, 7.02] 个百分点），场景均为 4/19，模型调用为 868 → 837，API 尝试为 2,414 → 3,337。这组结果覆盖 Dev，助手通过模拟器公开接口执行登录。

新版运行入口 `selective-page-receipts` 合用了普通恢复和三种读取缓存。4B 和 9B 在原版 Dev、Normal 和 Challenge 共完成 1,284 对固定回复回放，工具观察、原生请求日志、终态数据库和官方评分逐题一致。两套测试集的实际请求从 39,013 降至 36,891，减少 5.44%。4B 从头运行完整 Dev 时通过 21/57，先前无缓存实时对照通过 24/57，所有评分变化的题都从同一输入下的不同模型回复开始分叉。接手时可从冻结回放复算请求节省，后续实时比较可用同服务的多次配对运行来估计推理波动。[运行和复现说明](appworld-selective-pages.md#pagination-receipts-with-action-recovery-and-read-reuse) · 组合模式审计（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-selective-page-receipts-20261121.4NMyMw3D/aggregate.json`）

## 归档与复算

保留四个归档内的冻结源、退出文件、完整 `results.json`、逐题轨迹和原生评分；运行产物留在实验目录。原存档对照位于 `egab-appworld-qwen-small-20261120.jug4xb6G`。本交接是本地研究记录。

| 归档（`AW_ARCHIVE` 下） | 结果和审计 |
| --- | --- |
| `egab-appworld-receipt-action-recovery-20261121.GbZ1tEF2` | 各 `模型/分割/audit.json`。用 `audit.sha256` 校验冻结分析脚本。 |
| `egab-appworld-receipt-code-prefill-20261121.AaM6H8jf` | 两款模型 `dev/audit.json`。用普通恢复的冻结分析脚本与预填的冻结运行脚本复算。 |
| `egab-appworld-native-login-helper-20261121.KiZQAv9w` | `qwen3.5-4b/dev/{control,helper}.exit` 和两臂的原生分数。 |
| `egab-appworld-receipt-live-control-20261121.FceFL4Po` | `qwen3.5-9b/{test_normal,test_challenge}/paired-audit.json`，同目录记录退出状态。 |

在仓库根目录设置 `AW_ARCHIVE` 为上述归档所在目录，执行以下命令复算 Challenge。审计验证两臂覆盖全部 417 道题，并核对共享前缀和原生评分。将 `AW_CASE` 改为 `qwen3.5-9b/test_normal` 可以复算 Normal。

```bash
AW_CASE=qwen3.5-9b/test_challenge
AW_RECOVERY="$AW_ARCHIVE/egab-appworld-receipt-action-recovery-20261121.GbZ1tEF2"
AW_LIVE="$AW_ARCHIVE/egab-appworld-receipt-live-control-20261121.FceFL4Po"
AW_CONTROL="$AW_ARCHIVE/egab-appworld-qwen-small-20261120.jug4xb6G"
AW_PY="$AW_ARCHIVE/egab-appworld-agent-20261119/.venv/bin/python"
AW_OUT=$(mktemp -d "${TMPDIR:-/data/lzh/default-storage/tmp}/egab-live-audit.XXXXXXXX")
test "$(cat "$AW_LIVE/$AW_CASE/live-control.exit")" = 0 &&
  "$AW_PY" -B paper/analysis/appworld_action_recovery.py \
    --control "$AW_CONTROL/$AW_CASE/commit-page-check-receipt" \
    --treatment "$AW_RECOVERY/$AW_CASE/recovery" \
    --driver "$AW_RECOVERY/frozen/benchmark_appworld_agent.py" \
    --live-control "$AW_LIVE/$AW_CASE/live-control" \
    --live-driver "$AW_LIVE/frozen/benchmark_appworld_agent.py" \
    --out "$AW_OUT/paired-audit.json"
cmp "$AW_OUT/paired-audit.json" "$AW_LIVE/$AW_CASE/paired-audit.json"
```
