"""Nuanced documentation reads, with per-claim freshness and evidence binding.

Reviewed web notes are not raw publisher bytes. No organ is impersonated and
documentation cannot create runtime equivalence, superiority or release rights.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone, timedelta
import hashlib
import html
from html.parser import HTMLParser
import json
import re
from pathlib import Path
import urllib.request
import urllib.parse
from .native_bridge import canonical_digest

HOSTS={'docs.nvidia.com','interposed.ai','docs.edera.dev','paperpal.com',
       'blog.khanacademy.org','support.carnegielearning.com','scite.ai','aclanthology.org'}
LIMIT=2*1024*1024

def public_url(url):
    p=urllib.parse.urlsplit(url)
    if p.scheme!='https' or p.hostname not in HOSTS or p.port not in (None,443) or p.username or p.password or p.fragment:
        raise ValueError('OFFICIAL_PUBLIC_HTTPS_REQUIRED')
    return url

def timestamp(value):
    t=datetime.fromisoformat(value.replace('Z','+00:00'))
    if t.tzinfo is None or t.utcoffset() is None:raise ValueError('TIMEZONE_REQUIRED')
    return t.astimezone(timezone.utc)

def binding(c):
    return canonical_digest({k:c[k] for k in ('id','url','representation','content_sha256')})

def capture(sid,url,content,observed_at,*,representation='REVIEWED_WEB_NOTES',error=None,**metadata):
    public_url(url);timestamp(observed_at)
    if representation not in {'REVIEWED_WEB_NOTES','HTTP_BODY'}:raise ValueError('REPRESENTATION_INVALID')
    if not isinstance(content,str) or len(content.encode())>LIMIT or (not content.strip() and not error):raise ValueError('CONTENT_INVALID')
    c={'id':sid,'url':url,'content':content,'observed_at':observed_at,'representation':representation,
       'error':error,'content_sha256':'sha256:'+hashlib.sha256(content.encode()).hexdigest(),
       'metadata':metadata,'publisher_identity_authenticated':False,'origin_cache_freshness_verified':False}
    c['binding']=binding(c)
    return c

def index(rows):
    result={}
    for r in rows:
        if not isinstance(r.get('id'),str) or not r['id'].strip() or r['id'] in result:raise ValueError('MISSING_OR_DUPLICATE_ID')
        result[r['id']]=r
    return result

class _DocumentText(HTMLParser):
    """Deterministic static HTML extraction, not a browser visibility assertion."""
    def __init__(self,url):
        super().__init__(convert_charrefs=True);self.url=url;self.parts=[];self.skip=[]
    def handle_starttag(self,tag,attrs):
        if tag in {'script','style','noscript','template'}:
            self.skip.append(tag);return
        if self.skip:return
        if tag in {'table','tr','td','th','caption','h1','h2','h3','h4','h5','h6'}:self.parts.append('['+tag+']')
        if tag=='a':
            href=dict(attrs).get('href')
            if href:self.parts.append('[LINK:'+urllib.parse.urljoin(self.url,href)+']')
    def handle_endtag(self,tag):
        if self.skip:
            if self.skip[-1]==tag:self.skip.pop()
            return
        if tag in {'table','tr','td','th','caption','h1','h2','h3','h4','h5','h6'}:self.parts.append('[/'+tag+']')
    def handle_data(self,value):
        if not self.skip:self.parts.append(value)

def text_unit(c,*,start=None,end=None):
    """Pin reviewed text, link destinations and table structure within exact scope.

    No fuzzy match, number stripping, generic counter removal or semantic verdict.
    Section markers must each occur exactly once in extracted document text.
    """
    if c['representation']!='HTTP_BODY' or c.get('error'):raise ValueError('HTTP_BODY_REQUIRED')
    parser=_DocumentText(c['url']);parser.feed(c['content']);parser.close()
    text=re.sub(r'\s+',' ',' '.join(parser.parts)).strip()
    left=0;right=len(text)
    if start:
        if text.count(start)!=1:raise ValueError('SECTION_START_AMBIGUOUS_OR_MISSING')
        left=text.index(start)
    if end:
        if text.count(end)!=1:raise ValueError('SECTION_END_AMBIGUOUS_OR_MISSING')
        right=text.index(end)
    if right<=left:raise ValueError('SECTION_RANGE_INVALID')
    unit=text[left:right].strip()
    if not unit:raise ValueError('EMPTY_TEXT_UNIT')
    return {'extractor':'dio.html_text_links_tables.v1','start':start,'end':end,
            'sha256':canonical_digest({'url':c['url'],'representation':'HTTP_BODY','text':unit})}

def compare(profile,captures,register,*,now=None,max_age_days=7):
    now=timestamp((now or datetime.now(timezone.utc)).isoformat())
    if not 0<max_age_days<=30:raise ValueError('INVALID_FRESHNESS_WINDOW')
    if profile.get('schema')!='dio.aemulus.live_profile.v1':raise ValueError('PROFILE_SCHEMA')
    if profile['dio_sha256']!=canonical_digest(register):raise ValueError('DIO_REGISTER_CHANGED')
    records=index(register['records']);props=index(profile['properties']);sources=index(profile['sources'])
    seen=index(captures);claims=index(profile['claims']);rivals=profile['rivals']
    if not rivals or len(rivals)!=len(set(rivals)):raise ValueError('RIVALS_INVALID')
    scope=profile.get('comparison_scope')
    if scope is not None:
        if set(scope)!=set(props) or any(not isinstance(v,list) or not v or len(v)!=len(set(v)) or set(v)-set(rivals) for v in scope.values()):
            raise ValueError('COMPARISON_SCOPE_INVALID')
    if set(seen)-set(sources):raise ValueError('UNREQUESTED_CAPTURE')
    for p in props.values():
        if not p.get('experiment') or any(i not in records for i in p['dio_record_ids']):raise ValueError('DIO_REFERENCE_OR_EXPERIMENT_MISSING')
    states={}
    for sid,s in sources.items():
        public_url(s['url']);c=seen.get(sid)
        if c is None:states[sid]='SOURCE_UNAVAILABLE';continue
        if c['url']!=s['url'] or c['representation'] not in {'REVIEWED_WEB_NOTES','HTTP_BODY'}:raise ValueError('SOURCE_IDENTITY_MISMATCH')
        if 'sha256:'+hashlib.sha256(c['content'].encode()).hexdigest()!=c['content_sha256'] or binding(c)!=c['binding']:raise ValueError('CAPTURE_DIGEST_MISMATCH')
        if len(c['content'].encode())>LIMIT:raise ValueError('CONTENT_LIMIT')
        age=now-timestamp(c['observed_at'])
        if age<timedelta(minutes=-5):raise ValueError('FUTURE_OBSERVATION')
        if not c['content'].strip() and not c.get('error'):raise ValueError('EMPTY_CAPTURE')
        states[sid]='SOURCE_UNAVAILABLE' if c.get('error') else 'SOURCE_STALE' if age>timedelta(days=max_age_days) else 'FRESH_OBSERVATION'
    evaluated=[]
    for cid,c in sorted(claims.items()):
        if (c['rival'] not in rivals or c['property'] not in props or c['stance'] not in {'SUPPORTS','QUALIFIES','CONTRADICTS'}
            or any(not c.get(k) for k in ('statement','mechanism','conditions','limits','bindings'))):raise ValueError('CLAIM_SCOPE_MISSING')
        if scope is not None and c['rival'] not in scope[c['property']]:raise ValueError('SCOPE_CANNOT_HIDE_REVIEWED_CLAIM')
        holds=[];basis={}
        for sid,digest in c['bindings'].items():
            if sid not in sources:raise ValueError('UNKNOWN_CLAIM_SOURCE')
            if states[sid]!='FRESH_OBSERVATION':holds.append(states[sid])
            elif seen[sid]['binding']==digest:basis[sid]='RAW_BODY'
            else:
                pin=c.get('text_bindings',{}).get(sid)
                if not pin:holds.append('SOURCE_CHANGED_REVIEW_REQUIRED');continue
                if pin.get('extractor')!='dio.html_text_links_tables.v1':holds.append('SOURCE_SCOPE_UNRESOLVED');continue
                try:current=text_unit(seen[sid],start=pin.get('start'),end=pin.get('end'))
                except ValueError:holds.append('SOURCE_SCOPE_UNRESOLVED');continue
                if current!=pin:holds.append('SOURCE_CHANGED_REVIEW_REQUIRED')
                else:basis[sid]='REVIEWED_TEXT_UNIT'
        evaluated.append({**c,'state':sorted(set(holds))[0] if holds else 'REVIEWED_DOCUMENTATION_ONLY','hold_reasons':sorted(set(holds)),
                          'binding_basis':basis})
    matrix=[]
    for pid,p in sorted(props.items()):
        for rival in rivals:
            rows=[c for c in evaluated if c['rival']==rival and c['property']==pid]
            selected=scope is None or rival in scope[pid]
            matrix.append({'property':pid,'rival':rival,'claim_ids':[c['id'] for c in rows],
                'selected_comparison':selected,'research_gap':selected and not rows,
                'state':'OUTSIDE_SELECTED_COMPARISON_SCOPE' if not selected else 'DOCUMENTED_SCOPE_REQUIRES_MATCHED_TEST' if rows and all(c['state']=='REVIEWED_DOCUMENTATION_ONLY' for c in rows) else 'REVIEW_HELD' if rows else 'NOT_ESTABLISHED_IN_REVIEWED_SOURCES',
                'dio_records':[records[i] for i in p['dio_record_ids']], 'dio_scope':p.get('dio_scope','Historical census; not re-executed'),
                'experiment':p['experiment']})
    r={'schema':'dio.aemulus.live_read.v1','observed_at':now.isoformat(),'source_states':states,
       'profile_sha256':canonical_digest(profile),'dio_sha256':canonical_digest(register),
       'captures':[{k:v for k,v in c.items() if k!='content'} for c in sorted(captures,key=lambda c:c['id'])],
       'claims':evaluated,'matrix':matrix,'advantage_verified':False,'runtime_equivalence_verified':False,
       'verdict':'INSUFFICIENT_MATCHED_EXECUTION_PROOF','external_release':'REFUSE','authority_created':False,
       'organ_dispatch_executed':False,'model_calls':0,
       'limitations':['Publisher documentation is not an independent benchmark.','DIO pointers refer to supplied historical census evidence, not fresh host verification.',
          'Missing reviewed features mean unknown, never absence.','Hashes bind supplied representations, not independent truth.','Web observation time does not guarantee an uncached publisher origin.']}
    r['sha256']=canonical_digest(r)
    return r

class Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        public_url(newurl)
        if urllib.parse.urlsplit(newurl).hostname!=urllib.parse.urlsplit(req.full_url).hostname:raise ValueError('CROSS_HOST_REDIRECT')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def fetch(source,*,timeout=20):
    """Public HTTPS only, default TLS checks, bounded UTF-8 response; no saved auth."""
    url=public_url(source['url']);now=datetime.now(timezone.utc).isoformat()
    try:
        request=urllib.request.Request(url,headers={'User-Agent':'DIO-Aemulus/1.0','Accept':'text/html,text/plain','Accept-Encoding':'identity'})
        with urllib.request.build_opener(Redirects()).open(request,timeout=timeout) as response:
            public_url(response.url)
            if response.status!=200 or response.headers.get_content_type() not in {'text/html','text/plain'}:raise ValueError('HTTP_TYPE_OR_STATUS')
            body=response.read(LIMIT+1)
            if len(body)>LIMIT:raise ValueError('BODY_LIMIT')
            content=body.decode('utf-8')
        return capture(source['id'],url,content,now,representation='HTTP_BODY')
    except (OSError,ValueError) as exc:
        return capture(source['id'],url,'',now,representation='HTTP_BODY',error=type(exc).__name__+': '+str(exc)[:200])

def report_html(r):
    e=lambda v:html.escape(str(v),quote=True)
    claims={c['id']:c for c in r['claims']};rows=[]
    for cell in r['matrix']:
        notes=[]
        for cid in cell['claim_ids']:
            c=claims[cid]
            notes.append('<p><b>'+e(c['statement'])+'</b><br>'+e(c['stance'])+' · '+e(c['mechanism'])+'<br>Conditions: '+e('; '.join(c['conditions']))+'<br>Limits: '+e('; '.join(c['limits']))+'<br>'+e(c['state'])+'<br>Bindings: '+e('; '.join(k+': '+v for k,v in c.get('binding_basis',{}).items()))+'</p>')
        dio='<br>'.join(e(x['id']+' · '+x['organ']+' · '+x.get('capability','')) for x in cell['dio_records'])
        rows.append('<tr data-selected="'+str(cell['selected_comparison']).lower()+'"'+(' hidden' if not cell['selected_comparison'] else '')+'><td>'+e(cell['rival'])+'<br><b>'+e(cell['property'])+'</b></td><td>'+(''.join(notes) or e(cell['state']))+'</td><td>'+dio+'<p>'+e(cell['dio_scope'])+'</p></td><td>'+e(cell['experiment'])+'</td></tr>')
    links=''.join('<li><a href="'+e(c['url'])+'">'+e(c['id'])+'</a> · '+e(c['representation'])+' · '+e(c['observed_at'])+(' · '+e(c['error']) if c.get('error') else '')+'</li>' for c in r['captures'])
    return '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Aemulus · live rival read</title><style>body{font:16px/1.5 system-ui;background:#111f2e;color:#edf3f8;margin:0;padding:28px}main{max-width:1560px;margin:auto}h1{font-size:38px}a{color:#91d5ff}table{width:100%;border-collapse:collapse;background:#1b2c40}td,th{border:1px solid #4a6078;padding:14px;text-align:left;vertical-align:top}th{background:#29445e}td:first-child{width:15%}td:nth-child(2){width:37%}.notice{padding:20px;background:#353d44;border-left:5px solid #edbd72;margin:24px 0}input{padding:12px;width:90%;margin:12px 0}p{margin:8px 0 16px}@media(max-width:800px){body{padding:10px}td,th{padding:7px;font-size:13px}}</style><main><small>AEMULUS / EVIDENCE BEFORE ADVANTAGE</small><h1>Live rival read — conditions included</h1><p>'''+e(r['observed_at'])+'''</p><div class="notice">Documentation read, not a matched execution benchmark. DIO's source receipts and rivals' documentation have different evidence scope. Hardware approval, VM isolation and measured execution are distinct properties. Unknown never means absent.</div><label for="filter">Search rival, organ, condition or mechanism</label><input id="filter" type="search" placeholder="Try ARDA, PIN, ipsative, network…"><p><label><input id="showall" type="checkbox" style="width:auto"> Show comparisons outside the selected scope</label></p><table><thead><tr><th>Rival / property</th><th>What the reviewed evidence supports</th><th>DIO evidence and boundary</th><th>Next matched experiment</th></tr></thead><tbody>'''+''.join(rows)+'''</tbody></table><h2>Sources</h2><ul>'''+links+'''</ul><p>Release: REFUSE · Model calls: 0 · Native organ dispatch: false. The stored notes are reviewer paraphrases; their hashes are not hashes of complete publisher pages.</p></main><script>function filter(){let q=document.querySelector('#filter').value.toLowerCase(),all=document.querySelector('#showall').checked;document.querySelectorAll('tbody tr').forEach(r=>r.hidden=(!all&&r.dataset.selected==='false')||!r.textContent.toLowerCase().includes(q))}document.querySelector('#filter').addEventListener('input',filter);document.querySelector('#showall').addEventListener('change',filter)</script></html>'''

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--profile',type=Path,required=True);p.add_argument('--dio-register',type=Path,required=True)
    g=p.add_mutually_exclusive_group(required=True);g.add_argument('--captures',type=Path);g.add_argument('--refresh',action='store_true')
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    profile=json.loads(a.profile.read_text());reg=json.loads(a.dio_register.read_text())
    captures=[fetch(s) for s in profile['sources']] if a.refresh else json.loads(a.captures.read_text())
    r=compare(profile,captures,reg);out=a.output/r['sha256'].split(':')[1][:20];out.mkdir(parents=True,exist_ok=True)
    (out/'READ.json').write_text(json.dumps(r,indent=2,ensure_ascii=False)+'\n');(out/'REPORT.html').write_text(report_html(r))
    private=out/'PRIVATE_CAPTURES.json';private.touch(mode=0o600,exist_ok=True);private.chmod(0o600);private.write_text(json.dumps(captures,indent=2,ensure_ascii=False))
    print(json.dumps({'report':str(out/'REPORT.html'),'verdict':r['verdict'],'source_states':r['source_states']},indent=2))
    return 0

if __name__=='__main__':raise SystemExit(main())
