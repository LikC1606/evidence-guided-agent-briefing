# M0 技术检查与执行器验证（2026-09-21）

里程碑 M0（锁定任务与执行器）的 `task_selection.json` 之外，本文记录对执行器主机、
代码版本、已知执行缺陷与各候选任务可运行性的真实检查结果。所有结论基于本机实际
检查与一次向量化任务的端到端执行，不编造 task ID、分数或“已存在”的资产。

## 1. 代码基准核对

- 当前分支：`experiment`；HEAD = `925a110cebf041e731d275b4c99d64c62f34416d`
- 计划指明“代码基准：925a110cebf041e731d275b4c99d64c62f34416d”
- **结论**：工作树 HEAD 与计划基准完全一致，无分歧需要补丁。
- 未提交改动仅 `docs/egab-related-papers/papers/` 与 `plan/`（均为资料/本次计划，
  非运行代码），其余干净。

## 2. 执行器主机（真实宿主）

| 项 | 状态 |
| --- | --- |
| 完整 DeepScientist 源码 | 可用：`artifacts/external/DeepScientist`（`src/deepscientist/__init__.py`） |
| 运行入口 | `scripts/run_deepscientist_outcome_run.py`（`--ds-repo` 指向上述源码，runner=`codex`） |
| codex runner | 已安装：`/run/determined/workdir/.nvm/versions/node/v24.21.0/bin/codex` |
| DS Python 虚拟环境 | 计划第 5.1 条要求“不把短文本提议器冒充完整 DeepScientist”；实跑用完整入口 |

**边界**：旧 stepwise 短文本提议器（`run_stepwise_memory.py`）作为接口调试保留，
但不作为“原生 agent 对比”的主机。真实对比使用完整 DeepScientist 入口。

## 3. 候选任务可运行性矩阵（真实检查）

对 `assets/confirmatory_tasks/` 下四个已就位候选任务逐一核对，并实际跑通了其中一个的
materialize→public feedback→verifier 全链路。

| 候选任务 | 任务类型 | 直接资产状态 | 数据来源需求 | 本机可运行性 |
| --- | --- | --- | --- | --- |
| `mlagentbench-vectorization` | Numerical Kernel Optimization（程序/脚本补丁） | `bundled_hardened_static_task` | 无外部数据 | ✅ **已验证端到端可运行** |
| `yelp-review-full` | Text Classification（监督建模） | `source_and_dataset_materialization_required` | 外部 Yelp 数据集源（`--dataset-root`） | ⚠️ prior_v1 已存在；数据需外部物料化 |
| `whoandwhen-attribution` | Agent Failure Attribution（提示/推理） | `source_materialization_required` | 外部 `Who&When/Algorithm-Generated` 源 | ❌ 源不存在，需外部获取 |
| `mlagentbench-cifar10` | Image Classification（监督建模） | `source_and_dataset_materialization_required` | 外部 CIFAR-10 数据集 + MLAgentBench 源 | ❌ 源/数据集不存在，需外部获取 |

### 3.1 已验证：vectorization 端到端（本轮实际执行）

- 静态资产检查：`materialize_prior_vectorization_task.py --check-only` → `status: ok`，19 个文件。
- 全新物料化到 `artifacts/m0-check/vectorization-task-v1/` → `status: ready`，
  `hygiene_audit: {blocking_finding_count: 0}`。
- 环境锁：Python 3.10.14 / NumPy 1.26.4 / CPython，线程环境 1 线程。
- 公共反馈环：`agent_workspace/public_check.py` 在 baseline 上运行 →
  `observation_quality: valid`，`correctness.all_passed: true`，`public_score: 0.877`。
- 独立最终评测：`verifier_bundle/evaluate.py` → `valid_endpoint: true`，`status: ok`，
  4 个 correctness case 全过，`endpoint_value: 0.04195`（越低越好），源 SHA-256 校验通过。

**结论**：vectorization 满足计划 §6.1 的“可运行科学代码任务”前提（可复用方法知识、
实际代码修改权限、正常执行反馈、独立最终评测），是本批最可靠的已合格任务。

## 4. 缺口（如实报告）

- 除 vectorization 外，其余三个候选任务都需要外部数据/源码物料化（Yelp 数据集、
  Who&When 源、CIFAR-10 数据集 + MLAgentBench 源），本机均未就绪。
- 因此“三个合格、且为不同任务”的目标**本机尚未齐备**。按计划 §6.1：
  - 若不补接科学与代码任务数据，则应如实报告“少于三个合格任务”的缺口；
  - 计划指定的唯一优先补接环境为 ScienceAgentBench verified 版（需固定提交与
    verified 工件版本，尚未克隆）。
- 依据计划 §8“没有可运行的三个合格任务时完成内容和离线工作，报告具体缺口；
  不编造 task ID 或分数”——本轮 M0 不虚构已完成的三任务清单。

## 5. 供 M0→M1 的下一步

- 选取当前最可靠、任务类型可区分的**已可运行**任务作为内容样板主力（vectorization），
  并尽力物料化 yelp（若其外部数据集源可获得）或接入 ScienceAgentBench verified 补齐
  三个不同类型任务。
