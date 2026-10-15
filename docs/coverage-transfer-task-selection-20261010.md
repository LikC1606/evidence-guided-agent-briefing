# 新工作簿的选择依据

本轮选用 SpreadsheetBench Verified 400 的 `13-1`，取自固定提交 `49b73a94775fb489063f60ca1865e3a650079a79` 的原始数据包。下载 14,958,255 字节，Git blob 核验通过。官方 README 说明数据来自 Excel 论坛真实问题，包含多表和非标准布局；这只证明来源和基准设计，不证明本题能产生干预收益。

先从已固定 SkillsBench 版本中排除旧开发/已审计任务。剩余经济题需要在线数据或 Excel Solver，超出当前简单离线工具范围。新取得的蛋白工作簿原始数据为连续 200 行、50 个样本，无发现的覆盖缺口；指定区域与嵌入说明还存在不一致，因此没有用它测试覆盖恢复。

随后只读取 SpreadsheetBench Verified 的指令元数据，使用多表、空行、重复表头等布局词筛出 23 个候选；这不是随机取样。具体读取 `13-1` 和 `84-40` 的原始输入；`80-42` 仅按指令及大输出范围作资源排除。选择记录在读取 `13-1` 参考工作簿和调用模型之前保存，没有依据新模型成绩换题。

`13-1` 的 RANGES 原始表包含 STAGE、DATA、OPERATION 三段，各有 11、15、19 条交易，段间有空行和重复表头。序号在每段重启，因此不能将序号单独当作全局唯一标识。LISTS 中已有 STAGE 示例，要求填 DATA/OPERATION 并按日期、REF 分组求和、排序和合计。原文件未改动，未挪走记录；原指令的 B/C 列提示与 RANGES 的实际 B/D 表头不符，但完整示例和 REF 字段可用。独立计算与发布参考区域逐值一致。

这道题检验的是先验在自然分段工作簿上的迁移边界。它没有骰子题那种“主表少一条、原始记录藏在别处”的隐蔽覆盖异常；基线可能已经充分识别全部段落。无论结果如何，不能将它再包装为随机任务样本或覆盖缺陷率证据。

本轮未执行广泛文献调研。筛选停止于一份满足原始输入、确定性评分与现有工具预算的工作簿。

证据：[需求与筛选标准](../artifacts/coverage-transfer-screen-20261010/need-map.md)、[选题冻结](../artifacts/coverage-transfer-screen-20261010/selection-frozen.json)、[原始布局读数](../artifacts/coverage-transfer-screen-20261010/layout-13-1.json)、[下载与固定版本](../artifacts/coverage-transfer-screen-20261010/source/spreadsheetbench-retrieval.json)、[已读取的官方 README](../artifacts/coverage-transfer-screen-20261010/source/spreadsheetbench-readme.md)、[独立参考](../artifacts/coverage-transfer-pilot-20261010/independent-reference.json)、[参考核对](../artifacts/coverage-transfer-pilot-20261010/golden-check.json)。
