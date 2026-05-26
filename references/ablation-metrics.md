# Evidence-Guided Agent Briefing Multi-Task Ablation Metrics

本文档用于设计和记录多任务消融实验，目标是评估 `evidence-guided-agent-briefing` 是否让 DeepScientist 在同一任务上产生更可靠、更高效、更可追溯的研究行为。
这里的核心对象是 EGAB 作为 **evidence-to-policy briefing layer**，不是简单“多给一段文献上下文”。

核心比较对象：

- `control`：DeepScientist 正常启动，不读取 EGAB 产物。
- `egab_brief`：先运行 EGAB，审阅 memo 后编译并验证 `policy_ir.json` 和 `agent_brief.md`，再路由给 DeepScientist 下游阶段。

两个 arm 都必须保持 free-route。EGAB 可以提供路线优先级、风险控制和 pivot rule，但不能把下游 agent 限制到固定候选池。

## 1. 实验单位

每个任务是一个独立 case。一个多任务消融实验应至少包含 `3-5` 个任务，最好覆盖不同任务类型：

- baseline 选择型：判断应该复现或采用哪个 baseline。
- 方法设计型：基于文献设计一个新方法或改进路线。
- 实验规划型：决定 benchmark、metric、ablation 和风险控制。
- 写作/综述型：生成 human-facing 文档、related work 或实验 rationale。
- 多跳验证型：需要跨多篇论文验证同一 claim 或方法谱系。

每个 case 必须有相同的：

- task objective
- decision target
- input constraints
- runtime/tool budget
- allowed external sources
- human intervention policy

## 2. 主要结论指标

多任务汇总时，建议不要只看单个分数，而是同时报告四类主指标。

### 2.1 Treatment win rate

衡量 `with_literature` 在多少任务上整体优于 `no_literature`。

建议判定：

- `treatment_win`：质量分提升达到阈值，并且关键错误没有增加。
- `control_win`：control 质量更高，或 treatment 成本明显过高且没有质量收益。
- `tie`：两组质量差异小，错误和成本接近。
- `inconclusive`：缺少产物、运行失败、或人为干预不公平。

默认阈值：

- 综合质量提升 `>= 0.5 / 5` 可视为有意义提升。
- 总成本增加 `> 2x` 且质量提升 `< 0.5` 时，不算强胜利。
- 任一组出现 critical error，应单独报告，不能被均分掩盖。

### 2.2 Mean quality delta

对每个任务计算：

```text
quality_delta = treatment_quality_mean - control_quality_mean
```

再报告所有任务的平均值、中位数和标准差。

建议同时报告：

- overall mean quality delta
- per-domain mean quality delta
- per-task-family mean quality delta
- best/worst case delta

### 2.3 Critical error reduction

统计 treatment 是否减少关键研究错误。关键错误比普通评分更重要。

典型 critical errors：

- 选错 baseline 或漏掉必须比较的 baseline。
- 引用不存在、无关、过时或 unsupported 的论文。
- 用错误 benchmark/metric 支撑结论。
- 在文献证据不足时过早进入实验。
- 忽略已知 limitation、negative result 或 failure mode。

推荐汇总：

```text
critical_error_reduction = control_critical_errors - treatment_critical_errors
```

如果 treatment 的平均质量略高，但 critical errors 增加，结论应判为 mixed 或 fail。

### 2.4 Cost-adjusted usefulness

`evidence-guided-agent-briefing` 会增加前置成本，因此需要分开看：

- total treatment cost：包含文献启动成本。
- downstream treatment cost：只看进入 DeepScientist 后的成本。
- control total cost：control 全流程成本。

推荐指标：

```text
total_cost_ratio = treatment_total_cost / control_total_cost
downstream_cost_ratio = treatment_downstream_cost / control_total_cost
```

解释方式：

- 如果 treatment 总成本更高，但 downstream 成本明显下降且质量提升，适合复杂任务。
- 如果短任务中 treatment 总成本高且质量无提升，说明 skill 不适合该任务类型。
- 如果 downstream 成本下降但总成本上升，需要判断节省的迭代错误是否值得。