- 所有分数仅来自真实执行（vectorization endpoint 0.04195），不在此前 M0 造表。

## 6. 更新：2026-09-21 补查（追加）

在第二/三轮推进中新取得的权威事实，追加记录：

### 6.1 外部数据集获取可行性（真实网络检查）

- HuggingFace `https://huggingface.co/api/datasets/yelp_review_full` 与
  `huggingface_hub 0.36.2` 的 `dataset_info(..., revision=c1f9ee9...)` 调用均**无响应**
  （curl 与 API 都未返回 HTTP 码）；`example.com` 与 `github.com` 可达（200）。
- **结论**：`yelp-review-full` 数据集所需的外部 HuggingFace snapshot
  （其物料化脚本“从不下载数据”，要求固定 revision + SHA-256）在本环境**不可达**，
  yelp 任务的阶段 A 数据物料化被阻断。

### 6.2 各任务内容来源（M1 评估）的真实核对

| 任务 | prior_v1/来源包 | 可否制作内容样板 | 阶段 A 可运行性 |
| --- | --- | --- | --- |
| `mlagentbench-vectorization` | 有（S001–S004） | ✅ 已制 CURRENT_AUTO + REVIEWED_REFERENCE | ✅ 端到端已验证 |
| `yelp-review-full` | 有（S001–S003 + Y001–Y004） | ✅ 已制 CURRENT_AUTO + REVIEWED_REFERENCE | ⚠️ 内容可先成立；运行需数据集（HF 不可达，被阻断） |
| `whoandwhen-attribution` | **无**（仅 task contract + verifier，无 prior_v1/source_snapshots/prior_cards） | ❌ 无法制作有把握的内容样板 | ❌ 需外部 Who&When 源 |

### 6.3 净结论

- M1 的离线内容工作可完成 2/3 有冻结来源包的任务（vectorization、yelp），已交付；
  whoandwhen 因无来源包而无法制作有把握的内容样板（如实缺口）。
- 阶段 A（18 条轨迹）要求“3 个不同类型且可运行的合格任务”；当前仅 vectorization
  完全可运行，yelp 运行被数据集/HF 阻断，whoandwhen 缺源。M2 的实际启动仍被“三任务
  未齐备”这一外部状态阻塞（需用户定夺方向：补外部数据集/ScienceAgentBench 或缩小范围）。

## 7. 更新：2026-09-21 解除三任务阻塞（追加）

用户提供镜像端点 `export HF_ENDPOINT=https://hf-mirror.com` 后，外部 HuggingFace
镜像 `hf-mirror.com` 实测可达（200），据此同时解除 yelp 与 whoandwhen 的物料化阻塞。

### 7.1 外部来源获取（真实执行，非虚构）

- **yelp-review-full**：数据集经镜像下载至 `artifacts/datasets/yelp_review_full`
  （163MB，固定 revision `c1f9ee939b7d05667af864ee1cb066393154bf85`，SHA-256 全部核对）；
  在 `pmlbmini-venv` 内安装 `pyarrow 25.0.1`；`materialize_prior_yelp_task.py` 物料化
  `artifacts/m0-check/yelp-task-v1/`（status=ready、hygiene ok；train 15k/calibration
  2500/eval 5000/reserve 5000；source SHA-256 与 config 完全一致）。
- **whoandwhen-attribution**：来源 `Who&When/Algorithm-Generated`（126 个 JSON）经镜像
  从 `ClearUp/Who_and_When` 下载至 `artifacts/datasets/whowhen_source/Who&When/Algorithm-Generated/`，
  并以本地 git 提交 `0706d813` 固定 provenance；`materialize_prior_whoandwhen_task.py`
  物料化 `artifacts/m0-check/whoandwhen-task-v1/`（status=ready、hygiene ok、123 个结构合格案例；
  partition calibration 12 / evaluation 24 / reserve 87）。

### 7.2 端到端可运行性复验（真实执行）

| 任务 | calibration public feedback | verifier endpoint | 结论 |
| --- | --- | --- | --- |
| `vectorization` | valid（baseline 正确率通过，public_score 0.877） | valid_endpoint=true（endpoint 0.04195，4 correctness 全过） | ✅ 可运行 |
| `yelp-review-full` | valid_feedback=true（top1 0.5412、macro_f1 0.5368、coverage 2500） | valid_endpoint=true（endpoint 0.5454、missing 0、integrity 0） | ✅ 可运行 |
| `whoandwhen-attribution` | status ok（coverage 1.0、joint 0.166（modal baseline）） | valid_endpoint=true（valid_prediction_rows 24、missing 0、integrity 0、prediction_issues 0） | ✅ 可运行 |

### 7.3 净结论（更新）

- 三个不同类型、且均可运行的合格任务（Numerical Kernel Optimization / Text Classification /
  Agent Failure Attribution）现已齐备，M0 三任务锁定完成（见 `task_selection.json`）。
- M2（阶段 A 18 条轨迹）的“三任务未齐备”外部阻塞已解除；可进入阶段 A 执行器接线与运行。
- 保留 6.1–6.3 作为“先前不可达、后经镜像解除”的如实过程记录。
