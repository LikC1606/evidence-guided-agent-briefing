# v11 完整 benchmark 结果（2026-10-24）

完整原生运行已结束，主进程exit 0，B/C各40题及80份新episode完整。**baseline / 无经验EGAB / 保留经验EGAB分别答对4 / 2 / 1题；没有任务净收益，保留经验组进一步退化。** 本轮复用历史baseline，没有重新运行它。

## 原生成绩与成本

| 指标 | A：历史baseline | B：无经验EGAB | C：保留经验EGAB |
| --- | ---: | ---: | ---: |
| 正确数 | 4/40（10%） | 2/40（5%） | 1/40（2.5%） |
| 原生平均reward | 0.046665 | 0.026665 | 0.005000 |
| 累计reward | 1.8666 | 1.0666 | 0.2 |
| 迁移前 / 后正确数 | 2/20、2/20 | 2/20、0/20 | 1/20、0/20 |
| 迁移前 / 后平均reward | 0.03333 / 0.06000 | 0.05333 / 0 | 0.01000 / 0 |
| QUERY | 406 | 374 | 290 |
| actor / helper调用 | 457 / 0 | 418 / 93 | 331 / 94 |
| 总token | 534,200 | 938,006 | 1,182,271 |
| 模型生成秒 | 220.63（历史） | 356.33 | 486.72 |
| token相对A | 1.00倍 | 1.756倍 | 2.213倍 |

题号均为0-based：A答对q5、q8、q22、q27；B只答对q5、q8，丢q22、q27；C只答对q5，丢q8、q22、q27。B/C相对A救回题均为0，C相对B再丢q8，token再增加26.04%。B的q5同样正确且reward提高0.4，但被其他题的损失抵消，不能只看该题或查询次数减少。

正式新推理为936次模型调用、2,120,277 token；另有双模型启动预检2次、82 token。全账本共 **938次调用、2,120,359 token、853.97秒模型生成**，外部模型API费用0，GPU费用未计价。457次baseline调用及534,200 token均为历史成本，本轮baseline新增调用为0。各表的臂成本不含启动，历史时延不冒充同期测量。

原生分析：[run/analysis.json](run/analysis.json)。机器复算：[verification.json](verification.json)。完整实际调用：[run/calls.jsonl](run/calls.jsonl)。

## 配置及验证

actor为原Qwen2.5-7B-Instruct，greedy、512输出token、24调用、15 QUERY、240秒/题；helper为获准的Qwen2.5-14B-Instruct，固定revision与权重摘要，仍3请求/6调用、每请求2步/20秒/512输出token。response上限60秒。protocol 11、brief模式，不给actor添加ASK动作提示；C从空库开始保留本轮历史，不加载旧run或单题开发经验。

同一run_index=0、seed=42、40题序列，上游、数据、actor提示、预算与复用baseline匹配。运行使用冻结源码、离线Docker镜像及GPU 0。完整命令及路径见[README.md](README.md)，配置见[plan.json](plan.json)。

复核结果如下：

- A/B/C各40个唯一原生outcome，instance_id/index逐题相同；B/C各40份episode、每题一个终局receipt。
- 原生success计数、reward均值、episode/臂/全调用账本及token一致，没有损坏行或缺失usage；startup费用单列。
- 19份生产源码与单题最终attempt-04及当前仓库一致；attempt-04另有replay脚本。154份上游摘要一致，数据库运行后SHA256未变。
- 单题计划协议字段10与本轮11均使用brief，现有分支不会因此改变行为。helper及actor模型配置一致，本轮正式冻结另外保存了14B文件摘要。
- 全部938次模型请求均正常返回；B的374次SQL含101次ERROR、33次empty，C的290次SQL含98次ERROR、27次empty。模型传输成功不代表SQL或任务正确。
- B有92个协作job，其中91次合法新交付，另1个job在q39因delivery_limit不可用并消耗2次helper调用；C的94个job均合法新交付。B/C分别12/65条回复带来源（包括本题观察，不等同于历史引用）。交付和引用仍未转化为净收益。
- 独立只读复核重算了所有原生成绩、题序、成本、baseline新增调用0及q10分叉。未读取题库expected、参考SQL或终局评分observation，只使用success/reward安全投影、非终局公开轨迹及不透明哈希。

## 为什么单题通过没有在本轮复现

原生q10在A/B/C均失败，reward均为0。此前attempt-04的原生通过记录保留；它从旧Q0–Q9公开回执重建经验，本轮C使用本轮实际产生的历史，模型输入不同。

| q10 | 单题attempt-04 | 本轮B | 本轮C |
| --- | --- | --- | --- |
| 原生成功 / reward | true / 0.5333 | false / 0 | false / 0 |
| QUERY / actor / helper | 7 / 8 / 3 | 13 / 14 / 3 | 10 / 11 / 3 |
| SQL ERROR | 0 | 7 | 4 |
| 关键路径 | 完整记录采样→空关联→attrs_g3→按Brand计数 | 获取键后重新猜不存在的brand/main_cat并重复错误条件 | 宽LIKE搜索→对键值字典计数→猜列→把品牌名是否含musical当总体过滤 |

B在O2/O4/O5后用完3个请求，第三条建议到O6才让actor采样到ref_id/attr_key/attr_val。O7已看到Brand/Brand Name，O8却再次查询不存在的brand；随后将main_cat放在属性表而未建立关联，O12/O13重复同一错误。最终提交Lamy，没有成功的目标聚合支持；仍余2条QUERY和3次helper调用，但3个请求已用完。

C与attempt-04的前两条QUERY/回执及初始actor消息相同。第二次helper的当前对话、预算及任务要求也相同，但历史来源、顺序、属性投影及可读枚举不同：C额外可见items_g3.main_cat受限类别画像，两路都有相同的items_g3完整列结构。实际helper输入分别为6,036与6,504 prompt token。

第二条建议由单题的“检查attrs_g1实际键值”变成本轮的“在attrs_g1和attrs_g3搜索brand/musical相关键值”，O3因此从完整记录抽样变成宽LIKE搜索。O4把包含musical的Best Sellers Rank字典按键值计数，未按产品关联或品牌分组。第三次helper确实通过ranking_result提醒总体/计数粒度未验证，却只泛泛建议检查代表记录；actor随后在items_g3猜4个不存在字段，最终筛选“品牌名称含musical instrument”的行并提交一个count=1的品牌。

分叉前的实际调用可直接比较：[attempt-04 helper call6](../q10-until-pass-20261024/attempt-04/run/calls.jsonl:6)与[完整C helper call626](run/calls.jsonl:626)。可证明输入和建议都发生变化，不能据此独立归因于某条类别画像；未做固定历史的反事实回放。q10定位也不能替代q8/q22/q27的逐题归因。

本轮实际暴露的缺口是：协作请求过早耗尽、拿到结构后仍猜列、宽泛文字建议被改写为错误总体和计数，以及经验输入改变后建议与行动缺乏稳定性。它们是后续优化依据，本次运行没有把新修复插入中途或改写结果。

## 结果范围

本次是“7B actor＋14B EGAB＋brief＋当前实现”相对历史7B baseline的完整开发评测；模型总计算量不同。旧v10的7B helper及ASK入口也不同，不能将变差单独归因于模型大小、brief或某项改动。这40题已多次用于开发，不能作为heldout或泛化证据。

此前806项及32子测试通过，只能作为本轮冻结实现的工程证据；最新任务结论以本次完整原生成绩为准：**当前EGAB仍明显低于baseline，保留经验尚未带来收益。**
