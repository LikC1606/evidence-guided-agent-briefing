# P01 第一轮共同修订

结论：撤回初稿的独立“最小依赖重验证”主张，加入 P02/P03 的共同窄机制。
保留一项可实现规格，等待后续代理实现/查重；没有把旧 B07 改名。

## 由谁改变了什么

1. **P03 /root/r2_b10_database** 指出 q07 是成功观察与绑定解释矛盾，SQL 没有error。
   我接受：触发不能限于工具失败；必须包含消费时公开观察与所用解释不相容。
   但q07尚没有两种已确认、要求不同修复的解释，固定category映射应先过，不将其当算法必要性证据。
2. **P02 /root/r2_b09_credit** 给出 q18：建议无WHERE查看价格/类别，actor加筛选得空；原检验未发生。
   我接受其状态 H/a/a'/o，放弃“收到反例就修记忆”的宽操作。
   新规格先问实际a'到底检验了哪条解释，空结果只能更新其真正覆盖的部分，不能凭建议已发/执行成功关闭。
3. **root** 提供 PLANFENCE 正文，我已读§3.2/§4/§6：显式D(a)、精确parent lineage、action边界head核验已有。
   删除依赖标签/版本gate作为贡献；其inferred dependencies边界也不能自动当创新，因为 CUPMEM/StateAuditor已有推断。
4. **P03 的回应**接受固定grain规则/固定review重数MR，并承认q36缺认证FK，单位干预合法性仍未过资格。
   我接受：q36只提供语义失败动机，不能直接作为可实施数据变换；不生成有利fixture冒充自然证据。
5. **P02 的回应**接受原样SQL透传/AST-diff/额外过滤空结果仍open规则，并要求健康修改可关闭检验。
   我加入正面见证分支，避免新机制比“完全不得改建议”更保守。

## 共同机制，待实现的最小规格

目标：让agent记忆“哪些解释真正被实际执行检验过”，并在下一步选择残余检验。
不是存更多事实；不是强制照抄helper SQL；不是给消息打新标签。

输入：公开任务；两个明确、可被当前工具观测区分的解释H1/H2；建议probe a；实际SQL a'；公开结果o；剩余query预算。
解释必须由公开schema/用户单位/实际矛盾支持，并标proposal，不能作为正确答案oracle。
状态：每对解释维护{unexecuted, discriminated, unresolved, unsupported}，保存实际a'与结果receipt及覆盖条件。
输出：tested claims、残余未分解释、一个预算内probe或abstain；不凭empty宣告总体不存在。

可实现边界：先限SQLite只读SELECT与确定性受限语法，不做任意SQL等价或任意自然语言证明。
提取WHERE/投影/聚合/实体键的可见变化；能证明a'保持判别能力时接受改写。
空结果且新增过滤收窄了判别域时，保留原解释未区分；有独立正面见证时可更新已测试部分。
下一动作先删去无依据过滤、或补剩余投影/单位；只允许一条残余查询，预算不足则输出unresolved。
合法scope变换必须来自公开约束；没有主键/关系支持时不做行重数干预。
所有语义判断保留可撤回状态；缓存项记录“在何scope观察到”，不能泛化成全表或新任务事实。

最小代码模块：`classify_probe_delta(a,a_prime,public_schema)`；`update_discrimination(H,delta,o)`；`choose_residual(H,history,budget)`。
P02负责实际建议→执行差异和自然轨迹队列；P03负责统计单位/合法干预；P01负责持久状态、scope和证据不升级保证。
建议P08先实现受限parser与纯状态更新，单独报告其范围；自然task效果仍需actor continuation。

## 最近方法实际碰撞

E CUPMEM/STALE已将新证据转为KEEP/STALE/REPLACE/UNKNOWN，并搜索受隐含变化影响的state slot。
E StateAuditor已从draft推断隐含premise，按时间证据验证transition，再做repair/verify。
E PLANFENCE已按显式依赖版本在行动前核验；本方案不能泛称“状态新鲜却行为旧”首次出现。
I 剩余候选操作是按**实际执行后获得的判别证据**更新H的残余，而非对存储、响应或计划统一判新旧。
? VMAO/VERIMAP、verification-aware planning近期近邻交后续先查。
E 收尾已读Dar等VLDB1996 Semantic Data Caching §2.4/§3.1：regions、probe Q∧V、remainder Q∧¬V均已有。
其原文限single-relation selection；样本/LIMIT/聚合结果的证据强度与有限存在谓词才是当前需实测的消费边界。
P02最终将命题收窄exists_joint_nonnull/exists_unequal_pair；P03为exists/absence/sample-price/universal-scale四类。
NL→有限谓词translator必须公开计成本，semantic cache获得同一translator后仍为强对照。
若仅为SQL域coverage/remainder query，就是标准semantic cache；换为“记忆义务”也无增量。

## 最强简单控制与明确淘汰条件

必须比较全历史单agent、建议SQL原样执行、AST差异提示、固定“额外过滤且empty→未检验”规则。
还比固定grain/重数MR、普通SQLens/单位自检、query-snapshot cache、TMS+PRAGMA/schema查询。
相同总调用/工具预算；若省下一次重发，不能在候选中免费加入更多检验。
若自然case都被上述固定规则覆盖，撤算法主张，最多保留自然协作的失检统计。
若H必须靠隐藏答案/正确SQL构造，或健康等价改写频繁被判失效，停止当前实现规格。
若实际效果只保持原query检索不变，query-snapshot缓存直接解释，停止。
B07的269配对相关、65暴露变/58旧fact落选仍只作背景资格，不加为task harm。

## 下一最小实验

从q18类自然队列找至少2例失检和至少2例健康改写，冻结原prefix与公开回执。
先验证状态更新是否给出不同动作：未执行的判别才补probe，已提供正面见证的改写不重问。
随后由root安排同模型、同预算的短continuation；主指标为原生任务与多余探测数，非语法通过/保持率。
不先训练、不先设复杂评分权重；没有case资格就不扩大付费长跑。
第一版没有新模型/新环境；本lane研究正文和协作设计已完成，待后续复议。
