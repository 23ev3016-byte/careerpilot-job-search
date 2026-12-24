"""Rebuild the structure of a resume so the Word draft keeps headings, bullets, dates and links.

A block is {'kind': 'name'|'top'|'heading'|'bullet'|'text', 'runs': [[text, bold, italic, url], ...]}.
A tab inside a run marks text that belongs at the right margin. Only layout is inferred: `same_words`
rejects any result whose characters differ from the plain extracted text.
"""
import io, re
from collections import Counter
from app import safe_url

HEADINGS = {'summary', 'professional summary', 'profile', 'objective', 'career objective', 'education', 'skills', 'technical skills', 'work experience', 'experience',
            'professional experience', 'projects', 'academic projects', 'personal projects', 'certifications', 'achievements', 'publications', 'awards', 'internships',
            'languages', 'activities', 'research', 'training', 'positions of responsibility', 'extracurricular activities', 'coursework', 'relevant coursework',
            'certifications & achievements', 'achievements & certifications', 'skills & interests', 'interests', 'leadership', 'volunteering', 'hobbies'}
GLYPH = re.compile(r'^\s*[•●○◦▪■‣∙·\uf0b7\u2043➢➤]\s*')
MONTH = r'(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?'
DATE = re.compile(rf'\s+((?:{MONTH}\s+)?(?:19|20)\d\d(?:\s*[-–—]\s*(?:(?:{MONTH}\s+)?(?:19|20)\d\d|present|current|ongoing))?)$', re.I)
# Helvetica character widths in thousandths; close enough to tell a full line from a short one.
WIDTH = dict(zip(map(chr, range(32, 127)), [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278] + [556] * 10 + [278, 278, 584, 584, 584, 556, 1015,
    667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333,
    556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584]))


def is_heading(text):
    return re.sub(r'\s+', ' ', text).strip().rstrip(':- ').casefold() in HEADINGS


LABEL = re.compile(r'[A-Z][^:.]{1,40}: ')  # "Languages: ..." starts a new line, never continues one


def words_only(text):
    return re.sub(r'[\s•●○◦▪■‣∙·\uf0b7\u2043➢➤]+', '', text)


def content(block):
    return ''.join(run[0] for run in block['runs'])


def same_words(blocks, text):
    """Every character is still there. Whole lines may move, so the order is not compared."""
    return Counter(words_only(''.join(map(content, blocks)))) == Counter(words_only(text))


def width(text, size, font):
    return sum(WIDTH.get(c, 556) for c in text) * size / 1000 * (.88 if 'Times' in font else 1)


def clean(runs):
    """Collapse spaces, drop empty ends and merge equal neighbours. Tabs stay."""
    out = []
    for text, *style in runs:
        text = re.sub(r'[^\S\t]+', ' ', text)
        if out and out[-1][0][-1:] in ' \t':
            text = text.lstrip(' ')
        if not text:
            continue
        if out and (out[-1][1:] == style or not text.strip()):
            out[-1][0] += text
        else:
            out.append([text, *style])
    while out and not out[0][0].strip():
        out.pop(0)
    while out and not out[-1][0].strip():
        out.pop()
    if out:
        out[0][0] = out[0][0].lstrip()
        out[-1][0] = out[-1][0].rstrip()
    return out


def date_right(block):
    """Move a date at the end of a short line to the right margin."""
    text = content(block)
    last = block['runs'][-1]
    found = DATE.search(text)
    if block['kind'] == 'text' and '\t' not in text and found and len(text) <= 110 and found.start() > 3 and not text[:found.start()].endswith((' in', ' of', ',')):
        size = len(found.group(0))
        if len(last[0]) >= size:
            last[0] = last[0][:-size] + '\t' + found.group(1)
    return block


