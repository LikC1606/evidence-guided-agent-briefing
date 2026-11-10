# EGAB 顺序语义修复开发记录（全量验收完成，性能未改善）

本轮按 q22 → q35 → q39 推进。局部 q22 一次原生通过，q35 的 attempt-00..27 全部失败；q39 attempt-00 仅已冻结（prepared-only），attempt-01..03均已完成失败。完整 B/C 各40题已完成并独立验收，复用 baseline 后 baseline/B/C＝4/1/2，未取得相对 baseline 的性能收益。局部32次尝试仍为1成功、31失败，与完整成绩分别记账；旧完整 baseline/B/C＝4/2/1 仅作旧版本历史记录。

actor 保持 Qwen2.5-7B；q35-25使用已获授权的Qwen2.5-32B做纯模型对照，26..27及q39-03使用后续修复源码与32B做开发验证，其余已完成尝试helper为Qwen2.5-14B。baseline 新增调用为0。每个 attempt 在新目录冻结源码，保留失败、双模型启动与所有实际调用。各题使用既有完整运行的公开历史切片，属于开发验证。

评分只读取各 native-run/summary.json 的 native_scorer.success/reward。先调用 public_episode 去掉终局后，才检查实际 QUERY 和公开观测；没有读取参考答案、参考 SQL 或终局正文。完整机器记录见 [development-results.json](development-results.json)。

## 已实现与实际边界

- 价格表示：遇到多个候选价格字段时，helper 先要求同记录并列采样、比较NULL覆盖，保留正价总体和比较符号；类别标签与字段名不能证明价格单位或list-price含义。q22-00 的 helper 给出了此建议，但 actor 未执行，直接把不存在的 list_price 改为 prc_v2，原生通过只表明该提交被评分器接受。
- 品牌与年份：增加品牌实体、逐品牌每年覆盖、已填时间字段及类型归一化诊断；将可用review时间列和实际样本作为下一次观察目标。helper 回复检查要求保留属性键、统一派生年份、先筛请求年份、再逐品牌HAVING并外层计数；这些是建议检查，不代actor执行或改写SQL。
- 回复交付与成本：修复观察查询label解析及相应回复格式，保留重试调用；q35-26源码相关回归908项通过但题目仍失败；此后缩小取证目标，69项定向通过，但q35-27原生仍失败，不能以测试通过代替原生题目通过。
- 标签经验与检索：保留同一列LIKE条件下实际观察到的正标签，regular plural只调整label检索排序，不把标签升级为业务身份/关系证明。父agent审查确认19未检出目标、20已正确交付Q34:O2但actor忽略、21的helper仍把产品列表称为品牌；新增entity_key_candidates提前协助后，22仍未形成品牌测量。检索成功、交付成功与actor采纳是不同的实际行为。
- 进一步交付调整：标签检索去掉近期schema表头词干扰，entity_key与新review schema提前协助，缩短缺实体目标；五字段回复把message放到证据之后，字段和值保持相同。24已有3次helper交付，但actor未执行样本，不能把文本位置调整视为采纳成功。
- q39失败测量诊断：识别AVG(CASE WHEN ... THEN rating END)的评分结果分支，避免条件中的rating、AVG(price)或0/1结果误触发；SQL因review flag缺失而失败时，也优先保留review粒度、active、verified与价格区间诊断，不能因产品表缺字段而删除评论过滤。q39-02已促使actor改用评论评分，但未验证关联，漏active并保留重叠区间；四均值全NULL后仍提交0.00。
- 完整运行边界：终局在native_system进入session前替换固定占位，结果只投影outcome ID/index/success/reward；旧baseline冻结文件与哈希保留，新运行结果安全投影。该修复不改变actor提示、预算或原生评分。

q35还未解决：任一年匹配替代每一年、产品与品牌计量混淆、将计数标量做集合运算、错误字段关联、时间字段及类型混用、遗漏Brand属性键、逐品牌列表被50行截断后提交首值，或分别计算年度产品边际数后提交首值。后期类型已统一但仍失败；current/legacy品牌来源、关联覆盖以及NULL品牌键排除仍未独立核验。

## 每次原生尝试

