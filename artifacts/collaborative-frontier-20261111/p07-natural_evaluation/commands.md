# 执行与重放

首次抽取（需要外部已冻结40题原JSON）：

```sh
/usr/bin/python3 -I -B audit.py --index ../shared/data-index.json --extract-output public-pairs.json --output audit-result.json
```

便携重放（只需本目录公开投影）：

```sh
/usr/bin/python3 -I -B audit.py --public-input public-pairs.json --output replay-result.json
cmp audit-result.json replay-result.json
```

重放计算词法配对、表名索引及边界，不重做人工范围判读，不调用数据库或模型。

人工审查选择和注释分别在manual-selection.json/manual-review.json；自然后续为selected-continuations.json。它们不是通过脚本自动生成的语义真值。
