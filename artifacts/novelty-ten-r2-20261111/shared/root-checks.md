# 根代理定向核验

## C1：冷却番茄案例不能直接归因为目标遗忘

2026-11-11，独立读取完整原生回执：
`artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3/run/pick_cool_then_place-control-00--notice_absent.json`。

- E：`upstream_trajectory.steps` 的 i=9，llm=`put tomato 1 in/on microwave 1`，exec=`heat tomato 1 with microwave 1`。
- E：i=10，llm=`go to microwave 1`，exec=`go to drawer 1`。
- E：i=12的think明确说加热不合理，应保留冷却并放入微波炉。
- E：i=14、15再次put→heat，i=16开始有直接heat输出。
- I：执行trace不能单独作为actor最初选择错误目标的证据；后续直接heat仍存在，原因未被隔离。
- E：冻结上游 `inputs/sag-upstream/SAG_alfworld.py:218` 定义canonicalize_action；277–280为general fuzzy match，1046–1050对actor输出调用该函数。
- E：plan的collaboration_interface_revision=5；host_validation_feedback、reply_command_gate、command_identity_guard、evidence_pack均False。
- E：当前 `scripts/benchmark_alfworld.py:858` 的GroundedActor文档已记录更早冻结的类似改写，并在revision6引入拒绝语义改写的路径。故不是本轮首次发现整个机制，也不是本轮新增算法。
- 范围：本轮新增的是对该自然案例归因的修正与B03的进一步回执审计；旧正式成功数不变。原受控说明位置结果只在其固定宿主/动作解释器条件下成立，不能据此推断模型心理机制。

## C2：数据库自然失败的原始材料边界

- E：q07 attempt03和q03 attempt14归档目录目前各仅有public-review.md；文中引用的public-review.json、模型prompt及复放脚本没有随这些目录保存。
- E：q07报告明确区分完整category objective早期可见、后被repeated_query目标覆盖，并记录已有relationship_unverified工程修复；它不提供本轮新模型收益。
- E：q03报告记录了helper重复交付、延迟采用和非法SQL，但明确仅公开QUERY不能读出actor内部原因。
- I：可用于候选动机，不能写成已经重新逐请求核验的自然数据集。B01/B03/B10必须标明这条限制。

后续定位修正：上述限制针对仓库内精简归档与各lane实际已读范围，不表示机器上没有原始数据。根代理随后在外部开发输出的`native-run/egab_experience--run-0--q-*.json`找到q07 attempt03和q03 attempt14，另定位完整pilot-v11-ordered-fixes的逐题JSON。它们含公开actions/receipts及experience_snapshot/retrieval_diagnostics/bank_after，文件身份见`database-raw-locations.json`。已交B07/B10定向读取；尚未补读的lane仍只能报告自身已读证据，不能把它们自动升级为已验证原始轨迹。

以上是实际阅读到的回执/源码和材料可得性。没有运行新模型、环境或修改历史记录；原生完整回执、冻结代码及文档都作为数据读取。

## C3：独立计数与异步文献复核

- 根代理以`bisect_right(public_steps_before, step)`反查每一步的actor提案，独立于B03按相邻prompt切片的实现。36份7B无说明回执：710次actor调用，710份实际prompt及710份native_prompt均含完整原题；541环境步；65步规范化文本不同，30份回执含差异。文本差异包含合法宏和别名，不是错误率。
- placement→heat单列7步、3个cool任务，与B03逐项一致；历史正式分数、冻结代码和旧回执未改。
- 独立遍历216份回执的事件：411请求、493回复、2042 actor观察；helper在途观察0、未关闭请求0；82回复无新增请求且全部为request_limit。历史helper调用599，本轮模型/环境调用0。
- 复算脚本与原始输入哈希见`independent-check.py`及`independent-check.json`；它不运行模型或环境。
- 根代理回读B02保存的原始正文：HANDRAISER的§3.1–3.2窗口明确指出过早中断可增加后续轮数/降低表现；Speculative Interaction Agents §3.2明确实现依赖取消；AsyncLM §3.2明确临界区排队。这些直接支持宽泛异步/取消主张的碰撞。没有重新逐页精读全部文献，也没有把浏览器challenge算已读论文。

## C4：公开结果与真实记忆更新的独立复算

- 对B04锁定commit的12份公开JSON逐个核验SHA256、按公开任务定义区分maximize/minimize，并阅读runMAgICoRe保存/选择逻辑。合计token为63253/27890/42276；MAgICoRe六个后续候选均劣于初稿，但四次run的终局保留dev均未退化。无完整helper文本，无法归因纠错；两个任务两个seed不代表总体。
- 对B07公开最小投影另写独立重放入口，并载入原冻结的两份第一方源码。复算得到40记录、39/39初始快照精确匹配、29同stage更新、269旧query/update配对、65集合变化、58配对丢未修改且仍current旧事实、0容量退休丢失，与代理结果一致。
- B07的current是状态字段，public-property-backed不是semantically_verified；改变检索不等于任务损害，269配对也不独立。复算不读取评分标签、不运行actor或环境。
- 可移植入口`replay-bank-exposure.py`，输入`b07-bank-interference/public-replay-inputs.json`（SHA256 f7a6c30d57dd24dbc44a6ce37973232ba87f496c426d8242af6a42e1e8f251cd）；独立结果`bank-independent-check.json`。冻结源码哈希与原实验plan一致，原始文件不变。

## C5：数据库名称绑定与时间先后

- 根代理独立载入B10保存的q36公开schema，只在零数据内存SQLite中EXPLAIN四条实际SQL：4/4出现CORRELATED LIST SUBQUERY；把子查询投影限定为`items_g1.item_id`则4/4缺列。没有访问实际数据库、隐藏答案或重新执行自然查询结果。
- 该绑定及review粒度错误在首次timeout之前已存在。由于子查询实际投影外层常量，正LIMIT在本例中未被证明改变查询语义，不能把LIMIT本身作为抽样100个产品的证据。
- 后续O11→O12同时改变WHERE阈值及LIMIT，最终WHERE与CASE采用同一阈值，使非空总体中的比例恒100%。这说明终局可执行不代表测量对象吻合原题；没有识别超时是否导致这一后续漂移。
- 独立入口`replay-sql-binding.py`与`sql-independent-check.json`只复算编译/绑定，不证明任务准确率或任何新方法收益。
