#!/usr/bin/env python3
"""Bounded, opt-in reconnaissance of operator-supplied public HTTPS source pages.

Extracts only page metadata and hashes, not funding eligibility or investor intent.
Never writes to the CapitalCensus database.
"""
from __future__ import annotations
import argparse
import hashlib
from html.parser import HTMLParser
import ipaddress
import json
import socket
import ssl
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

MAX_BYTES = 750_000


def public_url(url: str) -> str:
    u = urlparse(url)
    if u.scheme != 'https' or not u.hostname or u.username or u.password:
        raise ValueError('Only plain public HTTPS URLs allowed')
    if u.port not in (None, 443):
        raise ValueError('Only HTTPS port 443 allowed')
    hostname = u.hostname.lower()
    if hostname in ('localhost',) or hostname.endswith(('.local', '.internal')):
        raise ValueError('Private hostname disallowed')
    for entry in socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(entry[4][0])
        if not ip.is_global:
            raise ValueError('Non-public IP address disallowed')
    return url


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Metadata(HTMLParser):
    def __init__(self):
        super().__init__(); self.title=''; self.description=''; self.in_title=False
    def handle_starttag(self, tag, attrs):
        args=dict(attrs)
        if tag.lower()=='title': self.in_title=True
        if tag.lower()=='meta' and args.get('name','').lower()=='description':
            self.description=args.get('content','')[:500]
    def handle_endtag(self, tag):
        if tag.lower()=='title':self.in_title=False
    def handle_data(self,data):
        if self.in_title:self.title+=data


def fetch(url: str, timeout=12):
    public_url(url)
    opener=urllib.request.build_opener(SafeRedirect())
    req=urllib.request.Request(url,headers={'User-Agent':'DIO-CapitalSensoriumResearch/1.0 (+manual review; no contact)'})
    with opener.open(req, timeout=timeout) as response:
        final=public_url(response.geturl())
        data=response.read(MAX_BYTES+1)
        if len(data)>MAX_BYTES:raise ValueError('Page exceeds byte cap')
        if 'text/html' not in response.headers.get('Content-Type','').lower():
            raise ValueError('Only HTML pages supported')
        charset=response.headers.get_content_charset() or 'utf-8'
    meta=Metadata();meta.feed(data.decode(charset,errors='replace'))
    return {'url_final':final,'http_status':200,'title':meta.title.strip()[:250], 'meta_description':meta.description,
            'content_sha256':hashlib.sha256(data).hexdigest(),'content_bytes':len(data)}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--sources',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args()
    manifest=json.loads(args.sources.read_text(encoding='utf-8'))
    if manifest.get('schema')!='dio.capital.sensorium_recon_sources.v1':raise SystemExit('Invalid sources schema')
    sources=manifest.get('sources') or []
    if not isinstance(sources,list) or len(sources)>30:raise SystemExit('Up to 30 source URLs per run')
    output=[]
    for source in sources:
        item={'organisation':source.get('organisation'),'opportunity_type':source.get('opportunity_type'),
              'source_url':source.get('url'),'retrieved_at':datetime.now(timezone.utc).isoformat(),
              'source_published_at': None, 'route_state':'NEEDS_REVIEW',
              'eligibility_state':'UNVERIFIED','approved_for_ingestion':False}
        try:
            item.update(fetch(str(source.get('url') or '')))
            item['fetch_state']='HTTP_FETCHED_METADATA_ONLY'
        except Exception as exc:
            item['fetch_state']='ERROR';item['error']=type(exc).__name__+': '+str(exc)[:400]
        output.append(item)
        print(item['organisation'],item['fetch_state'],item.get('title',''))
    result={'schema':'dio.capital.sensorium_review_queue.v1','records':output,
            'external_actions':'READ_ONLY_PUBLIC_HTTP', 'source_claims_verified':False,
            'no_contact_no_submission':True}
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print('REVIEW QUEUE:',args.out)

if __name__=='__main__':main()
