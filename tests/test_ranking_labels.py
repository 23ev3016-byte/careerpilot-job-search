"""Manually assigned synthetic judgments for one software search in India."""
from app import rank
import workspace as w

# Relevant means worth reviewing for a software engineer with Python and SQL.
# Titles include hard negatives sharing technical terms.
CASES = [
    ('Software Engineer','Python SQL','Delhi',1),
    ('Backend Developer','Python','India',1),
    ('Software Engineer Intern','SQL','Mumbai',1),
    ('Software Developer','Java','Pune',1),
    ('Frontend Developer','JavaScript','Chennai',1),
    ('SWE Intern','Python','India',1),
    ('Full Stack Engineer','SQL Python','Bengaluru',1),
    ('Software Engineer','Python SQL','Berlin',0),
    ('Software Sales Representative','Python SQL','India',0),
    ('Software Engineering Recruiter','Python SQL','India',0),
    ('Data Analyst','Python SQL','India',0),
    ('Compliance Associate','Python SQL','India',0),
    ('Electrical Engineer','SQL','India',0),
    ('Hardware Engineer','Python','India',0),
    ('Business Developer','SQL','India',0),
    ('Product Manager, Software','Python','India',0),
]


def evaluate():
    results=[]
    for title,description,location,label in CASES:
        job=rank(dict(title=title,description=description,location=location),
                 ['Python','SQL'],'Software Engineer','India',True)
        if job:
            results.append((job['score'],label))
    labels=[label for _,label in sorted(results,key=lambda item:-item[0])]
    return sum(labels)/len(labels),sum(labels)/sum(row[-1] for row in CASES),sum(labels[:5])/5


def test_ranking():
    precision,recall,p5=evaluate()
    assert precision>=.8 and recall>=.8 and p5>=.8


def test_evidence_and_flags():
    job=dict(title='Software Engineer',description='Python SQL. Pay a registration fee',
             matched=['Python'],missing=['SQL'],score=60)
    row=w.enrich(job,dict(level='any',min_monthly_inr=0,evidence='Built with Python'))
    assert row['score']==65 and row['evidence_skills']==['Python']
    assert w.fit_warnings(row,{})


if __name__=='__main__':
    print('Precision, recall, P@5', evaluate())
