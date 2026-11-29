#!/usr/bin/env python3
"""Canary Market Command server, inheriting the production HTTP handler.

GET only. No existing routes replaced. Original service remains unchanged.
"""
from __future__ import annotations
import argparse
import json
from http.server import ThreadingHTTPServer
from pathlib import Path
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.serve_market_command_ms10 import MS10MarketCommandHandler  # noqa: E402
from market_command.commercial_opportunity_read import load_projection, client_projection  # noqa: E402
from dio_secrets import load_secret_env  # noqa: E402

class CommercialReviewHandler(MS10MarketCommandHandler):
    server_version = 'DIOMarketCommercialReview/1.0'

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == '/api/market/commercial-opportunities':
            try:
                value = client_projection(load_projection(self.server.projection_path))
            except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
                self._json_error(503, 'RESEARCH_PROJECTION_UNAVAILABLE_OR_INVALID')
                return
            self.send_json(value)
            return
        if path == '/dashboard/commercial-opportunities.html':
            try:
                # Additive static page under the existing dashboard namespace.
                page = ROOT / 'dashboard' / 'commercial-opportunities.html'
                if page.is_symlink() or not page.is_file():
                    raise OSError('page missing')
                body = page.read_bytes()
            except OSError:
                self._json_error(503, 'REVIEW_DASHBOARD_UNAVAILABLE')
                return
            self.send_response(200)
            self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def _json_error(self, code, reason):
        body = json.dumps({'error':reason, 'release':'REFUSE','external_effects':False}).encode()
        self.send_response(code)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.end_headers()
        self.wfile.write(body)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--host',default='127.0.0.1')
    ap.add_argument('--port',type=int,default=18771)
    ap.add_argument('--business-port',type=int,default=8767)
    ap.add_argument('--projection',required=True,type=Path)
    args=ap.parse_args()
    if args.host not in ('127.0.0.1','localhost','::1'):
        raise SystemExit('REFUSE: NON_LOOPBACK_BIND')
    # Fail before serving if the current advisory projection has drifted.
    load_projection(args.projection)
    load_secret_env(overwrite=False)
    server = ThreadingHTTPServer((args.host,args.port), CommercialReviewHandler)
    server.business_port=args.business_port
    server.projection_path=args.projection
    print(f'COMMERCIAL_REVIEW_LOCAL_ONLY http://{args.host}:{args.port}/dashboard/commercial-opportunities.html',flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

if __name__=='__main__': main()
