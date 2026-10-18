# 快速开始

当前研究状态见 [RESEARCH_STATUS.md](RESEARCH_STATUS.md)。以下步骤检查本地工程和合成流程。

```bash
python -m pip install -e .
egab doctor
egab self-test
```

在尚不存在的输出目录运行离线演示：

```bash
egab operation-memory demo --out /tmp/egab-operation-demo
egab operation-study demo --out /tmp/egab-operation-study-demo
```

演示不调用模型，合成结果仅用于检查来源绑定、适用条件和比较流程。
构建真实经验与接入外部宿主见[操作经验](operation-memory.md)和[比较协议](operation-study.md)。
原生接口见 [AppWorld](appworld-episode.md)、[AppWorld 比较](appworld-study.md)及 [OS](os-interaction-episode.md)。

```bash
make check
make release-check
```

检查包含测试、链接、仓库清单、归档完整性、打包与安装。
全部命令见 [CLI 参考](cli-reference.md)。早期先验材料流程和旧协作说明保存在[历史档案](../history/README.md)。
