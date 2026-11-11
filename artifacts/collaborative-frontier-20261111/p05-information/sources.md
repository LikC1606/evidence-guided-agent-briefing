# P05 来源与实际阅读范围

E=已读直接事实，I=推断，?=未核验。两批6条search均partial，涉及挑战/429/超时；不能据此断言文献不存在。第三方全文只在research缓存，不打包分发。

## E1 RFC3227
URL：https://www.rfc-editor.org/rfc/rfc3227.html
正文hash：`ba84ab7708d7f640da810291193bbdbcb27470a6695c8d2dfb0acda452bc6545`。
实际读§2.1–2.2，lines168–243；未逐行全文读。
原文："Don't shutdown until you've completed evidence collection. Much evidence may be lost"；§2.1明确volatile到less volatile顺序，内存、临时文件系统等。
支持：取证机会可能被动作关闭，是已有领域知识；不支持agent失败率或本文方法创新。

## E2 Near-optimal Bayesian Active Learning with Noisy Observations / EC2
URL：https://arxiv.org/pdf/1010.3091 （返回v2, 2013-12-16）
正文hash：`c68c5812610bf7823d5d03954ab3a172b9ab7f6398a8094da0518bb28af9d11e`。
实际读read返回摘要/引言局部及§3 lines150–245；非全文精读。
原文§3："our set of hypotheses H is partitioned into a set of m equivalence classes"；目标最小化测试期望成本，并在停止时version space位于一个类。
支持：按候选动作分区而非精确识别所有H的选择目标已有直接算法；非均匀cost、noisy/correlated tests也已有。
I：当前有限确定性选集只是此类目标的一个简单实例，不独立立算法贡献。

## E3 EPC-AW
URL：https://arxiv.org/html/2605.23414v1
正文hash：`f07203c9b7a448f218f1ff2865113508c405091ba85b9dfb0575cbcc2f49783f`。
实际读§3 lines211–290、§4.1–4.2开头lines350–460，以及read返回引言局部。
E：Planner生成π=(g,a)，Executor产生o，Diagnoser判o是否meet plan；eq7只在满足时把ψ加入共享证据；IPS按异质信息下plan评价稳定性选plan。
已通知root/P03作为前三人共同方向近邻。不能说首次区分计划意图和实际证据支持。只读此范围不证明全文没有机会调度。
之前DOI读仅OpenAlex abstract，后补以上正文；不以摘要数字支持效果结论。

## E4 SIR-Bench（数据线索）
URL：https://arxiv.org/pdf/2604.12040
正文hash：`5e86b076c64cdd4edd4a47eb410783ad835e7920999448b6ab202f790b832f12`。
实际读摘要及§3.1–3.2 lines100–245。
E：129匿名incident patterns生成794受控simulations；OUAT在真实AWS资源上回放事件以产生telemetry，作者强调合成变化与专家验证。
?：本轮未取得可复位原始工具轨迹，也未验证有行动关闭取证机会；不可直接算P05自然case。

## 仅摘要，不作机制证据
CFA-Bench：https://doi.org/10.1109/eurospw67616.2025.00031 ，本轮仅OpenAlex abstract，hash `5efc05589f8fe4a24a4697bf1fffd49d61cd9ee185b445a4ddff2b5891ce002c`。证明作者研究日志/packet forensic benchmark；不足以支持机会调度覆盖或不覆盖。

## 本地CPU
作者构造输入写在probe.py；无gold API/模型/环境访问。result.json含完整输入及对照；普通action-partition cover完全匹配。

## E5 ContractBench（P04推荐后补读）
URL：https://arxiv.org/html/2605.17281v1
正文hash：`f32cd459d7a24c2ec555ddf34f9b2a5e9db033781ada7e51dfc3da201bdb0f90`。
实际读read返回§3 lines226–265/305–335、引言128–145局部窗口；未逐页全文读、未核查模型结果。
E：33 parameterized任务、虚拟时钟、确定性validator；validity/integrity双轴，包含expiry、VERSION_CONFLICT、COMPENSATION_FAILURE等。
支持：普通时效/版本/恢复contract均已有直接研究；不能主张首创一般deadline。未以当前局部阅读证明全文不含取证机会机制。
