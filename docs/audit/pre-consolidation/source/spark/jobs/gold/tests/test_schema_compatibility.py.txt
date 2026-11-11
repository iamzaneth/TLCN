import unittest
from schema_compatibility import compare_columns

class CompatibilityTests(unittest.TestCase):
    def test_append_migration_order_is_safe_for_named_writes(self):
        actual=[('hour','timestamp'),('provider','string')]
        expected=list(reversed(actual))
        self.assertEqual(compare_columns(actual,expected),dict(differences={},column_order_differs=True))
    def test_type_change_and_missing_columns_still_fail(self):
        result=compare_columns([('value','string')],[('value','double'),('unit','string')])
        self.assertEqual(result['differences']['missing_columns'],['unit'])
        self.assertIn('value',result['differences']['types'])
        self.assertFalse(result['column_order_differs'])
    def test_extra_columns_are_not_silently_ignored(self):
        self.assertEqual(compare_columns([('extra','int')],[])['differences'],dict(extra_columns=['extra']))
