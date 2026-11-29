import copy
import unittest
from datetime import datetime, timezone, timedelta
from aemulus.native_bridge import canonical_digest
from aemulus.live_read import capture, compare, public_url
from aemulus.live_read import fetch, Redirects, LIMIT
from aemulus.live_read import text_unit
from unittest.mock import patch
from email.message import Message
import urllib.request

class LiveReadTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026,11,25,18,tzinfo=timezone.utc)
        self.reg = {'records':[{'id':'D1','organ':'ARDA','capability':'Scoped historical receipt'}]}
        self.c = capture('S1','https://docs.nvidia.com/a','Reviewed notes',self.now.isoformat())
        self.p = {'schema':'dio.aemulus.live_profile.v1','dio_sha256':canonical_digest(self.reg),
          'sources':[{'id':'S1','url':self.c['url']}], 'rivals':['OpenShell','Other'],
          'properties':[{'id':'approval','dio_record_ids':['D1'],'experiment':'Substitute target object after approval.'}],
          'claims':[{'id':'C1','rival':'OpenShell','property':'approval','statement':'Conditional approval',
            'mechanism':'kernel','conditions':['Linux'],'limits':['Configured scope'], 'stance':'QUALIFIES',
            'bindings':{'S1':self.c['binding']}}]}
    def run_read(self,c=None):return compare(self.p,[self.c] if c is None else c,self.reg,now=self.now)
    def test_docs_never_mint_authority(self):
        r=self.run_read();self.assertFalse(r['advantage_verified']);self.assertEqual(r['external_release'],'REFUSE')
    def test_conditions_preserved(self):
        self.assertEqual(self.run_read()['claims'][0]['conditions'],['Linux'])
    def test_counterevidence_preserved(self):
        self.assertEqual(self.run_read()['claims'][0]['stance'],'QUALIFIES')
    def test_changed_source_held(self):
        c=capture('S1',self.c['url'],'Changed',self.now.isoformat())
        self.assertEqual(self.run_read([c])['claims'][0]['state'],'SOURCE_CHANGED_REVIEW_REQUIRED')
    def test_failed_refresh_no_cached_pass(self):
        c=capture('S1',self.c['url'],'',self.now.isoformat(),error='HTTP 403')
        self.assertEqual(self.run_read([c])['claims'][0]['state'],'SOURCE_UNAVAILABLE')
    def test_missing_source_held(self):self.assertEqual(self.run_read([])['claims'][0]['state'],'SOURCE_UNAVAILABLE')
    def test_stale_source_held(self):
        self.c['observed_at']=(self.now-timedelta(days=8)).isoformat()
        self.assertEqual(self.run_read()['claims'][0]['state'],'SOURCE_STALE')
    def test_future_time_refused(self):
        self.c['observed_at']=(self.now+timedelta(hours=1)).isoformat()
        with self.assertRaises(ValueError):self.run_read()
    def test_naive_time_refused(self):
        self.c['observed_at']='2026-11-25T18:00:00'
        with self.assertRaises(ValueError):self.run_read()
    def test_forged_hash_refused(self):
        self.c['content']='forged'
        with self.assertRaises(ValueError):self.run_read()
    def test_wrong_dio_register_refused(self):
        self.reg['records'][0]['organ']='other'
        with self.assertRaises(ValueError):self.run_read()
    def test_unknown_is_not_absence(self):
        self.assertEqual(next(x for x in self.run_read()['matrix'] if x['rival']=='Other')['state'],'NOT_ESTABLISHED_IN_REVIEWED_SOURCES')
    def test_distinct_properties_not_collapsed(self):
        p=copy.deepcopy(self.p['properties'][0]);p['id']='vm_isolation';self.p['properties'].append(p)
        self.assertEqual(next(x for x in self.run_read()['matrix'] if x['property']=='vm_isolation' and x['rival']=='OpenShell')['claim_ids'],[])
    def test_duplicate_capture_refused(self):
        with self.assertRaises(ValueError):self.run_read([self.c,self.c])
    def test_missing_dio_record_refused(self):
        self.p['properties'][0]['dio_record_ids']=['absent']
        with self.assertRaises(ValueError):self.run_read()
    def test_unknown_binding_refused(self):
        self.p['claims'][0]['bindings']={'missing':self.c['binding']}
        with self.assertRaises(ValueError):self.run_read()
    def test_claim_change_changes_fingerprint(self):
        before=self.run_read()['sha256'];self.p['claims'][0]['limits'].append('New limit')
        self.assertNotEqual(before,self.run_read()['sha256'])
    def test_untrusted_urls_refused(self):
        for url in ['http://docs.nvidia.com','https://user:pw@docs.nvidia.com','https://127.0.0.1','https://docs.nvidia.com.evil.test','https://docs.nvidia.com:444']:
            with self.assertRaises(ValueError):public_url(url)
    def test_notes_are_not_raw_publisher_bytes(self):
        self.assertEqual(self.c['representation'],'REVIEWED_WEB_NOTES')
        self.assertFalse(self.c['publisher_identity_authenticated'])
    def test_unchanged_second_source_not_held(self):
        second=capture('S2','https://docs.edera.dev/a','VM',self.now.isoformat())
        self.p['sources'].append({'id':'S2','url':second['url']})
        c=copy.deepcopy(self.p['claims'][0]);c.update(id='C2',bindings={'S2':second['binding']});self.p['claims'].append(c)
        changed=capture('S1',self.c['url'],'Changed',self.now.isoformat())
        self.assertEqual([x['state'] for x in self.run_read([changed,second])['claims']],['SOURCE_CHANGED_REVIEW_REQUIRED','REVIEWED_DOCUMENTATION_ONLY'])

    def test_outside_scope_does_not_count_as_research_gap(self):
        self.p['comparison_scope']={'approval':['OpenShell']}
        cell=next(x for x in self.run_read()['matrix'] if x['rival']=='Other')
        self.assertEqual(cell['state'],'OUTSIDE_SELECTED_COMPARISON_SCOPE')
        self.assertFalse(cell['research_gap'])

    def test_in_scope_unknown_remains_research_gap(self):
        self.p['comparison_scope']={'approval':['OpenShell','Other']}
        cell=next(x for x in self.run_read()['matrix'] if x['rival']=='Other')
        self.assertTrue(cell['research_gap'])

    def test_scope_cannot_hide_existing_evidence(self):
        self.p['comparison_scope']={'approval':['Other']}
        with self.assertRaises(ValueError):self.run_read()

    def test_scope_typo_refused(self):
        for scope in [{'missing':['OpenShell']},{'approval':['misspelled']}]:
            self.p['comparison_scope']=scope
            with self.assertRaises(ValueError):self.run_read()

    def test_missing_scope_entries_refused(self):
        self.p['comparison_scope']={}
        with self.assertRaises(ValueError):self.run_read()