| 尝试 | success / reward | actor提交 | QUERY | actor / helper | 启动调用 | 总调用 | token（含启动） |
|---|---|---|---:|---:|---:|---:|---:|
| [q22/attempt-00](q22/attempt-00/native-run/summary.json) | true / 0.8 | 1049 | 3 | 4 / 1 | 2 | 7 | 9,446 |
| [q35/attempt-00](q35/attempt-00/native-run/summary.json) | false / 0 | 2559 | 5 | 6 / 2 | 2 | 10 | 25,087 |
| [q35/attempt-01](q35/attempt-01/native-run/summary.json) | false / 0 | 2559 | 4 | 5 / 3 | 2 | 10 | 31,789 |
| [q35/attempt-02](q35/attempt-02/native-run/summary.json) | false / 0 | 30 | 4 | 5 / 2 | 2 | 9 | 17,174 |
| [q35/attempt-03](q35/attempt-03/native-run/summary.json) | false / 0 | 0 | 4 | 5 / 4 | 2 | 11 | 37,963 |
| [q35/attempt-04](q35/attempt-04/native-run/summary.json) | false / 0 | 0 | 3 | 4 / 5 | 2 | 11 | 42,584 |
| [q35/attempt-05](q35/attempt-05/native-run/summary.json) | false / 0 | 2559 | 3 | 4 / 4 | 2 | 10 | 37,109 |
| [q35/attempt-06](q35/attempt-06/native-run/summary.json) | false / 0 | 0 | 8 | 9 / 3 | 2 | 14 | 45,921 |
| [q35/attempt-07](q35/attempt-07/native-run/summary.json) | false / 0 | 32 | 4 | 5 / 4 | 2 | 11 | 41,785 |
| [q35/attempt-08](q35/attempt-08/native-run/summary.json) | false / 0 | 823 | 4 | 5 / 4 | 2 | 11 | 40,859 |
| [q35/attempt-09](q35/attempt-09/native-run/summary.json) | false / 0 | 29 | 4 | 5 / 5 | 2 | 12 | 50,093 |
| [q35/attempt-10](q35/attempt-10/native-run/summary.json) | false / 0 | 10616 | 4 | 5 / 4 | 2 | 11 | 40,979 |
| [q35/attempt-11](q35/attempt-11/native-run/summary.json) | false / 0 | 698 | 4 | 5 / 4 | 2 | 11 | 42,569 |
| [q35/attempt-12](q35/attempt-12/native-run/summary.json) | false / 0 | 1 | 4 | 5 / 5 | 2 | 12 | 50,833 |
| [q35/attempt-13](q35/attempt-13/native-run/summary.json) | false / 0 | 0 | 4 | 5 / 5 | 2 | 12 | 48,009 |
| [q35/attempt-14](q35/attempt-14/native-run/summary.json) | false / 0 | 1 | 4 | 5 / 4 | 2 | 11 | 41,525 |
| [q35/attempt-15](q35/attempt-15/native-run/summary.json) | false / 0 | 1 | 4 | 5 / 5 | 2 | 12 | 50,534 |
| [q35/attempt-16](q35/attempt-16/native-run/summary.json) | false / 0 | 30 | 4 | 5 / 1 | 2 | 8 | 11,321 |
| [q35/attempt-17](q35/attempt-17/native-run/summary.json) | false / 0 | 30 | 4 | 5 / 1 | 2 | 8 | 11,335 |
| [q35/attempt-18](q35/attempt-18/native-run/summary.json) | false / 0 | 1 | 8 | 9 / 3 | 2 | 14 | 41,558 |
| [q35/attempt-19](q35/attempt-19/native-run/summary.json) | false / 0 | 1 | 4 | 5 / 1 | 2 | 8 | 11,561 |
| [q35/attempt-20](q35/attempt-20/native-run/summary.json) | false / 0 | 1 | 4 | 5 / 1 | 2 | 8 | 12,949 |
| [q35/attempt-21](q35/attempt-21/native-run/summary.json) | false / 0 | 30 | 4 | 5 / 1 | 2 | 8 | 11,945 |
| [q35/attempt-22](q35/attempt-22/native-run/summary.json) | false / 0 | 30 | 4 | 5 / 2 | 2 | 9 | 20,414 |
| [q35/attempt-23](q35/attempt-23/native-run/summary.json) | false / 0 | 1 | 4 | 5 / 4 | 2 | 11 | 37,358 |
| [q35/attempt-24](q35/attempt-24/native-run/summary.json) | false / 0 | 2559 | 5 | 6 / 3 | 2 | 11 | 29,764 |
| [q35/attempt-25](q35/attempt-25/native-run/summary.json)（32B） | false / 0 | 4619 | 4 | 5 / 1 | 2 | 8 | 12,886 |
| [q35/attempt-26](q35/attempt-26/native-run/summary.json)（32B） | false / 0 | 30 | 4 | 5 / 4 | 2 | 11 | 35,874 |
| [q35/attempt-27](q35/attempt-27/native-run/summary.json)（32B） | false / 0 | 8446 | 4 | 5 / 2 | 2 | 9 | 20,708 |
| q39/attempt-00 | prepared-only，未评分 | — | 0 | 0 / 0 | 0 | 0 | 0 |
| [q39/attempt-01](q39/attempt-01/native-run/summary.json) | false / 0 | 0.252894736842105 | 8 | 12 / 3 | 2 | 17 | 66,387 |
| [q39/attempt-02](q39/attempt-02/native-run/summary.json) | false / 0 | 0.00 | 5 | 6 / 3 | 2 | 11 | 35,190 |
| [q39/attempt-03](q39/attempt-03/native-run/summary.json)（32B） | false / 0 | 0.00 | 15 | 18 / 3 | 2 | 23 | 82,356 |

