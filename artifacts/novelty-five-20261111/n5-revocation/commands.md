# N5 运行命令与证据

以下路径根为本目录，源码只写本目录。宿主使用`/usr/bin/python3 -I`；PATH中的`python3`是环境wrapper，不用于此轮。

准备与冻结6例：

```sh
/usr/bin/python3 -I /home/lzh/workspace/outputs/research/egab-novelty-five-20261111/n5-revocation/probe.py prepare
```

固定镜像、数据与原始代码只读挂载，执行CPU原生环境probe：

```sh
/usr/bin/python3 -I /home/lzh/workspace/outputs/research/egab-novelty-five-20261111/shared/run_lane.py n5-revocation /home/lzh/workspace/outputs/research/egab-novelty-five-20261111/n5-revocation/native_probe.py
/usr/bin/python3 -I /home/lzh/workspace/outputs/research/egab-novelty-five-20261111/n5-revocation/probe.py analyze
```

`analyze`只读真实原生结果，重建`result.json`。`prepare`是确定性选择，重跑不会改变原规则；正式复核可先比较plan SHA，不应改变case定义。第一轮look语义错误后已经修正，原case及选题顺序不变，失败诊断额外14动作已计费记录。

文献检索和读取用`DEEP_RESEARCH_RUN_DIR`指向本目录、`DEEP_RESEARCH_SOURCE_POLICY=mixed`，前缀：

```sh
uv run --with-requirements /home/lzh/.codex/skills/deep-research/requirements.txt /home/lzh/.codex/skills/deep-research/scripts/research.py
```

执行过`search-batch search-plan.json --workers 2 --limit 4`，分别read Mem0、A-MEM及Doyle MIT官方摘要。原文快照及Read结果留在`.deep-research/`与`raw/`。原Doyle PDF两个地址均429，本次未继续重试，也未将官方摘要当原论文全文。成功证据卡记录明确方法段落及页码；最早一次只有三词的A-MEM测试卡不是最终报告依据，以`raw/evidence-read-*.json`两张完整摘录卡为准。

本次无需新增模型判断：手写依赖与普通状态跟踪的等价已足够否定宽泛算法差异；不以不必要的模型调用包装可行性。