def from_lines(rows):
    """Plain text: only marks that are written in it can be used."""
    blocks, long_line = [], 0
    for raw in rows:
        text = re.sub(r'\s+', ' ', raw).strip()
        if not text:
            continue
        glyph, body = GLYPH.match(text), GLYPH.sub('', text)
        if not body:
            continue
        if blocks and not glyph and long_line >= 80 and text[0].islower() and blocks[-1]['kind'] != 'heading':
            blocks[-1]['runs'][0][0] += ' ' + text  # a wrapped sentence
        else:
            blocks.append({'kind': 'heading' if is_heading(text) else 'bullet' if glyph else 'text', 'runs': [[body, False, False, '']]})
        long_line = len(text)
    return finish(blocks)


def finish(blocks):
    # Where the known headings are in capitals, other short lines in capitals are headings too.
    if sum(b['kind'] == 'heading' and content(b).isupper() for b in blocks) >= 2:
        for b in blocks[1:]:
            text = content(b)
            if b['kind'] == 'text' and text.isupper() and 6 <= len(text) <= 45 and not re.search(r'[\d@|\t]', text):
                b['kind'] = 'heading'
    first = next((n for n, b in enumerate(blocks) if b['kind'] == 'heading'), None)
    for n, b in enumerate(blocks[:first if first and first <= 8 else 1]):
        if n == 0 and len(content(b)) <= 100 and '@' not in content(b):
            b['kind'] = 'name'
        elif first and first <= 8 and b['kind'] == 'text':
            b['kind'] = 'top'
    return [date_right(b) for b in blocks]


def from_docx(data):
    from docx import Document
    doc, blocks = Document(io.BytesIO(data)), []
    for p in doc.paragraphs:
        parts = [[r.text, bool(r.bold), bool(r.italic), ''] for r in p.runs]
        if ''.join(r[0] for r in parts) != p.text:
            parts = [[p.text, False, False, '']]  # links are outside the normal runs
        listed = p.style.name.startswith('List') or (p._p.pPr is not None and p._p.pPr.numPr is not None)
        rows = [[]]  # a manual line break starts a new line
        for text, *look in parts:
            for n, piece in enumerate(text.split('\n')):
                if n:
                    rows.append([])
                rows[-1].append([piece, *look])
        for n, runs in enumerate(filter(None, map(clean, rows))):
            text = ''.join(r[0] for r in runs)
            glyph = bool(GLYPH.match(runs[0][0]))
            if glyph:
                runs[0][0] = GLYPH.sub('', runs[0][0])
            blocks.append({'kind': 'heading' if is_heading(text) else 'bullet' if glyph or listed and not n else 'text', 'runs': clean(runs)})
    cells = [c.text for t in doc.tables for r in t.rows for c in r.cells]
    blocks += [{'kind': 'heading' if is_heading(x) else 'text', 'runs': [[x, False, False, '']]} for c in cells for x in map(str.strip, c.splitlines()) if x]
    return finish([b for b in blocks if b['runs']])


def pdf_lines(page):
    """Lines in reading order: runs with style and link, left edge, height on the page, size and right edge."""
    links = []
    for a in page.get('/Annots') or []:
        a = a.get_object()
        target = a.get('/A')
        uri = str(target.get_object().get('/URI', '')) if target else ''
        if a.get('/Rect') and (safe_url(uri) or re.fullmatch(r'mailto:[\w.+-]+@[\w.-]+', uri)):
            x0, y0, x1, y1 = map(float, a['/Rect'])
            links.append((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1), uri))
    lines, line = [], []

    def close():
        nonlocal line
        parts = [p for p in line if p[0].strip()]
        if parts:
            runs, edge, gap = [], None, False
            for text, x, y, size, font in line:
                if not text.strip():
                    runs.append([text, False, False, ''])
                    continue
                shown = text.strip()
                if edge is not None and x - edge > 30 and not gap:
                    gap = True
                    runs.append(['\t', False, False, ''])
                    text = text.lstrip()
                wide = width(shown, size, font)
                middle = x + wide / 2
                uri = next((u for x0, y0, x1, y1, u in links if x0 - 2 <= middle <= x1 + 2 and y0 - 3 <= y + size / 4 <= y1 + 3), '') if re.search(r'\w', shown) else ''
                runs.append([text, 'Bold' in font, 'Italic' in font or 'Oblique' in font, uri])
                edge = x + wide
            lines.append({'runs': clean(runs), 'x': parts[0][1], 'y': parts[0][2], 'size': parts[0][3], 'right': edge})
        line = []

    def visit(text, cm, tm, font, size):
        x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
        scale = abs(tm[3] * cm[3]) or 1
        name = str((font or {}).get('/BaseFont', ''))
        for n, part in enumerate(text.split('\n')):
            if n:
                close()
            if part:
                line.append((part, x, y, size * scale, name))
    page.extract_text(visitor_text=visit)
    close()
    return lines


