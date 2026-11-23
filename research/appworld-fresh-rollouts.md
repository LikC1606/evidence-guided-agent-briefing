# AppWorld 原版测试集独立运行

这项复跑检验两套 Qwen3.5-4B Agent 从任务初始状态开始运行的表现。
两组都接收原任务、分页检查指令和已读页历史，启用空动作恢复。
回执组另外收到待查的后继页码。每组独立生成原始轨迹，使用同一模型服务、
种子 42、温度 0 和预算。每题最多 30 次模型调用，每次最多生成 1,536
token，API 尝试限额为每题 800 次、每个代码单元 200 次。各组 12 个
worker，共用物理 GPU 0 的一副 H200 模型副本。

测试保留 AppWorld 0.1.0 的完整 Test Normal 和 Test Challenge，
分别含 168 和 417 题。AppWorld 0.1.3.post1 检查最终应用状态和提交答案。
两组共享待执行动作的消融见[分页回执配对实验](appworld-matched-page-review.md)。
独立运行还包含首次复核前因模型输出产生的轨迹差异。

冻结协议和启动记录（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-fresh-matched-20261121.9IGXZFtv/protocol.md`） ·
模型服务和物理 GPU 记录（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-fresh-matched-20261121.9IGXZFtv/service.txt`） ·
[复现指南](../paper/acl-appworld/REPRODUCE.md#independent-rollouts-at-the-same-generation-seed)

## 已核验的结果

| 原版分集 | 整题通过，查询历史 → 回执 | 提升（百分点）和 95% 场景区间 | 完整通过的场景 | API 尝试 |
| --- | --- | --- | --- | --- |
| Test Normal | 55/168 → 69/168 | +8.33 [2.38, 14.29] | 6/56 → 11/56 | 5,673 → 5,761 |
| Test Challenge | 69/417 → 76/417 | +1.68 [−1.68, 5.28] | 6/139 → 7/139 | 13,357 → 13,984 |

四个运行均以退出码 0 结束，校验了 1,170 份原生评分。Normal 有 22 胜 8 负，
Challenge 有 37 胜 30 负。Challenge 的区间包含零。模型调用数分别从
2,783 增至 2,841 和从 9,009 增至 9,043。两组共用的 GPU 0 运行窗口约 1.14 小时。

Normal 和 Challenge 分别有 111 和 234 题在两组均触发复核，其中只有 17 和 10 题
在首次复核时匹配模型输入、待执行代码与请求账本。同一推理种子下，独立复跑的
整题差值包含复核前的轨迹差异。共享首提案的配对实验另行测量页码字段的作用。

Test Normal 聚合审计（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-fresh-matched-20261121.9IGXZFtv/test_normal/paired-audit.json`） ·
Test Challenge 聚合审计（本地归档：`/data/lzh/workspace/outputs/research/egab-appworld-fresh-matched-20261121.9IGXZFtv/test_challenge/paired-audit.json`）

## Dev 补读证据

对三款 Qwen3.5 已有的 Dev 配对轨迹，统计首个命中页在后续 GET 尝试中的
顺序。错误响应和其他 GET 均计入尝试，首次待执行动作后的下一次写入或提交
结束观察窗口。查询历史与回执的前三次 GET 内精确命中数分别为
5→11/25（27B）、5→11/37（4B）、4→5/25（9B）。27B 的第一次 GET
精确命中为 4→2/25。终态完成率另由完整运行评估。
[匿名命中频数](../paper/results/appworld-dev-first-read-20261121.json)
