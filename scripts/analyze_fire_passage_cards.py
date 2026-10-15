#!/usr/bin/env python3
"""Offline descriptive analysis of the completed, audited passage experiment."""
from collections import Counter
import json
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT/'artifacts/fire-passage-cards-20261015'


def read(path):
    return json.loads(path.read_text())


def main():
    manifest, summary, audit = [read(ROOT/name) for name in ('manifest.json', 'summary.json', 'audit.json')]
    assert summary['all_valid'] and summary['completed']==240 and audit['records_valid']
    arms = manifest['arms']
    rows = {a:{t['id']:read(ROOT/'runs'/a/t['id']/'result.json') for t in manifest['tasks']} for a in arms}
    history = {a:{t['id']:read(p) if (p:=ROOT/'runs'/a/t['id']/'public_searches.json').exists() else [] for t in manifest['tasks']} for a in arms}
    effects, changed = {}, []
    for control in ('fire', 'prose'):
        counts = Counter()
        for task in manifest['tasks']:
            i = task['id']
            e, c = rows['egab'][i], rows[control][i]
            effect = 'helped' if e['correct'] and not c['correct'] else 'harmed' if c['correct'] and not e['correct'] else 'unchanged'
            key = 'with_pages' if e['usable_passages'] else 'without_pages'
            counts[effect] += 1
            counts[key+'_'+effect] += 1
            es, cs = e['searches']['google_searches'], c['searches']['google_searches']
            same_knowledge = [s['result'] for s in es]==[s['result'] for s in cs]
            counts['same_knowledge'] += same_knowledge
            counts['same_knowledge_'+effect] += same_knowledge
            if effect != 'unchanged':
                changed.append({'control':control, 'id':i, 'claim':task['claim'],
                    'original_label':task['label'], 'effect_against_label':effect,
                    'predictions':{a:rows[a][i]['prediction'] for a in arms},
                    'same_native_knowledge':same_knowledge,
                    'search_history':{a:rows[a][i]['searches']['google_searches'] for a in arms},
                    'page_records':{a:[r for h in history[a][i] for r in h['records']] for a in arms}})
        for k in ('helped', 'harmed'):
            assert counts[k]==summary['paired'][control][k]
        effects[control] = dict(counts)
    for arm in arms:
        assert sum(r['correct'] for r in rows[arm].values())==summary['arms'][arm]['correct']
    analysis = {'kind':'post-run descriptive analysis; no new model or search requests',
        'label_counts':dict(Counter(t['label'] for t in manifest['tasks'])),
        'effects':effects, 'changed_cases':changed,
        'limits':['All effects use original labels, without adjudication.',
                  'Page availability is a post-treatment subset, not a causal estimate.',
                  'Different initial model calls and live search confound mechanism attribution.',
                  'An exact quote proves provenance, not semantic support or contradiction.',
                  'Webpages have current temporal scope; original benchmark labels may use an older scope.']}
    (ROOT/'analysis.json').write_text(json.dumps(analysis, ensure_ascii=False, indent=2)+'\n')
    table = ['| 方法 | 正确 | Accuracy | Macro-F1 | True F1 | False F1 | 搜索 | token |',
             '|---|---:|---:|---:|---:|---:|---:|---:|']
    names = {'fire':'原始 FIRE', 'prose':'普通文本段落', 'egab':'EGAB 段落卡片'}
    for arm in arms:
        s = summary['arms'][arm]
        table.append(f"| {names[arm]} | {s['correct']}/80 | {s['accuracy']:.4f} | {s['macro_f1']:.4f} | {s['true_f1']:.4f} | {s['false_f1']:.4f} | {s['search_requests']} | {s['tokens']:,} |")
    p, q = summary['paired']['fire'], summary['paired']['prose']
    status = '通过开发筛选，但尚未证明稳定提升' if summary['screen_passed'] else '未通过开发筛选，不扩量到 559 条测试集'
    ci = p['macro_f1_bootstrap_95_percentile']
    content = f'''# FIRE＋EGAB 网页段落：完整开发结果

本轮{status}。保留作者 FIRE 完整循环，新增每题最多两页的网页读取，以词项重合选取可追溯原文段落；普通文本和卡片组采用相同先验与证据字段策略，原始 FIRE 同期运行。80 道新开发题、240 条轨迹全部完成并通过记录审计。冻结设计见[设计稿](fire-passage-cards-design-20261015.md)。

{chr(10).join(table)}

EGAB 相对 FIRE 修复 {p['helped']} 题、损害 {p['harmed']} 题，Accuracy 差异 {p['accuracy_difference']*100:+.2f} 个百分点，Macro-F1 差异 {p['macro_f1_difference']*100:+.2f} 个百分点；精确 McNemar p={p['mcnemar_exact_p']:.6f}。Macro-F1 配对 bootstrap 95% percentile 区间为 [{ci[0]:.4f}, {ci[1]:.4f}]。相对普通文本修复 {q['helped']}、损害 {q['harmed']}，Macro-F1 差异 {q['macro_f1_difference']*100:+.2f} 个百分点。EGAB 模型 token 是 FIRE 的 {summary['egab_token_ratio']:.2f} 倍。

这是一次开发实验，不能把一次运行、多次候选筛选后的点估计当作确认性论文结论。样本保留原标签；同一来源可能包含多条相关声明，逐行 bootstrap 未调整这种相关性。当前网页的事实与历史标签可能存在时间范围差异，本轮未重标。

网页成本为 {summary['web_cache']['distinct_requests']} 个不同 URL 的请求、{summary['web_cache']['recorded_body_bytes']:,} 字节已保存正文，累计记录请求耗时 {summary['web_cache']['seconds']:.1f} 秒。重试为零，正文与失败共享缓存。普通文本组有 {summary['arms']['prose']['pages']['episodes_with_passages']}/80 题、EGAB 组有 {summary['arms']['egab']['pages']['episodes_with_passages']}/80 题获得可用段落；未获得段落的题也完整计入。

逐题后分析：EGAB 获得页面的题目中，相对 FIRE 修复 {effects['fire'].get('with_pages_helped',0)}、损害 {effects['fire'].get('with_pages_harmed',0)}；未获得页面的题目中修复 {effects['fire'].get('without_pages_helped',0)}、损害 {effects['fire'].get('without_pages_harmed',0)}。未获得页面时没有注入先验或卡片，因此其分歧不能归功于网页或卡片机制。分层是事后描述，不能估计页面的因果效果。

限制包括：实时搜索和首轮随机查询可能不同；词项选择可能提取导航、购物提示或其他不相关段落；来源原文不等于语义验证；本候选没有语义状态更新。即使优于 FIRE，新增网页证据与卡片结构仍需区分，普通文本是必要对照。

审计在 {audit['host']} CPU 作业 {audit['slurm_job_id']} 完成，核对冻结实现、作者提示与搜索解析、来源 URL、缓存正文、文本抽取、段落位置与选择、动作和模型成本。它不验证语义蕴含或标签真值。新模型调用 {audit['model_calls']} 次。

可复核材料：[协议](../artifacts/fire-passage-cards-20261015/manifest.json)、[完整统计](../artifacts/fire-passage-cards-20261015/summary.json)、[审计](../artifacts/fire-passage-cards-20261015/audit.json)、[全部分歧与页面原文](../artifacts/fire-passage-cards-20261015/analysis.json)。
'''
    (PROJECT/'docs/fire-passage-cards-results-20261015.md').write_text(content)
    print(json.dumps({'screen_passed':summary['screen_passed'], 'effects':effects,
                     'report':'docs/fire-passage-cards-results-20261015.md'}, ensure_ascii=False))


if __name__=='__main__':
    main()
