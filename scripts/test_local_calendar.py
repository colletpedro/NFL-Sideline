import copy
from contextlib import contextmanager
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import polars as pl
import export_local_calendar as cal
from evaluate_coverage import ROOT, read

# Hermetic: no Parquet is versioned. The 272 modern REG games of 2025 (public nflverse schedule, 5 columns)
# live in scripts/fixtures/schedules-2025-reg.csv and are written to a temporary Parquet at test time.
FIXTURE = Path(__file__).resolve().parent / 'fixtures' / 'schedules-2025-reg.csv'


@contextmanager
def schedule_root(rows=None):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        p = root / 'etl-pipeline/data/raw/schedules/season=2025/schedules.parquet'
        p.parent.mkdir(parents=True)
        df = pl.read_csv(FIXTURE).with_columns(pl.lit('REG').alias('game_type'))
        (df if rows is None else df.head(rows)).write_parquet(p)
        with patch.object(cal, 'ROOT', root), patch.object(cal, 'rel', lambda q: str(q.relative_to(root))):
            yield root


class LocalCalendarTest(unittest.TestCase):
    def manifest(self):
        m = read(ROOT / 'editorial/coverage-clarity-v1/manifest.json')
        return {'cases': [c for c in m['cases'] if c['gameId'] == '2025_08_CHI_BAL']}

    def test_known_gaps_are_confirmed_by_complete_schedule_not_metric_absence(self):
        with schedule_root():
            result = cal.build(self.manifest())
        gaps = result['cases']['2025_08_CHI_BAL']['gaps']
        self.assertEqual({(g['team'], g['week']) for g in gaps if g['byeConfirmed']}, {('BAL', 7), ('CHI', 5)})
        self.assertTrue(result['schedules'][2025]['completeModernRegularSeason'])
        self.assertEqual(set(result['schedules'][2025]['games'][0]), {'game_id', 'season', 'week', 'home_team', 'away_team'})

    def test_missing_scheduled_week_does_not_become_bye(self):
        m = self.manifest()
        m['cases'][0]['descriptors']['missingExpectedWeeks'] = {'CHI': [6]}
        with schedule_root():
            result = cal.build(m)['cases']['2025_08_CHI_BAL']
        self.assertFalse(result['byeConfirmed'])
        self.assertTrue(result['unknownGap'])
        self.assertEqual(result['gaps'][0]['scheduledGameIds'], ['2025_06_CHI_WAS'])

    def test_incomplete_calendar_cannot_confirm_bye(self):
        with schedule_root(rows=2):
            result = cal.build(self.manifest())
        self.assertFalse(result['schedules'][2025]['completeModernRegularSeason'])
        self.assertFalse(result['cases']['2025_08_CHI_BAL']['byeConfirmed'])
        self.assertTrue(result['cases']['2025_08_CHI_BAL']['unknownGap'])


if __name__ == '__main__':
    unittest.main()