表中token与调用均包含该次双模型启动；每次已完成启动为2调用、82 token。未删除失败结果，也没有以成功尝试覆盖失败成本。

## 公开轨迹诊断

| 尝试 | 公开证据支持的判断 |
|---|---|
| q22/attempt-00 | 原生通过，但actor未采纳helper并列价格采样，直接将list_price改为prc_v2；价格含义及数据集身份未独立验证。 |
| q35/attempt-00 | 只筛选任一年评论的产品后计品牌，没有要求每个品牌覆盖全部三年。 |
| q35/attempt-01 | 修复不存在review_date后仍使用任一年IN条件，缺少逐品牌三年覆盖。 |
| q35/attempt-02 | 按产品分组返回多个1，被50行截断；提交30不是完整品牌数。 |
| q35/attempt-03 | 把属性值用于评论表条件，SQL超过10秒；超时不能支持提交0。 |
| q35/attempt-04 | 在品牌属性表猜Review键，并用属性值作日期条件，计得0。 |
| q35/attempt-05 | SQL包装改变，但仍为任一年匹配，未建立三年覆盖。 |
| q35/attempt-06 | 对三个计数标量做INTERSECT，空结果反复执行4次后提交0。 |
| q35/attempt-07 | 逐品牌三年列已有，但结果是被50行截断的列表；提交32没有完整总数证据。 |
| q35/attempt-08 | 增加外层COUNT得到823，但只读review_year，未覆盖其他已填时间字段。 |
| q35/attempt-09 | 混用原始时间字段，COUNT(DISTINCT)未先限制请求年份，额外年份可能排除合格品牌。 |
| q35/attempt-10 | 派生年份混合INTEGER/TEXT，且遗漏Brand属性键过滤，把其他属性值计为品牌。 |
| q35/attempt-11 | strftime与review_year混合TEXT/INTEGER，再用字符串年份比较，得到698；类型及总体仍未证明。 |
| q35/attempt-12 | 年份转为TEXT，但返回逐品牌1列表，被50行截断；提交1。 |
| q35/attempt-13 | 把brand属性值与评论ref_id比较，错配关联键，得到0。 |
| q35/attempt-14 | 年份归一为INTEGER，但仍返回逐品牌1列表，被50行截断；提交1。 |
| q35/attempt-15 | 建议验证已要求外层总计数，但actor最终仍提交逐品牌列表首值1，未得到scalar总数。 |
| q35/attempt-16 | 回到产品ref_id逐组计数，返回被50行截断的1列表；提交30，品牌总体未建立。 |
| q35/attempt-17 | 仍按产品ref_id分组，返回被50行截断的1列表；单次helper未改变实际计量，提交30。 |
| q35/attempt-18 | 增加关联采样，先猜小写brand无结果，再取Brand Name样本；最终混用品牌属性与评论年份、超时后提交1。来源、品牌键覆盖及每品牌三年总体仍未验证。 |
| q35/attempt-19 | 正标签保留已增加，但父agent轨迹审查指出目标证据未检出；实际仍按产品ref_id分组，截断1列表后提交1。 |
| q35/attempt-20 | 父agent轨迹审查确认Q34:O2品牌标签证据已交付；actor未采纳，实际仍按产品ref_id分组，截断1列表后提交1。 |
| q35/attempt-21 | 父agent加强诊断回复后，helper仍把产品列表误称品牌；实际SQL仍按ref_id分组，截断1列表后提交30。 |
| q35/attempt-22 | 已增加entity_key_candidates提前协助，实际仍按产品ref_id分组，返回被50行截断的1列表后提交30；未执行品牌来源与品牌级总数测量。 |
| q35/attempt-23 | 新增提前协助后仍按ref_id分组，得到被50行截断的产品1列表后提交1；未形成品牌总体测量。 |
| q35/attempt-24 | 父agent审查指出3次helper建议已交付，但actor未执行样本；实际先计任一年评论产品，再计任一年品牌2559，缺少每品牌三年覆盖。 |
| q35/attempt-25（32B） | 同源码同预算，仅替换helper模型。分别统计2019/2020/2021的产品ref_id，得到4619/4453/4720，提交首值4619；没有品牌总体或逐品牌三年交集。helper仍建议混合Brand/Brand Name/Processor Brand且无LIMIT的样本，actor未执行；年度边际计数漏诊在后续源码修复。 |
| q35/attempt-26（32B） | O4仍按ref_id分组，返回被50行截断的产品1列表，提交30。父agent公开交互审查确认：两次helper首次建议因缺attrs schema引用被拒，修正重试在各20秒请求的剩余约7.63/9.37秒窗口超时；没有品牌样本或品牌总数测量。两个error调用的实际16,631 token usage完整计入。 |
| q35/attempt-27（32B） | 两次单表样本SQL及Q34:O2/Q23:O3完整交付，actor均未执行；O4改计任一年评论产品8446，收到“不等于品牌数”的纠正后仍提交8446。本次无timeout或transport故障，不能归于source缺失；实际仍未测量品牌三年交集。 |
| q39/attempt-01 | 实际采样items_g2候选价格，却在产品avg_rtg上求均值；vrf报错后删除verified条件，未关联review评分，也未验证active总体；BETWEEN区间重叠。四个公开均值本身的max-min约0.58，提交0.252894736842105且未按两位小数，语义与算术均未解决。 |
| q39/attempt-02 | CASE与失败测量诊断促使actor改为AVG(f.rtg)，但items_g2与fdbk_g3仅凭同名ref_id关联，未验证关联覆盖；未筛active且BETWEEN仍重叠。四档均值全NULL后提交0.00，NULL不构成零差值证据。 |
| q39/attempt-03（32B） | helper给未过滤价格样本并另加vrf建议，actor加Office Supplies过滤；空结果后在items_g1/g2/g3间搬用错误字段，15QUERY耗尽后提交0.00。未形成rating测量，本轮rating人口、NULL和active等诊断没有被触达，不能将这些分支写成实际改善。 |

