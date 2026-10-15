#!/usr/bin/env python3
"""Summarize the completed fixed-evidence diagnosis without new API calls."""
from collections import Counter
import json
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT/'artifacts/fire-fixed-evidence-diagnosis-20261015'


def read(path):
    return json.loads(path.read_text())


def main():
    manifest, summary, audit = [read(ROOT/name) for name in ('manifest.json','summary.json','audit.json')]
    assert summary['all_valid'] and audit['records_valid'] and summary['completed']==640
    arms = manifest['arms']
    rows = {a:{t['id']:read(ROOT/'runs'/a/t['id']/'result.json') for t in manifest['tasks']} for a in arms}
    batch_patterns, changed = {}, []
    for batch in summary['batches']:
        patterns = Counter()
        for task in manifest['tasks']:
            if task['batch']!=batch:continue
            i = task['id']
            correct = [rows[a][i]['correct'] for a in arms]
            category = 'all_correct' if all(correct) else 'all_wrong' if not any(correct) else 'disagreement'
            patterns[category] += 1
            if category=='disagreement':
                changed.append({'id':i, 'batch':batch, 'claim':task['claim'], 'original_label':task['label'],
                    'predictions':{a:rows[a][i]['prediction'] for a in arms},
                    'has_pages':bool(task['records']), 'knowledge':task['knowledge'],
                    'page_records':task['records']})
        batch_patterns[batch] = dict(patterns)
        for a in arms:
            assert sum(r['correct'] for r in rows[a].values() if r['batch']==batch)==summary['batches'][batch]['arms'][a]['correct']
    analysis = {'kind':'Post-run descriptive mechanism diagnosis, not an agent evaluation',
        'patterns_by_batch':batch_patterns, 'changed_cases':changed,
        'limits':['Already observed claims; no confirmatory interpretation',
            'All-wrong outputs do not establish retrieval failure or an evidence ceiling',
            'One stochastic response per condition; no-page prompts are identical across conditions',
            'Historical full-loop and forced-final metrics are different estimands',
            'No independent semantic truth or label adjudication']}
    (ROOT/'analysis.json').write_text(json.dumps(analysis,ensure_ascii=False,indent=2)+'\n')
    names = {'native':'原生搜索摘要','page_only':'追加网页段落','prose':'再加普通文本先验','egab':'同内容结构化卡片'}
    contrasts = {'page_only-native':'网页段落＋公共说明','prose-page_only':'冻结先验','egab-prose':'卡片呈现','egab-native':'完整补充包'}
    sections = []
    for batch, values in summary['batches'].items():
        table = ['| 条件 | 正确 | Accuracy | Macro-F1 | True F1 | False F1 | token |',
                 '|---|---:|---:|---:|---:|---:|---:|']
        for arm in arms:
            s = values['arms'][arm]
            table.append(f"| {names[arm]} | {s['correct']}/80 | {s['accuracy']:.4f} | {s['macro_f1']:.4f} | {s['true_f1']:.4f} | {s['false_f1']:.4f} | {s['tokens']:,} |")
        differences = ['| 比较成分 | 修复 / 损害 | Accuracy 差异 | Macro-F1 差异 | Macro-F1 配对区间 |',
                       '|---|---:|---:|---:|---|']
        for key, label in contrasts.items():
            p = values['contrasts'][key]
            ci = p['macro_f1_bootstrap_95_percentile']
            differences.append(f"| {label} | {p['helped']} / {p['harmed']} | {p['accuracy_difference']*100:+.2f} pp | {p['macro_f1_difference']*100:+.2f} pp | [{ci[0]:.4f}, {ci[1]:.4f}] |")
        no = values['page_strata']['False']
        yes = values['page_strata']['True']
        same_prompt = '、'.join(f"{names[a]} {no['correct'][a]}" for a in arms)
        sections.append(f"## {batch}\n\n"+'\n'.join(table)+'\n\n'+'\n'.join(differences)+
            f"\n\n有网页 {yes['claims']} 题，无网页 {no['claims']} 题。无网页时四组完全相同提示，对应答对数为：{same_prompt}。无网页子集的 EGAB／普通文本预测分歧为 {no['egab_prose_prediction_disagreements']} 题。该子集仅描述采样变化，不能用作内容机制的效应。\n")
    result = f'''# FIRE 固定证据成分诊断

640 次最终定案全部完成并通过记录审计。两批共 160 条已观察开发题，固定每题旧 EGAB 轨迹的最后可见搜索前缀与页面原文；只调用作者强制定案函数，没有新搜索或网页请求。该实验隔离最终判断阶段的输入成分，不能替代完整 FIRE 循环，也不能把旧复测失败改写为成功。

{chr(10).join(sections)}
所有差异分别报告于两批，不用总体平均挽救失败候选。网页比较同时增加公共说明，先验比较只追加冻结 identity 先验，卡片比较使用完全相同的先验和页面字段值。各条件仅一次随机调用，置信区间未调整多重比较或同源题目相关性；原标签保留，未独立裁决。

节点 {audit['host']}，CPU 作业 {audit['job_id']}，退出码 0。新增模型调用 {audit['model_calls']} 次；新增搜索 0、网页访问 0。审计核对冻结输入、公开证据哈希与字符跨度、作者最终提示、四组呈现、响应与费用；不验证引文蕴含或原标签。

材料：[预先冻结的方案](fire-fixed-evidence-diagnosis-design-20261015.md)、[完整指标](../artifacts/fire-fixed-evidence-diagnosis-20261015/summary.json)、[审计](../artifacts/fire-fixed-evidence-diagnosis-20261015/audit.json)、[全部分歧和固定材料](../artifacts/fire-fixed-evidence-diagnosis-20261015/analysis.json)。
'''
    (PROJECT/'docs/fire-fixed-evidence-diagnosis-results-20261015.md').write_text(result)
    print(json.dumps({'patterns':batch_patterns, 'report':'docs/fire-fixed-evidence-diagnosis-results-20261015.md'},ensure_ascii=False))


if __name__=='__main__':
    main()
