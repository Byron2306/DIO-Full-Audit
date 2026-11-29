import importlib.util, unittest
from pathlib import Path
p=Path(__file__).resolve().parents[1]/'scripts'/'capital_discover_v2.py'
s=importlib.util.spec_from_file_location('capital_discover_v2',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class DiscoveryTests(unittest.TestCase):
 def test_all_seven_classes(self):self.assertEqual(len(m.TYPES),7)
 def test_normalizes_tracking(self):self.assertEqual(m.normalize_url('https://Example.org/p?utm_source=x&x=1#z'),'https://example.org/p?x=1')
 def test_no_http_or_private(self):
  for url in ('http://example.org','https://localhost/a','https://host.internal'):
   with self.assertRaises(ValueError):m.normalize_url(url)
 def test_dedupe_and_no_authority(self):
  def fake(q,n):
   return iter([{'url':'https://example.org/a?utm_source=news','title':'A','summary':'maybe','published_at':None,'provider':'TEST','source_type':'NEWS'}, {'url':'https://example.org/a','title':'A','summary':'maybe','published_at':None,'provider':'TEST','source_type':'NEWS'}])
  leads,errors,total=m.discover('news-rss',['GRANT'],3,{'GRANT':['x']},fetcher=fake)
  self.assertEqual((len(leads),total,len(errors)),(1,2,0))
  self.assertFalse(leads[0]['approved_for_ingestion']);self.assertFalse(leads[0]['outreach_authorized'])
  self.assertEqual(leads[0]['route_state'],'NEEDS_REVIEW')
 def test_query_failure_bounded(self):
  def fail(q,n):raise TimeoutError('provider unavailable')
  a,b,c=m.discover('news-rss',['DONOR'],1,{'DONOR':['x']},fetcher=fail)
  self.assertEqual((a,c),([],0));self.assertEqual(len(b),1)
if __name__=='__main__':unittest.main()
