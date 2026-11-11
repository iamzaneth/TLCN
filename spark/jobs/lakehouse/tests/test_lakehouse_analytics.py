from datetime import date,datetime,timedelta,timezone
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from analytics import periods,daily_provider,selected_provider
from sources import observation,series_row,VN

class CleanAnalyticsTests(unittest.TestCase):
    policy={'minimum_valid_hours':18,'expected_hours':24,'accepted_qc':['ok']}
    period_policy={'minimum_coverage':0,'minimum_valid_days':1,'denominator':'calendar'}

    def input(self,source='waqi',value=80):
        day=date(2024,2,29);at=datetime(2024,2,28,17,tzinfo=timezone.utc)
        s=series_row('waqi/live' if source=='waqi' else 'api_ninjas/province_air_quality',source,'loc','station' if source=='waqi' else 'province','method','provider','station_point','provider_snapshot','profile',day,day+timedelta(days=1))
        r=observation(s['series_id'],'aqi',at,day,'hourly',value,'AQI','f',1,'b',observed_at_utc=at if source=='waqi' else None,scheduled_at_utc=at,collected_at_utc=at+timedelta(hours=2))
        return s,r

    def test_both_sources_fraction_zero_empty_and_coverage(self):
        for source in ('waqi','api_ninjas'):
            s,r=self.input(source)
            for values,expected,status in [([80,81]*12,80.5,'complete'),([0]*24,0.,'complete'),([80]*20,80.,'partial'),([80]*17,None,'insufficient'),([],None,'empty')]:
                selected=[(s['series_id'],r['time_start_utc']+timedelta(hours=i),dict(r,value=v,revision_id=str(i))) for i,v in enumerate(values)]
                hourly,daily=daily_provider(selected,[s],date(2024,2,29),date(2024,3,1),self.policy)
                self.assertEqual(daily[0]['value'],expected);self.assertEqual(daily[0]['quality_status'],status)
                self.assertEqual(daily[0]['valid_hours'],len(values));self.assertEqual(daily[0]['expected_hours'],24)

    def test_unequal_months_direct_annual_and_leap_calendar(self):
        daily=[dict(series_id='s',local_date=date(2024,1,1)+timedelta(days=i),value=0.,is_eligible=True,policy_version='p') for i in range(31)]
        daily.append(dict(series_id='s',local_date=date(2024,2,1),value=100.,is_eligible=True,policy_version='p'))
        output=periods(daily,self.period_policy);annual=next(r for r in output if r['period_grain']=='yearly')
        self.assertEqual(annual['value'],100/32);self.assertEqual(annual['expected_days'],366)
        monthly=[r for r in output if r['period_grain']=='monthly']
        self.assertEqual(sum(r['sum_daily_aqi'] for r in monthly)/sum(r['valid_days'] for r in monthly),annual['value'])
        self.assertIn(29,[r['expected_days'] for r in monthly])
        with self.assertRaises(ValueError):periods(daily+daily,self.period_policy)

    def test_retry_conflict_and_explicit_revision(self):
        s,r=self.input();duplicate=dict(r,revision_id='retry',collected_at_utc=r['collected_at_utc']+timedelta(minutes=1))
        self.assertEqual(len(selected_provider([r,duplicate],'waqi')),1)
        correction=dict(duplicate,value=99.)
        with self.assertRaises(ValueError):selected_provider([r,correction],'waqi')
        correction['supersedes_revision_id']=r['revision_id']
        self.assertEqual(selected_provider([r,correction],'waqi')[0][2]['value'],99.)
        withdrawn=dict(correction,value=None,quality_status='withdrawn')
        self.assertIsNone(selected_provider([r,withdrawn],'waqi')[0][2]['value'])

    def test_latest_actual_slot_invalid_does_not_revive_old(self):
        s,r=self.input();later=dict(r,observed_at_utc=r['observed_at_utc']+timedelta(minutes=20),value=None,quality_status='invalid')
        selected=selected_provider([r,later],'waqi')
        self.assertIsNone(selected[0][2]['value'])
        self.assertEqual(selected[0][1].astimezone(VN).date(),date(2024,2,29))

    def test_inactive_inventory_no_pre_activation_rows(self):
        s,r=self.input();s['active_from']=date(2024,3,1)
        self.assertEqual(daily_provider([], [s],date(2024,2,29),date(2024,3,1),self.policy)[1],[])

    def test_source_clock_strings_require_offsets(self):
        from sources import instant
        for value in ('2026-11-01T07:00:00','2026-11-01'):
            with self.assertRaises(ValueError):instant(value)
        self.assertEqual(instant('2026-11-01T00:30:00+07:00').date(),date(2026,10,31))

    def test_period_sources_never_mix(self):
        base=dict(local_date=date(2024,2,1),value=0.,is_eligible=True,policy_version='p')
        output=periods([dict(base,series_id='waqi'),dict(base,series_id='ninjas',value=100.)],self.period_policy)
        annual={r['series_id']:r['value'] for r in output if r['period_grain']=='yearly'}
        self.assertEqual(annual,{'waqi':0.,'ninjas':100.})

    def test_changed_policy_cannot_reuse_old_daily_lane(self):
        a=dict(series_id='s',local_date=date(2024,2,1),value=80.,is_eligible=True,policy_version='old')
        b=dict(a,local_date=date(2024,3,1),policy_version='new')
        with self.assertRaisesRegex(ValueError,'policy changed'):periods([a,b],self.period_policy)

    def test_period_empty_is_null_not_zero(self):
        output=periods([dict(series_id='s',local_date=date(2024,2,1),value=None,is_eligible=False,policy_version='p')],self.period_policy)
        self.assertTrue(all(r['value'] is None and r['sum_daily_aqi']==0 and r['valid_days']==0 and r['quality_status']=='empty' for r in output))

    def test_period_coverage_threshold_is_explicit(self):
        output=periods([dict(series_id='s',local_date=date(2024,2,1),value=80.,is_eligible=True,policy_version='p')],dict(self.period_policy,minimum_coverage=.75))
        self.assertTrue(all(r['value'] is None and r['quality_status']=='insufficient' for r in output))
        self.assertTrue(all(r['sum_daily_aqi']==80. and r['valid_days']==1 for r in output))

    def test_withdrawn_day_leaves_period_sum_and_denominator(self):
        daily=[dict(series_id='s',local_date=date(2024,2,1)+timedelta(days=i),value=v,is_eligible=True,policy_version='p') for i,v in enumerate((0.,80.,100.))]
        direct=next(r for r in periods([daily[0],daily[2]],self.period_policy) if r['period_grain']=='yearly')
        self.assertEqual(direct['value'],50.);self.assertEqual(direct['valid_days'],2);self.assertEqual(direct['sum_daily_aqi'],100.)

    def test_empty_station_survives_complete_daily_scope(self):
        s,r=self.input();other=dict(s,series_id='other')
        _,daily=daily_provider([], [s,other],date(2024,2,29),date(2024,3,1),self.policy)
        self.assertEqual({r['series_id'] for r in daily},{s['series_id'],'other'})
        self.assertTrue(all(r['value'] is None for r in daily))

    def test_source_numbers_keep_signed_native_values_but_reject_boolean_and_infinity(self):
        from sources import number
        self.assertEqual(number(0),0.)
        self.assertEqual(number('-4454568.5'),-4454568.5)
        self.assertIsNone(number(''))
        for value in (True,False,float('inf'),float('nan')):
            with self.assertRaises(ValueError):number(value)

    def test_unknown_native_csv_units_and_bad_width_are_rejected(self):
        import tempfile
        from unittest.mock import patch
        from sources import waqi
        for content in ('date,temperature\n2024/2/1,20\n','date,pm25,pm25\n2024/2/1,20,20\n','date,pm25\n2024/2/1,20,30\n'):
            with tempfile.TemporaryDirectory() as tmp:
                folder=Path(tmp)/'waqi/historical';folder.mkdir(parents=True)
                (folder/'station.csv').write_text(content)
                with patch('sources.bronze',return_value='file'):
                    with self.assertRaises(ValueError):waqi(object(),tmp,'batch')

    def test_hourly_lineage_preserves_actual_and_scheduled_clocks(self):
        import json
        for source in ('waqi','api_ninjas'):
            s,r=self.input(source)
            if source=='waqi':r['observed_at_utc']+=timedelta(minutes=23)
            selected=selected_provider([r],source)
            hourly,_=daily_provider(selected,[s],date(2024,2,29),date(2024,3,1),self.policy)
            lineage=json.loads(hourly[0]['lineage_json'])
            self.assertEqual(lineage['observed_at_utc'],r['observed_at_utc'].isoformat() if source=='waqi' else None)
            self.assertEqual(lineage['scheduled_at_utc'],r['scheduled_at_utc'].isoformat())
            self.assertEqual(lineage['revision_id'],r['revision_id'])

    def test_halo_future_conflict_does_not_poison_completed_day(self):
        for source in ('waqi','api_ninjas'):
            _,r=self.input(source)
            clock='observed_at_utc' if source=='waqi' else 'scheduled_at_utc'
            future=dict(r,**{clock:r[clock]+timedelta(days=1)},value=17.)
            conflict=dict(future,value=12.,revision_id='different')
            with self.assertRaises(ValueError):selected_provider([r,future,conflict],source)
            result=selected_provider([r,future,conflict],source,end_local=date(2024,3,1))
            self.assertEqual(len(result),1)
            self.assertEqual(result[0][2]['value'],r['value'])


