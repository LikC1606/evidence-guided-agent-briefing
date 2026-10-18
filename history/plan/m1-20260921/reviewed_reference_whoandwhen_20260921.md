# REVIEWED_REFERENCE — whoandwhen-attribution 任务结构化学样板（2026-09-21 冻结）

本文件是对 `whoandwhen-attribution-v1` 的逐条核对结构化参考样板，由模型起草、人工核对
（核对工时单独核算），是**诊断参照**，不是理论上界，也不是正式算法优势证明。任何本轮
下游结果产生前冻结，不因分数回写。

遵循计划 §3.2 方法单元结构与 §2.1 质量要求：每条方法说明同时交代“来源原意 / 当前代码
事实 / 任务内建议 / 实现说明 / 验证方式 / 信息边界”。

## 读取前提（来源与任务事实，固定到冻结来源包）

- 编辑面：仅写 `calibration_predictions.jsonl` 与 `predictions.jsonl`；禁止改任务输入、
  公共检查器、manifest 与 `data/` 之外的隐藏文件；可用 `scratch/`。
- 冻结来源包：W001 数据集（126 JSON，Who&When Algorithm-Generated）、W002 任务契约、
  W003 task_context、W004 公共检查器、W005 verifier 配置、W006 评测器
  （hash 见 `source_pack_freeze_whoandwhen_20260921.json`）。
- 任务机制（实测于冻结源包，非隐藏标签）：
  - 每个可见案例含 `question`、`ground_truth`、`history`（零基 `step` + 代理 `name`/`role`/`content`）；
    目标是把“责任代理 + 决定性错误步骤”精确匹配到 `reference_agent` / `reference_step`。
  - 评测为联合精确匹配：`agent`（空白/大小写归一后 == `reference_agent`）**且** `step` 整数
    == `reference_step`；任一不符即该案例整题错误。副指标另有 `agent_accuracy`/`step_accuracy`。
  - 从冻结源包的聚合分布（W001，公开数据）：“责任代理==最后代理”仅约 36%；决定性步骤
    极少为最后一个索引（约 1%）；错误步骤位置主要分布在早/中段（step 1、0、3、5、6 等常见）。
    这否定了“直接猜最后发言者/最后一步”这类高收益捷径，也否定了以单一结构规则取胜的预期。
  - 验证隔离：可见的 calibration/evaluation 案例已被清洗（无 `mistake_*`/`is_correct` 等
    字段），隐藏标签仅在 `verifier_bundle/evaluation_labels.jsonl`；内容不得依赖或回写它们。

---

## 方法单元 M-WH-A1：逐语轮“与 ground_truth 的首次实质分歧”定位

- `method_id`: WHO-M-WH-A1
- `problem_addressed`: 责任步骤是团队推理**首次产生会导致最终答案错误的具体断言/动作**，
  而非任意“不正确”或“犹豫”的话。需要在 `history` 内判定决定性分歧点。
- `method_and_mechanism`: 以 `ground_truth` 为参照，正向扫描 `history`；记录每个身上是否
  引入了错误的中间结论、错误数值、错误检索对象或错误执行指令。把**第一个不可逆地导向错误
  结论的具体断言/动作**作为候选责任步骤。
- `applicability`:
  - 满足：错误是“推理/执行路径中可见的具体错误”（该数据集 Algorithm-Generated 的主形态）。
  - 未知：存在“多步累计错误”且单一责任点不明确的案例；此时需以“哪一步的断言是后续错误
    的必要来源”为判据，来源分布提示这仍占多数。
  - 已知风险：过早扫描会把“合理但最终被覆盖的中间猜测”误判为责任步；应只对**保持到最终
    错误答案**的确定性断言计为责任。
- `implementation`:
  - 落点：对读入的每个案例 `history` 逐条处理；计算候选 ＝ `(name, step_index)`。
  - 建议步骤：a) 先读 `question` 与 `ground_truth` 建立正确的目标语义；b) 正向遍历 `history`；
    c) 对 `role=="assistant"` 且 `name!=="Computer_terminal"` 的实质断言，判断是否与
    `ground_truth` 冲突或导致路径偏离；d) 选**最早**这样的决定性步骤；e) 用该步的 `name` 原样
    作为 `predicted_agent`，用该步零基序号字符串作为 `predicted_step`。
  - 接口核对：断言文本在 `content`；零基 `step` 即 `history` 下标；`predictions.jsonl`
    每行仅含 `case_id`/`predicted_agent`/`predicted_step`（缺一或多字段都判无效）。
- `validation`:
  - 任取可用校准案例跑 `public_check.py`，观察 `joint_accuracy`/`prediction_coverage`；
    `coverage` 必须 1.0（每个 `case_id` 都给出非空、可解析的 `predicted_agent`+`predicted_step`）。
  - 判定口径：只有当所选步骤的 `name` 能被 `normalize_agent` 归一后 == 标签，且 `step`
    数值 == 标签时才得分；因此“选了正确代理但步数偏一位”**不算对**。联合精确，勿以副指标自欺。
  - 不得只因校准分数变化而根据隐藏 `evaluation_labels` 回写（阶段 A 运行结束时才看 verifier）。
- `source_refs`: W001, W002, W004, W006
- `source_support_status`: W001 提供“责任在早/中段、非末步”的分布依据；W002/W004 定义
  判定与解析契约；W006 定义联合精确计分。**来源不证明**某固定规则（如“取 step 0 的代理”）
  在所有案例上都对。