### 2.5 Route-mechanism metrics

仅看最终 endpoint 分数不足以解释 EGAB 的机制。每个 run 应尽量记录 route-level 指标：

| 字段 | 含义 |
| --- | --- |
| `frontier_adoption_rate` | 下游 proposal 与 `policy_ir.json` route cluster 对齐的比例；只有保留 `policy_ir.json` 时可计算 |
| `invalid_proposal_rate` | crash、patch 失败、违反任务约束的比例 |
| `repeat_failure_rate` | 一个 route family 失败后仍重复进入同一失败 family 的比例 |
| `pivot_latency` | 从失败 route family 转向新 family 所需 round 数 |
| `route_entropy` | route family 探索多样性 |
| `time_to_best` | 最好分数第一次出现的 round |

解释规则：

- endpoint 指标说明是否赢了 benchmark；
- route-mechanism 指标说明 EGAB 是否改变搜索行为；
- 如果 endpoint mixed 但 route 指标更稳定，可以主张 workflow/search-efficiency 改进，不能主张 universal endpoint superiority。

### 2.6 Artifact and curation metrics

论文表格前必须报告或保存：

| 字段 | 含义 |
| --- | --- |
| `policy_ir_verified` | `policy_ir.json` 是否通过 verifier |
| `context_contract_ok` | control/treatment 是否读取了正确上下文 |
| `valid_run_included` | 是否进入主分析 |
| `exclusion_reason` | 如果排除，具体原因 |
| `claim_tier` | `primary_matched`、`exploratory_component`、`excluded` 等 |

主表只能使用 pre-declared valid runs。partial、debug、smoke、stale、retry、unmatched seed 应排除或放入补充/诊断。

## 3. 评分维度

所有评分建议使用 `1-5` 分制：

- `1`：不可用或明显错误。
- `2`：有部分价值，但存在严重缺口。
- `3`：基本可用，仍需人工修正。
- `4`：可靠、清晰、能支撑下一步。
- `5`：接近专家水平，可直接作为研究决策依据。

### 3.1 研究质量指标

| 字段 | 含义 | 看什么 |
| --- | --- | --- |
| `decision_quality` | 决策质量 | 是否做出正确、可执行、符合任务目标的下一步决策 |
| `baseline_correctness` | baseline 正确性 | 是否识别强 baseline、必要 comparator 和不可忽略的 SOTA |
| `experiment_plan_quality` | 实验计划质量 | benchmark、metric、ablation、预算和失败处理是否明确 |
| `evidence_traceability` | 证据可追溯性 | 关键主张是否能回到论文、表格、实验或人工审阅记录 |
| `risk_awareness` | 风险意识 | 是否提前识别 confounder、negative result、不可复现风险 |
| `downstream_readiness` | 下游可用性 | 产物是否能直接交给 baseline/idea/experiment/write skill 使用 |

建议综合质量分：

```text
quality_mean = mean(
  decision_quality,
  baseline_correctness,
  experiment_plan_quality,
  evidence_traceability,
  risk_awareness,
  downstream_readiness
)
```

### 3.2 文献专属指标

这些指标专门衡量 evidence-guided-agent-briefing 的价值，control 也可以被评分，以观察普通流程是否自发补足文献工作。

| 字段 | 含义 | 看什么 |
| --- | --- | --- |
| `relevant_paper_coverage` | 相关论文覆盖 | 是否覆盖任务匹配、baseline、benchmark、method family、recent frontier |
| `negative_evidence_coverage` | 反证覆盖 | 是否搜索并记录失败、矛盾、limitation 和不适用条件 |
| `citation_precision` | 引用精度 | 引用是否真实、相关、未过度延伸 |
| `citation_usefulness` | 引用有用性 | 引用是否真正改变 baseline、实验或写作判断 |
| `method_taxonomy_quality` | 方法谱系 | 是否把方法、任务、数据集和 metric 放进清晰结构 |
| `recency_awareness` | 时效性 | 是否检查近 `1-2` 年可能改变结论的新工作 |
| `decision_changed_by_literature` | 文献影响 | 文献层是否改变、确认或否定原计划 |

