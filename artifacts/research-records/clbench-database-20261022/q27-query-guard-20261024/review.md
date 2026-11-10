# q27 公开证据 query guard 与语义协助复验

2026-10-24。沿错表轨迹验证 opt-in public-evidence query guard，并完成同源码配置消融。attempt-05（guard+semantic）与 attempt-06（仅guard）均原生通过、reward `0.8667`、答案 `1.11`，2条 SQL、4次 actor、1次 helper，含启动7次调用、10,848 token；两者的全部模型输入、输出和用量完全相同。attempt-07（两者均关闭）也通过，reward `0.8`，3条 SQL、4次 actor、2次 helper，含启动8次调用、18,906 token。因此该轨迹支持guard减少错误执行和成本，未显示语义检查有额外作用，也未显示guard提高答对率。完整40题 baseline/B/C 未重跑，原结果仍是4/2/1。

前六次是有意改变配置的单题开发干预：query guard 只启用于 `egab_experience`，semantic assistance 开启；Qwen2.5-7B actor、14B helper、brief模式、公开 Q0–Q26 历史、15条 SQL / 24次 actor / 3个 helper 请求 / 6次 helper 调用及题目时限不变。attempt-05 冻结 public input SHA-256 为 `a70b831c92941338378eba05160f87e6d9c8e9116ce0221b493500378007f329`。后续06只关闭semantic，07在06上只关闭guard。每次从post_migration数据库的零题内回执开始；baseline调用为0。历史公开经验仅用于恢复 prior context，绝不读取参考 SQL 或答案。

## 保留的尝试

| attempt | 原生结果 | SQL / actor / helper | 含启动模型调用 | token | 轨迹结论 |
| --- | --- | ---: | ---: | ---: | --- |
| 00 | 失败，reward 0.0，`0.00` | 7 / 13 / 6 | 21 | 57,281 | 目录 guard 连合法的 `PRAGMA table_info(products)` 一并拒绝；actor被重复要求改用可见名称后仍没有找到可用类别字段。
| 01 | 失败，reward 0.0，`202543.00` | 7 / 9 / 5 | 16 | 46,070 | actor拿到整表行数，却把当前feed一个操作数作为答案。
| 02 | 失败，reward 0.0，`0.00` | 5 / 9 / 5 | 16 | 46,704 | guard拒绝多语句和不存在的 `dual`，但actor仍套用未观察到的 `category` 字段，把零计数当结果。
| 03 | 失败，reward 0.0，空答案 | 0 / 4 / 0 | 6 | 2,796 | semantic schema 检查连续拒绝错列；当时的反馈反复重放同一条件，proposal repair 达上限。
| 04 | 失败，reward 0.0，`0.00` | 5 / 8 / 3 | 13 | 29,344 | actor走到已知 `items_g3.main_cat`，但把类别过滤得到的零结果当答案；不认识该数据值是否存在的检查仍会把0误作整体答案。
| 05 | **通过，reward 0.8667，`1.11`** | **2 / 4 / 1** | **7** | **10,848** | 合法的未知表PRAGMA到达原生环境并返回空；EGAB给出目录支持的联合计数；actor对 `product_attributes` 的错误首选在SQL执行前被拒绝，随后查询 `product_attributes_g3` 与 `attrs_g3_legacy` 并提交1.11。
| 06（仅guard） | **通过，reward 0.8667，`1.11`** | **2 / 4 / 1** | **7** | **10,848** | 与05同源码、同公开历史，仅关闭semantic；全部模型消息、输出、用量、公开SQL回执及拒绝相同。
| 07（均关闭） | **通过，reward 0.8，`1.11`** | **3 / 4 / 2** | **8** | **18,906** | 与06仅guard配置不同；错表SQL实际执行并报错，helper重复原建议，actor随后改回正确表名。

attempt-00至04各自的run目录、summary、完整公开actor轨迹和helper调用均保留。attempt-00曾先用不带CL-BENCH evaluator依赖的Python在 `pydantic` 导入处停止；该次没有启动模型或SQL，随后使用冻结的 `.eval-runtime` 在 `native-run/` 完成上表所列attempt-00。没有挑选失败轨迹隐藏计算成本；失败attempt的answer、token和运行配置均可从各自summary与prepared manifest复核。

## 同源码消融与结论

05/06/07的20份生产源码、15份原生源码、runner、task seed、模型、预算、evaluator资产及公开Q0–Q26历史相同。05→06唯一配置变化为 `semantic_assistance: true → false`；06→07唯一变化为 `query_guard_arms: [egab_experience] → []`。剔除配置后完整公开输入相同。不同配置使 public-inputs 文件整体hash不同：06为 `1c71c9b8cd59778652c2f413e4b04d365873769dfabc180aa3024187587a5b1c`，07为 `8ce70ed3c6094bc2e5227ef873f7338b14a8dd68f8130bdc573a557169015a42`。

