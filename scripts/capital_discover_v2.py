#!/usr/bin/env python3
"""Discover capital/support research leads using approved search and RSS sources.

Discovery is NOT mandate verification, route verification, or authority to approach.
No write access to the capital census and no personal contact harvesting.
"""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, os, re, sys, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

TYPES = ("INVESTOR", "GRANT", "DONOR", "SPONSOR", "ACCELERATOR", "PRIZE", "PATRONAGE")
QUERIES = {
 "INVESTOR": ["Africa seed venture capital enterprise AI infrastructure investor", "South Africa early stage deeptech B2B software venture fund"],
 "GRANT": ["South Africa technology innovation grant applications 2026", "Africa responsible artificial intelligence research funding call 2026"],
 "DONOR": ["Africa education technology foundation funding programme", "South Africa digital inclusion philanthropic foundation grant"],
 "SPONSOR": ["South Africa corporate innovation sponsorship startup programme", "Africa enterprise AI technology innovation strategic partnership programme"],
 "ACCELERATOR": ["South Africa AI technology accelerator applications 2026", "Africa deep tech venture builder cohort applications"],
 "PRIZE": ["Africa technology innovation awards startup competition 2026", "AI for good innovation challenge Africa 2026"],
 "PATRONAGE": ["open source AI infrastructure fiscal sponsorship programme", "open research technology philanthropic patron funding"],
}
USER_AGENT = "DIO-Capital-Sensorium/2.0 (public discovery; human verification required)"

def clean(s, n=600):
    return re.sub(r"\s+", " ", str(s or "")).strip()[:n]

def normalize_url(url):
    u=urllib.parse.urlsplit(clean(url, 3000))
    if u.scheme != "https" or not u.hostname or u.username or u.password:
        raise ValueError("only public https URLs accepted")
    if u.hostname in ("localhost",) or u.hostname.endswith((".local", ".internal")):
        raise ValueError("private hostname")
    # This URL is stored, NEVER fetched. Remove tracking query parameters.
    qs=urllib.parse.parse_qsl(u.query,keep_blank_values=True)
    qs=[(k,v) for k,v in qs if not k.lower().startswith("utm_") and k.lower() not in ("fbclid","gclid")]
    return urllib.parse.urlunsplit(("https",u.netloc.lower(),u.path or "/",urllib.parse.urlencode(qs),""))

def get_bytes(url,headers=None,limit=600_000,timeout=12):
    request=urllib.request.Request(url,headers={"User-Agent":USER_AGENT,**(headers or {})})
    with urllib.request.urlopen(request,timeout=timeout) as response:
        data=response.read(limit+1)
        if len(data)>limit:raise ValueError("provider response too large")
        return data

def brave(query,limit,api_key):
    url="https://api.search.brave.com/res/v1/web/search?"+urllib.parse.urlencode({"q":query,"count":min(limit,20),"safesearch":"moderate"})
    payload=json.loads(get_bytes(url,headers={"X-Subscription-Token":api_key,"Accept":"application/json"}))
    for r in payload.get("web",{}).get("results",[])[:limit]:
        yield {"title":clean(r.get("title"),250),"url":r.get("url",""),"summary":clean(r.get("description")),"published_at":r.get("age"),"provider":"BRAVE_WEB_SEARCH","source_type":"SEARCH_SNIPPET"}

def news_rss(query,limit):
    # General public search feed, *not* evidence that funder owns the story.
    url="https://news.google.com/rss/search?"+urllib.parse.urlencode({"q":query,"hl":"en-ZA","gl":"ZA","ceid":"ZA:en"})
    root=ET.fromstring(get_bytes(url,limit=700_000))
    for item in root.findall("./channel/item")[:limit]:
        yield {"title":clean(item.findtext("title"),250),"url":item.findtext("link",default=""),"summary":clean(item.findtext("description")),"published_at":item.findtext("pubDate"),"provider":"GOOGLE_NEWS_RSS","source_type":"THIRD_PARTY_NEWS"}

