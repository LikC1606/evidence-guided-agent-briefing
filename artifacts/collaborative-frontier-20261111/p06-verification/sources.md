# P06 来源与实际阅读范围

E=实际阅读直接支持；I=推断；?=未验证。检索5条公开查询均partial（挑战/限流），不以未命中证明没有先例。
完整第三方正文仅留本地research缓存，不建议随仓库再分发。

## E1 WKGFC
《Multi-Sourced, Multi-Agent Evidence Retrieval for Fact-Checking》 https://arxiv.org/pdf/2603.00267
hash `4ad603eea5f937cd18c56387dffe5356d08d0f31042eee0efcdf7fb5333bde86`；全文fetch，实际精读§2–4.1 lines250–515及read返回局部窗口；未全文逐页精读。
E §4.1：initKGRetrieval/expandKG/webSearch/verdict；缺证据时按POMDP动态扩KG或补web，query由缺失信息引导。
最小原句："When the KG evidence remains incomplete, the agent reasons and formulates a focused web query guided by the missing information."
I：宽泛“缺关系→查询”已覆盖；consumer时隐含关系定位与成本差值尚需直接比较，不据段落未提及断言全篇不存在。

## E2 Tool-MAD
《Tool-MAD: A Multi-Agent Debate Framework for Fact Verification with Diverse Tool Augmentation and Adaptive Retrieval》 https://arxiv.org/abs/2601.04742
hash `c062270afb257a5ad59a48c4e5258dabb812bb03fafeff7e17de9e29b5b4575d`；实际读§III B–D，lines405–715及返回窗口，非全文逐页读。
E：RAG/Search两agent、judge；每statement判retrieved context支持，faithfulness与relevance、辩论对手信息驱动下一query。
原句："Each response ... is decomposed into a set of factual statements"；随后逐statement v(si,c(q))。
I：它不是只计多数票或不查外部证据；本方向必须与其动态检索公平比较，不能把一般证据驱动当新颖。

## E3 QuERy
《QuERy: A Framework for Integrating Entity Resolution with Query Processing》 https://www.vldb.org/pvldb/vol9/p120-altwaijry.pdf
hash `ecb1f1aaa278e414f3ca6f60071d25980de2faec84d04d79b73e5c5e04f9dbfa`；实际读摘要/引言返回窗口及§4–5 lines507–760。
E：analysis-aware SPJ、lazy/adaptive ER，利用query谓词和polymorphic operators排除无关清洗，目标保持与全clean结果相同。
原句（引言）："only deduplicating those parts of data that influence the query’s answer"。
E §4.4优化execution time并约束query satisfaction/answer correctness；§5潜在对象枚举使无关块跳过。
I：按实际consumer query选择必要关系本身已经典覆盖；agent自由合成里自动发现缺失关系若有改进须独立证明。

## E4 Query-Driven Sampling（范围有限）
《Query-Driven Sampling for Collective Entity Resolution》 https://arxiv.org/html/1508.03116v1
hash `4c8de24147f26bb1cf7d821a53c293e7afcfb280f19314fd82f2b9325a2b1c9e`；只读返回摘要/引言窗口lines1–64，未读算法正文，不能据此详述其保证。
E：已有selection-driven/join-driven、pay-as-you-go collective ER与query-driven scheduling；作为近邻范围提醒，不证明具体覆盖新接口。

## E5 LLM-SKAN（只摘要）
《Enhancing Multi-Hop Fact Verification with Structured Knowledge-Augmented Large Language Models》 https://doi.org/10.1609/aaai.v39i22.34520
读到OpenAlex摘要fallback，非方法正文；hash `c05211d8e8393d55cc19e94ff74e79df64f132e4655e2a4122788eddbee79e8e`。
E 仅可说作者提出实体/关系提取和relation graph fusion。?具体算法与本方向重叠未核验，不作淘汰决定证据。

## 本地证据
E：probe.py和probe-result.json是五个本轮作者构造SQLite接口例，无自然task与新模型调用。
E：与P04/P05的真实send_message与回应见messages.jsonl；revision逐项说明改变。
旧q07/q36仅由前人报告提供动机，本lane未独立重读完整自然轨迹，不将它们当本lane已证自然关系错误队列。
