# P08 来源与实际阅读范围

E=本lane实际读；I=推断；?=仅同行定位或待验证。

## 自然公开输入 E

- `public-q18-extract.json`逐字段复制P03公开最小投影，保留原源文件path/hash；本lane实际读取prompt、两条建议、O4/O5。原输入SHA256见result.json，不含hidden gold。
- `public-q25-extract.json`：P07给q25-c1，另从原freeze读取Q25:O5实际consumer。保留源hash，内容仅公开task、建议、O4和O5动作/观察。无评分标签。
- 本lane实际执行probe.py与consumer_probe.py；result.json/consumer-result.json保留结果。

## EPC-AW E（复用P05成功Read快照后本lane直接阅读）

- When Planning Fails Despite Correct Execution: On Epistemic Calibration for LLM-Based Multi-Agent Systems。
- P05成功Read URL：https://arxiv.org/html/2605.23414v1 。
- 本lane实读缓存文本§4.1 lines360–450：`p05-information/research/.deep-research/sources/REF-621D73B0F7EC54F4/f07203c9b7a448f218f1ff2865113508c405091ba85b9dfb0575cbcc2f49783f.txt`。
- body SHA256 `f07203c9b7a448f218f1ff2865113508c405091ba85b9dfb0575cbcc2f49783f`；未读全部实验/附录，不据局部窗口声称全文没有部分证据。
- 原文："The Diagnoser AD evaluates whether the outcome o(t) meets the plan π(t)"；证据ψ仅在meets时入共享Ψ，eq(5)–(9)。宽计划/执行一致性不新。

## 同行近邻证据 ?（本lane未独立精读原文）

- P09直接读VERIMAP§2.3–2.4 strict AND VF、retry/replan，VMAO§3.3 partial/result preserve/merge与missing aspects。消息见messages.jsonl；本lane未据这些转述宣称全文覆盖或缺失任何能力，最终文献结论由P09 sources支撑。
- P01 sources.md给Semantic Data Caching and Replacement，https://www.vldb.org/conf/1996/P330.PDF ，predicate-region及probe/remainder。P08读的是P01证据卡，非再次全文读；只补残余的逻辑本来就不作新意。

## 解释边界 I

- 当前有限逻辑可由同compiler的普通cache/VF实现；这是操作规则层面的理论覆盖，不是独立baseline实测。
- 模糊“scale”不蕴含∀100；生成table-level摘要是可选诊断，不代表原任务必须全域检查。
- 自然receipt回放和作者SQLite执行分别报告，不构成actor任务结果或算法优于近邻的证据。
