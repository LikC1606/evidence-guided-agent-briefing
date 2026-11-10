逐题原生改进记录（题号从 0 开始）。

本轮发现 69 次准备/试验，已评分 62 次，成功 5 次。至少成功过的题目 4/40；最新一次成功的题目 4/40。两项都是开发覆盖，可能来自不同源码和固定旧历史。

最近已完成的旧冻结 C 为 `c-only-scope-repair-20261025`：**9/40，mean reward 0.1300025**，成功题为 q04/q05/q08/q12/q16/q18/q20/q27/q28。见 [完整公开账本](c-only-final-public-ledger.md)。该版本早于当前修复；当前逐题改动尚无同一源码的完整 40 题验收。 没有重跑 baseline。

截至快照，全部已记账模型调用 1279 次，Actor 689 次，helper 461 次；合计 7,909,914 tokens，包括每次启动和所有失败。生成计时 6240.35 秒；GPU 金额未知。已记录 calls 的 usage 存在缺失，token 是已知部分；进行中的试验还会继续产生成本，当前记账不代表最终成本。

| 题目 | 尝试 | 原生 success / reward | Actor / helper | 含启动 tokens | 源码标识 |
|---|---|---|---:|---:|---|
| q00 | [q00/attempt-01](q00/attempt-01/prepared/manifest.json) | false / 0.0 | 13 / 0 | 11,030 | cc07dbf7ccce |
| q00 | [q00/attempt-02](q00/attempt-02/prepared/manifest.json) | false / 0.0 | 7 / 3 | 16,348 | a40568ffb4a2 |
| q00 | [q00/attempt-03](q00/attempt-03/prepared/manifest.json) | false / 0.0 | 6 / 2 | 10,807 | 5d36c195864c |
| q00 | [q00/attempt-04](q00/attempt-04/prepared/manifest.json) | false / 0.0 | 7 / 3 | 18,260 | 0c222d579330 |
| q00 | [q00/attempt-05-32b](q00/attempt-05-32b/prepared/manifest.json) | false / 0.0 | 5 / 1 | 6,389 | 0c222d579330 |
| q00 | [q00/attempt-06-32b](q00/attempt-06-32b/prepared/manifest.json) | false / 0.0 | 5 / 2 | 10,273 | 2bb38ea0d4fb |
| q00 | [q00/attempt-07-32b](q00/attempt-07-32b/prepared/manifest.json) | false / 0.0 | 5 / 3 | 14,649 | 832dd6d66559 |
| q00 | [q00/attempt-08-32b](q00/attempt-08-32b/prepared/manifest.json) | false / 0.0 | 5 / 3 | 14,649 | f2890c0566ea |
| q00 | [q00/attempt-09](q00/attempt-09/prepared/manifest.json) | false / 0.0 | 7 / 3 | 17,293 | b938e59f466d |
| q00 | [q00/attempt-10](q00/attempt-10/prepared/manifest.json) | true / 0.6 | 7 / 5 | 30,869 | b938e59f466d |
| q00 | [q00/attempt-11-32b-catalog-recovery](q00/attempt-11-32b-catalog-recovery/prepared/manifest.json) | false / 0.0 | 10 / 12 | 131,945 | 51a992dedae3 |
| q00 | [q00/attempt-12-32b-epoch-coverage](q00/attempt-12-32b-epoch-coverage/prepared/manifest.json) | true / 0.4 | 11 / 11 | 132,754 | f9c1d6b6534f |
| q01 | [q01/attempt-01](q01/attempt-01/prepared/manifest.json) | false / 0.0 | 9 / 2 | 17,408 | b938e59f466d |
| q01 | [q01/attempt-02](q01/attempt-02/prepared/manifest.json) | false / 0.0 | 14 / 6 | 62,878 | d8a76d81746e |
| q01 | [q01/attempt-03](q01/attempt-03/prepared/manifest.json) | false / 0.0 | 8 / 3 | 26,075 | 9fc08f65806b |
| q01 | [q01/attempt-04](q01/attempt-04/prepared/manifest.json) | false / 0.0 | 9 / 6 | 32,107 | 7267d45921c4 |
| q01 | [q01/attempt-05-32b](q01/attempt-05-32b/prepared/manifest.json) | false / 0.0 | 9 / 3 | 31,003 | c47da3d0bd20 |
| q01 | [q01/attempt-06-32b](q01/attempt-06-32b/prepared/manifest.json) | false / 0.0 | 15 / 6 | 133,241 | 6acda9d89954 |
| q01 | [q01/attempt-07-32b](q01/attempt-07-32b/prepared/manifest.json) | false / 0.0 | 7 / 4 | 39,775 | 3ae6cb1dedf1 |
| q01 | [q01/attempt-08-32b-semantic](q01/attempt-08-32b-semantic/prepared/manifest.json) | incomplete / — | 0 / 0 | 0 | 089f5cab9f77 |
| q01 | [q01/attempt-08-32b-semantic-retry](q01/attempt-08-32b-semantic-retry/native-run/manifest.json) | prepared_without_summary / — | 0 / 0 | 0 | 089f5cab9f77 |
| q01 | [q01/attempt-08-32b-semantic-retry2](q01/attempt-08-32b-semantic-retry2/native-run/manifest.json) | false / 0.0 | 16 / 3 | 85,480 | 089f5cab9f77 |
| q01 | [q01/attempt-09-32b-structure](q01/attempt-09-32b-structure/prepared/manifest.json) | false / 0.0 | 23 / 6 | 116,073 | 14fd31f07d8e |
| q01 | [q01/attempt-09-32b-structure/native-run-host-failed](q01/attempt-09-32b-structure/prepared/manifest.json) | prepared_without_summary / — | 0 / 0 | 0 | 14fd31f07d8e |
| q01 | [q01/attempt-09-32b-structure/native-run-host-failed-2](q01/attempt-09-32b-structure/prepared/manifest.json) | prepared_without_summary / — | 0 / 0 | 0 | 14fd31f07d8e |
| q01 | [q01/attempt-10-32b-recovery](q01/attempt-10-32b-recovery/prepared/manifest.json) | false / 0.0 | 18 / 8 | 145,550 | 82fa2278a35f |
| q01 | [q01/attempt-11-32b-coverage](q01/attempt-11-32b-coverage/prepared/manifest.json) | false / 0.0 | 15 / 11 | 171,048 | c485cd67d787 |
| q01 | [q01/attempt-12-32b-price-relationship](q01/attempt-12-32b-price-relationship/prepared/manifest.json) | false / 0.0 | 12 / 12 | 161,141 | 6e77e42f9850 |
| q01 | [q01/attempt-13-32b-population-guard](q01/attempt-13-32b-population-guard/prepared/manifest.json) | false / 0.0 | 12 / 11 | 149,081 | 128088d8a21d |
| q01 | [q01/attempt-14-32b-scale-tolerance](q01/attempt-14-32b-scale-tolerance/prepared/manifest.json) | false / 0.0 | 12 / 11 | 148,669 | 755199be5a03 |
| q01 | [q01/attempt-15-32b-real-conversion](q01/attempt-15-32b-real-conversion/prepared/manifest.json) | false / 0.0 | 19 / 10 | 187,494 | 5b8df1cbc2b1 |
| q01 | [q01/attempt-16-32b-probe-and-claims](q01/attempt-16-32b-probe-and-claims/prepared/manifest.json) | false / 0.0 | 10 / 8 | 91,743 | 2e10d2dbf7ec |
| q01 | [q01/attempt-17-32b-title-decision](q01/attempt-17-32b-title-decision/prepared/manifest.json) | true / 0.0 | 18 / 11 | 209,085 | 88260b71d2b4 |
| q02 | [q02/attempt-01-32b-time-memory](q02/attempt-01-32b-time-memory/prepared/manifest.json) | false / 0.0 | 16 / 7 | 192,149 | 4167d92fe60c |
| q02 | [q02/attempt-02-32b-task-focus](q02/attempt-02-32b-task-focus/prepared/manifest.json) | false / 0.0 | 15 / 6 | 127,768 | 969654e263ac |
| q02 | [q02/attempt-03-32b-scope-repair](q02/attempt-03-32b-scope-repair/prepared/manifest.json) | false / 0.0 | 11 / 4 | 71,253 | 4e871b8da6d7 |
| q02 | [q02/attempt-04-32b-time-counterexample](q02/attempt-04-32b-time-counterexample/prepared/manifest.json) | false / 0.0 | 9 / 7 | 97,372 | 51a992dedae3 |
| q02 | [q02/attempt-05-32b-review-link](q02/attempt-05-32b-review-link/prepared/manifest.json) | false / 0.0 | 10 / 10 | 161,229 | f9c1d6b6534f |
| q02 | [q02/attempt-06-32b-link-progress-memory](q02/attempt-06-32b-link-progress-memory/prepared/manifest.json) | false / 0.0 | 8 / 7 | 98,248 | c5d4088adf89 |
| q02 | [q02/attempt-07-32b-initial-catalog-compact](q02/attempt-07-32b-initial-catalog-compact/prepared/manifest.json) | true / 0.6 | 10 / 10 | 163,915 | c4a3ce11e3a2 |
| q03 | [q03/attempt-01-32b-initial-catalog-compact](q03/attempt-01-32b-initial-catalog-compact/prepared/manifest.json) | false / 0.0 | 3 / 7 | 64,024 | c4a3ce11e3a2 |
| q03 | [q03/attempt-02-32b-reply-envelope](q03/attempt-02-32b-reply-envelope/prepared/manifest.json) | false / 0.0 | 7 / 7 | 113,912 | 351f83f0a758 |
| q03 | [q03/attempt-03-32b-dataset-before-links](q03/attempt-03-32b-dataset-before-links/prepared/manifest.json) | false / 0.0 | 6 / 5 | 91,364 | 52d3e8face11 |
| q03 | [q03/attempt-04-32b-single-dataset-target](q03/attempt-04-32b-single-dataset-target/prepared/manifest.json) | false / 0.0 | 11 / 8 | 174,305 | e91cbfd5f1a9 |
| q03 | [q03/attempt-05-32b-product-schema-reuse](q03/attempt-05-32b-product-schema-reuse/prepared/manifest.json) | false / 0.0 | 7 / 9 | 121,205 | f41109abe38a |
| q03 | [q03/attempt-06-32b-one-prerequisite](q03/attempt-06-32b-one-prerequisite/prepared/manifest.json) | false / 0.0 | 11 / 10 | 204,503 | 8b94614d4131 |
| q03 | [q03/attempt-07-32b-review-progress](q03/attempt-07-32b-review-progress/prepared/manifest.json) | false / 0.0 | 10 / 11 | 184,890 | f5ee5194356e |
| q03 | [q03/attempt-08-32b-catalog-continuity](q03/attempt-08-32b-catalog-continuity/prepared/manifest.json) | false / 0.0 | 14 / 10 | 253,253 | 014d746e427e |
| q03 | [q03/attempt-09-32b-unmatched-pair](q03/attempt-09-32b-unmatched-pair/prepared/manifest.json) | false / 0.0 | 4 / 4 | 52,456 | 7cbb9bd03000 |
| q03 | [q03/attempt-10-32b-neutral-titles](q03/attempt-10-32b-neutral-titles/prepared/manifest.json) | false / 0.0 | 12 / 10 | 203,380 | cbecaae77a89 |
| q03 | [q03/attempt-11-32b-trigger-recovery](q03/attempt-11-32b-trigger-recovery/prepared/manifest.json) | false / 0.0 | 13 / 12 | 245,353 | 9f0b8a103d31 |
| q03 | [q03/attempt-12-32b-price-continuity](q03/attempt-12-32b-price-continuity/prepared/manifest.json) | false / 0.0 | 8 / 6 | 97,803 | b06f585a5790 |
| q03 | [q03/attempt-13-32b-review-recovery](q03/attempt-13-32b-review-recovery/prepared/manifest.json) | false / 0.0 | 20 / 12 | 329,299 | d3927ca76875 |
| q03 | [q03/attempt-14-32b-public-recovery](q03/attempt-14-32b-public-recovery/prepared/manifest.json) | false / 0.0 | 24 / 12 | 350,176 | e8bf446696bd |
| q03 | [q03/attempt-15-32b-aggregate-scope](q03/attempt-15-32b-aggregate-scope/prepared/manifest.json) | prepared_without_summary / — | 9 / 6 | 96,841 | b64b40d61100 |
| q03 | [q03-semantic-14b-current-041329](q03-semantic-14b-current-041329/prepared/manifest.json) | false / 0.0 | 9 / 4 | 39,093 | 14fd31f07d8e |
| q06 | [q06/attempt-00-32b-review-dataset-applicability](q06/attempt-00-32b-review-dataset-applicability/prepared/manifest.json) | false / 0.0 | 7 / 8 | 112,523 | 8b94614d4131 |
| q06 | [q06/attempt-01-32b-review-progress](q06/attempt-01-32b-review-progress/prepared/manifest.json) | false / 0.0 | 13 / 10 | 201,518 | f5ee5194356e |
| q06 | [q06/attempt-02-32b-evidence-continuity](q06/attempt-02-32b-evidence-continuity/prepared/manifest.json) | false / 0.0 | 8 / 10 | 179,813 | 014d746e427e |
| q06 | [q06/attempt-03-32b-unmatched-pair](q06/attempt-03-32b-unmatched-pair/prepared/manifest.json) | false / 0.0 | 18 / 10 | 306,818 | 7cbb9bd03000 |
| q06 | [q06/attempt-04-32b-pairing-recovery](q06/attempt-04-32b-pairing-recovery/prepared/manifest.json) | false / 0.0 | 10 / 11 | 222,127 | cbecaae77a89 |
| q06 | [q06/attempt-05-32b-condition-encoding](q06/attempt-05-32b-condition-encoding/prepared/manifest.json) | true / 0.4 | 13 / 11 | 255,553 | 9f0b8a103d31 |
| q07 | [q07/attempt-01-32b-price-continuity](q07/attempt-01-32b-price-continuity/prepared/manifest.json) | false / 0.0 | 8 / 5 | 73,251 | b06f585a5790 |
| q07 | [q07/attempt-02-32b-category-continuity](q07/attempt-02-32b-category-continuity/prepared/manifest.json) | false / 0.0 | 16 / 12 | 250,535 | d3927ca76875 |
| q07 | [q07/attempt-03-32b-category-target](q07/attempt-03-32b-category-target/prepared/manifest.json) | false / 0.0 | 15 / 12 | 259,164 | e8bf446696bd |
| q07 | [q07/attempt-04-32b-category-relationship](q07/attempt-04-32b-category-relationship/prepared/manifest.json) | prepared_without_summary / — | 6 / 5 | 66,973 | b64b40d61100 |
| q22 | [q22/attempt-00-32b-relative-mean-boundary](q22/attempt-00-32b-relative-mean-boundary/prepared/manifest.json) | false / 0.0 | 9 / 8 | 153,125 | e307b34f490f |
| q22 | [q22/attempt-00-32b-relative-mean-boundary/native-run-import-failure](q22/attempt-00-32b-relative-mean-boundary/prepared/manifest.json) | prepared_without_summary / — | 0 / 0 | 0 | e307b34f490f |
| q22 | [q22/attempt-01-32b-price-progress](q22/attempt-01-32b-price-progress/prepared/manifest.json) | false / 0.0 | 5 / 6 | 71,606 | 8b94614d4131 |

