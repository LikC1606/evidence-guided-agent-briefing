# P09 初版：优先做“有限观察怎样被升级为更强结论”的具体机制

初步建议保留A为条件性方法改进，B为有自然入口的实证主线；C/D为附条件备选，不强造四个新算法。

候选A的差值应落在一次实际执行之后：把原建议里可被观察支持的存在命题与全域/比例/单位主张分开；健康改写仍给正面见证，空的收窄查询不能关闭全域问题；下游确实消费更强主张时，编译一次反例或完整scope查询，只补所需强度。
这不是“缓存残余query”本身，也不以VERIMAP能写任意VF就断言完全覆盖。需要核对原方法是否已有具体量词/scope操作，以及自然部分有效改写是否存在。

最小新增操作：`compile_claim_strength(advice, schema, actual_receipt)` -> 含table/columns/quantifier/scope/provenance的义务；`check_consumed_claim`只允许实际receipt足以支持的强度；若需要全称scale，生成反例查询而不是重复取样。支持关系与逻辑后端是标准技术，潜在贡献在无gold编译/消费时修复与自然机制证据。

必须把同一translator给semantic cache、VERIMAP式VF或普通scope checker；若这些后端同成本同正确，算法主张撤回。研究仍可在自然轨迹上量化“建议已发/SQL成功/样本可见”到未受支持全称的升级以及对任务的影响。

B的可执行增量是同state原生错误反馈、宿主静默修复、显式受约束修复的后续策略对照；CAVA只讨论canonical identity不能直接否定此实证问题。C/D需对照ContractBench的artifact时效及QuERy的query-aware ER，不能靠新标签保方向。
