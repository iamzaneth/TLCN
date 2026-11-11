"""Bootstrap refuses schema drift before recovery or data mutations."""
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
import core


class Schema:
    def __init__(self,fields):self.fields=fields
    def __eq__(self,other):return self.fields==other.fields
    def json(self):return str(self.fields)


@pytest.mark.parametrize('actual', [[], [('value','string',False)], [('value','double',True)],
                                  [('value','double',False),('unexpected','double',True)]])
def test_type_change_missing_nullable_and_extra_columns_fail_before_data_write(monkeypatch,actual):
    expected=Schema([('value','double',False)])
    spark=Mock();spark.table.return_value=SimpleNamespace(schema=Schema(actual))
    monkeypatch.setattr(core,'schema_contracts',lambda _: {'nessie.aq_gold.fact_aqi_hourly':expected})
    with pytest.raises(ValueError,match='schema mismatch.*expected=.*actual='):
        core.bootstrap(spark)
    assert all('DROP ' not in call.args[0] and 'ALTER ' not in call.args[0] and 'MERGE ' not in call.args[0]
               for call in spark.sql.call_args_list)
    assert not spark.createDataFrame.called
