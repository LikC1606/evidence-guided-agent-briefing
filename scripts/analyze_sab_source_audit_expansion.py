#!/usr/bin/env python3
"""Summarize frozen outcomes; keep exploratory format normalization separate."""
import csv
import json
import math

import run_sab_source_audit_expansion as exp


def normalized_keys_diagnostic(job):
    gold = exp.sab.read(exp.sab.BENCHMARK / 'eval_programs/gold_results/jnmf_h_importances_gold.json')
    pred = exp.sab.read(job / 'pred_results/jnmf_h_importances.json')
    normalized = {}
    for key, value in pred.items():
        key = ' '.join(key.replace('_', ' ').casefold().split())
        if key in normalized:
            return {'passed': False, 'reason': 'ambiguous keys'}
        normalized[key] = value
    matches = sum(k in normalized and isinstance(normalized[k], (int, float))
                  and not isinstance(normalized[k], bool) and math.isfinite(normalized[k])
                  and abs(normalized[k] - v) <= 1e-4 for k, v in gold.items())
    return {'passed': matches == len(gold), 'finite_matches': matches, 'entries': len(gold),
            'note': 'Exploratory space/underscore/case normalization; frozen scores unchanged.'}


def climate_values_diagnostic(job):
    with (job / 'pred_results/polynomial_fit_pred.csv').open() as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames
        pred = list(reader)
    with (exp.sab.BENCHMARK / 'eval_programs/gold_results/polynomial_fit_gold.csv').open() as f:
        gold = list(csv.DictReader(f))
    normalize = lambda s: s.casefold().replace('_', ' ').strip()
    years = [k for k in header if normalize(k) == 'year']
    candidates = ['fitted temperature', 'predicted temperature', 'fitted temp', 'temperature']
    values = next(([k for k in header if normalize(k) == name] for name in candidates
                   if any(normalize(k) == name for k in header)), [])
    if len(years) != 1 or len(values) != 1:
        return {'passed': False, 'headers': header, 'reason': 'no unambiguous supported aliases'}
    pred_by_year = {int(float(r[years[0]])): float(r[values[0]]) for r in pred}
    gold_by_year = {int(r['Year']): float(r['Fitted_Temperature']) for r in gold}
    coverage = len(pred) == len(pred_by_year) == len(gold) and set(pred_by_year) == set(gold_by_year)
    if not coverage or not all(math.isfinite(v) for v in pred_by_year.values()):
        return {'passed': False, 'headers': header, 'reason': 'coverage or finite values'}
    diffs = [abs(pred_by_year[y] - v) for y, v in gold_by_year.items()]
    return {'passed': all(math.isclose(pred_by_year[y], v, rel_tol=1e-9, abs_tol=1e-9)
                          for y, v in gold_by_year.items()), 'headers': header,
            'value_column': values[0], 'max_absolute_error': max(diffs),
            'mean_absolute_error': sum(diffs) / len(diffs),
            'note': 'Exploratory header aliases with year alignment; frozen scores unchanged. Gold is one spatial grid point, not a regional mean.'}


