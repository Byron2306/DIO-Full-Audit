from pathlib import Path
from html import escape
import hashlib

ROOT = Path(__file__).resolve().parents[3]
LOGO = ROOT / "sites/product-classes/assets/dio-logo.png"

def render_html(body):
    paragraphs = "".join(
        '<p style="margin:0 0 18px;line-height:1.7;color:#ded8ce;">'
        + escape(part).replace("\n", "<br>")
        + "</p>"
        for part in body.split("\n\n") if part.strip()
    )
    return f"""<!doctype html>
<html><head><meta charset="utf-8"></head>
<body style="margin:0;padding:28px 10px;background:#101014;">
<table role="presentation" cellpadding="0" cellspacing="0"
 width="100%" style="max-width:620px;margin:auto;border:1px solid #ab8545;background:#18181d;">
<tr><td style="padding:32px 28px;text-align:center;border-bottom:1px solid #705931;">
<img src="cid:dio-logo" alt="DIO Workflows" width="110"
 style="display:block;margin:0 auto 16px;max-width:110px;">
<div style="font:bold 23px Arial,sans-serif;letter-spacing:3px;color:#e3be79;">DIO WORKFLOWS</div>
<div style="font:11px Arial,sans-serif;letter-spacing:2px;color:#bca67c;margin-top:9px;">
PRECISION · INTEGRITY · DELIVERY</div>
</td></tr>
<tr><td style="padding:36px 30px;font:15px Arial,sans-serif;">
<div style="font:11px Arial,sans-serif;letter-spacing:2px;color:#d6b36c;margin-bottom:23px;">
OFFICIAL COMMUNICATION</div>
{paragraphs}
</td></tr>
<tr><td style="padding:22px;text-align:center;border-top:1px solid #705931;
font:12px Arial,sans-serif;color:#b8a98f;">
DIO Workflows · Accountable digital services
</td></tr></table></body></html>"""

def brand_digest(body):
    logo = LOGO.read_bytes()
    return hashlib.sha256(
        render_html(body).encode("utf-8") + b"\0" + logo
    ).hexdigest()