class TransportTests(unittest.TestCase):
    class Response:
        def __init__(self,body=b'<html>Actual bytes</html>',status=200,content_type='text/html'):
            self.body=body;self.status=status;self.url='https://docs.nvidia.com/a'
            self.headers=Message();self.headers['Content-Type']=content_type
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def read(self,limit):return self.body[:limit]
    def fetch_response(self,response):
        with patch('aemulus.live_read.urllib.request.build_opener') as opener:
            opener.return_value.open.return_value=response
            return fetch({'id':'S','url':'https://docs.nvidia.com/a'})
    def test_http_representation_has_actual_body(self):
        c=self.fetch_response(self.Response());self.assertIsNone(c['error']);self.assertEqual(c['representation'],'HTTP_BODY')
        self.assertEqual(c['content'],'<html>Actual bytes</html>')
    def test_oversized_body_is_failed_not_partial_success(self):
        self.assertIn('BODY_LIMIT',self.fetch_response(self.Response(body=b'a'*(LIMIT+1)))['error'])
    def test_bad_status_and_binary_type_are_failed(self):
        for response in [self.Response(status=403),self.Response(content_type='application/octet-stream')]:
            self.assertIsNotNone(self.fetch_response(response)['error'])
    def test_network_error_cannot_supply_old_success(self):
        with patch('aemulus.live_read.urllib.request.build_opener',side_effect=OSError('offline')):
            c=fetch({'id':'S','url':'https://docs.nvidia.com/a'})
        self.assertEqual(c['content'],'');self.assertIsNotNone(c['error'])
    def test_redirect_to_another_host_refused(self):
        req=urllib.request.Request('https://docs.nvidia.com/a')
        for url in ['https://docs.edera.dev/a','https://127.0.0.1/']:
            with self.assertRaises(ValueError):Redirects().redirect_request(req,None,302,'',{},url)

