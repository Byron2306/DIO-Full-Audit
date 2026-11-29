"""Validate and load a research-only commercial projection. Never grants authority."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any

from market_command.commercial_opportunity_projection import digest_json, SCHEMA

MAX_BYTES = 2_000_000
EXPECTED_VIEWS = {'sensorium','atlas','hivenance','goldeneye','metamorphosis','market_command','nichefoundry','vesper'}

def validate_projection(data: Any, receipt: Any) -> dict:
    if not isinstance(data, dict) or data.get('schema') != SCHEMA:
        raise ValueError('PROJECTION_SCHEMA_REFUSED')
    if not isinstance(receipt, dict) or receipt.get('schema') != SCHEMA + '.receipt':
        raise ValueError('RECEIPT_SCHEMA_REFUSED')
    if data.get('release') != 'REFUSE' or data.get('external_effects') is not False:
        raise ValueError('PROJECTION_AUTHORITY_REFUSED')
    if data.get('verified_leads') != 0 or data.get('confirmed_partners') != 0:
        raise ValueError('UNVERIFIED_COMMERCIAL_CLAIM_REFUSED')
    if not isinstance(data.get('items'), list) or not 0 < len(data['items']) <= 100:
        raise ValueError('ITEMS_REFUSED')
    views = data.get('organ_views')
    if not isinstance(views, dict) or set(views) != EXPECTED_VIEWS:
        raise ValueError('ORGAN_VIEWS_REFUSED')
    digest = data.get('sha256')
    if not isinstance(digest, str) or len(digest) != 64:
        raise ValueError('DIGEST_REFUSED')
    unsigned = {k:v for k,v in data.items() if k != 'sha256'}
    if digest_json(unsigned) != digest or receipt.get('sha256') != digest:
        raise ValueError('DIGEST_MISMATCH_REFUSED')
    if receipt.get('release') != 'REFUSE' or receipt.get('external_effects') is not False or receipt.get('items') != len(data['items']):
        raise ValueError('RECEIPT_AUTHORITY_REFUSED')
    ids = set()
    for item in data['items']:
        if not isinstance(item, dict) or not item.get('id') or item['id'] in ids:
            raise ValueError('ITEM_ID_REFUSED')
        ids.add(item['id'])
        for k in ('qualified_lead','partner_confirmed','campaign_approved','channel_publication_authorized','contact_authorized'):
            if item.get(k) is not False:
                raise ValueError('ITEM_AUTHORITY_REFUSED:'+k)
        if item.get('requires_operator_review') is not True or item.get('external_release') != 'REFUSE':
            raise ValueError('ITEM_REVIEW_BOUNDARY_REFUSED')
        mt = item.get('metamorphosis') or {}
        if mt.get('integration_verified') is not False or mt.get('new_product_registered') is not False:
            raise ValueError('INTEGRATION_CLAIM_REFUSED')
        if item.get('commercial_priority') != 'RESEARCH_ONLY' or item.get('creative_direction') != 'NOT_AUTHORISED':
            raise ValueError('COMMERCIAL_PRIORITY_REFUSED')
        if not isinstance(item.get('capability_proof'),dict):
            raise ValueError('CAPABILITY_PROOF_MISSING')
    return data

def load_projection(projection: Path) -> dict:
    projection = Path(projection)
    receipt = projection.parent / 'RUN_RECEIPT.json'
    for p in (projection, receipt):
        if p.is_symlink() or not p.is_file() or p.stat().st_size > MAX_BYTES:
            raise ValueError('SOURCE_FILE_REFUSED')
    return validate_projection(json.loads(projection.read_text(encoding='utf-8')), json.loads(receipt.read_text(encoding='utf-8')))

def client_projection(data: dict) -> dict:
    """Only the research-facing whitelist is transmitted; no local filesystem paths."""
    items=[]
    for x in data['items']:
        items.append({k:x[k] for k in ('id','organisation','relationship_research_role','sources','atlas_baseline','hivenance','metamorphosis','capability_proof','next_action','commercial_priority','qualified_lead','partner_confirmed','requires_operator_review','external_release') if k in x})
    return {'schema':data['schema'], 'sha256':data['sha256'], 'items':items,
            'organ_views':data['organ_views'], 'release':'REFUSE','external_effects':False,
            'notice':'RESEARCH_ONLY · operator review; not a qualified-lead list'}
