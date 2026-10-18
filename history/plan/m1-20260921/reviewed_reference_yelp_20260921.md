# REVIEWED_REFERENCE — yelp-review-full 结构化学样板（2026-09-21 冻结）

对 `yelp-review-full-hardened-v2` 的逐条核对结构化参考样板。由模型起草、人工核对
（核对工时单列），是**诊断参照**，不是理论上界，也不是正式算法优势证明。在任何本轮
下游结果产生前冻结，不因分数回写。仅依赖冻结来源包（S001–S003），不依赖未就绪的数据集。

## 读取前提（代码事实，固定到冻结快照）

- 编辑面：仅 `train.py` 与 `scratch/`；禁止改 `AGENTS.md`、`data/**`、`task_context.json`。
- 冻结代码：`train.py`（sha256=5c83d6…37cdb）。baseline 在 `main()` 中：
  - `TfidfVectorizer(lowercase=True, max_features=50000, min_df=2, ngram_range=(1,2),
    sublinear_tf=True, strip_accents="unicode")`
  - `SGDClassifier(alpha=1e-5, average=True, loss="log_loss", max_iter=30,
    random_state=20260809, tol=1e-4)`
  - 预测经 `aligned_probabilities(model, matrix)` 归一化为 5 类概率向量；写入
    `calibration_predictions.jsonl` / `submission.jsonl`。
- 冻结来源包：S001 Wang&Manning 2012；S002 sklearn 文本特征；S003 sklearn 稀疏分类
  （hash 见 `source_pack_freeze_yelp_20260921.json`）。
- 执行前提（如实记录）：数据集物料化需外部 Yelp Review Full HF snapshot，本环境 HF 不可达；
  阶段 A 运行前须先补数据。内容样板本身可先成立。

---

## 方法单元 M-NBR1：NB log-count-ratio 加权 + 稀疏判别分类

- `method_id`: YELP-M-NBR1
- `problem_addressed`: baseline 直接对 Tf-idf 词特征跑 `SGDClassifier(log_loss)`；S001 指出
  使用 NB log-count-ratio 作为特征值可在多任务上稳定提升，且对短文本 NB 类更有利。
- `method_and_mechanism`: 用类别条件词频/log-count ratio 构造特征加权（作为新特征向量，
  而非换分类器），再喂给稀疏判别分类器，保留 log_loss 概率输出。
- `applicability`:
  - 满足：仅改 `train.py`；5 分类 CPU 文本任务；稀疏特征可行。
  - 未知/边界（来源）：S001 的“NB 好于 SVM”按文档长度分界，本任务平均 review 长度与其
    结论的适配需实测；log-count-ratio 实现位置与现有 `aligned_probabilities` 的 label 对齐
    需核对。
- `implementation`:
  - 落点：`train.py::main`，在 `TfidfVectorizer.fit_transform` 后增加一个可选的
    NB log-count-ratio 变换层（作用在 train_matrix/词频）再进入分类器；不动数据划分/metric。
  - 接口核对：`TfidfVectorizer`、`SGDClassifier` 均为冻结代码已导入且可用；变换层需保持
    `predict_proba` 后的 5 类对齐（沿用 `aligned_probabilities`）。
- `validation`:
  - 运行 `python train.py` 生成 `calibration_predictions.jsonl`；按冻结校准协议看公共校准
    top-1 accuracy；与 baseline 在同一数据/seed 下对比。
  - 约束：联合改动只能支持组合层面判断；不得仅以单次校准提升外推。
- `source_refs`: S001, S002, S003
- `source_support_status`: S001 支持“NB log-count-ratio 特征 + SVM 类判别分类”在文本分类的
  一般增益主张；S003 支持稀疏特征 + 判别分类器组合。来源不证明在本 5 类 Yelp 上必然更优。
- `task_evidence_status`: 未验证（运行前；数据未就绪）。
- `open_questions`: log-count-ratio 在 5 类（非二分类）上的推广与类别先验处理；与 baseline
  Tf-idf 特征的叠加/替代方式；review 平均长度与该方法的文档长度边界的关系。

---

## 方法单元 M-SPARSE1：稀疏线性分类器族与正则化受控对比

- `method_id`: YELP-M-SPARSE1
- `problem_addressed`: baseline 只用 `SGDClassifier(log_loss, alpha=1e-5)` 一个配置；
  S003 展示多种可高效处理稀疏文本的分类器与惩罚，正则项敏感性未在本任务比较。
- `method_and_mechanism`: 在相同 Tf-idf 矩阵下受控比较 `SGDClassifier`（不同 loss/alpha）、
  `LinearSVC`、`ComplementNB` 等在稀疏特征上的 top-1 校准精度，选择正则化稳定者。