def test_period_year_isolation_preserves_zero_null_fraction_and_daily_counts():
    policy={'minimum_coverage':0,'minimum_valid_days':1,'denominator':'calendar'}
    daily=[dict(series_id='s',local_date=date(2025,1,1),value=None,is_eligible=False,policy_version='p'),
           dict(series_id='s',local_date=date(2026,1,1),value=0.,is_eligible=True,policy_version='p'),
           dict(series_id='s',local_date=date(2026,1,2),value=101.,is_eligible=True,policy_version='p'),
           dict(series_id='s',local_date=date(2026,1,3),value=None,is_eligible=False,policy_version='p')]
    output=periods(daily,policy)
    annual={r['period_start'].year:r for r in output if r['period_grain']=='yearly'}
    assert annual[2025]['value'] is None and annual[2025]['valid_days']==0
    assert annual[2026]['value']==50.5 and annual[2026]['valid_days']==2
    monthly=next(r for r in output if r['period_grain']=='monthly' and r['period_start']==date(2026,1,1))
    assert monthly['value']==50.5 and monthly['sum_daily_aqi']==101. and monthly['valid_days']==2


def test_late_endpoint_invalidates_adjacent_day_month_and_disjoint_scope():
    from aqi.model import invalidation,plan_invalidations
    changed=datetime(2026,1,31,16,tzinfo=timezone.utc)
    scope=invalidation([changed])
    assert scope['start_utc'].astimezone(VN).date()==date(2026,1,31)
    assert scope['end_utc'].astimezone(VN).date()==date(2026,2,2)
    assert scope['pm_end_exclusive']==changed+timedelta(hours=12)
    assert scope['input_start_utc']==datetime(2026,1,30,6,tzinfo=timezone.utc)
    assert scope['months']==[(2026,1),(2026,2)]
    separated=plan_invalidations([changed,changed+timedelta(days=365)])
    assert len(separated)==2 and all((s['end_utc']-s['start_utc']).days<4 for s in separated)