## 当前成本与验证

已完成 32 次局部开发尝试：原生通过 1 次，失败 31 次，共 151 次非终局QUERY。总计 **349 次模型调用、1,095,865 token、957.75 秒模型生成**；其中启动 64 调用、2,624 token，题内推理 285 调用、1,093,241 token。外部模型API费用0，GPU费用未计价。

角色调用：preflight=32, helper_preflight=32, actor=188, helper=97。全部已完成attempt的summary成本与统一账本逐项一致。q39-00仍为prepared-only零费用；q39-03新增23次调用、82,356 token（含2次启动），全部调用为ok；q35-26两个超时error调用的16,631 token实际usage继续保留在总额内。最终完整B/C运行的已结算成本单列，不纳入本次局部开发总额。19..21、24..27及q39-02..03关于检索/交付/helper建议的细分结论来自父agent公开交互审查，本报告独立复核SQL、评分与费用。

父agent已实际执行完整benchmark冻结版本的相关回归，**908 passed（3.02秒）**；报告在启动前独立核对冻结plan中19份生产源码哈希，与当时工作仓库及冻结source逐项一致。本轮来源引用、建议顺序、rating条件、status schema检索、NULL测量和年度边际计数诊断均为建议级检查，无actor新增semantic veto。此前q35-26源码908项（2.92秒）及目标收缩69项定向结果保留为历史记录；q35-27与q39-03原生仍失败，测试通过不能替代实际性能。验收后工作仓库的修改与909项回归另记于后记，不能归入本次冻结benchmark。报告未重复运行测试或模型。

