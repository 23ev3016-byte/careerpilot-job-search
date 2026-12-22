"""Copy a trusted CareerPilot SQLite database to a new file, never over live data."""
import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3


def snapshot(source: Path, destination: Path):
    with closing(sqlite3.connect(source.resolve().as_uri()+'?mode=ro', uri=True)) as src:
        src.execute('PRAGMA trusted_schema=OFF')
        tables={row[0] for row in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'settings','applications','jobs','outreach','audit'} <= tables:
            raise ValueError('Expected a CareerPilot database')
        os.close(os.open(destination,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600))
        try:
            with closing(sqlite3.connect(destination)) as dst:
                src.backup(dst)
                dst.execute('PRAGMA trusted_schema=OFF')
                if dst.execute('PRAGMA integrity_check').fetchall()!=[('ok',)] or dst.execute('PRAGMA foreign_key_check').fetchone():
                    raise ValueError('Snapshot failed integrity checks')
        except BaseException:
            destination.unlink(missing_ok=True)
            raise


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source',type=Path)
    cli.add_argument('destination',type=Path)
    args=cli.parse_args()
    snapshot(args.source,args.destination)
    print('Verified SQLite copy created. Protect this file as private data.')
