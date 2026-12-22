from datetime import date
import workspace as w

def test_explicit_deadline_only():
    today=date(2026,12,23)
    assert w.deadline_hint('Apply by 2026-12-20',today)['status']=='past'
    assert w.deadline_hint('Application deadline: 25 December 2026',today)['status']=='near'
    assert w.deadline_hint('Applications close December 31, 2026',today)['date']=='2026-12-31'
    assert w.deadline_hint('Posted 2026-12-20',today)['status']=='unknown'
    assert w.deadline_hint('Apply by 03/04/2027',today)['status']=='unknown'
    assert w.deadline_hint('Apply by 2026-02-30',today)['status']=='unknown'
    assert w.deadline_hint('Apply by 2026-12-23. Application deadline 2026-12-31',today)['status']=='ambiguous'
    assert w.deadline_hint('Apply by 2026-12-22',today)['status']=='near'

def test_deadline_blocks_automated_preparation():
    job={'title':'Graduate Engineer','description':'Apply by 2001-01-01. Python','score':80,'matched':['Python'],'missing':[]}
    profile=w.Profile(role='Engineer',level='early',experience_years=0).model_dump()
    row=w.enrich(job,profile)
    assert row['deadline_hint']['status']=='past'
    assert any('deadline' in flag for flag in w.fit_warnings(row,profile))

def test_fresher_seniority():
    job={'title':'Senior AI Engineer','description':'Python','score':90,'matched':['Python'],'missing':[]}
    assert w.enrich(job,w.Profile(role='Engineer',level='early',experience_years=0).model_dump()) is None
    profile=w.Profile(role='Engineer',level='any',experience_years=0).model_dump()
    row=w.enrich(job,profile)
    assert w.fit_warnings(row,profile)