相同源码的开发覆盖：

- `cc07dbf7ccce`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `a40568ffb4a2`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `5d36c195864c`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `0c222d579330`：2 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `2bb38ea0d4fb`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `832dd6d66559`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `f2890c0566ea`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `b938e59f466d`：3 次试验，测试 2 题，曾成功题目 q00。这些独立重启不构成顺序全量结果。
- `51a992dedae3`：2 次试验，测试 2 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `f9c1d6b6534f`：2 次试验，测试 2 题，曾成功题目 q00。这些独立重启不构成顺序全量结果。
- `d8a76d81746e`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `9fc08f65806b`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `7267d45921c4`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `c47da3d0bd20`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `6acda9d89954`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `3ae6cb1dedf1`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `089f5cab9f77`：3 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `14fd31f07d8e`：4 次试验，测试 2 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `82fa2278a35f`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `c485cd67d787`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `6e77e42f9850`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `128088d8a21d`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `755199be5a03`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `5b8df1cbc2b1`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `2e10d2dbf7ec`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `88260b71d2b4`：1 次试验，测试 1 题，曾成功题目 q01。这些独立重启不构成顺序全量结果。
- `4167d92fe60c`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `969654e263ac`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `4e871b8da6d7`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `c5d4088adf89`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `c4a3ce11e3a2`：2 次试验，测试 2 题，曾成功题目 q02。这些独立重启不构成顺序全量结果。
- `351f83f0a758`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `52d3e8face11`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `e91cbfd5f1a9`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `f41109abe38a`：1 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `8b94614d4131`：3 次试验，测试 3 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `f5ee5194356e`：2 次试验，测试 2 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `014d746e427e`：2 次试验，测试 2 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `7cbb9bd03000`：2 次试验，测试 2 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `cbecaae77a89`：2 次试验，测试 2 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `9f0b8a103d31`：2 次试验，测试 2 题，曾成功题目 q06。这些独立重启不构成顺序全量结果。
- `b06f585a5790`：2 次试验，测试 2 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `d3927ca76875`：2 次试验，测试 2 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `e8bf446696bd`：2 次试验，测试 2 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `b64b40d61100`：2 次试验，测试 2 题，曾成功题目 无。这些独立重启不构成顺序全量结果。
- `e307b34f490f`：2 次试验，测试 1 题，曾成功题目 无。这些独立重启不构成顺序全量结果。

仅对 62 次已评分试验，安全字段与成本核对：通过。脚本不读取 episode、模型消息/输出、提交答案或终局反馈。源码标识由 manifest 的全部生产文件 SHA-256 计算。

尚未最终核验的尝试：q01/attempt-08-32b-semantic, q01/attempt-08-32b-semantic-retry, q01/attempt-09-32b-structure/native-run-host-failed, q01/attempt-09-32b-structure/native-run-host-failed-2, q03/attempt-15-32b-aggregate-scope, q07/attempt-04-32b-category-relationship, q22/attempt-00-32b-relative-mean-boundary/native-run-import-failure。

重新汇总：`/usr/bin/python3 -B summarize.py`。机器可读明细见 [results.json](results.json)。
