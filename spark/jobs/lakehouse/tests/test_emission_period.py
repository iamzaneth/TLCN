from datetime import date
import pytest
from sources import emission_period,emission_record_locator


def test_monthly_emission_uses_reported_month_and_exclusive_leap_day_end():
    assert emission_period({'year':'2024','data_month':'2024-02'})==(date(2024,2,1),date(2024,3,1))
    assert emission_period({'year':'2024','month':'12'})==(date(2024,12,1),date(2025,1,1))
    assert emission_period({'year':'2024','source_id':'123'})==(date(2024,1,1),date(2025,1,1))


@pytest.mark.parametrize('fields',[
    {'data_month':'2023-02'}, {'data_month':'2024-02','month':'3'},
    {'data_month':'2024-2'}, {'data_month':'2024-13'}, {'month':'0'},
    {'source_id':'123','data_month':'2024-02'},
])
def test_conflicting_or_invalid_emission_periods_fail_closed(fields):
    with pytest.raises(ValueError):emission_period(dict(year='2024',**fields))


def test_emission_record_locators_match_legacy_logical_keys():
    row=dict(year='2024',data_month='2024-02',country='VNM',gas='co2',aggregation='totals',sector='',subsector='')
    assert emission_record_locator(row,*emission_period(row))=='csv:country=VNM;period=2024-02;gas=co2;level=totals;sector=<TOTAL>;subsector=<NONE>'
    row=dict(year='2024',source_id='123',gas='co2')
    assert emission_record_locator(row,*emission_period(row))=='csv:source_id=123;year=2024;gas=co2'
