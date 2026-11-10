# EGAB v11 两项修复及局部原生结果

2026-10-24。最终 q8 恢复原生通过，q27 仍未通过。已修复计数对象解析错误和两类无明确缺口的自动介入；尚未解决 helper 将产品总体错当属性 feed 的建议错误。本轮是开发验证，完整 v11 的 baseline/B/C=4/2/1 题没有改写。

## 实现与职责

`database_task_contract.py` 仅在被计数名词短语的 of 前识别外层实体。“lines of product attribute data”现在为 attribute_rows；“reviews of products”为 reviews；“product reviews”仍为 reviews；不支持的 manufacturers 不因后接 of products 被误认成 products。清单保留原文片段，没有指定表名、字段或答案。

`database_assistance.py` 收紧历史信息触发：仅近期成功 QUERY 访问同名表，或原题匹配历史类别标签，不构成自动咨询缺口。原题/候选的明确表名、错误、空结果、重复、候选矛盾、属性调查及调查回执仍按原路径处理。检索排序不变，历史结构和标签仍可在明确缺口或显式 chat 中使用。

这两个改动均位于数据库 Adapter 内。start/observe/brief/chat/close、五字段交付和预算不增加；observe 零模型，actor 独占环境执行及最终提交。[最终生产补丁](production-fix.patch)相对完整 v11 的 19 个生产文件仅改变上述两份，其他 17 份一致。

## q8：恢复原本正确的行动路径

完整 v11 的 C 组在 O5 成功抽样后，仅因访问 fdbk_g1 匹配历史 schema 就调用 helper。首条泛泛建议引出无依据的跨表关联；之后 helper 两次误诊缺列，actor 最后在未完成月度聚合时提交。

第一轮修复后，按本轮 C 的相同 Q0–Q7 公开历史重建经验。开题及 O1–O5 的六次 brief 均静默，Q0:O3 等历史结构仍能检索到，零 helper、零 SQL；见[公开前缀检查](q08-public-prefix-check.json)。

[初次原生运行](q08/run/summary.json)通过：10 QUERY、11 actor、0 helper，success=true、reward=0.3333。10 条公开 QUERY action/observation 与历史 baseline 逐条完全一致，prompt、题号与阶段也一致，见[独立核对](q08-audit.json)。

进一步收紧标签触发后，[最终同源码验证](q08-label-fix/run/summary.json)再次通过，10 QUERY、11 actor、0 helper、reward=0.3333，21,051 token 含两次启动。这里证明的是避免协作干扰后恢复 baseline 行为，不能据此宣称经验带来新增能力。

## q27：解析已修，建议仍错配总体

原题要求 current attribute feed 与 older attribute export 的数据行数比。旧清单误写成产品数；修正后，“Count/aggregate attribute_rows”已进入真实 14B helper 输入。

初次 q27 局部运行在原生漂移库加载时中止：复制的上游代码按 __file__ 定位资产，runner 没有接入 products_drifted.db。该轮只有两次启动、82 token，零题目 QUERY、零评分，保留于 [q27](q27/run/summary.json)。随后只在实验 runner 中将该资产链接到 manifest 已哈希的原始数据，恢复 post_migration；没有改写原生 SQL 执行或评分逻辑。

[补齐运行路径后的第一轮](q27-runtime-fix/run/summary.json)仍失败。helper 在零 QUERY 时因历史 Musical Instruments 标签介入，推荐对 items_g3/items_g2 分别 COUNT，并擅自对应 current/older。实际执行两次产品计数 17162/85 后提交 20.19，reward=0。清单正确到达不等于模型遵守计数粒度。

由此进一步删除“仅标签相同就自动咨询”。[最终运行](q27-label-fix/run/summary.json)开题静默，但仍失败：