def discover(provider,types,limit,queries=None,api_key=None,fetcher=None):
    fetcher=fetcher or (brave if provider=="brave" else news_rss)
    seen={}; failures=[]; total=0
    for category in types:
        for query in (queries or QUERIES).get(category,[]):
            try:
                result=fetcher(query,limit,api_key) if provider=="brave" else fetcher(query,limit)
                for r in result:
                    try:url=normalize_url(r["url"])
                    except (ValueError,KeyError):continue
                    total+=1
                    key=(category,url)
                    if key in seen:
                        seen[key]["matched_queries"].append(query)
                        continue
                    seen[key]={
                        "lead_id":"LEAD-"+hashlib.sha256((category+"\n"+url).encode()).hexdigest()[:18].upper(),
                        "opportunity_type_candidate":category,
                        "title":r["title"],"discovered_url":url,"snippet_unverified":r["summary"],
                        "snippet_date_unverified":r.get("published_at"),"provider":r["provider"],
                        "source_type":r["source_type"],"matched_queries":[query],
                        "classification":"SEARCH_LEAD_ONLY","mandate_verified":False,
                        "eligibility_state":"UNVERIFIED","route_state":"NEEDS_REVIEW",
                        "approved_for_ingestion":False,"outreach_authorized":False,
                        "research_next":"Find official organisation/programme page; save source snapshot; attribute mandate, date, requirements and application route",
                    }
            except Exception as e:
                failures.append({"type":category,"query":query,"error":f"{type(e).__name__}: {str(e)[:250]}"})
    return list(seen.values()), failures, total

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--provider",choices=("brave","news-rss"),default="news-rss")
    p.add_argument("--types",default="ALL",help="comma separated: "+", ".join(TYPES)+" or ALL")
    p.add_argument("--per-query",type=int,default=8)
    p.add_argument("--out",type=Path,default=Path("state/market_capital/discovery/CAPITAL_DISCOVERY_REVIEW_V2.json"))
    p.add_argument("--queries",type=Path,help="optional JSON object mapping categories to query arrays")
    args=p.parse_args(argv)
    kinds=list(TYPES) if args.types.upper()=="ALL" else [t.strip().upper() for t in args.types.split(",")]
    if not kinds or len(set(kinds))!=len(kinds) or any(t not in TYPES for t in kinds):p.error("invalid --types")
    if args.per_query<1 or args.per_query>20:p.error("--per-query must be 1..20")
    key=os.environ.get("BRAVE_SEARCH_API_KEY","").strip()
    if args.provider=="brave" and not key:p.error("BRAVE_SEARCH_API_KEY is required for Brave search")
    queries=QUERIES
    if args.queries:
        queries=json.loads(args.queries.read_text())
        if not isinstance(queries,dict) or any(k not in TYPES or not isinstance(v,list) or len(v)>6 or any(not isinstance(q,str) or len(q)>180 for q in v) for k,v in queries.items()):p.error("bad queries file")
    leads,failures,total=discover(args.provider,kinds,args.per_query,queries,key)
    timestamp=dt.datetime.now(dt.timezone.utc).isoformat()
    report={"schema":"dio.capital_sensorium.discovery_review.v2","retrieved_at":timestamp,
            "search_provider":args.provider,"types_requested":kinds,"raw_result_count":total,
            "unique_type_url_leads":len(leads),"provider_errors":failures,"leads":leads,
            "source_truth":"UNVERIFIED_SEARCH_LEADS","census_mutated":False,
            "send_authority":False,"submit_authority":False,"external_effects":"READ_ONLY_PUBLIC_SEARCH"}
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print("DISCOVERY PROVIDER:",args.provider)
    for kind in kinds:
        print(f"{kind:12} {sum(x['opportunity_type_candidate']==kind for x in leads)} leads")
    print("RAW RESULTS:",total,"DEDUPLICATED:",len(leads),"ERRORS:",len(failures))
    for err in failures[:8]:print("PROVIDER ERROR:",err['type'],err['error'],file=sys.stderr)
    print("REVIEW QUEUE:",args.out)
    print("CENSUS: UNCHANGED | MANDATES: UNVERIFIED | ROUTES: NEEDS_REVIEW")
    if failures and not leads:return 2
    return 0
if __name__=="__main__":raise SystemExit(main())
