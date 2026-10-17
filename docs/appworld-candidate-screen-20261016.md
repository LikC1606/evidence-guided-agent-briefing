# AppWorld 操作经验候选筛选

2026-10-16。本轮覆盖公开 train 的 90 个实例、30 个场景，保留一条具有两个源场景操作观察的候选：
**先完整收集目标 ID，再修改正在分页的集合。**
手写源探针观察到边分页边删除会遗漏，先收集再删除则完成所选子操作；
尚未发现自然模型基线的能力缺口，也没有新的经验收益结果。

这是[相同前缀比较](appworld-prefix-study-20261016.md)后的内容筛选阶段。
本轮没有运行目标任务、调用模型、使用私有评分或修改经验库/选择器。
证据记号：E 为已读公开合同或实际 API 观察，I 为推断或拟议设计，? 为未核验。

## 候选筛选

筛选依据来自已下载论文和作者代码，以及固定 `ace-appworld` 提交
`9f3e92155345a9159f3a8b25abc334eeca05b545`、data `0.1.0` 的公开材料。
任务只从 `runtime/data/datasets/train.txt` 及对应 `specs.json` 读取；
接口只从 `runtime/data/api_docs/standard/` 和原生 API 文档调用取得。
任务复杂、文档没有直接示例、成功轨迹或模型反思，均不自动构成知识缺口。

| 候选 | 公开材料与拟行动差别 | 本轮决定 |
| --- | --- | --- |
| 修改集合前完整收集 ID | Spotify、Phone、Venmo 均有索引分页与删除/状态修改合同。先枚举到空页，再按当前任务谓词变更，避免修改后页位移 | 保留；两个源场景已观察到删除时遗漏。目标迁移与模型缺口仍未知 |
| 批量集合运算与歌曲详情复用 | `show_album_library`、`show_playlist_library` 返回 `song_ids`，liked/downloaded 可枚举；可能减少逐对象重复查询 | 暂缓；没有自然重复调用成本或两源效果证据 |
| 跨应用身份与交易方向 | Phone 联系人关系/email 与 Venmo sender/receiver、direction 合同可组合 | 暂缓；尚无真实漏匹配、方向错误或恢复观察 |
| 支付请求批准与实付角色 | Venmo 审批参数提到支付卡/余额及 transaction privacy；请求角色与交易角色不能直接混用 | 暂缓；实付副作用和角色对应未观察。不得把保留目标 `6ea6792` 再用作源 |
| query + sort 的全局极值 | Spotify `search_songs` 等明确写明 relevance → 分页 → 页内排序；可先解析实体 ID 再 typed filter，或收齐再取极值 | 用作文档派生策略控制；不是未文档化事实 |
| 备份/压缩后再删除 | 导出后注销、压缩后删目录的顺序已在任务中给出，压缩 API 也直接提供删除选项 | 暂缓；没有重复出现的特殊失败/恢复关系，仅复述顺序不足以进入经验比较 |

“已文档化”不意味着记忆不能帮助查找或复用文档；这种作用应按文档知识复用或效率报告，
并与同内容的文档派生策略比较。当前不把重新包装已有参数当作新增操作知识。
公开 train 中没有 Gmail、Splitwise、Todoist 场景，未为凑候选转读 dev/test。

## 两个源场景的实际观察

源为 `ce359b5_1` 的 Spotify song-library 删除子操作，以及 `771d8fc_1` 的短信/语音清理。
每种策略都在新的原生环境中先完整读取初始集合，保持相同 seed 123，
然后分别执行递增页码时删除、完整收集后删除。两种策略的初始记录、顺序、目标 ID 与分页大小逐项一致。
没有读取业务实现、直接查询数据库、加载 ground truth 或运行 scorer。

| 源集合 | 初始记录 | 待删目标 | 边分页边删：删除 / 遗漏 | 先收集再删：删除 / 遗漏 |
| --- | ---: | ---: | ---: | ---: |
| Spotify song library | 14 | 5 | 4 / 1 | 5 / 0 |
| Phone text messages | 10 | 10 | 5 / 5 | 10 / 0 |
| Phone voice messages | 12 | 12 | 7 / 5 | 12 / 0 |

