"""Layout of resume drafts. The PDF is written by hand; no real resume is used."""
import io
import pytest
from docx import Document
import resume_draft as d
from app import parse_resume
from skills import spans


def pdf(rows, links=()):
    """rows: (x, y, font, text). F1 regular, F2 bold."""
    ops = ''.join(f'BT /{f} 10 Tf 1 0 0 1 {x} {y} Tm ({t}) Tj ET\n' for x, y, f, t in rows).encode()
    notes = ' '.join(f'<</Type/Annot/Subtype/Link/Rect[{r}]/A<</S/URI/URI({u})>>>>' for r, u in links)
    parts = ['<</Type/Catalog/Pages 2 0 R>>', '<</Type/Pages/Kids[3 0 R]/Count 1>>',
             f'<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Annots[{notes}]/Resources<</Font<</F1 5 0 R/F2 6 0 R>>>>>>',
             f'<</Length {len(ops)}>>\nstream\n{ops.decode()}endstream', '<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>', '<</Type/Font/Subtype/Type1/BaseFont/Helvetica-Bold>>']
    out, at = b'%PDF-1.4\n', []
    for n, part in enumerate(parts, 1):
        at.append(len(out))
        out += f'{n} 0 obj\n{part}\nendobj\n'.encode()
    table = ''.join(f'{x:010d} 00000 n \n' for x in at)
    return out + f'xref\n0 7\n0000000000 65535 f \n{table}trailer<</Size 7/Root 1 0 R>>\nstartxref\n{len(out)}\n%%EOF'.encode()


LONG = 'Built a scheduler in Python that keeps every flat under its supply limit and checks the plan again'
ROWS = [(230, 800, 'F2', 'ASHA RAO'), (37, 780, 'F2', 'EDUCATION'), (37, 765, 'F2', 'Example Institute'), (500, 765, 'F1', '2023 - 2027'),
        (37, 745, 'F2', 'PROJECTS'), (37, 730, 'F2', 'Load Scheduler'), (480, 730, 'F1', 'Code'),
        (48, 716, 'F1', LONG), (48, 703, 'F1', 'every five minutes.'), (48, 689, 'F1', 'Wrote 40 tests.'),
        (37, 670, 'F2', 'AWARDS WON'), (37, 655, 'F1', 'Languages: Python, SQL')]


def shape(blocks):
    return [(b['kind'], d.content(b)) for b in blocks]


def test_pdf_layout_is_rebuilt_and_links_are_kept():
    data = pdf(ROWS, [('478 728 505 741', 'https://github.com/example'), ('37 653 90 665', 'javascript:alert(1)')])
    blocks = d.build(data, '.pdf', parse_resume(data, '.pdf'))
    assert shape(blocks) == [('name', 'ASHA RAO'), ('heading', 'EDUCATION'), ('text', 'Example Institute\t2023 - 2027'), ('heading', 'PROJECTS'), ('text', 'Load Scheduler\tCode'),
                             ('bullet', LONG + ' every five minutes.'), ('bullet', 'Wrote 40 tests.'), ('heading', 'AWARDS WON'), ('text', 'Languages: Python, SQL')]
    assert [r[3] for b in blocks for r in b['runs'] if r[3]] == ['https://github.com/example']
    doc = Document(d.write(blocks, {'Python'}, spans, 'Skills relevant to this role: Python'))
    assert [p.text for p in doc.paragraphs][:3] == ['ASHA RAO', 'Skills relevant to this role: Python', 'EDUCATION']
    assert doc.paragraphs[6].style.name == 'List Bullet'
    assert [r.text for r in doc.paragraphs[6].runs if r.bold] == ['Python']
    assert [h.address for p in doc.paragraphs for h in p.hyperlinks] == ['https://github.com/example']


def test_heading_stored_before_the_name_is_put_back():
    data = pdf([(37, 780, 'F2', 'EDUCATION'), (230, 800, 'F2', 'Asha Rao'), (37, 765, 'F1', 'Example Institute, Pune')])
    assert shape(d.build(data, '.pdf', parse_resume(data, '.pdf')))[:2] == [('name', 'Asha Rao'), ('heading', 'EDUCATION')]


def test_layout_is_refused_when_text_would_change():
    data = pdf(ROWS)
    assert d.build(data, '.pdf', parse_resume(data, '.pdf') + ' lost') is None
    assert d.build(b'not a pdf', '.pdf', 'text') is None


@pytest.mark.parametrize('text', ['Asha\n• Built a tool\n● Wrote tests', 'One line only', '•\n•', 'Skills\nPython\n\nSkills\nSQL', 'संदीप\nशिक्षा\nबी.टेक 2024'])
def test_plain_text_never_loses_words(text):
    assert d.words_only(''.join(map(d.content, d.plain(text)))) == d.words_only(text)
    Document(d.write(d.plain(text), set(), spans))


def test_word_lists_bold_and_dates():
    doc = Document()
    doc.add_paragraph('Asha Rao')
    doc.add_paragraph('Projects')
    p = doc.add_paragraph()
    p.add_run('Load Scheduler').bold = True
    p.add_run(' Nov 2025 – Present')
    doc.add_paragraph('Built a tool', style='List Bullet')
    doc.add_paragraph('School A 2022\nSchool B').runs[0].italic = True
    out = io.BytesIO()
    doc.save(out)
    data = out.getvalue()
    blocks = d.build(data, '.docx', parse_resume(data, '.docx'))
    assert shape(blocks) == [('name', 'Asha Rao'), ('heading', 'Projects'), ('text', 'Load Scheduler\tNov 2025 – Present'), ('bullet', 'Built a tool'),
                             ('text', 'School A\t2022'), ('text', 'School B')]
    assert blocks[2]['runs'][0][:2] == ['Load Scheduler', True]


def test_saved_resume_keeps_its_layout(tmp_path, monkeypatch):
    from cryptography.fernet import Fernet
    from fastapi.testclient import TestClient
    import workspace as w
    key = tmp_path / 'k'
    key.write_bytes(Fernet.generate_key())
    monkeypatch.setenv('CAREERPILOT_LIBRARY_KEY_FILE', str(key))
    monkeypatch.setattr(w, 'DB', tmp_path / 'r.sqlite3')
    with w.db() as c:
        c.execute('INSERT INTO jobs VALUES(?,?,?,1)', ('j', w.dumps({'id': 'j', 'title': 'Engineer', 'company': 'x', 'description': 'Python'}), w.now()))
    client = TestClient(w.app, headers={'X-CareerPilot': 'local'})
    saved = client.post('/api/workspace/private-library/resume', data={'label': 'a', 'confirm': 'true', 'days': '7'}, files={'resume': ('cv.pdf', pdf(ROWS))}).json()['id']
    r = client.post('/api/workspace/resume-docx', data={'job_id': 'j', 'library_id': saved})
    assert 'List Bullet' in {p.style.name for p in Document(io.BytesIO(r.content)).paragraphs}
    # Records saved before layouts existed hold only text.
    import library_store
    old = library_store.add_record('resume', {'label': 'old', 'text': 'Asha\nSkills\nPython'}, 7, True)['id']
    assert client.post('/api/workspace/resume-docx', data={'job_id': 'j', 'library_id': old}).status_code == 200
