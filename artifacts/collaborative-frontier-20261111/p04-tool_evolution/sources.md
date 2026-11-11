# P04来源与实际阅读范围

E=已读原文/运行，I=推断，?=未核验。第三方全文只在research缓存。

## CAVA（直接近邻）
《CAVA: Canonical Action Verification and Attestation for Runtime Governance of Agentic AI Systems》，v1，https://arxiv.org/html/2607.13716v1 。PDF fallback全文下载；实际读§2.1 lines80–102、§3.1–4.4 lines130–320、§6.1 lines412–443、Threats/Conclusion lines724–767及read摘要窗口，非全文逐页读。
body SHA256 `db5c36c40c5452c29c8127dd97cfb4017b2a5f72aca74c1eb2825de74675a55e`。
E：canonical action含operation/system/target，定义等价/分离、wrapper robustness、approval binding、receipt reproduction与portability；96seed/384variant为作者报告，未复现。
原文§2.1："Its target, however, is not task success or scenario discovery. Its target is governance-grade action identity"。
I：同state native-error/silent-repair/explicit-repair的actor continuation与task效果是不同问题；不能据此证明首创。

## ContractBench（交叉近邻）
《ContractBench: Can LLM Agents Preserve Observation Contracts?》，v1，https://arxiv.org/html/2605.17281v1 。首次DOI仅OpenAlex abstract，随后arxiv取得全文；实际读摘要/intro窗口与§3 lines220–360，未引用结果数值。
PDF body SHA256 `f32cd459d7a24c2ec555ddf34f9b2a5e9db033781ada7e51dfc3da201bdb0f90`。
E：33参数化模板、virtual clock、FastAPI deterministic labels/validators；对象为工具返回artifact的temporal validity/byte integrity，包括URL/OAuth/token、VERSION_CONFLICT与compensation。
I：直接约束P05的TTL/handle例；与P02“实际查询支持哪些语义主张”不同，不能仅见contract词就判完全覆盖。

## AgentDiagnose（只读摘要）
https://doi.org/10.48448/xt44-cx73 ，OpenAlex abstract fallback；未取得method，不能据此判它无host干预审计。hash `014a487a18842cf5a4ac6895f731e9dc1a67580ffd45d2435a2fa05eae60d31b`。

## 自然输入与公开操作语义
既有仓库 `artifacts/novelty-ten-r2-20261111/b03-goal-drift/aligned-events.json`：本lane遍历541条中的65个text mismatch，按预定义类别冻结3state（frozen-cases.json），不是新独立任务。
原notice_absent回执与plan只读；冻结只保public prefix/action/observation及gamefile元数据。
ALFWorld0.4.2本地公开alfred.pddl实际读Clean/Heat/Cool lines370–455；旧B03身份SHA256 `f1473041ed01da514de1f87adfd7ef0804862361f83ccf63c75e43633b0eb280`，本lane未重下载master。
E：native_probe.py在原固定Docker CPU runtime/network none执行7reset/34action，全部prefix match；无模型/GPU/production SQL/隐藏state读取。结果native-result.json。

## 搜索边界
3条检索；初2条partial含DDG challenge/arxiv timeout。未命中不证明无近邻。CAVA覆盖宽canonicalization，root读的Limbo harness/retry效应须比较。未完成全面优先权查重。
