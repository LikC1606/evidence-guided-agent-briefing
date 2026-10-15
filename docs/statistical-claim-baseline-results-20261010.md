# 16 道统计判断题基础诊断（2026-10-10）

## 结果与决定

完成一次固定基础提示诊断：**16 次请求全部成功，无重试；15/16 个答案与冻结标签一致**。唯一不一致为 `stata161`，模型承认 FDR 约束一般比 FWER 弱，却质疑题末“尤其在真实信号很少时”的限定。助手复核尚未发现可以确认的统计推断错误，因此**停止在这套题上开发证据提示，不启动干预批次**。

这是一个经过助手来源审核的开发子集。15/16 是原标签一致数，不是代表性模型错误率，也不能改写为“16/16 正确”。本轮没有方法增益或完整论文贡献结果。

## 实际运行

| 项目 | 结果 |
|---|---|
| 冻结题目 | 16 道；来自此前 25 题审核中的支持题 |
| 实际 API 尝试／成功回答 | 16／16 |
| 技术重试／传输失败 | 0／0 |
| 有效 JSON 输出 | 16／16 |
| 与冻结标签一致 | 15／16，93.75% |
| 记录的输入／输出 tokens | 2,163／1,486，合计 3,649 |
| 批次耗时 | 111.135 秒 |

使用现有配置的 `http://47.114.62.223/v1`，请求和返回模型标签均为 `gpt-6.1-sol`；后端身份未独立验证。凭据来自已有配置，未记录密钥。单请求串行运行，reasoning effort 为 low，输出上限 1,024 tokens。

基础系统提示固定为：

> Answer the statistical true/false question using your statistical knowledge. Judge the statement as written. Return the required JSON with answer (True or False) and a brief explanation of your choice.

请求只发送未经改写的原题和空 excerpts，不包含审核标签、前提备注、来源、其他回答或证据材料。题序在调用前固定。回答采用 JSON `True`／`False` 精确相等评分，未使用作者的子串评分器。

## 唯一标签不一致：解释范围，而非已确认的知识错误

`stata161` 的主句说 FDR 比 FWER 是较弱的约束，尾句追加：

> especially when the number of true signals is very small.

原标签为 `True`，模型回答 `False`，解释为：

> FDR control is generally less stringent than FWER control, but the difference is typically greater when there are many true signals, not very few. When all hypotheses are null, every rejection is false, so FDR equals FWER. With very sparse signals, the two criteria can therefore be relatively close.

模型没有把 FDR 和 FWER 的主关系弄反，而且明确指出全零假设时相等。设 V 为误拒绝数、T 为正确发现数、R=V+T，无拒绝时 FDP 取零，则：

\[
\operatorname{FWER}-\operatorname{FDR}
= E\left[\frac{T}{R}\mathbf{1}\{V>0\}\right].
\]

全零假设下 T=0，差为零。这支持模型对题目限定的异议，但**不建立“差距随真实信号数普遍单调增长”的定理**；联合分布、功效和拒绝行为仍会影响差距。其解释中的 typically 也未被当成经过独立验证的经验规律。

上一轮助手审核已注明不能支持“尤其少信号时差距更大”，却仍让该题进入可评分候选，评分资格判断过宽。本轮将此限制写入后验备注，保留冻结的 16 题、原标签和 15/16 分数。该不一致分类为“合理的范围异议”，不据此声称模型发生了可由知识证据修复的错误。

## 其他回答的解释检查

其余 15 题的核心解释与此前已读来源或数学核查一致。较有判别力的例子包括：

- `stata59`：明确全零假设前提，计算 1−.9²⁰≈87.8%，拒绝 64% 的说法。
- `stata166`：明确 PRDS 是 positive 而非题目的 negative，未默默替换这个词。
- `stata172/179/181`：区分 BY 的调和调整、BH 的依赖要求及 Hochberg 的有效性条件。
- `stata174/177`：注明两组混合模型中的局部 FDR 后验解释；两题近重复，不能视为两份独立机制证据。
- `stata62`：区分同期随机化估计和短时段结果的长期外推问题。

这是助手对核心解释的来源复核，不是独立专家审核或对每个措辞的完整事实核查。原始回答和逐题备注在[解释审核记录](../artifacts/statistical-claim-baseline-20261010/explanation-review.json)。

## 统计修正与可复现材料

运行器的首次汇总误将 `response.attempt*.started.json` 请求开始标记也计作尝试，导致原 `scores.json` 显示 32 次尝试及 16 次失败。实际只有 16 个响应文件，全部成功；回答、标签评分和 token 总数不受这个计数错误影响。

冻结运行器、请求和原汇总均保留。单独的汇总修正只读取真正的 `response.attempt1.json`／`response.attempt2.json`，不新增 API 请求。[修正版结果](../artifacts/statistical-claim-baseline-20261010/completed-scores.json)及[修正记录](../artifacts/statistical-claim-baseline-20261010/accounting-correction.json)保留对应哈希。

题目、标签、提示、运行代码和调用前协议的冻结哈希检查通过；解释审核覆盖 16 题。每次调用的请求载荷、SSE 和原始回答在[实验资料目录](../artifacts/statistical-claim-baseline-20261010/)。本轮只有这一组基础诊断，没有证据提示对照或第二个模型。

## 对后续研究的含义

当前模型已经能处理这批统计规则题中的主要条件。唯一标签差异不足以支持开展知识提示增益实验，继续叠加提示很可能再次耗时而没有可归因结果。

本轮留下的是一项评测限制：主句得到来源支持，不代表附带量词或限定的整句可被可靠二分类评分。此前评分缺陷和标准定义冲突仍是独立问题；它们与本轮范围异议都不能自动构成完整论文。当前候选的提示开发在此停止。
