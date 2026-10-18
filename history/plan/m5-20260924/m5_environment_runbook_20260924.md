# M5 审计与可复现性加固 — 环境与运行说明

日期：2026-09-24
对应计划：`plan/EGAB_v4_选择性内容与证据约束更新计划_20260923.md` §5（M5）

## 1. Python 环境与角色

仓库声明要求 Python `>=3.10`。正式复现实验必须使用兼容解释器；现有仓库根 `/run/determined/workdir/data/EGABnew/.venv` 为 **Python 3.8.10，不作为正式复现环境**。

| 环境 | 版本 | 角色 | 复现可用 |
| --- | --- | --- | --- |
| 默认 `python3`（/opt/conda） | 3.10.14 | 通用脚本 / 测试运行 | ✔ 是 |
| `artifacts/pmlbmini-venv/bin/python` | 3.10.14 | benchmark 评分环境（numpy 1.26.4），供 `public_check.py` / 任务评分 | ✔ 是 |
| DS host `/run/determined/workdir/data/EGAB/DeepScientist/runtime/python-env/bin/python` | 3.11.15 | DeepScientist 宿主 / outcome-run 驱动（`datetime.UTC` 需要 3.11） | ✔ 是 |
| `./.venv` | 3.8.10 | 旧的临时环境 | ✘ 否（不用于复现） |

依赖清单见 `requirements-dev.txt` 与 `pyproject.toml`。评分环境依赖（numpy 等）以 `artifacts/pmlbmini-venv` 锁定为准。

## 2. 运行命令

### 2.1 Stage-B 离线重建汇总（M5 验收）
```bash
# 用符合 >=3.10 的解释器（默认 python3 或 pmlbmini-venv 均可）
python3 scripts/report_stage_b.py artifacts/stage-b
# 输出：artifacts/stage-b/stage_b_report.json（原子写入 + 读回校验，失败不覆盖旧报告）
```

### 2.2 端到端 artifact manifest（M5 新增）
```bash
python3 scripts/make_stage_artifact_manifest.py artifacts/stage-b --stage stage-b
# 输出：artifacts/stage-b/stage_b_manifest.json + .sha256
# 每个期望槽位判定 valid / invalid / missing；NFS 瞬态缺失会报错并不覆盖旧 manifest
```

### 2.3 测试
```bash
# 在兼容环境运行 M5 相关测试（pytest 位于 pmlbmini-venv）
artifacts/pmlbmini-venv/bin/python -m pytest tests/test_report_stage_b.py tests/test_artifact_manifest.py -q
```

### 2.4 环境变量
```bash
export HF_ENDPOINT=https://hf-mirror.com          # HuggingFace 镜像（离线/受限网络）
export CODEX_HOME=/run/determined/workdir/home/.codex
export HOME=/run/determined/workdir/home
```

## 3. NFS 易失性处理
- `artifacts/` 下 Python `write_json` 存在跨命令不持久现象；持久物放 `plan/` 或由 executor `shutil.copy2` 挂载写入。
- 结果文件一律原子落盘（temp + `fsync` + `os.replace`），写后读回校验；manifest 校验失败时报明确错误，**不覆盖旧报告**。
- 每个期望槽位以 `stage_b_manifest.json` 判定 valid / invalid / missing；有报告但源文件缺失时被判定为 NFS 丢失并触发失败，禁止静默接受缺失槽位。
