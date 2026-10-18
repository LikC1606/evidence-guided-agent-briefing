# 从先验分析转向失败证据编译

日期：2026-10-08。状态：方向冻结与离线盘点，不是新的模型实验结果。

## 决策

论文主问题从“什么先验文字对 agent 有效”改为：

> **给定可观察的失败证据，怎样把它编译成环境绑定、最小、可验证、可
> 拒答的修复策略？这种策略在哪些失败状态之间可以迁移？**

研究对象不再是 briefing 的长度、格式或背景知识量，而是一个完整的
**repair envelope**：

```text
failure signature
    -> applicability gate
    -> minimal legal edit
    -> independent acceptance contract
    -> fallback / abstain rule
```

这个转向直接利用已有 EGAB 资产，同时避开继续扩大低辨识度的自然语言先验
消融。当前结论仍是局部开发证据；本文件定义下一篇论文的可检验对象，不能把
“compiler”称为已经验证的系统能力。

## 为什么旧问题应当停止

已有结果已经排除了几种低价值主张：

1. Stokes 固定预算实验中，精确 MUMPS 配置能稳定恢复，抽象根因解释不能；
   这说明可执行编辑比背景诊断更接近有效单元，但预算截断使其不是纯信息因果
   效果。
2. 跨任务动作/检查实验中，通用检查卡没有修复真正的输入类型和输出字段契约；
   它没有显示独立收益，也不能被解释为有害。
3. 条件迁移队列中，抽象经验加条件的正差异全部来自交付，而不是已经交付程序
   的科学质量。
4. failure-conditioned pilot 的第一轮已有 46/48 个程序正确；第二轮主要暴露
   过度修改和长度截断，而不是有效的恢复头部。

这些结果共同说明，继续问“哪种先验更长、更结构化或更有条件”会把搜索预算花在
错误层次。真正尚未被清楚定义的是：**一个修复建议什么时候算完整，什么时候算
可迁移，什么时候必须停止并拒答。**

## 核心对象：Repair Operator

令可观察失败状态为 `s = (x, e, E, B, K)`：

- `x`：当前程序或候选结果；
- `e`：日志、错误类型、输出形状、数值和执行轨迹等公开证据；
- `E`：环境能力与版本，包括可用后端、API 版本和资源限制；
- `B`：剩余调用、时间和输出预算；
- `K`：任务的交付契约和独立验收规则。

一个 repair operator 不是一句建议，而是：

```text
r = (signature, precondition, edit, check, fallback, abstain, provenance)
```

其中 `edit` 只能使用任务允许的动作；`check` 必须使用公开观察并能拒绝
一个看似成功的修复；`fallback` 保留合法替代路线；`abstain` 指定环境能力不满足
时的停止条件。操作符的效用按计划请求计，而不是只在“成功交付的程序”上计：

```text
U(r) = I(validated_recovery)
       - λ·I(invalid_delivery)
       - μ·edit_cost
       - ρ·harmful_edit_on_valid_candidate
       - κ·brief_and_verification_cost
```

这一定义把交付失败、错误修复和真实数值恢复拆开，避免把 finite output、零场或
analytic fallback 当成成功。

## 编译器接口

编译器接收失败记录和环境快照，输出如下中间表示；所有字段在模型调用前冻结，
不能从同一比较的治疗结果反推。

```json
{
  "operator_id": "petsc-lu-to-mumps-v1",
  "failure_signature": {
    "observables": ["ksp_reason == -11", "solved_vector_finite == false"],
    "scope": "stokes_basic/draw-0",
    "confidence": "moderate"
  },
  "applicability": {
    "required_capabilities": ["petsc", "mumps"],
    "public_predicates": ["direct_lu_backend_is_available"]
  },
  "edit": {
    "kind": "config_assignment",
    "target": "pc_factor_mat_solver_type",
    "value": "mumps",
    "max_changed_lines": 1
  },
  "acceptance": {
    "required": [
      "ksp_reason > 0",
      "all_solved_vector_entries_finite",
      "all_requested_evaluations_finite",
      "heldout_relative_l2 <= threshold"
    ]
  },
  "fallback": "retain_original_route_and_report_unresolved_backend",
  "abstain_if": ["mumps_unavailable", "signature_not_observed"],
  "provenance": ["trace_summary.json", "backend_intervention.json"]
}
```

这个表示比把 MUMPS 写进 AGENTS.md 更强：它规定了何时适用、改哪里、如何验收，
以及何时不能照做。

## 要测的不是“是否听从”，而是四个可观察能力

| 能力 | 可观察终点 | 现有资产中的证据边界 |
|---|---|---|
| Signature grounding | 选中的失败签名与独立运行记录一致 | Stokes trace 已有；尚未做跨任务统计 |
| Minimal repair | 编辑命中预注册的最小补丁，且未改动无关逻辑 | MUMPS 单行干预是局部见证；尚未做编译器输出比较 |
| Contract completeness | 输入类型、必需字段、求解器收敛和数值结果全部通过 | AC 的 list/dict 与 `element_degree` 遗漏暴露了缺口 |
| Defeasible transfer | 签名或能力不匹配时拒绝旧操作、回退或报告未解决 | stale-actionable 与 pilot 仅给出设计线索，未完成验证 |

