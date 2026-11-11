# P08 共同修订与已运行原型

结论：已把共同规格落成两个受限、可独立运行的原型。保留条件方向：**按下游consumer真正消费的证据强度，编译并修复尚未完成的检验**。有限模板、存在见证规则、残余查询都不是已证明创新；未验证任务收益。

## 同行意见改变了什么

- P07要求不得把q18原样执行视为complete。我接受：样本存在见证与全域ratio/NULL/category摘要分开，O5仅前两项有正见证。
- P09指出EPC-AW/VERIMAP会检查结果是否满足计划，VMAO已有partial/merge/missing-query；不能以表达能力不足否定它们。我接受：可测试增量收窄到自由建议/consumer的量词和作用域编译，以及实际结果的可执行支持。
- P09与root要求不能把模糊scale偷译成∀100。我接受：scope记ambiguous；摘要query只是可选诊断，无consumer需求时不自动选，不认证任何currency/恒100关系。
- P07给q25多SQL自然例及下一actual consumer。我加入第二个原型，自动从JOIN别名和literal谓词抽出Office Products字面要求，并用Q25:O4见证；无过滤DISTINCT完整枚举仍open，未查review codes不补真值。
- root代码审查发现同表不同WHERE的scope bug。我修为充分条件：原domain为空，或actual简单conjunction字面包含全部原domain atoms。跨类别、大小写不同literal都保持open；相同原domain加条件可接受正见证。不做通用SQL蕴含。
- root指出baseline描述不能算独立运行。我接受：同compiler cache/固定规则是已知逻辑覆盖的**理论对照**，未运行独立方法，不写“实测追平”。

## 已运行结果

`probe.py`直接读q18公开投影，不手工输入H：有限英文关键词与单表identifier projection生成5个诊断子问题。O4空支持0项；O5的两个非空且不等价格对支持2个存在子问题。3个table-summary要求保持open。representative被标不受LIMIT支持。

它生成共享ratio/null摘要SQL，在**一个作者构造SQLite表**实际执行，得到4行、3个有效pair、ratio min100/max300，说明原型query可运行并揭示样本没见的差异。不是原数据库结果、自然失败率或任务收益。追加3个作者scope检查：异类别、literal大小写差异均open；健康更窄域接受。JOIN/AVG等不支持输入返回unsupported。

`consumer_probe.py`读q25自然建议/O4/后续O5，自动抽取`i.main_cat='Office Products'`所需的表/列/literal，Q25:O4确有正见证。只验证该literal被观察；不验证表就是office数据集，不验证active、ONLY unverified、产品而非评论粒度或JOIN正确性。完整类别枚举仍未完成。另一review编码建议仅记录待观察，未执行，尚需schema验证。

共3条自然receipt输入（q18 O4/O5、q25 O4）及q25的后续consumer SQL；自然记录只作资格/接口回放，未续跑actor。新增模型0，生产SQL0，作者内存SQLite摘要SELECT1。

## 对照与创新边界

理论控制：同compiler+semantic cache/普通VF可以使用相同原子见证和scope规则，有限backend没有独立新意；固定量词模板也覆盖当前compiler。没有独立运行SQLens、VMAO、VERIMAP或LLM比较，不能声称胜出。

可继续研究的差值是：在不依赖gold、没有预置任务模板时，从自由建议与actual consumer可靠地产生正确强度的检验，并比公平适配的已有方法提高原任务正确性或总成本。当前有限grammar没有证明这一步；不把工程代码完成当论文贡献。

## 下一资格实验

用P07混合自然队列冻结公共输入与人工双标的证据强度。比较同一parser/生成器下：全计划VF、VMAO式partial、同compiler semantic cache、固定scope规则、原样重发和一次LLM自检；所有调用/工具预算相同。translator解析错也算失败，不能只评后端。

若固定模板/同compiler完成表解释全部效果，停止有限backend算法主张；若只降低support标签而没有任务/可证总成本差异，保留测量接口，不宣传收益。scope未知、字段/关系无公开支持的输入输出UNKNOWN，不为通过率补gold。
