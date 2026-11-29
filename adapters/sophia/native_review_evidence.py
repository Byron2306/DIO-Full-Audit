"""Connect existing canonical Writing Desk checks to native review preparation.
Internal consistency and engineering diagnostics never authorize scholarly release.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import re
import tempfile
import types

SOURCE_PINS = {'sophia_academic_claim_tools': 'f9e3ba468a1b8c4b49b9b73f395eb316c8d238a9573a0ae6ec5d822ebfd42bf7', 'advanced_evidence_engine': '423ce95c4f7cd9e7fd22ff4616c03e322c2e63f2088e01232277d90a143d9965', 'sophia_project_store': '7bbe867b1c92d4a0372f5cb4b06643f004f515465673c0dcb7748dc5d54bf834'}

def _load(name, services):
    path=Path(services)/(name+'.py'); data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=SOURCE_PINS[name]:
        raise ValueError('Sophia native evidence source hash mismatch: '+name)
    module=types.ModuleType('_dio_native_'+name);module.__file__=str(path.resolve())
    exec(compile(data,str(path),'exec'),module.__dict__)
    return module

def prepare(text, document_name, services, claims):
    tools=_load('sophia_academic_claim_tools',services)
    engine=_load('advanced_evidence_engine',services)
    project=_load('sophia_project_store',services)
    # Bind the exact reviewed helpers even if another backend package is loaded.
    project.classify_claim_type=tools.classify_claim_type
    project.source_quality_rubric=tools.source_quality_rubric
    project.verify_table_claim=tools.verify_table_claim
    source_hash=hashlib.sha256(text.encode()).hexdigest()
    tables=engine.extract_structured_tables([{'name':document_name,'text':text}])
    checks=[]; numeric=[]
    for paragraph in re.split(r'\n\s*\n',text):
        for pair in re.finditer(r'\bfrom\s+(\d+(?:\.\d+)?)\s*%[^.!?\n]{0,120}?\bto\s+(\d+(?:\.\d+)?)\s*%',paragraph,re.I):
            start,end=pair.groups()
            # Scope is deliberately narrow: one table, two ordered rows, one
            # percent-valued measure. Never let native global cell matching
            # combine unrelated tables, columns, or reversed rows.
            tab=tables.get('tables') or []
            if len(tab)!=1:
                checks.append({'source_quote':paragraph,'status':'AMBIGUOUS_TABLE_SCOPE'});continue
            rows=tab[0].get('rows') or []
            cols=[]
            if len(rows)==2:
                for col in rows[0]:
                    vals=[re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*%\s*',str(row.get(col,''))) for row in rows]
                    if all(vals) and [float(v.group(1)) for v in vals]==[float(start),float(end)]:cols.append(col)
            if len(cols)!=1:
                checks.append({'source_quote':paragraph,'status':'UNRESOLVED_MEASURE_OR_ROW_SCOPE'});continue
            normalized=f'from {start} to {end}'
            declared=re.search(r'(\d+(?:\.\d+)?)\s*%\s+relative\s+(increase|decrease)',paragraph,re.I)
            if declared: normalized+=f'; {declared.group(1)} percent {declared.group(2).lower()}'
            scoped={'tables':[{**tab[0],'rows':[{cols[0]:row[cols[0]]} for row in rows]}]}
            result=tools.verify_table_claim(normalized,scoped)
            direction_conflict=bool(declared and ((float(end)-float(start)>0 and declared.group(2).lower()=='decrease') or (float(end)-float(start)<0 and declared.group(2).lower()=='increase')))
            checks.append({'source_quote':paragraph,'normalized_check':normalized,
                'normalization':'Percent symbols and relative-change wording normalized for existing verifier; original quotation retained.',
                'measure':cols[0],'row_scope':'single_table_two_ordered_rows',
                'native_result':result,'direction_conflict':direction_conflict,
                'authority':'MANUSCRIPT_INTERNAL_CONSISTENCY_ONLY'})
            for calc in result.get('calculation_checks') or []:
                if calc.get('type')=='from_to_values' and calc.get('supported'):
                    for key in ('observed_delta','observed_percent_change'):
                        if isinstance(calc.get(key),(int,float)):
                            numeric.append({'measure':cols[0],'calculation':key,'value':calc[key],
                              'source_text_sha256':source_hash,'source_quote':pair.group(0),
                              'formula':'end - start' if key=='observed_delta' else '(end - start) / start * 100',
                              'start':float(start),'end':float(end)})
    with tempfile.TemporaryDirectory(prefix='dio-sophia-native-evidence-') as tmp:
        store=project.SophiaProjectStore(Path(tmp)); pid='review-'+source_hash[:20]
        store.upsert_project(project_id=pid,document_name=document_name,document_hash=source_hash)
        version=store.add_draft_version(project_id=pid,draft_text=text,source='native_review_manuscript')
        store.append_source_records(project_id=pid,sources=[{'name':document_name,'text':text,
          'category':'MANUSCRIPT_INTERNAL_CONSISTENCY_NOT_EXTERNAL_SUPPORT'}])
        records=[{'record_id':f'C{i}','claim':row['claim'],'claim_type':row.get('claim_type'),
          'status':'unverified','support_label':'unmapped','source_name':'Unassigned',
          'limitation':'The manuscript reports this claim; independent support is not established.'}
          for i,row in enumerate(claims,1)]
        store.append_claim_records(project_id=pid,draft_version_id=version['version_id'],records=records)
        integrity=store.export_integrity_record(project_id=pid,include_excerpts=True)
        dashboard=store.export_reviewer_dashboard(project_id=pid,include_answer_key=False)
    audit={'schema':'dio.sophia.native_review_evidence.v1','source_text_sha256':source_hash,
      'native_source_pins':SOURCE_PINS,'tables':tables,'quantitative_checks':checks,
      'derived_calculations':numeric,'native_speculum_entries':len(integrity.get('speculum_ledger') or []),
      'independent_scientific_verification':False,'constitutional_release_authorized':False,
      'limits':['Internal table arithmetic does not verify causal effects, individual learning, transfer, or primary data.',
        'Speculum and authorship scores are engineering diagnostics, not independent quality acceptance.',
        'Separate C9 enrichment and C10 longitudinal aggregation have not been recovered.',
        'Native project-store source excerpts are limited to its existing twenty-thousand-character storage cap.']}
    outputs={'NATIVE_EVIDENCE_AUDIT.json':audit,'SOPHIA_INTEGRITY_RECORD.json':integrity,
      'SOPHIA_INTEGRITY_RECORD.md':integrity['markdown'],
      'AUTHORSHIP_PRESERVATION_INDEX.json':integrity.get('authorship_preservation_index') or {},
      'SUPERVISOR_SPECULUM.html':dashboard['html']}
    tokens=[]
    for row in numeric:
        variants={str(row['value']),format(row['value'],'.12g')}
        tokens.extend(sorted(variants))
        if row['calculation']=='observed_percent_change': tokens.extend(value+'%' for value in sorted(variants))
    return audit,outputs,' '.join(tokens)
