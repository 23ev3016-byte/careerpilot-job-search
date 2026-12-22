"""Read-only, bounded application pages; existing workspace snapshot remains compatible."""
import workspace as w
from fastapi import Query

@w.app.get('/api/workspace/application-page')
def application_page(q:str=Query('',max_length=150),stage:str=Query('',max_length=40),offset:int=Query(0,ge=0),limit:int=Query(12,ge=1,le=50)):
    if stage and stage not in w.STATUS:w.fail(422,'Invalid application stage')
    query=q.strip().lower()
    where="WHERE (?='' OR a.status=?) AND instr(lower(coalesce(json_extract(j.data,'$.title'),'') || ' ' || coalesce(json_extract(j.data,'$.company'),'') || ' ' || coalesce(json_extract(j.data,'$.location'),'')),?)>0"
    # SQLite instr(text,'') is 1. User input is always bound, never interpolated.
    params=(stage,stage,query)
    with w.db() as c:
        c.execute('BEGIN')
        total=c.execute('SELECT COUNT(*) FROM applications a JOIN jobs j ON j.id=a.job_id '+where,params).fetchone()[0]
        rows=c.execute('SELECT a.*,p.notes,p.deadline,j.data AS job_data,j.seen AS job_seen,j.active AS job_active FROM applications a JOIN jobs j ON j.id=a.job_id LEFT JOIN planning p ON p.job_id=a.job_id '+where+' ORDER BY a.updated DESC,a.job_id ASC LIMIT ? OFFSET ?',(*params,limit,offset)).fetchall()
        items=[]
        for row in rows:
            item=dict(row)
            job=w.loads(item.pop('job_data'))
            job.update(seen=item.pop('job_seen'),active=bool(item.pop('job_active')))
            item['job']=job
            item['history']=[dict(r) for r in c.execute('SELECT * FROM transitions WHERE job_id=? ORDER BY id',(item['job_id'],))]
            items.append(item)
    return {'items':items,'total':total,'offset':offset,'limit':limit}
