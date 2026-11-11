# P07 来源与读取范围

E 表示直接读取公开任务、建议、实际动作和receipt；I是相应逻辑支持范围推断；?是未跑的任务续跑或方法效果。

- 同一来源：`clbench-database-20261022/pilot-v11-ordered-fixes-20261025/run/egab_experience--run-0--q-00.json`至`q-39.json`。40个文件身份由shared/data-index.json逐项SHA256核对，具体hash保留在public-pairs.json的source_manifest。文件位于既有外部研究目录，不是新采确认集。
- 实际读取：全部87次consultation的message及紧接next receipt经脚本读取；人工语义范围审查29个配对，选择和逐项推断见manual-selection.json/manual-review.json。没有声称逐字段精读全部原始日志。
- 额外读取：q02/q06/q24/q25/q33/q38的公开完整receipt序列；其中q24/q25/q33/q38最小投影存selected-continuations.json。评分、gold、task-success字段未进入投影或分析。submitted ANSWER是actor的公开动作，不是正确答案。
- 同行设计材料：P01–P06 revision及P02/P03接口；它们是待审方案，文献主张不因读同行报告升级为本lane已读原文。本lane不新增文献首创判断。
- 可引用事实定位：q25类别正见证为Q25:O4，消费查询Q25:O5；q24跨表同名标签为Q24:O3/O4；q33重复样本为Q33:O6/O7及O9/O10；q38部分复用为Q38:O5/O7。原文随公开投影可查。

本lane只进行本地资料审查与stdlib脚本。没有外网搜索、模型评测、训练、生产数据库查询或新actor continuation。P05自然证据丢失未得到资格，不据未找到断言领域不存在。
