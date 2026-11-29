"""Local SVG generator for Evidex claim reconciliation visuals."""
from __future__ import annotations

import html
from pathlib import Path
from typing import Any


def render_workshop_reconciliation(bridge: dict[str, Any], output_dir: Path, *, stem: str = "workshop-reconciliation") -> dict[str, Any]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    claimed = int(bridge["claimed_value"])
    attendance = int(bridge["attendance_reported_value"])
    email_only = int(bridge["email_only_additional_value"])
    claim_id = html.escape(str(bridge.get("claim_id") or "Claim"))
    state = html.escape(str(bridge.get("state") or "RECONCILIATION_REQUIRES_REVIEW").replace("_", " "))
    conclusion = html.escape(str(bridge.get("conclusion") or "Supporting source review remains required."))
    svg_path = output_dir / f"{stem}.svg"
    png_path = output_dir / f"{stem}.png"
    svg_path.write_text(f'''<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="760" viewBox="0 0 1600 760" role="img" aria-labelledby="title desc">
<title id="title">Workshop count reconciliation for {claim_id}</title>
<desc id="desc">Claimed value {claimed}; attendance sheets report {attendance}; an email-only summary mentions {email_only} additional workshops. The arithmetic matches but is not verified evidence.</desc>
<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#101c2b"/><stop offset="1" stop-color="#1b3041"/></linearGradient><filter id="shadow" x="-20%" y="-20%" width="140%" height="150%"><feDropShadow dx="0" dy="12" stdDeviation="14" flood-color="#000" flood-opacity=".24"/></filter></defs>
<rect width="1600" height="760" rx="30" fill="url(#bg)"/>
<text x="84" y="88" fill="#d9b66e" font-family="Arial,sans-serif" font-size="22" font-weight="700" letter-spacing="3">EVIDEX · REPORTED QUANTITY RECONCILIATION</text>
<text x="84" y="150" fill="#fff" font-family="Arial,sans-serif" font-size="42" font-weight="700">{claim_id}: {claimed} workshops claimed</text>
<g filter="url(#shadow)">
 <rect x="90" y="220" width="390" height="205" rx="22" fill="#f8f6ef"/>
 <rect x="605" y="220" width="390" height="205" rx="22" fill="#e4f0ed"/>
 <rect x="1120" y="220" width="390" height="205" rx="22" fill="#fff1df"/>
</g>
<text x="285" y="280" text-anchor="middle" fill="#48545e" font-family="Arial,sans-serif" font-size="22" font-weight="700">CUSTOMER CLAIM</text>
<text x="285" y="365" text-anchor="middle" fill="#152434" font-family="Arial,sans-serif" font-size="66" font-weight="800">{claimed}</text>
<text x="285" y="402" text-anchor="middle" fill="#9a3d37" font-family="Arial,sans-serif" font-size="18" font-weight="700">UNVERIFIED</text>
<text x="800" y="280" text-anchor="middle" fill="#48545e" font-family="Arial,sans-serif" font-size="22" font-weight="700">ATTENDANCE SHEETS REPORT</text>
<text x="800" y="365" text-anchor="middle" fill="#152434" font-family="Arial,sans-serif" font-size="66" font-weight="800">{attendance}</text>
<text x="800" y="402" text-anchor="middle" fill="#9a3d37" font-family="Arial,sans-serif" font-size="18" font-weight="700">SOURCE CONTENT NOT VERIFIED</text>
<text x="1315" y="280" text-anchor="middle" fill="#48545e" font-family="Arial,sans-serif" font-size="22" font-weight="700">EMAIL SUMMARY MENTIONS</text>
<text x="1315" y="365" text-anchor="middle" fill="#152434" font-family="Arial,sans-serif" font-size="66" font-weight="800">+{email_only}</text>
<text x="1315" y="402" text-anchor="middle" fill="#9a3d37" font-family="Arial,sans-serif" font-size="18" font-weight="700">SECONDARY REPORT · UNVERIFIED</text>
<path d="M495 322 H575 M1010 322 H1090" fill="none" stroke="#d9b66e" stroke-width="7" stroke-linecap="round"/>
<path d="M558 302 L584 322 L558 342 M1073 302 L1099 322 L1073 342" fill="none" stroke="#d9b66e" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>
<rect x="165" y="480" width="1270" height="196" rx="22" fill="#0a121c" stroke="#b18b47" stroke-width="2"/>
<text x="800" y="538" text-anchor="middle" fill="#f0cc80" font-family="Arial,sans-serif" font-size="29" font-weight="700">{attendance} + {email_only} = {attendance + email_only} · {state}</text>
<text x="800" y="584" text-anchor="middle" fill="#fff" font-family="Arial,sans-serif" font-size="21">Arithmetic agreement only. The email does not verify delivery, dates, population, or distinctness from the {attendance} listed workshops.</text>
<text x="800" y="622" text-anchor="middle" fill="#c4d0d7" font-family="Arial,sans-serif" font-size="18">Obtain the original email and dated event records; reconcile event IDs, period, population and overlap.</text>
<text x="84" y="720" fill="#98aab6" font-family="Arial,sans-serif" font-size="16">Synthetic controlled example · human review required · no support adjudication or release authority</text>
</svg>''', encoding="utf-8")
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True, args=["--no-sandbox"])
            page = browser.new_page(viewport={"width": 1600, "height": 760}, device_scale_factor=1)
            page.set_content('<!doctype html><html><body style="margin:0">' + svg_path.read_text(encoding="utf-8") + '</body></html>', wait_until="load")
            page.screenshot(path=str(png_path), full_page=True)
            browser.close()
    except Exception as exc:
        raise RuntimeError(f"Local browser SVG render failed: {exc}") from exc
    if not png_path.is_file() or png_path.stat().st_size < 1024:
        raise RuntimeError("Local SVG to PNG render produced no usable image")
    return {"svg_path": svg_path, "png_path": png_path, "state": "LOCAL_SVG_RENDERED", "meaning": "reported arithmetic only; no evidence adjudication"}
