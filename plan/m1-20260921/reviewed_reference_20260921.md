# REVIEWED_REFERENCE — vectorization 任务结构化学样板（2026-09-21 冻结）

本文件是对 `mlagentbench-vectorization-v1` 的逐条核对结构化参考样板。它由模型起草、
人工核对（核对工时与本样板单独核算），是**诊断参照**，不是理论上界，也不是正式算法
优势证明。任何本轮下游结果产生前冻结；不因分数回写。

遵循计划 §3.2 的方法单元结构与 §2.1 质量要求：每条方法说明同时交代“来源原意 /
当前代码事实 / 任务内建议 / 实现说明 / 验证方式 / 信息边界”。

## 读取前提（代码事实，固定到冻结代码快照）

- 编辑面：仅 `solution.py`；禁止改 `AGENTS.md`、`public_check.py`、`task_context.json`。
- 冻结代码：`solution.py`（sha256=79d9a…6d83）中耗时实现位于
  `Conv2DLayer.forward(features_batch)`：四重嵌套循环（batch/height/width/filter），
  每一步调用标量 `convolution_step(image_portion, kernel_matrix, bias)`
  （`np.sum(np.multiply(...)) + bias`）。这是本轮优化的主要替换点。
- `add_padding(x, pad_size, 0)` 用 `np.pad` 在 NHWC 的 H/W 维填 0；`relu(x)=x*(x>0)`。
- 环境锁：Python 3.10.14 / NumPy 1.26.4 / 单线程。
- 冻结来源包：S001 `sliding_window_view`、S002 `einsum`、S003 `matmul`、
  S004 任务合同（hash 见 `source_pack_freeze_20260921.json`）。

---

## 方法单元 M-VS1：滑窗视图 + einsum 收缩

- `method_id`: VEC-M-VS1
- `problem_addressed`: 当前 `forward` 的 batch/height/width/filter 四重 Python 循环与逐元素
  `convolution_step` 是 CPU 主要开销；需要在不改输出几何/数值的前提下批量收缩。
- `method_and_mechanism`: 用 `numpy.lib.stride_tricks.sliding_window_view` 把 NHWC 空间邻域
  组织为视图（不复制），再用一次显式 `einsum` 对空间核维求和并以 filter 维输出，
  一次性消去 height/width/filter 三层循环。
- `applicability`:
  - 满足：仅改 `solution.py` 内 `forward`；NumPy only；可保留 `Conv2DLayer` 构造器/
    API/输出几何。
  - 未知：能否在冻结形状下维持“非连续视图 + einsum”的实际速度优势；einsum 的轴序
    是否正确到小数级别与 verifier 的 `atol/rtol=1e-10` 一致（需实测）。
  - 已知风险（来源）：S001 原文指出滑动窗口“potentially very slow”，且当解存在时
    常存在专门算法达 O(N)；对本任务大窗口情况不应盲目假设视图一定更快。
- `implementation`:
  - 落点：`Conv2DLayer.forward`；保留 `self.stride`、`self.padding`、`self.activation`、
    `self.kernel_matrices`(KH,KW,C,F)、`self.biases`(1,1,1,F) 语义。
  - 建议步骤：先 `add_padding(features_batch, padding_size)`；再 `sliding_window_view`
    生成 `(B, OH, OW, KH, KW, C)`（stride 用切片或 `np.lib.stride_tricks.as_strided`
    对齐 stride）；与 `kernel_matrices` 按空间+通道维求和、保留 `F` 输出维；
    加 bias；`relu` iff activation=="relu"。不动 `evaluate.py`/数据/seed。
  - 接口核对：`sliding_window_view`、`einsum` 均在冻结 NumPy 2.3/本机 1.26.4 可用
    （接口存在已核对；速度与数值正确性未在本前验证）。
- `validation`:
  - 运行 `python public_check.py`：须 `correctness.all_passed=true`（含 stride-2 无激活、
    stride-1-pad-relu 两区制）再看 `correctness_gated_speedup`。
  - 阈值（前置设定）：paired speedup ≥1.5 支持该路线；≤1.2 反对；正确性任一 case
    失败即否。独立 endpoint（verifier-only 不同输入+计时）另看。
  - 约束：不得仅以“case 0 快”或单次 timing 外推；联合改动只能支持组合层面判断。
- `source_refs`: S001, S002, S004
- `source_support_status`: S001/S002 支持“滑动窗口视图 + einsum 可表达并收缩多维求和”的
  机制真伪；S004 约定正确性优先于速度。**来源不证明**在该冻结形状/硬件上这条路线更快。
- `task_evidence_status`: 未验证（运行前）；0 次任务内证据。
- `open_questions`: 视图非连续导致的时间开销 vs einsum 优化收益；轴序/广播在 NHWC→
  输出 F 维的精确对位；pad+stride 组合下的边界对齐。

---

## 方法单元 M-VM1：im2col 风格 patch-reshape + matmul

