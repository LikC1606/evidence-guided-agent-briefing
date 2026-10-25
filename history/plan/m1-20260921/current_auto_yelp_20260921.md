# CURRENT_AUTO — yelp-review-full 任务（2026-09-21 冻结）

记录“当前生成器”对 `yelp-review-full-hardened-v2` 在运行前冻结的自动内容，
以及按计划 §7.2 的内容质量检查。用于阶段 A 与 REVIEWED_REFERENCE 对比。

## 1. 来源与冻结

- 冻结来源包：见 `source_pack_freeze_yelp_20260921.json`（S001 Wang&Manning 2012；
  S002 sklearn 文本特征；S003 sklearn 稀疏分类），pre-run 冻结，未含 hidden/endpoint。
- 当前生成器产物（proxy_reviewed，非人工）：
  - `prior_v1/prior_cards.json`（Y001–Y004 候选路线卡）
  - `prior_v1/free_text_prior.md`（free-text 证据简报）

## 2. 当前自动内容的实质内容（摘要）

| 卡 | 方法主张 | 对应用法 |
| --- | --- | --- |
| Y001 | NB log-count-ratio 加权后再用稀疏判别分类器 | S001 的 NB–SVM 变体 + S003 的稀疏分类 |
| Y002 | 比较稀疏线性分类器族与正则化 | S003 的 LogisticRegression/LinearSVC/SGD 等 |
| Y003 | 在词特征外加封顶的字符 n-gram 通道 | S002 的 bag-of-n-grams（含字符 n-gram） |
| Y004 | 保稀疏词 bigram 的 guardrail/challenge | S001 的词 bigram 增益 + S003 稀疏约束 |

## 3. 按 §7.2 的内容质量检查

| 类别 | 当前状态 |
| --- | --- |
| 来源误读/无依据 | 主张均挂 S001–S003 合法 span；未发现明显无来源说法。 |
| 任务条件不匹配 | 大致匹配（CPU、5-class Yelp、top-1 accuracy、稀疏文本）；但未显式说明“数据集未物料化”这一当前执行前提。 |
| 实现对象不存在/不能执行 | 未指向不存在文件；但 `implementation` 粒度偏路线级，未落到 `train.py` 的具体函数/行与可执行接口。 |
| 结论超出实验范围 | 无 endpoint 结论；claims 均为可提分的候选路线，未宣称已验证。 |

**与 REVIEWED_REFERENCE 的已知差距（诊断）**：缺 (a) `train.py` 内可落地的实现说明；
(b) 区分 source 支持与任务证据的显式字段； (c) 显式“条件未知”边界。

## 4. 附加说明

- 数据集物料化需外部 Yelp Review Full HuggingFace snapshot；本环境 HF 不可达（见 M0
  检查）。本文档仅依赖冻结来源包，可在数据集就绪前成立；阶段 A 运行需先物料化数据。
- 本 CURRENT_AUTO 冻结于运行前，不因分数回写。
