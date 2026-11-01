import unittest
from historical_projection import changed_months

class ProjectionScopeTests(unittest.TestCase):
    def test_correction_withdrawal_rollback_and_replay(self):
        old=dict(start='2024-02-28T17:00:00Z',end='2024-03-01T17:00:00Z',release_id='old')
        new=dict(old,release_id='new')
        self.assertEqual(changed_months([old],[old]),{})
        self.assertEqual(set(changed_months([old],[new])),{'2024-02-01','2024-03-01'})
        self.assertEqual(changed_months([new],[old]),changed_months([old],[new]))
        self.assertEqual(set(changed_months([old],[dict(old,withdrawn=True)])),{'2024-02-01','2024-03-01'})