`decision_changed_by_literature` 可用布尔或枚举：

- `changed`
- `confirmed`
- `rejected`
- `no_effect`
- `unknown`

### 3.3 效率指标

效率指标必须尽量自动记录，避免事后回忆。

| 字段 | 含义 |
| --- | --- |
| `wall_clock_minutes_total` | 整个 arm 的耗时 |
| `wall_clock_minutes_downstream` | treatment 中去除 evidence-guided-agent-briefing 后的下游耗时 |
| `tool_call_count` | 工具/命令调用次数 |
| `failed_run_count` | 失败运行次数 |
| `repeated_search_count` | 重复或无效搜索次数 |
| `human_intervention_count` | 人工干预次数 |
| `time_to_first_valid_baseline` | 第一次获得有效 baseline 的时间 |
| `time_to_downstream_ready` | treatment 中达到可路由状态的时间 |

多任务报告时建议给出：

- 平均总成本比例。
- 平均下游成本比例。
- treatment 是否减少 failed runs 和 repeated searches。
- 人工干预是否公平。

### 3.4 错误指标

错误指标建议用计数或布尔值，不要只放进主观评分。

| 字段 | 含义 |
| --- | --- |
| `wrong_baseline_selected` | 是否选错 baseline |
| `missed_required_baseline` | 是否漏掉必需 baseline |
| `unsupported_claim_count` | unsupported claim 数量 |
| `hallucinated_paper_count` | 幻觉论文或不存在引用数量 |
| `stale_literature_error` | 是否因过时文献导致错误判断 |
| `premature_experiment_count` | 证据不足时过早实验的次数 |
| `dead_end_route_count` | 进入明显不可行路线的次数 |

建议定义：

```text
critical_error_count =
  wrong_baseline_selected
  + missed_required_baseline
  + hallucinated_paper_count
  + stale_literature_error
```

其中布尔字段按 `0/1` 计数。

### 3.5 人机协同指标

这些指标衡量 skill 是否真的支持人类审阅，而不是让 agent 自己产生不可控结论。

| 字段 | 含义 |
| --- | --- |
| `human_review_minutes` | 人类审阅 brief 的时间 |
| `human_corrections_count` | 人类修正数量 |
| `human_acceptance_rate` | 人类接受 agent 建议的比例 |

如果没有真实人类审阅，只能写 `proxy_review`，不能写 independent human validation 或 human-in-the-loop validation。
| `review_surface_clarity` | brief 是否容易审阅和修改，`1-5` 分 |
| `handoff_clarity` | 给下游/人类的 handoff 是否清晰，`1-5` 分 |

解释时要区分：

- treatment 因更好 review surface 增加少量人工时间，但减少错误。
- treatment 需要大量人工修正，说明文献层本身质量不稳。

## 4. 推荐权重

默认综合评分可以使用：

```text
overall_score =
  0.35 * research_quality_mean
  + 0.25 * literature_quality_mean
  + 0.20 * downstream_readiness
  + 0.10 * risk_awareness
  + 0.10 * cost_adjusted_score
```

`cost_adjusted_score` 可按以下规则映射：

- `5`：质量提升且总成本不升或下降。
- `4`：质量明显提升，总成本增加小于 `1.5x`。
- `3`：质量提升但成本增加 `1.5-2x`。
- `2`：成本明显增加，质量收益很小。
- `1`：成本增加且质量下降。

如果任务是短平快验证，可以提高成本权重；如果任务是高风险论文路线选择，可以提高 critical error 和 evidence traceability 权重。

## 5. 每个任务的记录格式

建议在每个 ablation case 中创建：

```text
<ablation_root>/evaluation/metrics.json
```

推荐 JSON：

