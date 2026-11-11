# 可重跑命令

从本目录执行（stdlib，无网络/模型/原数据库）：

```sh
/usr/bin/python3 -I probe.py --input public-q18-extract.json --output result.json
/usr/bin/python3 -I consumer_probe.py --input public-q25-extract.json --output consumer-result.json
```

结果不含时钟/临时路径，可逐字节对照。q18有1次作者内存SQLite SELECT；q25仅公共receipt及SQL词法提取。
