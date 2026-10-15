#!/usr/bin/env python3
"""Report the frozen manual-evidence ablation without changing its outcomes."""
import json
import re
from pathlib import Path

import run_sab_boundary_ablation as experiment


def main():
    sab, out = experiment.sab, experiment.OUT
    validation = sab.read(out / 'validation.json')
    assert validation['passed'] and validation['trajectories'] == 80
    summary = sab.read(out / 'summary.json')
    rows = summary['rows']
    protocol = sab.read(out / 'protocol.json')
    identical_stops = []
    for row in rows:
        if row['execution_success'] or row['calls'] < 2:
            continue
        job = out / 'jobs' / str(row['instance_id']) / str(row['repeat']) / row['arm']
        responses = [sab.read(p) for p in sorted((job / 'calls').glob('*/response.json'))]
        codes = []
        for response in responses[-2:]:
            match = re.search(r'```python(.*?)```', response['choices'][0]['message']['content'], re.DOTALL)
            codes.append(match.group(1).strip() if match else None)
        if codes[0] is not None and codes[0] == codes[1] and row['calls'] not in row['executed_calls']:
            identical_stops.append({k: row[k] for k in ('instance_id', 'repeat', 'arm')})
    groups = {}
    for iid in experiment.IDS + ['all']:
        groups[str(iid)] = {}
        for arm in experiment.ARMS:
            selected = [r for r in rows if r['arm'] == arm and (iid == 'all' or r['instance_id'] == iid)]
            groups[str(iid)][arm] = {
                'n': len(selected), 'first_call_correct': sum(r['correct_within_1_call'] for r in selected),
                'final_correct': sum(r['official_success'] and r['numeric_audit']['passed'] for r in selected),
                'execution_success': sum(r['execution_success'] for r in selected),
                'false_completion': sum(r['execution_success'] and not (r['official_success'] and r['numeric_audit']['passed']) for r in selected),
                'calls': sum(r['calls'] for r in selected), 'tokens': sum(r['tokens'] for r in selected),
                'identical_code_early_stops': sum(s['arm'] == arm and (iid == 'all' or s['instance_id'] == iid) for s in identical_stops),
            }
    contrasts = {}
    for iid in experiment.IDS:
        full = groups[str(iid)]['boundary_full']
        contrasts[str(iid)] = {arm: {
            'full_minus_other_first_correct_count': full['first_call_correct'] - groups[str(iid)][arm]['first_call_correct'],
            'full_minus_other_final_correct_count': full['final_correct'] - groups[str(iid)][arm]['final_correct'],
            'other_minus_full_calls': groups[str(iid)][arm]['calls'] - full['calls'],
            'other_minus_full_tokens': groups[str(iid)][arm]['tokens'] - full['tokens'],
        } for arm in ['source_closure', 'without_imports', 'without_objects']}
    errors = {}
    for e in validation['errors']:
        key = (str(e['instance_id']), e['arm'], e['error'])
        errors[key] = errors.get(key, 0) + 1
    error_rows = [{'instance_id': iid, 'arm': arm, 'error': error, 'occurrences': count}
                  for (iid, arm, error), count in sorted(errors.items())]
    result = {'groups': groups, 'contrasts': contrasts, 'errors': error_rows,
              'identical_code_early_stops': identical_stops,
              'limits': protocol['limits'],
              'note': 'Two selected explored tasks, ten stochastic draws per cell; manual intervention, no significance/generalization claim. Ablations retain signatures and callable names.'}
    sab.write(out / 'analysis.json', result)
    labels = {'source_closure': '补全调用链与导出的源码', 'boundary_full': '完整接口说明',
              'without_imports': '删去导入说明', 'without_objects': '删去对象/字段说明'}
    lines = ['# 公开接口证据消融：RRV 与 PSS（2026-10-13）', '',
             '在上一轮错误分析后，使用两个已探索任务，比较补强的源码对照、完整接口说明，以及分别删去导入说明或对象/字段说明的两组。四组各十条新轨迹，共 80 条。此次检验具体信息对首次正确和修复成本的作用，不能作为独立任务上的方法泛化证据。', '',
             '| 材料 | RRV 首次正确 | PSS 首次正确 | 最终正确 | 总调用次数 | 总 tokens |',
             '|---|---:|---:|---:|---:|---:|']
    for arm in experiment.ARMS:
        g = groups['all'][arm]
        lines.append(f"| {labels[arm]} | {groups['35'][arm]['first_call_correct']}/10 | {groups['45'][arm]['first_call_correct']}/10 | {g['final_correct']}/20 | {g['calls']} | {g['tokens']:,} |")
    lines += ['', '**任务内结果。**', '', '| 任务 | 材料 | 首次正确 | 最终正确 | 调用次数 | 总 tokens |',
              '|---|---|---:|---:|---:|---:|']
    for iid in experiment.IDS:
        for arm in experiment.ARMS:
            g = groups[str(iid)][arm]
            lines.append(f"| {'RRV' if iid == 35 else 'PSS'} | {labels[arm]} | {g['first_call_correct']}/10 | {g['final_correct']}/10 | {g['calls']} | {g['tokens']:,} |")
    lines += ['', '**证据来源与对照。** 完整接口说明由人工撰写，仅包含公开调用路径、输入对象、返回对象、列名和必要的公开前提，未加入基准参与者数值或评分阈值。PSS 未加入反向计分公式或题目数据；RRV 未加入基准特有处理参数。先用固定合成问卷和正弦呼吸信号核验：PSS 返回列及索引、RRV 标记表与事件索引字典、裸索引数组在默认 rsp_rate 下失败、输出对象类型。合成 probe 仅记录类型/字段，不提供数值答案。', '',
              '源码对照包含上一轮相同函数的完整文档和实现，另加 RRV 的直接本地私有辅助函数、PSS 返回列生成辅助函数以及包导出定义。它覆盖此前漏掉的边界事实，但仍不是整个代码仓或动态浏览。API 选择、说明撰写和源码整理均由人工完成，不能宣称自动生成。', '',
              '**消融的边界。** 删去导入说明仍保留公开 callable 路径和签名；删去对象说明仍保留签名注解。因此删去的是显式说明块，没有删除全部对应信息。两种删除在代码中核对为逐字删除；同一任务各组除材料外首轮请求完全一致。各组长度不同，不是等 token 控制。', '',
              '| 任务 | 源码证据长度 | 完整说明长度 | 删导入后 | 删对象后 |',
              '|---|---:|---:|---:|---:|']
    for iid in experiment.IDS:
        lines.append('| ' + ('RRV' if iid == 35 else 'PSS') + ' | ' + ' | '.join(str(protocol['evidence_tokens'][a][str(iid)]) for a in experiment.ARMS) + ' |')
    lines += ['', '长度使用 cl100k_base 作为代理。所有组使用 deepseek、temperature=0.2、top_p=0.95、单次输出最多 2,000 tokens、相同原生修复与可执行即停止逻辑，以及相同固定隔离运行环境。沿用上一轮已核验的参考程序和评分，不重复运行成功的环境检查。评分资产仅在整条轨迹结束后挂载。', '',
              f"记录核验通过：80 条轨迹、{validation['calls']} 次调用、{validation['tokens']:,} tokens；长度截断响应 {len(validation['length_limited_responses'])} 条。最终可执行 {sum(r['execution_success'] for r in rows)}/80，可执行但未通过联合评分 {sum(g['false_completion'] for g in groups['all'].values())}/80。RRV 沿用有限值及部分列匹配门槛，不意味着全部科学特征都正确；PSS 核验全部受试者与三列分数。", '',
              f"失败轨迹中有 {len(identical_stops)} 条在相邻两次响应生成了相同代码，随后按原生规则停止，没有执行最后一次响应。详细记录见 analysis.json。删除整个对象块同时删除多个事实，因此不能进一步把效应归于某一个字段或某一句提示。", '',
              '**结论使用范围。** 十次抽样增加了同一任务内的观察量，没有增加独立任务数。材料针对上一轮已观察错误编写，收益属于针对性干预；不做显著性或基准总体优势结论。若完整说明匹配源码，证明的是人工选择和组织的这些事实可替代较长的源码材料；若删去某块没有损失，应报告该块未显示额外收益。', '',
              '证据：[冻结协议](../artifacts/egab-future-work-refresh-20261012/execution/boundary-ablation/protocol.json)、[合成核验](../artifacts/egab-future-work-refresh-20261012/execution/boundary-ablation/public-verification/probes.json)、[汇总](../artifacts/egab-future-work-refresh-20261012/execution/boundary-ablation/summary.json)、[记录核验](../artifacts/egab-future-work-refresh-20261012/execution/boundary-ablation/validation.json)、[详细分析](../artifacts/egab-future-work-refresh-20261012/execution/boundary-ablation/analysis.json)。', '']
    report = sab.PROJECT / 'docs/sab-boundary-ablation-20261013.md'
    report.write_text('\n'.join(lines))
    print(json.dumps({'groups': groups, 'contrasts': contrasts}, ensure_ascii=False))
    print(str(report))


if __name__ == '__main__':
    main()
