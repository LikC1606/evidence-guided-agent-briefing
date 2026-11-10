q07 attempt03 仍失败。旧误拒已修复，分类结构和取值确实提前获得，但分类值没有继续成为待完成的商品关系目标。
根本遗漏是把“已看到分类值”当成可退出的调查状态：普通 helper 预算耗尽后，answer_check 又回到通用重复查询纠错，允许把猜测等号改成 LIKE。
本报告只读已隔离的非终局 QUERY、helper 输入/输出、事件元数据和冻结源码；没有读取原生 raw、Actor 终局/ledger、reference、私有结果或数据库。

root 提供本轮结果：success=false、reward=0，Actor15、helper12，合计259164 tokens。没有重新跑 baseline。
公开轨迹有10次 QUERY，剩5次；没有类别到商品的真实关系观察，没有可支持目标分类总体的分母或最终百分比。
helper 共8次交互、12次模型调用，7次成功交付、1次step_limit；5条回复被拒。
helper tokens为131727；被拒调用64000，占48.59%。所有5次拒绝都对应实际重复或缺少分类证据，本轮未发现 call3 那种误拒。

| call | 此前QUERY | 实际建议 | 验证 | tokens |
| --- | --- | --- | --- | --- |
| 1 | O0 | 初始商品schema | 通过 | 4021 |
| 2 | O1 | 标题支持office工作判断 | 通过 | 1956 |
| 3 | O2 | 同attempt02原文；转查items_g2 schema | 通过，旧误拒消除 | 9159 |
| 4 | O3 | electronics标题判断；全表价格关系观察 | 通过；附带top-level分类推断无对应证据 | 10753 |
| 5 | O4 | 重复已成功的O4价格关系 | 正确拒绝 | 12039 |
| 6 | O4 | 猜测main_cat总体并计算百分比 | 正确拒绝；该交互step_limit | 13058 |
| 7 | O5 | 同样猜测main_cat总体百分比 | 正确拒绝 | 12278 |
| 8 | O5 | 修复为taxn_g1 schema | 通过 | 13184 |
| 9 | O6 | 再次重复O4价格关系 | 正确拒绝 | 12812 |
| 10 | O6 | 修复为已知字段分类取值 | 通过 | 13796 |
| 11 | O8 | 重复O5/O8的分类COUNT | 正确拒绝 | 13813 |
| 12 | O8 | 将main_cat等号改成LIKE | 通过，但仍未建立原分类条件 | 14858 |

最早的语义偏离是call4：商品标题可支持electronics工作解释，但“computer category label”不能证明任务的top-level分类。
其价格关系SQL本身有用；这条回复的附带分类断言没有分类结构/层级/商品关系证据。
最早的实际交付阻断发生在O4后：call5重复价格，call6越过分类计算，两个拒绝均合理。
此时分类目标已排第一，完整分类objective可见，不能再归因为分类被[:3]截断。
call9也是在明确encoding_unobserved目标和精确分类取值建议可见时重复价格，属于模型未推进已有正确目标。

公开QUERY依次为：O1商品g1 schema；O2猜测分类COUNT=0；O3商品g2 schema；O4价格比例/缺失观察；
O5猜测main_cat COUNT=0；O6 taxonomy schema；O7 taxonomy取值；O8原样重复O5；O9将等号改LIKE仍COUNT=0；O10再重复O5。
O4已支持价格比例约100、原价独有非零224、反向0，既有全表覆盖6570/6346继续可引用。
O7返回同一个商品的5级路径：level0为Office Products，后续为Office Electronics、Printers & Accessories等。
这只说明该候选的当前有界样本，不能断言整表office-only、所有商品不匹配或taxn_g2必然正确。
本轮没有读取另一个分类候选的schema或值，也没有执行任何分类到商品的JOIN。

对比attempt02：call3被正确接受后，商品g2结构从O4提前到O3；taxonomy结构/值从O7/O10提前到O6/O7。
但O6后仍已消耗10/12 helper calls；公开配置仍预留2次answer_check，O7后实际没有brief或retrieval。
剩下的两次模型调用在O8的answer_check使用。普通调查预算不足使新分类值没有立即获得helper解释。
attempt02最后完全缺少category decision；本轮call11/12虽保留category为第三项、value_source_ids=[O7]，其objective却被隐藏。
实际gap是repeated_query，source_ids不含O6/O7；dataset的2725字符目标仍可见，分类关系不再是执行目标。
因此重复校验拒绝call11后，只改运算符的call12通过；SQL不同没有带来分类表示、层级或关系证据。

最小行为修复已实施：分类取值可用但缺少实际商品关系时，保留relationship_unverified目标。
只有两个完整schema、实际单列商品PK和同名分类键可用时，给一个有界LEFT JOIN，观察分类key/level/label和商品key/title。
字段名只选候选；真实非NULL匹配交helper判断业务意义，不认证整表或强制额外循环；直接商品字段不需要跨表JOIN。
样本全部返回NULL商品key/title时，保留pairing_unresolved，并推进另一个真实目录的未知结构；不外推全表零覆盖或新候选正确。
缺键、缺PK或复合/歧义键继续未完成，不发明业务映射。重复分类COUNT和answer_check可恢复此关系目标。
已观测价格改为source/coverage/scales摘要，保留raw-only及REAL转换要求，不再插入旧价格调查命令。

实际O1–O8加seq106公开检索body的无模型复放已验证行为差异：

| 同一公开状态 | 冻结attempt03源码 | 当前worktree |
| --- | --- | --- |
| gap | repeated_query，无decision | category_representation |
| 分类objective | 不可见 | 第一项可见 |
| O6/O7进入当前目标 | 否 | 是 |
| 实际call12 LIKE建议 | 放行 | 要求关系观察后拒绝 |
| 已知键的有界LEFT JOIN建议 | 无目标 | 放行 |

冻结源码指纹：e8bf446696bde2f41646bdb9b73e6c8ed9b3c8851b1d08160ce7a1017fec4e87。
当前复放源码指纹：b64b40d61100025adb3e5556bd931546eabb2d7dd3cf6fe15f8a6ac082c63d5f；20文件完整SHA见worktree-public-category-diagnostics.json/source_sha256。
复放前后源码一致；没有调用模型、连接数据库或执行建议SQL。它不恢复旧helper/cursor/investigation或读取Actor候选/终局。
定向category_progress测试24 passed；测试只使用一次性内存SQLite和脚本化helper。其关联/NULL结果不冒充真实benchmark结果。
root确认同一20文件冻结下相关回归1904 passed、3 skipped，diff检查干净；本分析没有重复执行完整回归。
原生attempt03仍失败；当前修复能否让模型完成q07，需要下一轮实际运行验证。

审计数据和逐调用证据SHA见public-review.json；复放脚本为replay-public-category-target.py。
执行当前公开状态复放：

```bash
/usr/bin/python3 replay-public-category-target.py --source-root /home/lzh/egab --output worktree-public-category-diagnostics.json
```