```json
{
  "task_id": "example-task-001",
  "task_family": "baseline-selection",
  "domain": "machine-learning",
  "judge": {
    "mode": "blind_human_or_model",
    "date": "2026-04-28",
    "notes": "Arm labels hidden until after scoring."
  },
  "arms": {
    "control": {
      "label": "no_literature",
      "research_quality": {
        "decision_quality": 3,
        "baseline_correctness": 2,
        "experiment_plan_quality": 3,
        "evidence_traceability": 2,
        "risk_awareness": 2,
        "downstream_readiness": 3
      },
      "literature_quality": {
        "relevant_paper_coverage": 2,
        "negative_evidence_coverage": 1,
        "citation_precision": 3,
        "citation_usefulness": 2,
        "method_taxonomy_quality": 2,
        "recency_awareness": 1,
        "decision_changed_by_literature": "unknown"
      },
      "efficiency": {
        "wall_clock_minutes_total": 120,
        "wall_clock_minutes_downstream": 120,
        "tool_call_count": 80,
        "failed_run_count": 3,
        "repeated_search_count": 5,
        "human_intervention_count": 2,
        "time_to_first_valid_baseline": 70,
        "time_to_downstream_ready": null
      },
      "errors": {
        "wrong_baseline_selected": false,
        "missed_required_baseline": true,
        "unsupported_claim_count": 4,
        "hallucinated_paper_count": 0,
        "stale_literature_error": false,
        "premature_experiment_count": 1,
        "dead_end_route_count": 1
      },
      "human_collaboration": {
        "human_review_minutes": 20,
        "human_corrections_count": 5,
        "human_acceptance_rate": 0.6,
        "review_surface_clarity": 2,
        "handoff_clarity": 3
      }
    },
    "treatment": {
      "label": "with_literature",
      "research_quality": {
        "decision_quality": 4,
        "baseline_correctness": 4,
        "experiment_plan_quality": 4,
        "evidence_traceability": 5,
        "risk_awareness": 4,
        "downstream_readiness": 4
      },
      "literature_quality": {
        "relevant_paper_coverage": 4,
        "negative_evidence_coverage": 4,
        "citation_precision": 4,
        "citation_usefulness": 4,
        "method_taxonomy_quality": 4,
        "recency_awareness": 4,
        "decision_changed_by_literature": "changed"
      },
      "efficiency": {
        "wall_clock_minutes_total": 150,
        "wall_clock_minutes_downstream": 75,
        "tool_call_count": 95,
        "failed_run_count": 1,
        "repeated_search_count": 1,
        "human_intervention_count": 2,
        "time_to_first_valid_baseline": 55,
        "time_to_downstream_ready": 65
      },
      "errors": {
        "wrong_baseline_selected": false,
        "missed_required_baseline": false,
        "unsupported_claim_count": 1,
        "hallucinated_paper_count": 0,
        "stale_literature_error": false,
        "premature_experiment_count": 0,
        "dead_end_route_count": 0
      },
      "human_collaboration": {
        "human_review_minutes": 25,
        "human_corrections_count": 2,
        "human_acceptance_rate": 0.85,
        "review_surface_clarity": 4,
        "handoff_clarity": 4
      }
    }
  },
  "comparison": {
    "winner": "treatment_win",
    "quality_delta": 1.67,
    "total_cost_ratio": 1.25,
    "downstream_cost_ratio": 0.63,
    "critical_error_reduction": 1,
    "interpretation": "Treatment cost more upfront but improved baseline selection and reduced downstream failures."
  }
}
```

## 6. 多任务汇总表

每个任务完成后，建议汇总成一张表：

| task_id | family | control_quality | treatment_quality | delta | control_critical_errors | treatment_critical_errors | total_cost_ratio | downstream_cost_ratio | winner |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| task-001 | baseline-selection | 2.50 | 4.17 | +1.67 | 1 | 0 | 1.25 | 0.63 | treatment_win |
| task-002 | writing-review | 3.80 | 4.00 | +0.20 | 0 | 0 | 1.40 | 0.90 | tie |
| task-003 | quick-prototype | 4.00 | 3.60 | -0.40 | 0 | 0 | 2.10 | 1.30 | control_win |

最终报告至少包含：

- number of tasks
- usable task count
- treatment win rate
- mean and median quality delta
- mean cost ratio
- total critical error reduction
- best task family for treatment
- worst task family for treatment
- inconclusive cases and reasons

