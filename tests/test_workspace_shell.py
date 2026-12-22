"""Static shell contract: no original control IDs are removed."""
from html.parser import HTMLParser
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
class Workspace(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids=[]
        self.details=0
        self.bad_details=False
    def handle_starttag(self,tag,attrs):
        values=dict(attrs)
        if 'id' in values:self.ids.append(values['id'])
        if tag=='details':self.details+=1
    def handle_endtag(self,tag):
        if tag=='details':
            self.details-=1
            if self.details<0:self.bad_details=True
def test_shell_contract():
    parser=Workspace()
    page=(ROOT/'static/workspace.html').read_text(encoding='utf-8')
    parser.feed(page)
    assert len(parser.ids)==len(set(parser.ids))
    assert parser.details==0 and not parser.bad_details
    required={'workspaceSidebar','menuToggle','themeToggle','pageTitle','jobFilter','jobScoreFilter','appFilter','appStageFilter','moreJobs','moreApps','home','profile','advanced','scan','runCycle','googleStatus','calendarTest','applyForm','formAssist','save','clear'}
    assert required<=set(parser.ids)
    assert '/static/shell.js' in page
