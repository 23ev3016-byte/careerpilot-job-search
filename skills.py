"""Skill mention detection for job descriptions and resumes.

Most names are matched as whole words in any case. Names that are also everyday
words (Go, Excel, React) need the usual capitalisation and a context that is not
ordinary prose. Aliases map common spellings to one canonical name.
"""
import re

SKILLS = ['Python','Java','JavaScript','TypeScript','C++','C#','SQL','React','Next.js','Node.js','FastAPI','Flask','Django','AWS','Azure','GCP','Docker','Kubernetes','Linux','Git','Machine Learning','Deep Learning','NLP','TensorFlow','PyTorch','MATLAB','Simulink','Embedded Systems','PCB Design','Power Systems','Electrical Engineering','Excel','Power BI','Tableau','Data Analysis','Communication','Project Management','REST API','HTML','CSS','Go','Rust','FPGA','Verilog','VHDL','AutoCAD','PLC','SCADA','Computer Vision','PostgreSQL','MongoDB','Redis','Spark','Pandas','NumPy','Figma','Salesforce','SAP','Accounting','Financial Modeling','Digital Marketing']

# Spellings that mean exactly the same thing. Related but different skills do not belong here.
ALIASES = {
    'React': ['ReactJS', 'React.js'],
    'Next.js': ['NextJS'],
    'Node.js': ['NodeJS'],
    'AWS': ['Amazon Web Services'],
    'Azure': ['Microsoft Azure'],
    'GCP': ['Google Cloud Platform', 'Google Cloud'],
    'Kubernetes': ['K8s'],
    'NLP': ['Natural Language Processing'],
    'Embedded Systems': ['Embedded System'],
    'PCB Design': ['PCB Designing', 'PCB Layout'],
    'Power Systems': ['Power System'],
    'Excel': ['MS Excel', 'Microsoft Excel', 'MS-Excel'],
    'Power BI': ['PowerBI'],
    'REST API': ['REST APIs', 'RESTful API', 'RESTful APIs'],
    'Go': ['Golang', 'Go-lang'],
    'PostgreSQL': ['Postgres'],
    'Financial Modeling': ['Financial Modelling'],
}

# Capitalised use that is still prose: "Go-to-Market", "Go onsite", "Excel in a fast-paced team".
PROSE = {
    'Go': r'(?<!-)Go(?!\s*-|\s+(?:to|live|beyond|above|onsite|on-site|deep|deeper|the|through|further|ahead|out|into|from|back|where|get|make|build)\b)',
    'Excel': r'Excel(?!\s+(?:in|at|as|when|under|within|by|through|across|both|with(?!\s+(?:VBA|macros)))\b)',
    'React': r'React(?!\s+(?:to|quickly|swiftly|appropriately|fast)\b)',
}
# Lower case counts only as a whole list item, as in a resume line "python, excel, sql".
LIST_ITEM = r'(?:(?<=[,;|/•:(])|(?<=[,;|/•:(]\s)|^[ \t]*)%s(?=[ \t]*(?:[,;|/)]|$))'


def _bounded(name):
    return r'(?<![\w+])' + re.escape(name) + r'(?![\w+])'


def _compile(name):
    patterns = [re.compile('|'.join(_bounded(n) for n in sorted(ALIASES.get(name, []) + ([] if name in PROSE else [name]), key=len, reverse=True)), re.I)]
    if name in PROSE:
        patterns.append(re.compile(r'(?<![\w+])' + PROSE[name] + r'(?![\w+])'))
        patterns.append(re.compile(LIST_ITEM % name.lower(), re.M))
    return patterns


PATTERNS = {name: _compile(name) for name in SKILLS}
CANONICAL = {spelling.casefold(): name for name in SKILLS for spelling in [name, *ALIASES.get(name, [])]}


# Plain substring checks are far cheaper than the expressions and rule out most names.
HINTS = {name: [n.casefold() for n in [name, *ALIASES.get(name, [])]] for name in SKILLS}


def skills_in(text):
    folded = text.casefold()
    return [name for name, patterns in PATTERNS.items()
            if any(hint in folded for hint in HINTS[name]) and any(p.search(text) for p in patterns)]


def canonical(name):
    """Comparison key for a skill the candidate typed, so 'golang' equals 'Go'."""
    key = name.strip().casefold()
    return CANONICAL.get(key, key).casefold()