def from_pdf(data):
    from pypdf import PdfReader
    blocks = []
    for page in PdfReader(io.BytesIO(data)).pages:
        rows = pdf_lines(page)
        if not rows:
            continue
        # Some files store the first heading before the name that is printed above it.
        lower = next((n for n, r in enumerate(rows) if n and r['y'] < rows[0]['y']), len(rows))
        if 1 < lower <= 6 and is_heading(''.join(x[0] for x in rows[0]['runs'])):
            rows.insert(lower - 1, rows.pop(0))
        body = [r for r in rows if len(''.join(x[0] for x in r['runs'])) > 20] or rows
        lefts = Counter(round(r['x']) for r in body)
        margin = min(x for x, n in lefts.items() if n >= 2 or len(lefts) == 1) if any(n >= 2 for n in lefts.values()) else min(lefts)
        right = max(r['right'] for r in rows if '\t' not in ''.join(x[0] for x in r['runs'])) if any('\t' not in ''.join(x[0] for x in r['runs']) for r in rows) else 0
        previous = None
        waiting = False
        for r in rows:
            text = ''.join(x[0] for x in r['runs'])
            glyph = bool(GLYPH.match(text))
            if glyph:
                r['runs'][0][0] = GLYPH.sub('', r['runs'][0][0])
                r['runs'] = clean(r['runs'])
                if not r['runs']:
                    waiting = True
                    continue
            indent = r['x'] - margin
            before = content(blocks[-1]) if blocks and previous else ''
            wrapped = (previous and not glyph and not waiting and not is_heading(text) and not LABEL.match(text) and blocks[-1]['kind'] != 'heading' and '\t' not in before and '\t' not in text
                       and abs(previous['size'] - r['size']) < .6 and 0 < previous['y'] - r['y'] <= 1.6 * r['size']
                       and previous['right'] >= margin + .84 * (right - margin) and not before.endswith(('.', '!', '?', ':'))
                       and (abs(previous['x'] - r['x']) < 3 or blocks[-1]['kind'] == 'bullet' or text[0].islower() or r['runs'][0][2]))
            if wrapped:
                blocks[-1]['runs'] = clean(blocks[-1]['runs'] + [[' ', False, False, '']] + r['runs'])
            else:
                kind = 'heading' if is_heading(text) else 'bullet' if glyph or waiting or 5 <= indent <= 40 and not r['runs'][0][2] else 'text'
                blocks.append({'kind': kind, 'runs': r['runs']})
            waiting, previous = False, r
    return finish(blocks)


def build(data, ext, text):
    """Blocks for a resume file, or None when the layout cannot be read without changing the text."""
    try:
        blocks = from_pdf(data) if ext == '.pdf' else from_docx(data) if ext == '.docx' else from_lines(text.splitlines())
        if blocks and same_words(blocks, text):
            return blocks
    except Exception:  # unusual files: the plain draft still works
        pass
    return None


def plain(text):
    blocks = from_lines(text.splitlines())
    if same_words(blocks, text):
        return blocks
    return finish([{'kind': 'heading' if is_heading(x) else 'text', 'runs': [[x, False, False, '']]} for x in map(str.strip, text.splitlines()) if x])


