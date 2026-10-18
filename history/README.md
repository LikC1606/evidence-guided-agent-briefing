# EGAB 历史档案

这里集中保存退出日常入口的研究材料。当前状态见[研究状态](../docs/RESEARCH_STATUS.md)。
归档文件保持原始字节；清单记录旧路径、新路径、大小和 SHA256。

| 材料 | 入口 |
| --- | --- |
| 分阶段研究报告、旧方案与文献 | [文档目录](catalog.md) |
| 历次研究计划和运行记录 | [plan/](plan/) |
| 论文旧稿、分析、图表与投稿快照 | [paper/](paper/) |
| 旧发布、PR 和 staging 说明 | [project/](project/) |
| 清理前的项目、状态与地图原文 | [snapshots/](snapshots/) |
| 原路径和内容校验清单 | [manifest.json](manifest.json) |

较近阶段：[SWE MONAI](docs/swe-monai-recovery-20261018.md)、[AppWorld 内容比较](docs/appworld-content-study-20261017.md)、
[OS 阶段收尾](docs/os48-technical-rebuild-20261017.md)、[FIRE 来源审计](docs/fire-action-knowledge-audit-20261016.md)。

## 校验与恢复

```bash
python scripts/history_archive.py verify
python scripts/history_archive.py restore --output /tmp/egab-history-restored
```

恢复只把归档材料复制到指定目录的原相对路径，不执行实验，不覆盖不同内容的文件。
复现还需要清单记录的源码提交、相应依赖和未随仓库发布的本地数据；恢复材料本身不代表实验可直接重跑。
本地原始证据保留在 `artifacts/` 和外部研究目录，归档没有把它们全部发布。

历史正文中的相对链接、绝对路径与冻结 manifest 仍按原目录布局解释；在归档页面里，这些旧链接可能不能直接打开。
当前入口已更新为归档新路径，完整性检查同时核对旧路径映射，拼写错误仍会报错。
旧报告的“当前”“下一步”和成功统计均表示当时状态。