所有调用保留原生默认 `page_limit=5`，没有添加记录或缩小页大小。
这三个源集合都能放进允许的最大一页 20 条；后续模型可自由选择 20，可能自然避开问题。
不能把默认 5 强加给无记忆基线，也不能由上述诊断断言其会失败。

公开合同 E 给出 `page_index`、默认/最大页大小及删除操作；相关合同没有直接演示跨次删除后的页位移。
原始源观察 E 显示变更后继续递增页码会越过存活目标。
由此保留的行动关系 I 是先完成枚举、保存 ID 和谓词所需字段，再修改该集合并回读当前任务后置条件。
这是已观察有效的充分策略，不是必要顺序；完整单页、适当的逆序分页或其他正确交错策略同样合格。
后续只按实际遗漏、错误修改或可量化额外成本判定缺口，不能把没有使用快照本身算作失败。
这是可由索引分页和编程常识推得的策略；两源观察不证明历史经验提供了独有知识或新方法。
Venmo 审批后 pending 集合是否发生相同变化仍为 ?，未用删除结果代替目标验证。

两种策略均预先拿到完整目标集合，因此只隔离“变更时怎样扫描”，不是自然 agent 的无记忆/经验比较。
手写的递增分页删除不充当弱基线。三类集合仍只有两个独立源场景；
Spotify 只做 song-library 子操作，未完成 playlist 部分，不能报告完整任务成功率。
未误删的核查仅覆盖已枚举集合，不代表审计了所有数据库副作用。

### 版本与计数

原计划要求第一页含被删目标才标为激活。Spotify 第一页无目标，删除发生在第二页、使第三页目标前移，
因此原记录 `activated=false` 保留，该位移只列为探索性发现；Phone 两类集合满足原判据。
未来的“任一非末页变更”判据另行冻结，不能回写源阶段的预注册阳性。

执行前审查发现 Phone 正则的外层字符串会把 `\b` 转成退格；当时 Phone 尚未运行。
原脚本与计划保留为 v1，v2 修正后才执行两个 Phone 副本。
Spotify v1 没有打印用于筛选的发行日期，另以 v3 新环境只读补录；
补录的初始有序记录、页大小及据日期算出的 5 个目标，与两个 v1 原件一致。
这是独立补证，不声称日期原已保存在 v1 观察里。

| 探针 | execute | 原生 API |
| --- | ---: | ---: |
| Spotify 递增分页删除 | 5 | 38 |
| Spotify 先收集再删除 | 5 | 35 |
| Phone 递增分页删除 | 5 | 38 |
| Phone 先收集再删除 | 5 | 41 |
| Spotify 只读谓词补证 | 3 | 27 |
| 合计 | 23 | 179 |

179 次包含 32 次文档 API、15 次认证、68 次初始读取、52 次变更阶段 API 和 12 次回读。
模型调用、provider tokens、scorer 调用均为 0；网络、私有文件及 GT loader guard 均零触发。
原始记录重算通过，5 个进程正常退出，均在外层 300 秒限额内。

## 冻结的下一步

候选固定为 `snapshot-before-membership-changing-mutation`，内容只保留枚举与修改的顺序、
当前谓词和后置条件；不携带源账号、token、对象 ID、手机号或答案。

预选目标为两个未运行的 train/development 场景，不作为盲确认集：

| 目标实例 | 用途与迁移边界 |
| --- | --- |
| `229360a_1` | 跨场景 song/album 清理；当前要求 liked **OR** downloaded，并保留 playlist library |
| `229360a_2` | 同场景逻辑反例，改为 liked **AND** downloaded；不增加独立场景数 |
| `6ea6792_1` | 跨应用批准指定关系人的 pending 请求；membership 变化未观察 |
| `6ea6792_2` | 同场景反向操作，要求拒绝；经验不得覆盖当前 approve/deny 指令 |