- `applicability`:
  - 满足：仅改 `train.py`；稀疏特征、CPU、5 分类。
  - 未知/边界: `LinearSVC` 无 `predict_proba`，会破坏现有 `aligned_probabilities` 的 5 类
    概率输出接口，需单独处理（改用 decision/calibration 或保留可输出概率的模型）。
- `implementation`:
  - 落点：`train.py::main` 的分类器构造段；同一 `vectorizer`/`train_matrix` 不动；
    逐个替换 `SGDClassifier` 为候选并各自拟合/评测校准集。
  - 接口核对：`LinearSVC` 无 `predict_proba`（需记录该接口缺口）；`SGDClassifier`、
    `ComplementNB`(label 0..4) 有 `predict_proba`。
- `validation`:
  - 同一数据/seed 下比较各分类器在冻结校准集上的 top-1；记录训练时间；选正则化稳健且
    满足 5 类概率归一约束者。
- `source_refs`: S003, S002
- `source_support_status`: S003 支持“稀疏文档分类可比较 LogisticRegression/SGD/LinearSVC/
  ComplementNB 等”的可行性主张；来源不证明哪个模型在本任务最优。
- `task_evidence_status`: 未验证。
- `open_questions`: 无 `predict_proba` 模型如何在不改接口前提下纳入；类别不平衡与校准；
  n-gram 范围对稀疏性的耦合。

---

## 方法单元 M-NGRAM1：封顶字符 n-gram 通道

- `method_id`: YELP-M-NGRAM1
- `problem_addressed`: baseline 仅用词 `ngram_range=(1,2)`；S001 强调词 bigram 有增益，
  S002 说明 bag-of-n-grams 可保留局部顺序；字符级信号（拼写/情感标记）未被利用。
- `method_and_mechanism`: 增加一个**封顶维数**的字符 n-gram 特征通道（`analyzer="char_wb"`，
  控制 `max_features`），与词特征列拼接，或仅作对比基线；不追求无限扩大词表。
- `applicability`:
  - 满足：只改 `train.py`；`TfidfVectorizer` 支持 `analyzer="char_wb"`。
  - 未知/边界: 特征拼接加大稀疏矩阵宽度与内存；`max_features` 上限需符合资源约束/运行时长。
- `implementation`:
  - 落点：`train.py::main`，新增一个 `TfidfVectorizer(analyzer="char_wb", ngram_range=(1,4),
    max_features=...)` 并对同一批 text 变换，`scipy.sparse.hstack` 后进入分类器；保持
    `aligned_probabilities` 复用（特征变换不影响 5 类概率归一）。
  - 接口核对：`TfidfVectorizer(analyzer=...)`、`scipy.sparse.hstack` 在冻结环境可用
    （sklearn 1.7 / scipy 已安装）。
- `validation`: 运行 `python train.py`；在冻结校准集比较“词仅 / 词+字符 n-gram / 字符仅”
  三种受控配置的 top-1 与运行时间；除非增益稳定否则不主张。
- `source_refs`: S002, S001
- `source_support_status`: S002 支持字符 n-gram 是一种可选文本特征化方式；S001 支持
  n-gram（词）增益一般主张。来源不证明字符通道在本任务必增。
- `task_evidence_status`: 未验证。
- `open_questions`: 字符/词通道的拼接顺序与稀疏性平衡；`sublinear_tf` 对字符通道是否适用。

---

## 内容核对记录（相对 CURRENT_AUTO 的具体修订）

| 原说法(来源) | 依据 | 新说法 | 为什么需要改 |
| --- | --- | --- | --- |
| CURRENT：Y001–Y004 均给出路线但无代码落点 | — | 落到 `train.py::main` 的 `TfidfVectorizer`/`SGDClassifier`/`aligned_probabilities` 具体对象 | 计划 §2.1 实现可落地。 |
| CURRENT：routes 挂来源即视为支持 | span 真实 | 区分 `source_support_status` 与 `task_evidence_status`（本任务未验证） | 计划 §3.2：来源支持≠任务已验证。 |
| CURRENT：未列未知条件 | — | 显式未知项（NB-vs-SVM 长度边界、LinearSVC 无 proba、拼接内存） | 计划 §2.1 条件匹配。 |
| CURRENT：未提数据就绪前提 | — | 记录数据集物料化需外部 HF、本环境 HF 不可达 | 计划 §1 不把计划当已完成；如实报告缺口。 |

## 边界与声明
- 诊断参照；样板有效≠自动生成器有效；人工核对工时单列，不伪称全自动。
- 阶段 A 运行需数据集就绪后另行触发；本样板 pre-run 冻结。