32B helper对照已完成q35-25，revision为 `5ede1c97bbab6ce5cda5812749b4c0bdf79b18dd`。以q35-24冻结源码为参照，20份EGAB源码、15份上游源码、runner、37项历史文件哈希、公开cases、limits及非helper配置逐项一致；helper上下文24576、输出512 token、最多6调用/3请求等预算不变。完整public-input哈希因helper配置改变而不同，不能写成两份输入文件完全相同。14B与32B两次均false/0；32B仍未形成品牌三年交集，不能声称能力提高或原生成绩改善。

32B官方验证清单为 [verified-manifest.json](/home/lzh/egab-core-research-20261016/benchmark-selection-20261022/download-qwen32b-range-20261024/verified-manifest.json)，SHA256 `944c8b42d6fcd9c363ea35de8272a812dfd856f57b85e7bc074624881071b932`，含17个权重分片、27个文件，共65,539,412,503字节。报告独立核对清单哈希及数量总额；模型权重逐文件官方校验由父agent完成。

## 完整验收与后记

q35局部开发保留attempt-00..27共28次失败，q39-03也已结算失败；32B局部开发没有带来原生通过。最终冻结版本继续使用原7B actor与14B helper、brief、guard-only、无semantic assistance和entry-control，复用pilot-v11-14b baseline。B/C均从第0题开始，C从空经验库积累。运行正常exit 0；[verify_full_run.py](verify_full_run.py) 已核对80份episode、120个配对outcome、新增baseline调用0、安全终局投影及含startup成本，[verification.json](../pilot-v11-ordered-fixes-20261025/verification.json) 为 `verified=true`。

| 完整40题臂 | 原生通过 | 平均reward | 通过题号 |
|---|---:|---:|---|
| baseline（复用） | 4/40 | 0.046665 | q5、q8、q22、q27 |
| B：EGAB无经验 | 1/40 | 0.0083325 | q8 |
| C：EGAB有经验 | 2/40 | 0.03 | q8、q27 |

C的q22、q35、q39均为false，局部q22通过未在完整序列复现。B/C相对baseline均无新增通过题；C相对旧完整C恢复q8、q27但失去q5，不能写成优于baseline。完整运行新增 **1010次模型调用、2,202,857 token、878.27秒模型生成**，包含2次启动、82 token；全部1010调用为ok，新增baseline调用0。这些费用单列，不混入前述32次局部开发的349调用、1,095,865 token。运行完成不表示语义或性能问题已经修复。

完整分析见新运行的 [review.md](../pilot-v11-ordered-fixes-20261025/review.md) 和 [trajectory-diagnostics.json](../pilot-v11-ordered-fixes-20261025/trajectory-diagnostics.json)。本报告仅复核已安全投影的最终验收与诊断，不读取私有参考、题库或终局正文。

在完整运行及独立验收之后，父agent才修复工作仓库 `database_investigation.py` 对“rounding to … decimal places”的词形漏检，并补充实际会话回归。新增用例先出现1失败、2通过，修复后3通过，相关回归最终 **909 passed（2.96秒）**。冻结源码未变，没有新增模型调用或原生分数；这项后续修复不能解释或改善已经完成的4/1/2成绩。冻结benchmark的回归证据仍为908项，验收后工作仓库的证据为909项。
