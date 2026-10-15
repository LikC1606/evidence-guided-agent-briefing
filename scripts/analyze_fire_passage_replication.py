#!/usr/bin/env python3
"""Report the completed frozen-candidate replication without API calls."""
from collections import Counter
import json
from pathlib import Path
import statistics

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT/'artifacts/fire-passage-replication-20261015'


def read(path):
    return json.loads(path.read_text())


def main():
    manifest, summary, audit = [read(ROOT/name) for name in ('manifest.json', 'summary.json', 'audit.json')]
    assert summary['all_valid'] and summary['completed']==240 and audit['records_valid']
    original = read(PROJECT/'artifacts/fire-passage-cards-20261015/summary.json')
    rows = {arm:{t['id']:read(ROOT/'runs'/arm/t['id']/'result.json') for t in manifest['tasks']} for arm in manifest['arms']}
    history = {}
    for arm in manifest['arms']:
        history[arm] = {}
        for task in manifest['tasks']:
            path = ROOT/'runs'/arm/task['id']/'public_searches.json'
            history[arm][task['id']] = read(path) if path.exists() else []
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
            same_inputs = es==cs and [
                {k:r[k] for k in ('id', 'title', 'url', 'quote')}
                for h in history['egab'][i] for r in h['records']]==[
                {k:r[k] for k in ('id', 'title', 'url', 'quote')}
                for h in history[control][i] for r in h['records']]
            counts['same_native_knowledge'] += same_knowledge
            counts['same_native_knowledge_'+effect] += same_knowledge
            counts['same_searches_and_page_inputs'] += same_inputs
            counts['same_searches_and_page_inputs_'+effect] += same_inputs
            if effect!='unchanged':
                changed.append({'control':control, 'id':i, 'claim':task['claim'],
                    'original_label':task['label'], 'effect_against_label':effect,
                    'predictions':{a:rows[a][i]['prediction'] for a in manifest['arms']},
                    'same_native_knowledge':same_knowledge, 'same_searches_and_page_inputs':same_inputs,
                    'search_history':{a:rows[a][i]['searches']['google_searches'] for a in manifest['arms']},
                    'page_records':{a:[r for h in history[a][i] for r in h['records']] for a in manifest['arms']}})
        for key in ('helped', 'harmed'):
            assert counts[key]==summary['paired'][control][key]
        effects[control] = dict(counts)
    for arm in manifest['arms']:
        assert sum(r['correct'] for r in rows[arm].values())==summary['arms'][arm]['correct']
    latency = {a:{'median_seconds':statistics.median(r['seconds'] for r in rows[a].values()),
                  'sum_seconds':sum(r['seconds'] for r in rows[a].values())} for a in manifest['arms']}
    analysis = {'kind':'Post-run descriptive analysis; no model, search or page requests',
        'labels':dict(Counter(t['label'] for t in manifest['tasks'])), 'effects':effects,
        'latency':latency, 'changed_cases':changed,
        'limits':['Page subsets are descriptive and post-treatment, not causal estimates',
            'Same source inputs do not remove model sampling noise',
            'Original labels have not been independently adjudicated',
            'The original and replication batches are judged separately; no pooled rescue']}
    (ROOT/'analysis.json').write_text(json.dumps(analysis, ensure_ascii=False, indent=2)+'\n')
    names = {'fire':'原始 FIRE', 'prose':'普通文本段落', 'egab':'EGAB 段落卡片'}
    table = ['| 方法 | 正确 | Accuracy | Macro-F1 | True F1 | False F1 | 搜索 | token |',
             '|---|---:|---:|---:|---:|---:|---:|---:|']
    detail = ['| 方法 | True precision | True recall | False precision | False recall |',
              '|---|---:|---:|---:|---:|']
    for a in manifest['arms']:
        s = summary['arms'][a]
        table.append(f"| {names[a]} | {s['correct']}/80 | {s['accuracy']:.4f} | {s['macro_f1']:.4f} | {s['true_f1']:.4f} | {s['false_f1']:.4f} | {s['search_requests']} | {s['tokens']:,} |")
        detail.append(f"| {names[a]} | {s['true_precision']:.4f} | {s['true_recall']:.4f} | {s['false_precision']:.4f} | {s['false_recall']:.4f} |")
    p, q = summary['paired']['fire'], summary['paired']['prose']
    ci = p['macro_f1_bootstrap_95_percentile']
    cache = summary['web_cache']
    status = '再次通过工程筛选，但不足以证明稳定提升' if summary['screen_passed'] else '未通过冻结复测，不扩大到 559 条测试集'
    result = f'''# 网页段落 EGAB：冻结复测结果

本轮{status}。上一批的代码、先验、取段规则和模型参数均未修改；在另一批 80 条开发声明上同期运行 FIRE、普通文本段落和 EGAB，240 条完整轨迹均通过记录审计。抽样排除的是前述五批 400 行，新行可能共享主题或原文，并非全新语料。详见[预先冻结的复测方案](fire-passage-replication-design-20261015.md)。

{chr(10).join(table)}

{chr(10).join(detail)}

EGAB 相对 FIRE 修复 {p['helped']}、损害 {p['harmed']}，准确率差异 {p['accuracy_difference']*100:+.2f} 个百分点、Macro-F1 差异 {p['macro_f1_difference']*100:+.2f} 个百分点，精确 McNemar p={p['mcnemar_exact_p']:.6f}。Macro-F1 配对 bootstrap 95% 区间为 [{ci[0]:.4f}, {ci[1]:.4f}]。相对普通文本修复 {q['helped']}、损害 {q['harmed']}，Macro-F1 差异 {q['macro_f1_difference']*100:+.2f} 个百分点。EGAB 模型 token 为 FIRE 的 {summary['egab_token_ratio']:.2f} 倍。

上一批的 EGAB−FIRE Macro-F1 是 {original['paired']['fire']['macro_f1_difference']*100:+.2f} 个百分点，净答对 {original['paired']['fire']['helped']-original['paired']['fire']['harmed']:+d} 题。本轮单独应用同一门槛，不用合并统计挽救失败，也不能将多次开发筛选后的一次正向估计当作论文确认性证据。逐行重采样未调整同源声明的相关性。

普通文本和 EGAB 分别有 {summary['arms']['prose']['pages']['episodes_with_passages']}/80、{summary['arms']['egab']['pages']['episodes_with_passages']}/80 题得到可用网页段落。EGAB 有页面的题相对 FIRE 修复 {effects['fire'].get('with_pages_helped',0)}、损害 {effects['fire'].get('with_pages_harmed',0)}；没有页面时修复 {effects['fire'].get('without_pages_helped',0)}、损害 {effects['fire'].get('without_pages_harmed',0)}。没有页面时不注入增强提示，这些差异不能归功于网页或卡片。此分层是事后描述。

复用旧缓存 {cache['inherited_url_entries']} 个 URL，新增 {cache['new_url_requests']} 次起始 URL 请求、保存 {cache['new_recorded_body_bytes']:,} 字节正文，新增请求累计耗时 {cache['new_request_seconds']:.1f} 秒，无网页重试。重定向可能产生额外 HTTP 请求。正文与失败按 URL 只读复用，费用中的旧快照不重复计为本轮下载；它也使这次复测不等于更新全部网页的测试。轨迹中位耗时：FIRE {latency['fire']['median_seconds']:.2f} 秒、普通文本 {latency['prose']['median_seconds']:.2f} 秒、EGAB {latency['egab']['median_seconds']:.2f} 秒，受共享缓存影响。

运行节点 {audit['host']}，CPU 作业 {audit['slurm_job_id']}，退出码 0。审计回放冻结代码、作者提示与循环接口、Serper 解析、URL 归属、正文和摘录字符位置、原生动作与最终响应，共 {audit['model_calls']} 次模型调用。它验证记录一致性，不验证来源真值、语义蕴含或原标签。原标签未改。

可复核材料：[协议](../artifacts/fire-passage-replication-20261015/manifest.json)、[完整指标](../artifacts/fire-passage-replication-20261015/summary.json)、[审计](../artifacts/fire-passage-replication-20261015/audit.json)、[全部变化和原文](../artifacts/fire-passage-replication-20261015/analysis.json)、[上一批结果](fire-passage-cards-results-20261015.md)。
'''
    (PROJECT/'docs/fire-passage-replication-results-20261015.md').write_text(result)
    print(json.dumps({'screen_passed':summary['screen_passed'], 'effects':effects,
                     'report':'docs/fire-passage-replication-results-20261015.md'}, ensure_ascii=False))


if __name__=='__main__':
    main()
