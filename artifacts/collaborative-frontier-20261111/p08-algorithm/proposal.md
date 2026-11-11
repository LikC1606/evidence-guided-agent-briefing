# P08 原型提案：把建议中的证据强度编译成可执行检验

共同接口已有清楚后端，但H仍手工初始化。这里推进一个可实现增量：从公开建议文本与单表SQL投影自动提取**存在/样本/全域**三种证据要求，独立编译成查询，而不是假定原建议本身正确。

具体问题：q18原建议无WHERE样本能显示某些价格对，但其“representative”“establish scale/NULL coverage”强于有限样本。原样重发也不能完成这些全域主张；只检查a是否执行会复制建议错误。

实现范围：受限英语关键词和单表identifier projection。scale/NULL coverage/category distribution是已冻结语法；其他文本UNKNOWN，不装通用NL理解。实际改写即使加WHERE仍可产生存在见证；没有见证保持open；聚合与scope明确后才能支持全域摘要。

输出：自动编译的questions（文本依据、表/列、量词和可执行certificate）、实际receipt支持的子命题、未完成项、一条共享聚合或原query。

增量候选：从“验证执行是否满足原计划”推进到**先纠正计划证据强度，再按真实部分证据修复探测**。模板编译器是MVP，不宣称自然语言方法已成立。

必须打的对照：同compiler+传统semantic cache/verification backend、原样重发、仅SQL一致性检查、全计划all-or-none gate、固定quantifier lint、同预算一次LLM自检。预计同compiler backend可追平；若如此，有限后端不立创新，后续差值仅能落到可靠自动抽取与自然效果。

P07提供自然混合队列，P09核最近方法；本原型不读取hidden gold，不用用户答案构造检验。
