import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from market_capital.census import CapitalCensus
from market_capital.sensorium_ingest import ingest_records
from market_capital.projection import capital_support_projection

NOW = datetime(2026, 11, 5, tzinfo=timezone.utc)

def sample(**changes):
    row = {"organisation":"Example Venture Fund", "opportunity_type":"INVESTOR", "title":"Enterprise Technology Research", "source_url":"https://example.org/mandate", "source_published_at":"2026-10-15T00:00:00Z", "source_excerpt":"The published mandate describes enterprise technology investments.","domains":["enterprise ai"]}
    row.update(changes)
    return row

class IngestionTests(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.db = CapitalCensus(Path(self.t.name)/"census.sqlite")

    def test_round_trip_and_no_outreach(self):
        result = ingest_records(self.db,[sample()],now=NOW)
        self.assertEqual(result['counts']['opportunities'],1)
        ranked = capital_support_projection(self.db,root=Path(self.t.name))['items']
        self.assertEqual(ranked[0]['action_recommendation']['recommendation'], 'RESEARCH_FIRST')
        self.assertFalse(ranked[0]['action_recommendation']['send_authority'])

    def test_repeat_is_idempotent(self):
        ingest_records(self.db,[sample()],now=NOW)
        counts=ingest_records(self.db,[sample()],now=NOW)['counts']
        self.assertEqual(counts['opportunities'],1)
        self.assertEqual(counts['assertions'],1)

    def test_untrusted_verified_route_is_ignored(self):
        ingest_records(self.db,[sample(route_state='PUBLIC_ROUTE_VERIFIED',priority_score=100)],now=NOW)
        ranked=capital_support_projection(self.db,root=Path(self.t.name))['items']
        self.assertEqual(ranked[0]['route_state'],'NEEDS_REVIEW')
        self.assertEqual(ranked[0]['action_recommendation']['recommendation'],'RESEARCH_FIRST')

    def test_stale_never_becomes_fresh_from_retrieval(self):
        result=ingest_records(self.db,[sample(source_published_at='2024-01-01T00:00:00Z')],now=NOW)
        self.assertEqual(result['records'][0]['freshness_state'],'STALE')
        ranked=capital_support_projection(self.db,root=Path(self.t.name))['items']
        self.assertEqual(ranked[0]['evidence_freshness'],1.0)
        self.assertEqual(ranked[0]['action_recommendation']['recommendation'],'RESEARCH_FIRST')

    def test_invalid_batch_is_atomic_validation(self):
        with self.assertRaises(ValueError):
            ingest_records(self.db,[sample(),sample(source_url='http://localhost/admin')],now=NOW)
        self.assertFalse(self.db.path.exists())

    def test_dry_run_no_files(self):
        r=ingest_records(self.db,[sample()],now=NOW,dry_run=True)
        self.assertTrue(r['dry_run'])
        self.assertFalse(self.db.path.exists())

if __name__=='__main__': unittest.main()
