# EGAB 原型演示

幻灯片第 4 页配合轨迹回放。双击交付目录中的 `EGAB-轨迹回放.html`，按右方向键依次查看共同提案、复核提示、后续行动和评分。第 20 轮两组都提出同一段提交代码。分页组查到第 10 页，并在第 24 轮发送两条模拟短信。最后展示计数复核 **2/5** 和分页复核 **5/5** 的官方检查结果。回放只需要浏览器。

如需同时展示实时运行，在幻灯片开场前启动下方命令，第 4 页看终端结果。开发集主案例 `0d8a4ee_2` 跨 Phone 和 Venmo，演练耗时约 80 秒，通过 5 项检查。可把同一命令里的任务改为 Spotify 任务 `d4e9306_2`，该任务在演练中用时约 38 秒，通过 6 项检查。终端实时显示工具名称和每轮状态，评分在运行结束后出现。

在 EGAB 仓库根目录运行。`EGAB_APPWORLD_RUN` 指向包含评测环境、原版数据和提示文件的已有目录。示例使用本机 Qwen3.5-27B 推理服务。

```bash
export EGAB_APPWORLD_RUN=/data/lzh/workspace/outputs/research/egab-appworld-agent-20261119
export EGAB_APPWORLD_OUT=/data/lzh/workspace/outputs/research/egab-defense-rehearsal-20261120
mkdir -p "$EGAB_APPWORLD_OUT"
demo_run=$(mktemp -d "$EGAB_APPWORLD_OUT/session.XXXXXX")
"$EGAB_APPWORLD_RUN/.venv/bin/python" scripts/benchmark_appworld_agent.py \
  --root "$EGAB_APPWORLD_RUN" --prompt "$EGAB_APPWORLD_RUN/react-prompt.txt" \
  --api-base http://127.0.0.1:18783/v1 --model qwen3.5-27b \
  --mode selective-pages --split dev --task-id 0d8a4ee_2 --progress --jobs 1 \
  --out "$demo_run/run"
```

完整评测使用 `--split test_normal` 或 `--split test_challenge`。下面用冻结版本的驱动复算两套完整测试集的配对结果。该命令读取已有轨迹和原生评分。

```bash
audit_root="$EGAB_APPWORLD_RUN/selective-eval-v1"
for split in test_normal test_challenge; do
  "$EGAB_APPWORLD_RUN/.venv/bin/python" paper/analysis/appworld_commit_results.py \
    --data "$EGAB_APPWORLD_RUN/data" --run "$audit_root/$split" \
    --phase test --driver "$audit_root/driver.py" \
    --out "$demo_run/$split-audit.json"
done
```

从官方 Dev 对照归档重新生成离线回放。页面只保存必要的轮次、接口名称、页号、计数和官方评分。

```bash
"$EGAB_APPWORLD_RUN/.venv/bin/python" scripts/build_appworld_demo.py \
  --comparison "$EGAB_APPWORLD_RUN/dev-receipt-ablation-v1" \
  --out "$demo_run/EGAB-轨迹回放.html"
```

[七分钟讲稿与提问卡](talk.md) · [完整测试结果](../../paper/results/appworld-agent-selective-test-20261119.md) · [执行器和完整评测说明](../../research/appworld-selective-pages.md)