下一轮先为这四个实例建立完整原生 `NO_MEMORY` 轨迹，保留所有结果。
沿用 `gpt-6.1-sol` Responses/low、零 transport 重试、seed 123，
40 steps/calls、800 API、250,000 tokens、1,200 秒墙钟、每步 200 API/60 秒；
不限制 actor 的合法页大小或删减文档、工具、原生 prompt。
执行前必须另建冻结当前代码、数据、配置身份的可执行计划，本页的候选选择不是运行计划。
独立 scorer 只在 actor 结束后运行，不向 actor 或候选库提供私有测试。

只有自然轨迹出现该工作流确实覆盖的行动缺口，或有可具体度量的效率机会，才进入经验内容比较。
错误 OR/AND、账号、provider 失败或预算不足不算此候选修复的分页问题。
若无记忆已经正确组织操作且无具体效率缺口，停止此候选的收益比较，保留为机制与协议回归。

若达到门槛，再冻结真实前缀、剩余预算及固定文本，比较无记忆、长度匹配提醒与源工作流；
若要把作用归于历史来源，还需同信息的文档派生策略控制。
当前 prefix 只支持 docs-only，经验 gate 又硬编码 Spotify 认证/playlist：
不能直接运行新目标或把任意业务状态切片当作已支持重放，届时只做经过验证的必要扩展。
所有预选目标都保留；不可按某臂事后的激活/成功结果筛样本。
当前边界看不到集合大小或变更语义时记为未知，不拿隐藏状态或未来结果做运行时选择。

## 资料与本地证据

AWM 抽取指令要求跨任务重复子流程、至少两步并参数化可变内容；
SkillWeaver 附录 D.2.1 明确指出“调用不抛异常”会把实际未执行的动作误标为 verified；
ACE no-GT reflector 列出 source of truth、timeframe/direction/identity 和返回 schema 错误。
这些材料约束候选与后置核查，不证明本候选有模型收益。
本地正文定位均相对资料目录的 `library/`：AWM 为
`repos/awm/webarena/prompt/instruction.txt` 第 3 行，SkillWeaver 为
`papers/skillweaver--2504.07079v1.txt` 第 1898 行，ACE 为
`repos/ace/ace-appworld/experiments/prompts/appworld_react_reflector_no_gt_prompt.txt` 第 8、13 行。
接口定位相对 `runtime/data/api_docs/standard/`：
`spotify.json#/show_song_library/parameters`、`#/remove_song_from_library`、`#/search_songs/parameters/16`，
`phone.json#/search_text_messages`、`#/search_voice_messages`、`#/search_contacts`，以及
`venmo.json#/show_received_payment_requests`、`#/approve_payment_request`。
已下载文件的全文/作者仓库入口见[文献阅读记录](egab-paper-code-review-20261015.md)及
[操作知识研究报告](egab-action-knowledge-research-20261016.md)。

此次文献检索曾意外返回 ACE generator prompt 内嵌的 Spotify few-shot 片段，已停止展开并排除为证据。
未打开 playbook、compiled solution 或私有测试；不声称新候选是未接触任何示例的盲测。
FIRE 的 119 条保留记录未使用。

完整本地产物位于资料下载根目录下的 `appworld-candidate-screen-20261016/`：

- `need-map.md`、`.deep-research/`：三个必答方向、正文快照、摘录及证据边界。
- `public-train-inventory.json`：90 个 train 实例的 instruction/datetime 和场景分组。
- `source-probe-plan*.json`、`source_probe*.py`：三版源计划及对应代码，不覆盖旧版。
- `source-probes-v{1,2,3}/`：公开输入、逐次代码/输出/API、readback 和汇总。
- `source-evidence-hashes.json`、`source-audit.json`、`audit_sources.py`：来源哈希、独立重算及审计器。
- `candidate-selection.json`：固定候选内容、两源/两目标场景、下一轮基线预算及继续/停止条件。

源审计 SHA-256：`50810fa2320585668e9f36d8a97652fdd0e15025d5129de4b9abdc93253bdb4a`。
源审计 `--check` 独立复算通过，manifest 回归 14 项通过；文档、manifest、安全、wheel 和发布目录检查均通过。
本轮没有改动运行组件，未重复上一阶段已完成的全套发布/原生回归。
这些原件仍外置，仓库报告不等于完整复现包。本轮未提交或推送。
