# CFT 迁移检验：文档纠错后还有额外收益吗

**新任务上，公开接口证据帮助 agent 选对计算方法，但精简对象说明没有表现出超越直接修正文档的修复优势。** 完整文档加纠错附注时出现一次字段名混淆；将错误原文直接替换后，两条新轨迹均首次通过，与对象说明组相同。因此当前不能把此前收益当作新的对象表示方法贡献。

## 预先冻结的三组结果

ScienceAgentBench 37：读取 Excel 的 MIST3 心率数据，计算 baseline_hr、onset_hr、onset_hr_percent。此前未对该任务调用目标模型。采用 DeepSeek、47 开头的已配置服务、固定 BioPsyKit 0.14.0 环境和原作者生成／修复／停止逻辑，各组两条新轨迹。temperature=0.2、top_p=0.95，每次最多 2000 completion tokens；最终执行与完整轨迹结束后的数值评分分开。

| 材料 | 材料 tokens¹ | 首次通过 | 最终通过 | 两条轨迹调用次数 | 合计模型 tokens |
|---|---:|---:|---:|---|---:|
| 原始知识 | 0 | 0/2 | 0/2 | 3、1 | 4,243 |
| 相同 API 的完整文档＋源码纠错附注 | 1,778 | 1/2 | 2/2 | 1、3 | 12,711 |
| 精简对象说明＋相同源码纠错附注 | 484 | 2/2 | 2/2 | 1、1 | 2,589 |

¹ 材料长度用 cl100k_base 作代理，服务实际消耗以保存的 usage 为准。相同最大长度上限，实际长度不同。

这里的“通过”要求未修改的官方三值 scorer 和事后有限数值审计都通过。本题参考程序执行成功，全部三项匹配 gold；四条增强组成功输出也全部匹配，不再存在 RRV 的 12/20 版本边界。六条轨迹共十次调用、19,543 tokens，无截断或 API 错误。

所有组共享输入预览修正：官方预览误贴了 TP9、AF7 等 EEG 列，实际 MIST3 有 time、Heart_Rate。真实三行预览取自提供给 agent 的工作簿。这个修正与固定运行环境均使本实验不属于仅换模型的论文复现。

## 科学定义与字段访问的两类失败

原始组最终程序都能执行并保存文件，但计算方法不同。一条按猜测的采样频率截取前 102 个心率值作为基线，把最低心率当作 onset；另一条将 60–90 秒的平均心率当作 onset。两条均计算 `onset_hr / baseline_hr * 100`，而库的公开实现定义为 `(1 - onset_hr / baseline_hr) * 100`。后者是相对基线的下降百分比，前者是保留百分比。原生 agent 看到程序执行成功就停止，无法从运行错误反馈修正这些方法定义。

其中一条 baseline_hr 与 gold 只有四舍五入造成的小差异，严格评分仍判错。因此不把官方“0/3”解释为三个科学量全都存在严重错误；onset 和百分比定义的偏离更具实质意义。任务没有明确协议时长，gold 使用库的默认协议；增强组按公共库默认获得匹配，也不能据此判定所有其他科学协议都错误。

完整文档＋附注组有一条首次程序访问 `Baseline_HR` 而非 `baseline_hr`，随后又访问原文档中错误的 `onset_hr_brady_percent`。第 3 次生成才改成 `onset_hr_percent`，全部数值通过。对象说明组直接选择公开的 CFT 参数方法，读取正确字段，两条首次通过。

两增强组均手工选择相同五个公开接口，并得到相同源码纠错信息：CFT.onset 的实际字段名与下降百分比定义、Excel loader 的时区默认值。材料不包含参加者期望数值、评分阈值或参考程序内容。不过完整文档组仍同时看见错误原文与纠错附注，因此这一阶段无法完全分离文档冲突与对象说明的作用。

## 探索性补充：直接修正文档

看到上述结果后，新增独立协议，只在完整文档的对应位置把 `onset_hr_brady_percent` 改为 `onset_hr_percent`，将时区默认 Europe/Berlin 改为 None，保留相同纠错附注与其他材料。没有重跑或改写原六条结果，也未按成功情况重采样。

| 补充对照 | 材料 tokens | 首次通过 | 最终通过 | 调用次数 | 合计模型 tokens |
|---|---:|---:|---:|---|---:|
| 原文中直接应用两项源码修正 | 1,785 | 2/2 | 2/2 | 1、1 | 5,623 |

补充样本在初始实验之后执行，未与原三组随机交错；这是事后探索，不能合并为预注册的四组实验或作显著性结论。它说明**修正文档冲突之后，目前观察不到对象说明额外的调用次数优势**；不足以证明文档冲突是唯一原因。

对象说明组的实际 tokens 比补充文档组少约 54%，主要与材料长度有关。人工查源码、选 API 和制作材料的成本均未计入，所以只能说输入更短，不能宣称一个自动方法已获得总成本收益。

## 资格检查和停止结论

本轮另检查 ScienceAgentBench 44（睡眠 IMU）。原作者参考程序失败在库内部时间转换：纳秒时间戳被按微秒解释，产生 OutOfBoundsDatetime。该任务未修改输入、参考或评分器，也没有目标模型调用。大数据下载只用于本地资格检查，不重新分发。

本轮与补充合计八条新轨迹、十二次调用、25,166 模型 tokens，数值及请求一致性核验完成。后续主张应收窄为：**可行动、版本一致、没有冲突的方法与接口证据能约束 agent 的 API 选择及量的定义；这不证明精简对象表示是独立新方法。** 完整文档已是能够获得相同最终结果和首次结果的对照。

若继续做论文，优先研究证据的版本／定义冲突如何导致“可执行但错误”的分析，以及如何自动发现并解决冲突，而非继续在相同任务扩展提示变体。当前尚未实现自动冲突检测，也没有足够任务支持论文级泛化；本轮停止模型调用。

## 可复查产物

- [初始三组冻结协议](../artifacts/egab-future-work-refresh-20261012/execution/interface-transfer-pilot/protocol.json)
- [三组逐轨迹结果](../artifacts/egab-future-work-refresh-20261012/execution/interface-transfer-pilot/summary.json)
- [参考资格检查与睡眠任务排除](../artifacts/egab-future-work-refresh-20261012/execution/interface-transfer-pilot/qualification.json)
- [初始实验核验](../artifacts/egab-future-work-refresh-20261012/execution/interface-transfer-pilot/validation.json)
- [事后补充协议](../artifacts/egab-future-work-refresh-20261012/execution/interface-transfer-clean-docs/protocol.json)
- [补充实验结果](../artifacts/egab-future-work-refresh-20261012/execution/interface-transfer-clean-docs/summary.json)
- [补充实验核验](../artifacts/egab-future-work-refresh-20261012/execution/interface-transfer-clean-docs/validation.json)
- [三组运行入口](../scripts/run_sab_interface_transfer.py)与[补充运行入口](../scripts/run_sab_cft_clean_docs.py)

逐次请求、响应、程序、错误日志及事后评分都在对应 execution 目录下保存。生成容器只能访问任务数据与当前工作区；评分与 gold 不进入生成阶段。