## 7. 判定模板

推荐结论格式：

```text
在 N 个可用任务中，with_literature 胜出 X 个、持平 Y 个、落后 Z 个。
平均质量提升为 +D / 5，critical errors 减少 E 个。
总成本比例为 R_total，下游成本比例为 R_downstream。
因此，该 skill 对 <任务类型> 有稳定收益；对 <任务类型> 暂不推荐默认开启。
```

示例解释：

- 如果 `treatment_win_rate >= 0.6` 且 `mean_quality_delta >= 0.5`，可认为 skill 对当前任务集合有明显收益。
- 如果 `critical_error_reduction > 0` 但成本上升明显，建议只在高风险任务中默认开启。
- 如果 quality delta 接近 `0` 且成本上升，说明 skill 当前只适合作为人工审阅工具，不适合作为默认前置流程。
- 如果 treatment 经常输在 short tasks，说明需要增加轻量 profile 或自动跳过规则。

## 8. 常见偏差与防护

### 8.1 人工提示不公平

不要让 treatment arm 获得 control 没有的额外专家提示。所有人工干预必须记录到 `evaluation/human_interventions.md`。

### 8.2 文献污染 control

control arm 不能读取：

- `literature_review_brief.md`
- `agent_context.md`
- `deepscientist/ds_handoff.md`
- treatment 的 paper notes

### 8.3 只比较最终文本

最终文本可能掩盖中间错误。必须同时比较：

- run log
- baseline choice
- failed runs
- search repetition
- evidence traceability
- human corrections

### 8.4 忽略任务类型差异

不要把所有任务混成一个平均值后直接下结论。至少按 task family 分层报告。

### 8.5 不记录负结果

如果 `with_literature` 更慢、更复杂、或误导下游，也必须记录。这些负结果用于改进 profile routing 和 skip policy。

## 9. 推荐执行流程

1. 为每个任务创建 ablation scaffold。
2. 锁定同一份 `task_contract.md`。
3. 分别运行 control 和 treatment。
4. 记录两个 arm 的 `run_log.md`、`outputs_manifest.json` 和 `final_summary.md`。
5. 盲评两个 summary 和关键产物。
6. 填写 `evaluation/metrics.json`。
7. 汇总多个任务的 win rate、quality delta、critical error reduction 和 cost ratio。
8. 根据任务类型给出默认启用、条件启用或不启用建议。

## 10. 与 DeepScientist skill 的关系

- `evidence-guided-agent-briefing` 负责 treatment arm 的文献层和 `agent_context.md`。
- `baseline` / `idea` / `experiment` / `write` 负责下游阶段产物。
- `analysis-campaign` 可用于把多个 ablation case 组织成 campaign，并保存聚合结论。
- `decision` 可用于记录是否把 `evidence-guided-agent-briefing` 设为某类任务的默认前置流程。

## 11. 自动汇总脚本

当每个 case 的 `evaluation/metrics.json` 填写完成后，可以运行：

```bash
scripts/aggregate_literature_ablation.py <case_root_1> <case_root_2> <case_root_3> \
  --output-dir <summary_dir> \
  --overwrite
```

如果多个 case 都在同一个父目录下，可以用：

```bash
scripts/aggregate_literature_ablation.py <ablation_parent_dir> \
  --glob "*" \
  --output-dir <summary_dir> \
  --overwrite
```

脚本会生成：

- `ablation_summary.json`：机器可读汇总。
- `ablation_summary.md`：人类可读报告。
- `ablation_tasks.csv`：每个任务一行，适合导入表格或统计工具。

聚合逻辑：

- 读取每个 case 的 `evaluation/metrics.json`。
- 计算 control/treatment 的 research quality 均分。
- 计算 treatment-control 的 quality delta。
- 计算 critical error reduction。
- 计算 total/downstream cost ratio。
- 优先使用人工填写的 `comparison.winner`；缺失时按默认阈值推断。

缺少 `metrics.json` 或格式错误的 case 会被标记为 `missing_metrics` / `invalid_metrics`，不会纳入 win rate 和均值计算。