def main():
    summary = exp.sab.read(exp.OUT / 'summary.json')
    validation = exp.sab.read(exp.OUT / 'validation.json')
    assert validation['passed'] and len(summary['rows']) == 90
    protocol = exp.sab.read(exp.OUT / 'protocol.json')
    rows = summary['rows']
    diagnostics = []
    for row in rows:
        if row['instance_id'] not in (87, 92) or not row['execution_success']:
            continue
        job = exp.OUT / 'jobs' / str(row['instance_id']) / str(row['repeat']) / row['arm']
        try:
            result = (normalized_keys_diagnostic if row['instance_id'] == 92 else climate_values_diagnostic)(job)
        except (ValueError, TypeError, KeyError, OSError) as exc:
            result = {'passed': False, 'error': str(exc)[:200]}
        diagnostics.append({k: row[k] for k in ('instance_id', 'repeat', 'arm')} | result)
    groups = {}
    for iid in exp.IDS + ['all']:
        groups[str(iid)] = {}
        for arm in exp.ARMS:
            rr = [r for r in rows if r['arm'] == arm and (iid == 'all' or r['instance_id'] == iid)]
            groups[str(iid)][arm] = {
                'n': len(rr), 'execution_success': sum(r['execution_success'] for r in rr),
                'official_success': sum(r['official_success'] for r in rr),
                'finite_audit_success': sum(r['numeric_audit']['passed'] for r in rr),
                'official_and_audit_success': sum(r['official_success'] and r['numeric_audit']['passed'] for r in rr),
                'first_call_correct': sum(r['correct_within_1_call'] for r in rr),
                'false_completion': sum(r['execution_success'] and not (r['official_success'] and r['numeric_audit']['passed']) for r in rr),
                'calls': sum(r['calls'] for r in rr), 'tokens': sum(r['tokens'] for r in rr),
                'exploratory_alias_success': sum(d['passed'] for d in diagnostics if d['arm'] == arm and (iid == 'all' or d['instance_id'] == iid)),
            }
    identical = [iid for iid in exp.IDS if protocol['evidence']['raw_docs'][str(iid)] == protocol['evidence']['audited_docs'][str(iid)]]
    result = {'groups': groups, 'identical_raw_and_audited_tasks': identical,
              'exploratory_diagnostics': diagnostics, 'validation': validation,
              'note': 'Frozen success requires official and finite audit together. Alias diagnostics are post hoc and never replace primary scores. Repeat draws are not independent task samples.'}
    exp.sab.write(exp.OUT / 'analysis.json', result)
    lines = ['# 六任务证据审计扩展实验（2026-10-13）', '',
             '完成 6 个任务 × 3 种材料 × 5 次新抽样，共 90 条轨迹。模型为 deepseek，使用已配置的 47 开头服务；上游 agent、固定环境和原生停止逻辑相同。审计规则保持不变，直接提供源码作为强对照。', '',
             '| 任务 | 原始文档 | 文档＋源码 | 自动审计文档 |',
             '|---|---:|---:|---:|']
    names = {29: '事件相关生理信号', 35: 'RRV', 37: 'CFT', 45: 'PSS', 87: '气候拟合', 92: '因子重要性'}
    for iid in exp.IDS:
        lines.append('| ' + names[iid] + ' | ' + ' | '.join(str(groups[str(iid)][a]['official_and_audit_success']) + '/5' for a in exp.ARMS) + ' |')
    lines += ['', '表中成功要求官方评分和有限数值核验同时通过。RRV 仍沿用部分列匹配门槛；成功不等于所有科学量正确。', '',
              '| 材料 | 首次正确 | 最终正确 | 可运行但未通过 | 调用次数 | 总 tokens |',
              '|---|---:|---:|---:|---:|---:|']
    for arm, name in zip(exp.ARMS, ['原始文档', '文档＋源码', '自动审计文档']):
        g = groups['all'][arm]
        lines.append(f"| {name} | {g['first_call_correct']}/30 | {g['official_and_audit_success']}/30 | {g['false_completion']}/30 | {g['calls']} | {g['tokens']:,} |")
    lines += ['', '**材料处理范围。** CFT 和 RRV 的审计材料包含修正；事件、PSS、气候拟合和因子重要性的原文与审计材料完全相同。后四项的组间波动不是审计处理效应。五次抽样不是五个独立任务，不能据此报告基准泛化或显著性优势。API 仍由人工选择；不同组证据长度不同。', '',
              '**评分与计算定义。** 事件任务仅核验题目要求的四列，采用真实数值差，避免官方 RSP/EDA 比较表达式异常。HRV 候选在严格核验下只匹配 81/91 列，低于门槛，已在目标调用前换出；其官方 86/91 分数包含空值比较问题。', '',
              '**事后诊断，未改变主分数。** 因子任务另检查空格/下划线键名归一后六个数值是否一致；气候任务另检查列名别名和年份对齐后的数值。气候参考程序选择第一个空间网格点；题目没有明确指定空间位置，模型使用区域平均也可能得到合理但不同的结果。因此官方失败不能全部解释为科学错误。', '',
              '| 诊断 | 原始文档 | 文档＋源码 | 自动审计文档 |', '|---|---:|---:|---:|']
    for iid, name in [(92, '因子键名归一后的数值匹配'), (87, '气候列名归一后的数值匹配')]:
        lines.append('| ' + name + ' | ' + ' | '.join(str(groups[str(iid)][a]['exploratory_alias_success']) + '/5' for a in exp.ARMS) + ' |')
    lines += ['', f"核验覆盖全部 90 条轨迹，共 {validation['calls']} 次调用、{validation['tokens']:,} tokens；长度截断响应 {len(validation['length_limited_responses'])} 条。无 gold、评估器或参考程序进入生成请求。审计执行本身没有模型调用，人工规则开发、API 选择及采集成本未计入。", '',
              '证据：[冻结协议](../artifacts/egab-future-work-refresh-20261012/execution/source-audit-expansion/protocol.json)、[结果汇总](../artifacts/egab-future-work-refresh-20261012/execution/source-audit-expansion/summary.json)、[核验](../artifacts/egab-future-work-refresh-20261012/execution/source-audit-expansion/validation.json)、[详细分析](../artifacts/egab-future-work-refresh-20261012/execution/source-audit-expansion/analysis.json)。基准数据只保留本地。', '']
    path = exp.sab.PROJECT / 'docs/sab-source-audit-expansion-20261013.md'
    path.write_text('\n'.join(lines))
    print(json.dumps(groups, ensure_ascii=False))
    print('report', str(path))


if __name__ == '__main__':
    main()