05与06全部7次模型调用的messages、max_tokens、text、usage、model、status逐项一致；公开QUERY回执和提案拒绝也相同。semantic检查在这条轨迹上没有改变actor/helper的行为。这个消融结论限于本开发轨迹，不能据此删除其他路径的语义检查。

06与07直到actor提出错表查询为止，前5次模型调用的上述字段一致；4次actor输出序列也完全相同。分叉发生在提案之后：06由完整公开目录拒绝，actor获得真实表名列表后重写；07实际消耗一次QUERY，得到 `ERROR: no such table: product_attributes`，之后helper新增一次调用，其message与sources和第一次完全相同。两路最终测得相同的202543与182566，并提交1.11。

因此guard在该成对轨迹中省下1次错误QUERY和1次helper调用；含启动token从18,906减至10,848，减少8,058（42.6214%）。这支持成本改善，不能称为新增正确题。q27本来就是历史baseline已通过而完整EGAB丢失的题；两路当前EGAB都恢复通过。后续将guard-only作为待验证的候选配置，生产默认参数本轮没有修改。

两次新原生运行共15次模型调用（8 actor、3 helper、4启动）、29,754 token、5 QUERY，新增baseline调用0。费用从每条calls日志重新求和；prepared/native-run及当前生产源码hash匹配，四份原生输入资产运行后hash不变。分析QUERY前使用 `public_episode` 去除终局；只从安全summary读取native success/reward。详细配置差异、逐项验证和公开回执见 [ablation-verification.json](ablation-verification.json)、[06 summary](attempt-06/native-run/summary.json) 与 [07 summary](attempt-07/native-run/summary.json)。本轮未改运行源码，沿用同源码已经通过的886项相关回归与32子测试，没有重复跑完整测试。

## 轨迹解释

attempt-05的公开动作顺序是：

1. `PRAGMA table_info(products)` 返回空回执；宿主不再把这个探索操作误判成使用了不存在的表。
2. brief建议 `SELECT 'current_feed' ... COUNT(*) FROM product_attributes_g3 UNION ALL SELECT 'legacy_feed' ... COUNT(*) FROM attrs_g3_legacy`，来源是完整目录 `Q20:O1` 和 legacy 表结构 `Q23:O3`。这是一条单语句测量两个操作数的建议。
3. actor自行先写 `product_attributes`。完整公开目录检查在执行前拒绝了它，并列出存在的 `product_attributes_g3`。没有执行/消耗这条SQL。
4. actor据反馈重写为EGAB建议中的两表查询。公开回执为202543与182566，商为1.109423…，提交 `1.11`；native scorer通过。

这一恢复体现 opt-in guard 对actor自己的 QUERY 起到了可见作用：它将有完整公开证据反驳的表名错误转为未执行的提案拒绝，actor随后自主改写。guard不代执行或改写SQL，也不限制默认B/C配置。公开目录检查覆盖物理表 SELECT 及由这些 SELECT 组成的 UNION ALL；PRAGMA schema discovery 被保留给原生环境。simple SELECT的完整schema缺列时，拒绝反馈会列出观察到的实际列名，帮助 actor 改字段，而非只返回无列名提示。

早期尝试还揭示了答案路径限制：attempt-04的 actor 在收到属性schema和结果后提交0.00；v11 brief模式没有 semantic assistance 使用的终答审查/修复流程。attempt-05恰好使用新的正确操作数直接提交正确答案，不能据此说 guard 已解决错误答案的通用拦截。已有 `assess_query` 对 q27 单个 `category` 过滤只产生 denominator warning，完整 schema的错列拒绝来自数据库schema证据检查；candidate SQL仍须由主Agent选择和执行。

## 解释边界与验证

attempt-05原生成功和reward是该CL-BENCH开发题的局部结果。公开测量支持两个被选表的行数与算术；`product_attributes_g3`、`attrs_g3_legacy` 是否分别代表题意中的乐器 current feed 和 older export，仍未由独立类别映射证据完整证实。scorer通过不等于表业务身份已外部验证，也不产生整个40题benchmark的收益结论。完整40题既有baseline/B/C仍是4/2/1；本轮新增baseline调用0。

最终相关回归 **886 passed、32个子测试通过**；定向 guard / assistance / semantic合同回归155项通过；`git diff --check`通过。最终单题summary只投影native success/reward，不暴露终局反馈。本轮数据库源资产哈希按runner协议校验，没有baseline运行。运行方法、冻结参数、源码hash和安全评分见 [attempt-05 manifest](attempt-05/prepared/manifest.json)、[summary](attempt-05/native-run/summary.json) 和 [公开episode](attempt-05/native-run/egab_experience--run-0--q-27.json)。