| 公开位置 | 实际行为与证据限制 |
| --- | --- |
| O1 / 首次 helper | actor 查询 products 的结构得到空结果；helper 泛泛引导 items_g3，sources=[]，没有属性 feed 身份证据 |
| O2–O4 / 第二次 helper | 缺 category 后，helper 引用历史 main_cat 结构和标签；actor 查出 Musical Instruments 后统计 items_g3 的 17162 个产品。这只证明该字段中存在该标签 |
| O5–O6 / 第三次 helper | older_attribute_export 不存在；helper 建议列目录。目录实际包含 product_attributes_g3、attrs_g3_legacy 等表，但未观察其结构与记录 |
| O7–O15 | actor 在属性表和反馈表反复猜 category/main_cat，共九次新的缺列错误；未读取属性表结构，也没有得到旧 feed 的行数 |
| 提交 | 15 QUERY 耗尽后提交 3.24；没有两条属性行数或有支持的比值。原生 success=false、reward=0 |

最终共 11 次 SQL 错误、1 次空结果、3 次成功 QUERY；16 actor、3 helper。正确的 attribute_rows 要求仍在实际 helper 输入中。剩余问题集中在：helper 以相关类别标签与表结构替代任务所需的总体/角色证据，actor 随后猜列并把未完成的探索当成答案。此轮没有解决这一语义决策问题。

## 全部运行与成本

| 目录 / 修订 | 原生结果 | QUERY | actor / helper / 启动 | 总 token |
| --- | --- | ---: | ---: | ---: |
| q08，外层名词＋同表触发修复 | true / 0.3333 | 10 | 11 / 0 / 2 | 21,051 |
| q27，同一源码、运行路径中止 | 无评分 | 0 | 0 / 0 / 2 | 82 |
| q27-runtime-fix，同一源码 | false / 0 | 2 | 3 / 1 / 2 | 9,470 |
| q27-label-fix，额外收紧标签触发 | false / 0 | 15 | 16 / 3 / 2 | 45,917 |
| q08-label-fix，最终同源码验证 | true / 0.3333 | 10 | 11 / 0 / 2 | 21,051 |

合计 55 次实际模型调用（41 actor、4 helper、10 启动）、97,571 token、37 QUERY。最终两题合计 34 次调用、66,968 token、25 QUERY，包含四次启动。baseline 新增模型调用为 0；外部 API 费用为 0，GPU 未计价。中止和失败运行均计入开发成本，没有挑选、拼接或回写成绩。

## 验证与适用范围

最终针对性 127 项测试通过；协作、stdio、数据库、经验、独立 agent 与文档相关回归为 819 passed、32 subtests passed。新回归覆盖外层名词、成功查询静默、匹配标签静默、显式求助仍可交付经验，以及后续错误继续触发并使用历史结构。[源码与测试记录](source-and-regression-check.json)保留初轮 818 项到最终 819 项的区别。

两题均使用原 7B actor、获准的 14B helper、greedy、512 输出 token、15 QUERY、24 actor 调用、3 请求/6 helper 调用、每请求两步/20 秒、240 秒题目期限。每题从零开始，只重建其前序题的非终局 QUERY 经验；不恢复旧建议、ASK、答案或终局正文。

runner 使用原生 canonical builder/select 和公开 question ID 核对；q8 为 pre_migration，q27 显式恢复 post_migration 及原生漂移库。只有 native success/reward 被导出；终局正文和 metadata 在进入 host 前替换，不读取参考 SQL、答案或私有题目映射。模型 worker 仅挂载模型、runtime 和 worker 代码。

两题跨修订的 public-inputs 字节一致；最终两题的生产源码相同，并与当前仓库一致。两个原始数据库运行后哈希与冻结值一致，见[输入核对](input-source-verification.json)。最终逐题账本和公开行为见[独立复核](final-run-audit.json)。

这不是新一轮完整 benchmark。q8 的局部恢复不能与旧 40 题结果拼接；q27 尚未解决，也没有证明整体通过率或经验净收益改善。
