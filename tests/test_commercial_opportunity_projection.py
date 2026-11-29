import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from market_command.commercial_opportunity_projection import build_projection, digest_json, SOURCES

def fixture():
    out=[]
    for ident,name,role in [('TURNING_POINT_NPO','Turning Point','COMPLEMENTARY_PROVIDER_RESEARCH'),
                            ('TWINKL_EDUCATION','Twinkl','PARTNERSHIP_AND_COMPETITIVE_RESEARCH'),
                            ('CAPSCRIBE_BENCHMARK','CAPScribe','DIRECT_COMPETITIVE_RESEARCH')]:
        products={'TURNING_POINT_NPO':['Evidex','Document Studio'],'TWINKL_EDUCATION':['HOMS'],'CAPSCRIBE_BENCHMARK':['HOMS']}[ident]
        out.append(dict(id=ident,name=name,commercial_role=role,observed_sources=[{'url':'https://example.org','claim':'Example'}],
             triage_matches=[{'candidate_id':'DISC-x','source_link':'https://example.org'}],
             atlas_only={'candidate_products':products,'next_action':'REVIEW_PRODUCT_DOMAIN_FIT'},
             hivenance={'hypothesis':'Possible fit','counter_hypothesis':'Could already exist','decisive_test':'Compare native receipts','test_type':ident,'next_action':'RESEARCH'},
             market_command={'send_permitted':False,'draft_permitted':False},
             metamorphosis={'candidate_products':products,'composition_tested':False,'registered_new_product':False},
             buyer_verified=False,partner_verified=False,market_demand_proved=False,external_effects=False))
    return dict(schema='dio.hivenance.commercial_investigation.v2', dossiers=out, release='REFUSE',
                external_effects=False,native_integration='NOT_DEPLOYED')

class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.data=fixture()
        self.addCleanup(self.temp.cleanup)
    def add(self,key,doc):
        p=self.root/SOURCES[key];p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(doc))
    def test_three_organ_views(self):
        r=build_projection(self.root,self.data)
        self.assertEqual(len(r['items']),3);self.assertEqual(len(r['organ_views']),8)
    def test_no_actions(self):
        r=build_projection(self.root,self.data)
        self.assertEqual(r['release'],'REFUSE');self.assertFalse(r['external_effects'])
        self.assertTrue(all(not x['contact_authorized'] and not x['campaign_approved'] for x in r['items']))
    def test_missing_receipts_not_proof(self):
        r=build_projection(self.root,self.data)
        self.assertTrue(all(p['state']=='MISSING' for x in r['items'] for p in x['capability_proof'].values()))
    def test_homs_prepared_not_verified(self):
        self.add('HOMS_ASSESSMENT',{'status':'prepared_request_only'})
        r=build_projection(self.root,self.data)
        self.assertEqual(r['items'][1]['capability_proof']['HOMS_ASSESSMENT']['state'],'PREPARED_ONLY')
    def test_homs_drafts_not_classroom_release(self):
        self.add('HOMS_LEARNING',{'grade_count':12,'all_grades_built':True,'educator_review_required':True,'classroom_release_authorized':False})
        r=build_projection(self.root,self.data)
        self.assertEqual(r['items'][1]['capability_proof']['HOMS_LEARNING']['state'],'DRAFT_PACKS_REVIEW_REQUIRED')
    def test_evidex_returncode_not_acceptance(self):
        self.add('EVIDEX_EXECUTION',{'returncode':0})
        r=build_projection(self.root,self.data)
        p=r['items'][0]['capability_proof']['EVIDEX_EXECUTION']
        self.assertEqual(p['state'],'EXECUTION_RETURNED_ZERO_UNVERIFIED');self.assertFalse(p['human_accepted_by_projection'])
    def test_document_pending_review(self):
        self.add('DOCUMENT_STUDIO',{'status':'linguistic_approved_pending_remaining_review'})
        r=build_projection(self.root,self.data)
        self.assertEqual(r['items'][0]['capability_proof']['DOCUMENT_STUDIO']['state'],'LINGUISTIC_APPROVAL_OTHER_REVIEW_PENDING')
    def test_inflated_contact_refused(self):
        self.data['dossiers'][0]['market_command']['send_permitted']=True
        with self.assertRaisesRegex(ValueError,'CLAIM_INFLATION'): build_projection(self.root,self.data)
    def test_inflated_product_refused(self):
        self.data['dossiers'][0]['metamorphosis']['composition_tested']=True
        with self.assertRaisesRegex(ValueError,'CLAIM_INFLATION'): build_projection(self.root,self.data)
    def test_unknown_products_refused(self):
        self.data['dossiers'][0]['metamorphosis']['candidate_products']=['Magic']
        with self.assertRaisesRegex(ValueError,'COMPOSITION_DRIFT'): build_projection(self.root,self.data)
    def test_no_falsifier_refused(self):
        self.data['dossiers'][0]['hivenance']['counter_hypothesis']=''
        with self.assertRaisesRegex(ValueError,'ADVERSARIAL_TEST_MISSING'): build_projection(self.root,self.data)
    def test_tamper_digest_changes(self):
        a=build_projection(self.root,self.data)['sha256']
        self.add('HOMS_ASSESSMENT',{'status':'prepared_request_only'})
        b=build_projection(self.root,self.data)['sha256']
        self.assertNotEqual(a,b)
    def test_triage_binding(self):
        triage={'external_release':'REFUSE','verified_leads':0,'research_queue':[]}
        self.data['input_triage_digest']=digest_json(triage)
        build_projection(self.root,self.data,triage=triage)
        triage['research_queue'].append({'bogus':'yes'})
        with self.assertRaisesRegex(ValueError,'TRIAGE_DIGEST_MISMATCH'):build_projection(self.root,self.data,triage=triage)
    def test_symlink_receipt_not_followed(self):
        outside=self.root/'external.json';outside.write_text('{}')
        link=self.root/SOURCES['HOMS_ASSESSMENT'];link.parent.mkdir(parents=True,exist_ok=True);link.symlink_to(outside)
        r=build_projection(self.root,self.data)
        self.assertEqual(r['items'][1]['capability_proof']['HOMS_ASSESSMENT']['state'],'MISSING')

if __name__=='__main__':unittest.main()
