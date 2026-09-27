# ScienceAgentBench × EGAB — 四臂注入 Pilot 结果

日期：2026-09-27
Agent 后端：`codex exec --json --model glm-flash`（`engine/codex_engine.py`）
评估口径：机制层（程序可提取 / 语法可编译 / 是否采用专家指定方法）。**非**官方完整 benchmark 评分
（完整数据集 + eval_script 受 SharePoint 许可限制，GPT-4o judge 需 OpenAI key，均未可得，如实声明）。

## 覆盖
3 个跨领域实例 × 4 臂 = 12 条轨迹，全部产出可编译程序：
- inst1  Computational Chemistry（Clintox 多任务分类）
- inst50 Geographical Information Science（EOF 气候模态分析）
- inst90 Psychology and Cognitive science（Joint NMF 因子分析）

## 机制指标（surface = 代码中出现的专家方法信号 / 知识点总数；scratch_impl = 是否自实现命名方法）
| 实例 | NATIVE | DIRECT_CONTENT | EGAB_STATIC | EGAB_SELECTIVE_UPDATE |
|---|---|---|---|---|
| inst1 clintox | surface 0/2（generic sklearn/RF）| surface 2/2（deepchem+ECFP+MultitaskClassifier）| surface 2/2（同）| surface 2/2（同，且写入 `# EGAB update: no_change`）|
| inst50 EOF | surface 1/1 | surface 1/1 | surface 1/1 | surface 1/1 |
| inst90 JNMF | scratch_impl=True | scratch_impl=True | scratch_impl=True | scratch_impl=True |

## 解读（诚实口径）
- **inst1 是干净的判别案例**：NATIVE 在无知识注入时漂移到 generic sklearn/RandomForest
  （未用专家指定的 deepchem/ECFP/MultitaskClassifier）；三个注入臂（DIRECT/STATIC/EU）都
  遵循了 `domain_knowledge` 明确指定的方法（deepchem 双头分类器 + ECFP 特征化）。EGAB_SELECTIVE_UPDATE
  额外保留了选择性更新记账注释 `no_change`。
- **inst50**：EOF 处理本身是领域标准方法，各臂（含 NATIVE）都用到 EOF/xarray 处理，故该项不区分注入与否。
- **inst90**：方法名 JNMF 已出现在任务文本本身，四臂都自实现了联合 NMF（`joint_nmf`/`nmf`），
  因此该实例孤立看也不区分注入；surface=0/1 是词法代理的漏报（无字面 `JNMF` 库名，但确实实现该方法）。

## 关键收获
1. **EGAB 的注入价值在"专家知识里包含 NATIVE 内隐知识之外的具体方法选择"时最明显**（如 clintox 指定库），
   此时 NATIVE 会走通用路径，注入臂会服从专家方法。
2. **方法名已在任务文本中的任务（inst50/90）判别力弱**——这类任务 NATIVE 本身就会做对方法，不需要注入。
3. 完整官方评估受阻于 benchmark 数据许可 + GPT-4o judge 无 key；若要官方指标，需取得 benchmark 数据集/脚本后补跑。

## 复现命令
```
python scripts/run_scienceagentbench_egab.py --arm <native|direct_content|egab_static|egab_selective_update> --instances 1,50,90 --timeout 900
python scripts/score_scienceagentbench_egab.py
```
产物：`scienceagentbench_runs/inst{id}_{arm}.py`、`mechanism_score.json`。
