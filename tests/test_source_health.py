import workspace as w

def test_source_health_distinguishes_empty_and_failed():
    boards=['greenhouse:a','lever:b']
    first=w.update_source_health({},boards,[],[{'source':'greenhouse','company':'a'}],'2026-12-22T00:00:00Z')
    assert first['greenhouse:a']['eligible_in_response']==1
    assert first['lever:b']['eligible_in_response']==0
    second=w.update_source_health(first,boards,[{'board':'lever:b'}],[],'2026-12-23T00:00:00Z')
    assert second['lever:b']['eligible_in_response'] is None
    assert second['lever:b']['last_success']==first['lever:b']['last_success']
    assert second['lever:b']['consecutive_failures']==1
    third=w.update_source_health(second,['lever:b'],[],[],'2026-12-24T00:00:00Z')
    assert list(third)==['lever:b']
    assert third['lever:b']['consecutive_failures']==0


def test_cached_source_keeps_original_timestamp():
    original='2026-12-23T00:00:00Z'
    current='2026-12-23T00:02:00Z'
    board='lever:fixture'
    row=w.update_source_health({},[board],[],[],current,{board:{'cached':True,'fetched_at':original}})[board]
    assert row['status']=='cached' and row['last_success']==original
    assert row['last_attempt']==current and row['eligible_in_response']==0
