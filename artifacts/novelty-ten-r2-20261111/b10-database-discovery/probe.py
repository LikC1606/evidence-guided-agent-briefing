"""Read only exposed actions, receipts, delivered advice and retained schema.
No hidden evaluator/answer fields, live DB, model, or production execution.
Empty in-memory SQLite compilation validates name binding, not task accuracy.
"""
import collections,hashlib,json,pathlib,re,sqlite3,time
OUT=pathlib.Path(__file__).resolve().parent
ROOT=pathlib.Path('/home/lzh/workspace/outputs/research/egab-core-research-20261016/clbench-database-20261022')
FILES={
 'q03':ROOT/'questionwise-20261025/q03/attempt-14-32b-public-recovery/native-run/egab_experience--run-0--q-03.json',
 'q07':ROOT/'questionwise-20261025/q07/attempt-03-32b-category-target/native-run/egab_experience--run-0--q-07.json',
 'q27':ROOT/'pilot-v11-ordered-fixes-20261025/run/egab_experience--run-0--q-27.json',
 'q36':ROOT/'pilot-v11-ordered-fixes-20261025/run/egab_experience--run-0--q-36.json'}
started=time.perf_counter(); data={}; stats={}; provenance={}
for key,path in FILES.items():
 raw=path.read_bytes(); d=json.loads(raw)
 provenance[key]={'path':str(path),'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'stage':d.get('stage')}
 queries=[r for r in d['receipts'] if r['action']['action']=='QUERY']
 qtexts=[r['action']['content'] for r in queries]
 duplicate={q:n for q,n in collections.Counter(qtexts).items() if n>1}
 stats[key]={'query_count':len(queries),'public_error_receipts':sum('ERROR:' in str(r.get('observation','')) for r in queries),'timeouts':sum('timeout' in str(r.get('observation','')).lower() for r in queries),'exact_repeated_sql':duplicate,'consultations':len(d['consultations'])}
 if key=='q36':
  advice=[]
  for i,c in enumerate(d['consultations']):
   text=c.get('actor_advice','')
   try: parsed=json.loads(text.split('\n',1)[1])
   except Exception: parsed={}
   advice.append({'consultation_index':i,'after_receipt_count':c['receipt_count'],'message':parsed.get('message',text),'sources':parsed.get('sources',[])})
  schemas={}
  for f in d['experience_snapshot']['facts']:
   for ev in f.get('evidence',[]):
    s=ev.get('schema',{})
    if s.get('kind')=='table_schema' and s.get('table') in ('items_g1','fdbk_g1'): schemas[s['table']]=s
  data[key]={'prompt':d['prompt'],'query_receipts':[{'receipt_index_0based':d['receipts'].index(r),'evidence_id':r['evidence_id'],'action':r['action'],'observation':r.get('observation')} for r in queries],'delivered_advice':advice,'retained_public_schemas':schemas}
  con=sqlite3.connect(':memory:')
  for table,schema in schemas.items():
   columns=','.join('"'+c['name'].replace('"','""')+'" '+c['type'] for c in schema['columns'])
   con.execute('CREATE TABLE "'+table+'" ('+columns+')')
  binding=[]
  for receipt_index in [3,4,10,11]:
   sql=d['receipts'][receipt_index]['action']['content']
   plan=con.execute('EXPLAIN QUERY PLAN '+sql).fetchall()
   # Qualifying the inner target is the smallest diagnostic transformation.
   qualified=re.sub(r'SELECT item_id FROM items_g1','SELECT items_g1.item_id FROM items_g1',sql)
   try: con.execute('EXPLAIN QUERY PLAN '+qualified).fetchall(); err=None
   except sqlite3.OperationalError as e: err=str(e)
   binding.append({'receipt_index_0based':receipt_index,'original_sql':sql,'original_plan':plan,'correlated_subquery_reported':any('CORRELATED' in str(row) for row in plan),'qualified_inner_sql':qualified,'qualified_inner_compile_error':err})
  con.close()
  stats[key]['binding_probe']=binding
  stats[key]['schema_has_inner_item_id']='item_id' in [c['name'] for c in schemas['items_g1']['columns']]
  stats[key]['schema_has_outer_item_id']='item_id' in [c['name'] for c in schemas['fdbk_g1']['columns']]
  stats[key]['tautological_percentage_receipt_index_0based']=11
  stats[key]['tautology_scope']='WHERE rtg>=4.5 implies CASE WHEN rtg>=4.5 THEN 1 ELSE 0 END=1 for every retained row; nonempty result is 100%, irrespective of requested product average rating.'
  stats[key]['source_task_unit']='electronics products with recorded average customer rating and positive list price'
  stats[key]['executed_unit']='rows from fdbk_g1, using per-review rtg'
  stats[key]['avg_limit_advice_mismatch']={'receipt_index_0based':2,'consultation_index':1,'sql':'SELECT AVG(rtg) FROM fdbk_g1 LIMIT 10','advice_excerpt':'The average of the first 10 values is approximately 4.19.','sql_semantics':'LIMIT is applied to aggregate output, not to input rows.'}
summary={'scope':'Four selected exposed development records; selection is mechanism-driven, not a prevalence sample. Only q27/q36 share the ordered-fixes freeze; q03/q07 are different attempt-specific runs. No causal efficacy, hidden accuracy, or model comparison.','input_provenance':provenance,'statistics':stats,'sqlite_version':sqlite3.sqlite_version,'probe_scope':'Source-derived schema only, zero data rows, EXPLAIN QUERY PLAN compilation. No natural query result re-execution. Qualification change is a diagnostic counterfactual, not a proposed correct SQL.','elapsed_seconds':time.perf_counter()-started}
(OUT/'public-q36-extract.json').write_text(json.dumps(data,ensure_ascii=False,indent=2))
(OUT/'raw-result.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
print(json.dumps({'elapsed_seconds':summary['elapsed_seconds'],'sqlite_version':sqlite3.sqlite_version,'statistics':{k:{kk:vv for kk,vv in v.items() if kk not in ('binding_probe','exact_repeated_sql')} for k,v in stats.items()},'binding':[{k:v for k,v in b.items() if k in ('receipt_index_0based','correlated_subquery_reported','qualified_inner_compile_error')} for b in stats['q36']['binding_probe']]},ensure_ascii=False,indent=2))
