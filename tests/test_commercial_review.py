import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('commercial_opportunity_read', SRC/'market_command/commercial_opportunity_read.py')
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)

class ReviewTests(unittest.TestCase):
    def fixture(self):
        items=[]
        for i in range(3):
            items.append(dict(id=f'ID{i}',organisation=f'Org {i}',relationship_research_role='COMPETITIVE_RESEARCH',
              sources=[{'url':'https://example.org'}],atlas_baseline={'products':['HOMS']},
              hivenance={'hypothesis':'Test','counter_hypothesis':'No fit','decisive_test':'Compare'},
              metamorphosis={'integration_verified':False,'new_product_registered':False},capability_proof={'HOMS':{'state':'PREPARED_ONLY'}},
              next_action='RESEARCH',commercial_priority='RESEARCH_ONLY',qualified_lead=False,partner_confirmed=False,
              campaign_approved=False,creative_direction='NOT_AUTHORISED',channel_publication_authorized=False,
              contact_authorized=False,requires_operator_review=True,external_release='REFUSE'))
        d={'schema':mod.SCHEMA,'source_dossier_sha256':'s'*64,'source_triage_sha256':'t'*64,
           'source_repository':'/private/user/path','items':items,'organ_views':{k:{} for k in mod.EXPECTED_VIEWS},
           'verified_leads':0,'confirmed_partners':0,'external_effects':False,'release':'REFUSE'}
        d['sha256']=mod.digest_json(d)
        return d,{'schema':mod.SCHEMA+'.receipt','sha256':d['sha256'],'items':len(items),'release':'REFUSE','external_effects':False}
    def test_valid(self):
        d,r=self.fixture(); self.assertEqual(len(mod.validate_projection(d,r)['items']),3)
    def test_digest_tamper(self):
        d,r=self.fixture();d['items'][0]['organisation']='FAKE'
        with self.assertRaisesRegex(ValueError,'DIGEST'):mod.validate_projection(d,r)
    def test_bad_receipt(self):
        d,r=self.fixture();r['items']=2
        with self.assertRaises(ValueError):mod.validate_projection(d,r)
    def test_fake_lead_even_with_recomputed_digest(self):
        d,r=self.fixture();d['items'][0]['qualified_lead']=True;d['sha256']=mod.digest_json({k:v for k,v in d.items() if k!='sha256'});r['sha256']=d['sha256']
        with self.assertRaisesRegex(ValueError,'AUTHORITY'):mod.validate_projection(d,r)
    def test_fake_integration(self):
        d,r=self.fixture();d['items'][0]['metamorphosis']['integration_verified']=True;d['sha256']=mod.digest_json({k:v for k,v in d.items() if k!='sha256'});r['sha256']=d['sha256']
        with self.assertRaisesRegex(ValueError,'INTEGRATION'):mod.validate_projection(d,r)
    def test_source_root_not_leaked(self):
        d,r=self.fixture();out=mod.client_projection(mod.validate_projection(d,r));self.assertNotIn('/private/user/path',json.dumps(out))
    def test_no_cgi_html(self):
        html=(SRC/'dashboard/commercial-opportunities.html').read_text();self.assertIn('textContent',html);self.assertNotIn('innerHTML',html)
    def test_absent_receipt_refused(self):
        d,r=self.fixture()
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'COMMERCIAL_OPPORTUNITIES.json';p.write_text(json.dumps(d))
            with self.assertRaises(ValueError):mod.load_projection(p)
    def test_symlink_refused(self):
        d,r=self.fixture()
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); real=root/'real.json';real.write_text(json.dumps(d));p=root/'COMMERCIAL_OPPORTUNITIES.json';p.symlink_to(real)
            (root/'RUN_RECEIPT.json').write_text(json.dumps(r))
            with self.assertRaises(ValueError):mod.load_projection(p)
    def test_real_files(self):
        d,r=self.fixture()
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'COMMERCIAL_OPPORTUNITIES.json';p.write_text(json.dumps(d));(Path(t)/'RUN_RECEIPT.json').write_text(json.dumps(r))
            self.assertEqual(len(mod.load_projection(p)['items']),3)
    def test_no_outbound_in_handler(self):
        server=(SRC/'scripts/serve_market_command_commercial_v1.py').read_text()
        self.assertIn('super().do_GET()',server)
        self.assertNotIn('def do_POST(',server)
        self.assertIn('NON_LOOPBACK_BIND',server)

if __name__=='__main__':unittest.main()