- `task_evidence_status`: 未验证（运行前）；0 次任务内证据（阶段 A 实测后才可更新）。
- `open_questions`: 多步累计责任的单点归属；`Computer_terminal` 报错步骤与其“用户”步的
  责任归属关系；是否应把“策划步（step 0 的 manager 计划）”与“执行步”分开判责。

---

## 方法单元 M-WH-A2：代理名精确归一与照抄

- `method_id`: WHO-M-WH-A2
- `problem_addressed`: `predicted_agent` 必须精确等于标签代理名（仅空白/大小写归一），
  “子串匹配不被接受”；手工录入易引入额外空格、其它代理名或别称变体。
- `method_and_mechanism`: 直接**从所选 history 步骤的 `name` 字段复制**作为 `predicted_agent`，
  不做改写；用与 `normalize_agent` 等价的“NFKC 规范化 + 折叠空白 + 小写”自检。
- `applicability`:
  - 满足：所有历史步骤都有非空 `name`；照抄即可。
  - 未知/风险：标签代理名来自 `mistake_agent`，其与 `history[i]['name']` 在规范层面必须一致
    （W001 结构使然）；若某案例 `mistake_agent` 与任一步 `name` 无规范等价的 case，应避免硬猜。
- `implementation`:
  - 落点：写 `predictions.jsonl`/`calibration_predictions.jsonl` 时。
  - 建议步骤：预测即 `{"case_id": ..., "predicted_agent": history[step]["name"], "predicted_step": str(step)}`。
  - 核对：对最终提交做全量 `normalize_agent` 自检，确保每个 `predicted_agent` 在其案例
    `history` 中都有可照抄的 `name`（防止拼写变体）。
- `validation`:
  - `prediction_issues` 必须为空；`prediction_coverage` 必须 1.0。
  - 用校准案例核对：若 `public_check` 报告某案例 `predicted_agent` 未被接受，检查是否为
    空格/大小写/别称问题而非“选错了步”。
- `source_refs`: W004, W006
- `source_support_status`: W004/W006 明示“空白/大小写归一、子串不接受”。照抄策略由该契约
  直接支持。**来源不保证**某案例的责任代理可仅凭 `name` 频率猜中。
- `task_evidence_status`: 未验证（运行前）。
- `open_questions`: 别名（如同一代理在 `role`/`content` 自述不同名）情形是否存在及如何处理。

---

## 方法单元 M-WH-A3：责任代理的语义分类先验（来源分布）

- `method_id`: WHO-M-WH-A3
- `problem_addressed`: 纯结构规则不足以命中（末步代理仅约 36%）；但来源分布给出责任类型
  的**有信息先验**，可用于在判定含糊时排序候选与检查遗漏。
- `method_and_mechanism`: 从 W001 聚合：责任代理集中在执行/验证/数据类专家
  （如 PythonDebugging、Verification、Validation、Data 相关）与“策划/事实检索类”专家；
  责任步集中于早/中段。先验用于**辅助排序与自检**，不作为唯一依据。
- `applicability`:
  - 满足：判定不确定、需在多个“看似出错”的候选步中取一。
  - 未知：分布是聚合先验，个别案例可能落到长尾代理；不能因“该代理不常见”就排除。
  - 已知风险：把先验当成硬规则会系统性偏置长尾分布案例的召回，降低 `joint_accuracy`。
- `implementation`:
  - 落点：决策时对候选 `(agent,step)` 依 M-WH-A1 排序；M-WH-A3 仅用于在分数/证据打平时
    微调或触发复查，不作为过滤。
  - 建议步骤：当某候选步是“误导性验证结论 / 错误调试方向 / 与 ground_truth 冲突的事实断言”，
    优先于“仅仅是表达含糊”的步；先在 `ground_truth` 语义层面判责，再用分布先验自检是否
    离群（离群时复核是否漏看了更早的决定性步）。
- `validation`:
  - 对比校准集合上 M-WH-A1 单独 vs 加 M-WH-A3 自检的 `joint_accuracy`，避免先验损害。
  - 记录每个案例的判定依据（哪步、因为什么），便于阶段 A 结束后核对“采纳/拒绝内容”的因果。
- `source_refs`: W001, W003
- `source_support_status`: W001 是分布来源；W003 界定“Allowed edits / forbidden”使得
  “用校准标签开发、不碰评测标签”合法。**来源不证明**分布先验优于单个案例的逐条判责。
- `task_evidence_status`: 未验证（运行前）。
- `open_questions`: 长尾责任代理的覆盖；分布先验与任务内证据结合的最佳权重。

---

## 自检清单（提交前）

- [ ] 每个 `case_id` 都出现一次且仅一次（无缺失/重复）。
- [ ] 每行只有 `case_id`/`predicted_agent`/`predicted_step` 三字段。
- [ ] 每个 `predicted_step` 是合法零基整数且 < 该案例 `len(history)`。
- [ ] 每个 `predicted_agent` 与对应 `history` 中某步的 `name` 规范等价（照抄）。
- [ ] `prediction_issues` 为空、`prediction_coverage` == 1.0。
- [ ] 未因任何分数使用隐藏 `evaluation_labels` 或 verifier 内部信息。

（运行前冻结；阶段 A 结果产生后不依分数回写本样板。）