def write(blocks, required, spans, extra=''):
    """A Word file from blocks. Skills in `required` are bold; `extra` goes above the first heading."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
    from docx.opc.constants import RELATIONSHIP_TYPE
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt, RGBColor
    doc = Document()
    doc.core_properties.title, doc.core_properties.author = 'Resume draft', ''
    doc.core_properties.subject = 'Reformatted original resume with role-specific emphasis'
    page = doc.sections[0]
    page.page_width, page.page_height = Inches(8.27), Inches(11.69)
    page.top_margin = page.bottom_margin = Inches(.5)
    page.left_margin = page.right_margin = Inches(.6)
    edge = page.page_width - page.left_margin - page.right_margin

    def style(name, size, before, after):
        s = doc.styles[name]
        s.font.name, s.font.size, s.font.color.rgb = 'Calibri', Pt(size), RGBColor(0x1f, 0x1f, 0x1f)
        fonts = s.element.get_or_add_rPr().get_or_add_rFonts()
        for key in list(fonts.attrib):
            if 'Theme' in key:
                del fonts.attrib[key]
        s.paragraph_format.space_before, s.paragraph_format.space_after, s.paragraph_format.line_spacing = Pt(before), Pt(after), 1
        return s

    def rule(s):
        properties = s.element.get_or_add_pPr()
        for old in properties.findall(qn('w:pBdr')):
            properties.remove(old)
        return properties
    style('Normal', 10, 0, 1.5)
    style('List Bullet', 10, 0, 1.5)
    style('Title', 19, 0, 2).font.bold = True
    rule(doc.styles['Title'])
    style('Heading 2', 11, 7, 3).font.bold = True
    border, bottom = OxmlElement('w:pBdr'), OxmlElement('w:bottom')
    for key, value in (('val', 'single'), ('sz', '6'), ('space', '1'), ('color', '7F7F7F')):
        bottom.set(qn('w:' + key), value)
    border.append(bottom)
    properties = rule(doc.styles['Heading 2'])
    after = [properties.find(qn('w:' + n)) for n in ('shd', 'tabs', 'spacing', 'ind', 'jc', 'outlineLvl')]
    place = next((x for x in after if x is not None), None)
    properties.append(border) if place is None else place.addprevious(border)

    def add(block):
        kind = block['kind']
        p = doc.add_paragraph(style={'name': 'Title', 'heading': 'Heading 2', 'bullet': 'List Bullet'}.get(kind, 'Normal'))
        if kind in ('name', 'top'):
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        text = content(block)
        if '\t' in text:
            p.paragraph_format.tab_stops.add_tab_stop(edge, WD_TAB_ALIGNMENT.RIGHT)
        marks = [(a, b) for a, b, skill in spans(text) if skill in required] if kind in ('top', 'bullet', 'text') else []
        at = 0
        for value, bold, italic, url in block['runs']:
            cuts = sorted({0, len(value)} | {c - at for m in marks for c in m if 0 < c - at < len(value)})
            for a, b in zip(cuts, cuts[1:]):
                run = p.add_run(value[a:b])
                if bold or any(m[0] <= at + a < m[1] for m in marks):
                    run.bold = True
                if italic:
                    run.italic = True
                if url:
                    run.font.color.rgb = RGBColor(0x1f, 0x4e, 0x9e)
                    link = OxmlElement('w:hyperlink')
                    link.set(qn('r:id'), doc.part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True))
                    run._r.addprevious(link)
                    link.append(run._r)
            at += len(value)
        return p
    first = next((n for n, b in enumerate(blocks) if n and b['kind'] == 'heading'), None)
    for n, block in enumerate(blocks):
        if extra and n == first:
            add({'kind': 'top', 'runs': [[extra, False, False, '']]})
        add(block)
    out = io.BytesIO()
    doc.save(out)
    out.seek(0)
    return out
