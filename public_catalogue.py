"""Optional shared cache of public ATS responses only; trusted local beta processes."""
import json,os,re,sqlite3,time
from contextlib import contextmanager,closing
from datetime import datetime,timezone
from pathlib import Path
import tenancy

TTL=300
MAX_ENTRY=2*1024*1024
MAX_TOTAL=24*1024*1024
MAX_BOARDS=120
PUBLIC_FIELDS=('id','company','title','location','description','url','source','employment_type','published_at','provider_updated_at')

@contextmanager
def connection(directory):
    root=Path(directory).expanduser().resolve()
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    path=root/'public-catalogue-v1.sqlite3'
    if path.is_symlink():raise ValueError('Cache symlink not allowed')
    with closing(sqlite3.connect(path,timeout=2)) as c, c:
            tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if tables-{'board_cache'}:raise ValueError('Not a public catalogue database')
            c.execute('CREATE TABLE IF NOT EXISTS board_cache(board TEXT PRIMARY KEY,fetched REAL NOT NULL,payload TEXT NOT NULL,nbytes INTEGER NOT NULL)')
            yield c

def metadata(stamp,cached):
    return {'fetched_at':datetime.fromtimestamp(stamp,timezone.utc).isoformat(),'cached':cached}

def fetch_public(board,fetcher,directory=None,clock=time.time):
    """Return public rows and provenance. Never serve expired data on provider failure."""
    board=board.strip().lower()
    if not re.fullmatch(r'(greenhouse|lever|ashby):[a-z0-9][a-z0-9_-]{0,79}',board):raise ValueError('Invalid public board')
    directory=directory if directory is not None else os.environ.get('CAREERPILOT_PUBLIC_CACHE_DIR')
    if directory is None and tenancy.multi_user():directory=tenancy.accounts_dir()/'public-catalogue'
    stamp=clock()
    if directory:
        try:
            with connection(directory) as c:
                row=c.execute('SELECT fetched,payload FROM board_cache WHERE board=?',(board,)).fetchone()
            if row and 0<=stamp-row[0]<TTL:
                rows=json.loads(row[1])
                if isinstance(rows,list):return rows,metadata(row[0],True)
        except (sqlite3.Error,OSError,ValueError,TypeError):pass
    rows=fetcher(board)
    stamp=clock()
    if directory:
        # Cache projection excludes ranking, profile, contact and application fields.
        safe=[{k:j[k] for k in PUBLIC_FIELDS if k in j} for j in rows]
        payload=json.dumps(safe,ensure_ascii=False,separators=(',',':'))
        size=len(payload.encode('utf-8'))
        if size<=MAX_ENTRY:
            try:
                with connection(directory) as c:
                    c.execute('BEGIN IMMEDIATE')
                    c.execute('DELETE FROM board_cache WHERE fetched<=? OR fetched>?',(stamp-TTL,stamp))
                    c.execute('INSERT INTO board_cache VALUES(?,?,?,?) ON CONFLICT(board) DO UPDATE SET fetched=excluded.fetched,payload=excluded.payload,nbytes=excluded.nbytes',(board,stamp,payload,size))
                    count,total=c.execute('SELECT COUNT(*),COALESCE(SUM(nbytes),0) FROM board_cache').fetchone()
                    while count>MAX_BOARDS or total>MAX_TOTAL:
                        key,nbytes=c.execute('SELECT board,nbytes FROM board_cache ORDER BY fetched,board LIMIT 1').fetchone()
                        c.execute('DELETE FROM board_cache WHERE board=?',(key,))
                        count-=1;total-=nbytes
            except (sqlite3.Error,OSError,ValueError):pass
    return rows,metadata(stamp,False)