建议使用以下主指标：

```text
RS  = signature-matched repair selections / planned requests
MC  = minimal edits passing the independent verifier / delivered edits
CC  = complete acceptance-contract fields / required fields
DT  = correct abstain-or-fallback decisions on mismatched states
VR  = validated recovery / planned requests
H   = harmful edits on initially valid candidates / valid-candidate requests
```

`VR` 是结果指标；`RS/MC/CC/DT` 是过程和安全指标。论文不能只报告最终
成功率，也不能把模型写在 decision_note 中的“我检查了”当成检查已经执行。

## 第一批离线证据如何合并

下面的表只复用已经冻结的记录，不增加模型调用，也不把不同任务拼成一个
总体成功率。

| 失败签名族 | 候选操作符 | 已观察到的事实 | 对新论文的用途 |
|---|---|---|---|
| PETSc LU setup / KSP `-11` / zero solved vector | 设置 MUMPS，并检查 KSP、向量和 held-out 误差 | 四个 Stokes 程序经单行干预全部收敛，KSP 为 `4`，误差约 `1e-6` | `edit + acceptance` 的正向见证 |
| DOLFINx `dirichletbc` 构造器不匹配 | 删除不兼容参数，保留弱形式 | A 臂在该状态恢复；AC 版本因 `agent_knobs` 类型错误失败 | 证明通用检查不能替代接口契约 |
| 输出有限但求解器失败 / analytic fallback | 要求 runner 侧 solver provenance 和 finite solved vector | 原四个 Stokes 输出均可复现，但原求解 KSP 为 `-11` | 证明验收必须观察计算过程，不能只看返回数组 |
| 来源条件与目标环境不匹配 | 检查能力前提，拒绝或回退 | 条件迁移正差异全部是交付差异；valid 程序质量没有相应提升 | 负迁移与 abstain 的边界 |
| 已正确候选上的二次修改 | preserve-if-valid / low-output repair envelope | failure-conditioned pilot 第一轮 `46/48` 已正确，第二轮发生重写和截断 | 过度修复是主安全终点 |

这五类证据支持的是“修复包必须包含验收和拒答”，而不是“某个 MUMPS 提示
普遍有效”。

## 最小但有价值的下一项研究

先做一个 **零模型调用的编译器审计**，再做一批小规模前瞻验证。审计阶段应：

1. 从已有 artifacts 中抽取失败签名、实际观察、候选编辑和契约错误；
2. 为每个操作符标注 `signature / edit / acceptance / abstain / provenance`；
3. 检查是否存在“有编辑、无验收”“有验收、无适用条件”“验收只看返回数组”等
   不完整包；
4. 构造按失败签名族留出的 transfer matrix，不按模型重复次数计独立样本。

审计通过后，前瞻验证只需三个任务族、每族一个匹配状态和一个错配状态，比较：

```text
N       : 无修复先验
RAW     : 失败描述 + 编辑建议
COMPILED: 完整 repair operator
```

每个请求只允许一次低输出修复；初始候选已经通过时必须保持不变。把 `RS、CC、DT`
作为主终点，`VR` 作为次终点。若服务预算只能支持 18--36 次请求，也足以先回答
“编译包是否减少契约错误和错配跟随”；无需再做数百格的格式消融。

**升级条件**：在至少两个独立失败签名族上，`COMPILED` 同时提高 `CC` 和 `DT`，且
不增加 `H`；只有这时才值得继续测 `VR` 和端到端成本。

**停止条件**：如果完整包只提高返回格式而不提高独立验收，或在错配状态仍照做，
就把贡献收缩为失败记录与评测协议，不再声称 repair policy 有效。

## 与现有工作和 EGAB 的边界

执行反馈、ReAct/Reflexion 类循环、SWE-bench/自动程序修复和 agent memory 已经
说明“运行—观察—再尝试”有价值；因此本文不主张发明反馈循环，也不主张经验迁移
本身新颖。新的可检验对象是**修复包的完整性和跨失败状态的可拒答迁移**：把失败
证据编译为一个具有前提、最小编辑、独立验收和拒答条件的中间表示，并把过程指标
与任务终点分开。

EGAB 在这个方向中的角色也变得清楚：它是 evidence-to-operator 的编译和审计层，
而不是“把更多知识塞进上下文”的提示模板。已有 `references/egab-method-card.md`
中的 prior card 可以作为上游证据格式；本方向新增的是面向失败修复的 operator
和 acceptance contract。

## 当前结论

最值得继续的方向是：

> **Failure-conditioned repair compiler：把可观察失败编译成可迁移、可验收、可
> 拒答的最小修复策略。**

它比继续做自然语言先验消融更有价值，因为已有数据已经提供了失败状态、局部干预、
契约错误和伪恢复的四类机制证据；下一步可以用少量前瞻请求检验一个清晰的安全与
可靠性命题，而不需要再堆叠低辨识度的成功率。