class TextUnitTests(unittest.TestCase):
    run_read=LiveReadTests.run_read
    def setUp(self):
        LiveReadTests.setUp(self)
        self.c=capture('S1',self.c['url'],'<h1>Policy</h1><p>Allow 12 files.</p><script>nonce=1</script>',self.now.isoformat(),representation='HTTP_BODY')
        self.p['claims'][0]['bindings']={'S1':self.c['binding']}
        self.p['claims'][0]['text_bindings']={'S1':text_unit(self.c)}
    def changed(self,body):return capture('S1',self.c['url'],body,self.now.isoformat(),representation='HTTP_BODY')
    def test_script_nonce_change_retains_reviewed_text(self):
        c=self.changed(self.c['content'].replace('nonce=1','nonce=2'))
        r=self.run_read([c]);self.assertEqual(r['claims'][0]['state'],'REVIEWED_DOCUMENTATION_ONLY')
        self.assertEqual(r['claims'][0]['binding_basis']['S1'],'REVIEWED_TEXT_UNIT')
        self.assertNotEqual(r['captures'][0]['content_sha256'],self.c['content_sha256'])
    def test_numeric_change_held(self):
        self.assertEqual(self.run_read([self.changed(self.c['content'].replace('12','13'))])['claims'][0]['state'],'SOURCE_CHANGED_REVIEW_REQUIRED')
    def test_link_destination_change_held(self):
        self.c=self.changed('<p><a href="/old">Evidence</a></p>')
        self.p['claims'][0]['bindings']={'S1':self.c['binding']}
        self.p['claims'][0]['text_bindings']={'S1':text_unit(self.c)}
        self.assertEqual(self.run_read([self.changed('<p><a href="/new">Evidence</a></p>')])['claims'][0]['state'],'SOURCE_CHANGED_REVIEW_REQUIRED')
    def test_section_excludes_only_declared_outside_text(self):
        self.c=self.changed('<p>Counter 1</p><h2>START</h2><p>12 files</p><h2>END</h2><p>Footer A</p>')
        self.p['claims'][0]['bindings']={'S1':self.c['binding']}
        self.p['claims'][0]['text_bindings']={'S1':text_unit(self.c,start='START',end='END')}
        c=self.changed(self.c['content'].replace('Counter 1','Counter 2').replace('Footer A','Footer B'))
        self.assertEqual(self.run_read([c])['claims'][0]['state'],'REVIEWED_DOCUMENTATION_ONLY')
        c=self.changed(c['content'].replace('12 files','13 files'))
        self.assertEqual(self.run_read([c])['claims'][0]['state'],'SOURCE_CHANGED_REVIEW_REQUIRED')
    def test_missing_or_ambiguous_section_held(self):
        self.p['claims'][0]['text_bindings']={'S1':{'extractor':'dio.html_text_links_tables.v1','start':'Absent','end':None,'sha256':'bad'}}
        self.assertEqual(self.run_read([self.changed(self.c['content']+' ')])['claims'][0]['state'],'SOURCE_SCOPE_UNRESOLVED')
        with self.assertRaises(ValueError):text_unit(self.changed('<p>START START END</p>'),start='START',end='END')
    def test_unavailable_still_blocks_text_binding(self):
        c=capture('S1',self.c['url'],'',self.now.isoformat(),error='403',representation='HTTP_BODY')
        self.assertEqual(self.run_read([c])['claims'][0]['state'],'SOURCE_UNAVAILABLE')
    def test_row_and_cell_structure_preserved(self):
        a=self.changed('<table><tr><td>1</td><td>2</td></tr></table>')
        b=self.changed('<table><tr><td>1 2</td></tr></table>')
        self.assertNotEqual(text_unit(a)['sha256'],text_unit(b)['sha256'])
    def test_reviewer_notes_cannot_substitute_for_body(self):
        with self.assertRaises(ValueError):text_unit(capture('S1',self.c['url'],'notes',self.now.isoformat()))
