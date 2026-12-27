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


def spans(text):
    """Every mention as (start, end, canonical name), in order and without overlaps."""
    folded, found = text.casefold(), []
    for name, patterns in PATTERNS.items():
        if any(hint in folded for hint in HINTS[name]):
            found += [(*m.span(), name) for p in patterns for m in p.finditer(text)]
    result = []
    for item in sorted(found, key=lambda s: (s[0], -s[1])):
        if not result or item[0] >= result[-1][1]:
            result.append(item)
    return result


# "Desirable" is left out: some employers use it to head their main requirements.
OPTIONAL_HEADING = re.compile(r'\b(?:nice[ -]to[ -]haves?|good to have|bonus points|bonus if|preferred (?:qualifications|skills|experience|requirements))\b', re.I)
OTHER_HEADING = re.compile(
    r'\b(?:(?:minimum|basic|required|key) (?:qualifications|requirements|skills)|requirements:|responsibilities|must[ -]haves?'
    r"|what you[’']?(?:ll| will) (?:do|bring|need)|who you are|about (?:us|the (?:role|team|company)|you)\b|(?:our )?benefits|perks|compensation|what we offer"
    r'|why (?:join|you)|equal opportunity|how we work|interview process|pay (?:range|transparency)|base salary)', re.I)
OPTIONAL_PHRASE = re.compile(r'\b(?:(?:is|are|would be|as) an? (?:\w+ )?(?:plus|bonus|advantage)|(?:is|are|strongly|highly) preferred|preferred but not required|not required)\b|\bpreferred\s*$', re.I)
BREAK = re.compile(r'(?<!e\.g)(?<!i\.e)\.\s|[;•\n]|\s{3,}')
HEADING_END = re.compile(r'[^\S\n]*:?(?:[^\S\n]*\n|\s{3,})')
SECTION_LIMIT = 1500


def _optional_ranges(text):
    ranges = []
    for heading in OPTIONAL_HEADING.finditer(text):
        if not HEADING_END.match(text, heading.end()):
            # "Nice to have: a clearance" covers one item, not the rest of the list.
            item = BREAK.search(text, heading.end())
            ranges.append((heading.start(), item.start() if item else len(text)))
            continue
        end = OTHER_HEADING.search(text, heading.end())
        ranges.append((heading.start(), min(end.start() if end else len(text), heading.end() + SECTION_LIMIT)))
    start = 0
    for stop in [m.start() for m in BREAK.finditer(text)] + [len(text)]:
        if OPTIONAL_PHRASE.search(text, start, stop):
            ranges.append((start, stop))
        start = stop
    return ranges


def optional_skills(title, description):
    """Skills whose every mention is worded as preferred or a plus. A hint, not a verified requirement."""
    ranges, mentions = _optional_ranges(description), {}
    for start, _, name in spans(description):
        mentions.setdefault(name, []).append(any(a <= start < b for a, b in ranges))
    in_title = set(skills_in(title))
    return [name for name in SKILLS if name in mentions and name not in in_title and all(mentions[name])]


# Wording that marks a skill as central. Section headings such as "Requirements:" do not count:
# most listings put every skill under one, so they say nothing about which skill matters more.
CORE_PHRASE = re.compile(
    r"\b(?:must[ -](?:have|know)|(?<!not )(?<!n[’']t )(?:required|mandatory|essential)\b(?! (?:skills|qualifications|experience)\b)"
    r'|(?:strong|solid|deep|excellent|proven) (?:\w+ )?(?:knowledge|experience|proficiency|understanding|command|grasp|background|expertise) (?:of|in|with)'
    r'|proficien(?:t|cy) (?:in|with)|(?<!become an )expert(?:ise)? (?:in|with))\b', re.I)
# "Python, Go or Java": one of them is enough, so the others are not gaps for someone who has one.
CHOICE = re.compile(r'\b(?:or|either|one of|at least one|one or more|such as|like|similar|e\.g|for example)\b|\w\s?/\s?\w', re.I)
STRONG_BEFORE = re.compile(r'\b(?:strong|solid|expert|advanced)\s+$', re.I)
REPEATED = 3
GENERIC = {'Communication', 'Project Management'}


def explain_fit(title, description, matched, missing):
    """Say in words how a listing fits, and which missing skills it stresses.

    Never changes the score. A gap is called key only with evidence from the listing itself:
    the job title, wording such as "must have", or repeated mentions.
    """
    optional = set(optional_skills(title, description))
    have, gaps = [s for s in matched if s not in optional], [s for s in missing if s not in optional]
    ranges = _optional_ranges(description)
    in_title, stressed, count = set(skills_in(title)), set(), {}
    stops = [0, *(m.end() for m in BREAK.finditer(description)), len(description)]
    mentions = [(start, name) for start, _, name in spans(description)]
    for start, name in mentions:
        if any(a <= start < b for a, b in ranges):
            continue
        count[name] = count.get(name, 0) + 1
        begin = max(s for s in stops if s <= start)
        end = min((s for s in stops if s > start), default=len(description))
        if CHOICE.search(description, begin, end) and any(begin <= at < end and other in matched for at, other in mentions):
            continue
        if CORE_PHRASE.search(description, begin, end) or STRONG_BEFORE.search(description[begin:start]):
            stressed.add(name)
    key = []
    for name in gaps:
        if name in in_title:
            key.append((0, name, 'in the job title'))
        elif name in GENERIC:
            continue
        elif name in stressed:
            key.append((1, name, 'marked as required'))
        elif count.get(name, 0) >= REPEATED:
            key.append((2, name, f'mentioned {count[name]} times'))
    key.sort(key=lambda k: (k[0], -count.get(k[1], 0)))
    key_gaps = [{'skill': name, 'reason': reason} for _, name, reason in key]
    total = len(have) + len(gaps)
    return {'have': len(have), 'total': total, 'key_gaps': key_gaps, 'summary': _fit_sentence(have, gaps, key_gaps)}


def _fit_sentence(have, gaps, key_gaps):
    total = len(have) + len(gaps)
    if not total:
        return 'No known skills found in this listing. Read it in full before you decide.'
    if not gaps:
        if total == 1:
            return f'You have the only skill found in this listing ({have[0]}). That is little to go on, so read it in full.'
        return f'You have all {total} skills found in this listing.'
    lead = f'You match {len(have)} of {total} skills'
    if not key_gaps:
        return lead + '. The listing does not stress any of the missing ones.'
    named = ', '.join(f"{g['skill']} ({g['reason']})" for g in key_gaps[:3])
    more = f' and {len(key_gaps) - 3} more' if len(key_gaps) > 3 else ''
    return f"{lead}, but you miss what this job stresses most: {named}{more}."