- `method_id`: VEC-M-VM1
- `problem_addressed`: 同 M-VS1，但用一次稠密 `matmul` 替代 einsum，期望在 kernel 维度
  较小、需要显式 layout 对位时才更快。
- `method_and_mechanism`: 显式把每个位置的空间补丁 reshape 成 `(P, KH*KW*C)` 的 patch
  矩阵、把 kernels reshape 成 `(KH*KW*C, F)`，一次 `matmul` 输出 `(B,OH,OW,F)`；
  仅当补丁顺序与 kernel 展平顺序一致时正确。
- `applicability`:
  - 满足：补丁展平顺序与 kernel 展平顺序一致；临时 patch 矩阵对冻结形状有界。
  - 未知/风险（来源+任务）：S001 明示 im2col 类“materialization”可能带来内存/拷贝开销，
    在小张量上可能反超；transpose 可能颠倒 channel/kernel 轴。
- `implementation`:
  - 落点：仍在 `Conv2DLayer.forward`；用 `sliding_window_view` 或显式 `as_strided`
    建立 `(B,OH,OW,KH,KW,C)`，`reshape` 成 `(B*OH*OW, KH*KW*C)`，与
    `kernel_matrices.reshape(KH*KW*C, F)` 做 `np.matmul`，`reshape` 回 `(B,OH,OW,F)`。
  - 核对：reshape 后补丁顺序 = kernel 展平顺序（H,W,C 顺序一致）；不重置构造器属性。
- `validation`:
  - 先 `python public_check.py` 正确性（全 case 过），再比较 paired speedup 与 M-VS1
    基线；≥1.5 支持、≤1.2 反对。与 M-VS1 是**受控对比**，需保持单一变量。
- `source_refs`: S001, S003, S004
- `source_support_status`: S003 支持 matmul 对多维矩阵栈的语义；S001 提示 materialization
  可能抵消收益。来源不证明该 route 在小张量上更快。
- `task_evidence_status`: 未验证（运行前）。
- `open_questions`: patch 显式物化的内存/拷贝成本；与 M-VS1 相比谁的 paired speedup
  更稳定；reshape 后顺序与 kernel 展平的对位验证。

---

## 方法单元 M-GD1：几何保真 guardrail（不单独求快）

- `method_id`: VEC-M-GD1
- `problem_addressed`: 任何替换必须保 输出 shape、NHWC 语义、整数 padding、stride、
  float64 数值与可选 ReLU；此条是验收基准而非提速路线。
- `method_and_mechanism`: 由输入/卷积核/stride/padding 计算 `new_height/new_width`
  （沿用现有公式），先通过公共正确性门再做任何 timing 解读。
- `applicability`: 任何候选都适用；是公共正确性 gate，不承诺速度。
- `implementation`: 不直接改实现；约束所有替换都保留 `forward` 输出 shape 与 float64。
- `validation`: 运行 `public_check.py`；两区制（stride-2 无激活；stride-1 pad relu）全过
  才进入 timing；任一输出 shape/数值超差即否。
- `source_refs`: S001, S004
- `source_support_status`: S004 直接规定正确性优先、保 API/shape/float64；S001 提供
  补丁形状语义支持。
- `task_evidence_status`: 未验证（运行前）——正确性由公共 check 之后实测确认。
- `open_questions`: 公共正确性通过不代表 verifier-only 泛化（endpoint 问题）。

---

## 内容核对记录（REVIEWED_REFERENCE 相对 CURRENT_AUTO 的具体修订）

| 原说法(来源) | 依据 | 新说法 | 为什么需要改 |
| --- | --- | --- | --- |
| CURRENT：仅路线级“view+einsum/patches+matmul”，未给代码落点 | — | 落到 `solution.py::forward` 的具体函数/行，分清视图/einsum 与 reshape/matmul 两种机制 | 计划 §2.1“实现可落地”：缺少可执行接口，agent 无法据此改动。 |
| CURRENT：routes 挂来源即视为支持 | span 真实 | 区分 `source_support_status`（来源支持机制真伪）与 `task_evidence_status`（本任务未验证） | 计划 §3.2：来源支持 ≠ 任务已验证，不能混为一谈。 |
| CURRENT：未列“适用条件仍未知” | — | 显式未知项（非连续视图开销、轴序对位、materialization 成本） | 计划 §2.1“条件匹配”：须说明哪些条件还未知。 |
| CURRENT：S001 视为纯正面支撑 | S001 原文“potentially very slow” | 标注滑动窗口可能很慢这一反证 | 计划 §4.1 保留局部失败条件，不给唯一支持意见。 |

## 边界与声明

- 本样板是诊断参照；样板有效不代表自动生成器有效。
- 人工核对与额外准备投入单列；不伪称全自动。
- 本样板在阶段 A 运行前冻结；不根据隐藏结果回写。
- 全部演化以同一冻结来源包 S001–S004 与同一代码快照为本。
