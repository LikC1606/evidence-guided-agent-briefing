# 两项输入对应遗漏的补充检查验证

2026-10-11。**新增两项从实际输入读取参照的检查，拒绝两个原评分接受的错误探针，同时保留四份参照及已有等价变体。** 这是已知开发案例的修复验证，不是新方法效力或自然错误频率实验。本轮没有调用模型。

## 补充检查与结果

| 任务 | 已保存输出 | 原生评分（已有记录） | 新增对应检查 | 原生通过且对应检查通过 |
| --- | --- | --- | --- | --- |
| 人口报告 | 原参照 | 接受：23 通过、3 跳过 | 通过 | 是 |
| 人口报告 | EARNERS／Total 清零 | 接受：23 通过、3 跳过 | 拒绝：2,405 条已知数值不匹配 | 否 |
| 人口报告 | 字体等价变体 | 接受：23 通过、3 跳过 | 通过 | 是 |
| BGP 报告 | 原参照 | 接受：22 通过 | 通过 | 是 |
| BGP 报告 | 事件 AS 换为 1/2/3 | 接受：22 通过 | 拒绝：事件身份组合不匹配 | 否 |
| BGP 报告 | JSON 键序／空白变体 | 接受：22 通过 | 通过 | 是 |

原评分直接复用已保存记录，没有再次运行原生 verifier，也没有回填或覆盖原分。新增检查读取六份保存输出；六份来自两个已知开发任务，不能当作六个独立泛化样本。上表的联合结果是原接受记录与新检查结果的逻辑合取，未部署到上游 benchmark。

人口检查读取原始 income.xlsx，按 SA2_CODE 核对 SourceData 的 EARNERS，而非按行号比较。对 2,405 条公开数值要求唯一对应、数值一致；45 条非数值／未公开值不推断真值。检查限于存储值，不负责公式重计算、原始人口 PDF、MEDIAN_INCOME、Quarter、Total 或透视表的完整正确性。它不能代替原有评分。

BGP 检查从记录的 provider→peer 事件读取 advertiser/source/destination，并与报告的 leaker/source/destination 身份组合按多重集合比较，核对缺少或额外的事件。值不写死为 65002 等常量。检查只接受这一已确认事件范围，其他关系类型标为不可核查；它不独立证明泄漏检测、振荡检测或解决方案评价正确。

## 四项补充控制

| 控制 | 新检查结果 | 排除的简单实现错误 |
| --- | --- | --- |
| 人口报告记录顺序反转 | 通过 | 按行位置比较而误拒绝 |
| 输入收入加 1，报告同一键的收入也加 1 | 通过 | 把旧参照数值写死 |
| 输入收入加 1，报告保持旧值 | 拒绝 | 检查未实际依赖输入 |
| BGP source 与 destination 对调 | 拒绝 | 只检查 AS 值存在，不检查角色对应 |

这些是内存中的单项检查控制，没有生成新的完整工作簿或任务、没有跑原生评分。收入更新没有同步验证派生 Total；它只测试 EARNERS 对应。BGP 对调后的 AS 仍全部来自真实事件，但角色关系错误。控制结果不进入主表分母，不构成独立任务上的外推证据。

## 可复用代码与复现

[检查器](../scripts/check_input_correspondence.py)接收实际输入与提交文件。退出码 0 表示所声明义务检查通过，1 表示不满足，2 表示格式或检查范围等原因导致不可核查。通过不等于完整任务正确；不可核查也不等于语义错误。

```bash
# 在项目根目录执行，路径参数换为待核查文件。
uv run --with openpyxl==3.1.5 python scripts/check_input_correspondence.py income income.xlsx demographic_analysis.xlsx
python scripts/check_input_correspondence.py bgp route_events.json oscillation_report.json
```

[验证器](../scripts/validate_input_correspondence_repair.py)固定六份已有输出与四项控制，读取前绑定 20 个来源／代码文件的 SHA-256，结束后确认这些文件字节未变。使用 Python 与 openpyxl 版本记录在 manifest；依赖为 openpyxl 3.1.5。验证目录已存在时拒绝覆盖。

- [执行前清单与来源哈希](../artifacts/input-correspondence-repair-20261011/manifest.json)
- [逐项结果与四项控制](../artifacts/input-correspondence-repair-20261011/results.json)
- [依赖](../artifacts/input-correspondence-repair-20261011/requirements.txt)

原任务固定 commit 为 `9a1f4dd5f7659f75707435da3ce854b6e48321d1`。此前 60 条历史运行属于不同评分版本，且 45 条义务未知，本次修复不改变这一结论。没有重建缺失产物或重新评分历史技能收益。

## 稿件中的主张

可以新增的窄结论是：**这两个已知错误接受可由原始输入对应检查排除，并保留已测试的等价表达。** 不能写成通用检出率、完整评测已修复或自然 agent 分数得到纠正。代码是具体检查实现，不是新的语义评价原理。它给案例分析提供实际修复产物，尚未解决独立真实输出和总体影响证据不足的问题。
