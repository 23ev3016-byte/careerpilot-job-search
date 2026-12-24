"""Run the public demo with throwaway storage. Holds no real accounts or credentials."""
import base64, os, secrets, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    for name in list(os.environ):  # never inherit a real workspace or its credentials
        if name.startswith(('GOOGLE_CLIENT_', 'CAREERPILOT_')) and name != 'CAREERPILOT_PUBLIC_ORIGIN':
            del os.environ[name]
    data = Path(tempfile.mkdtemp(prefix='careerpilot-demo-'))
    key = data / 'keys' / 'master.key'
    key.parent.mkdir()
    key.write_bytes(base64.urlsafe_b64encode(secrets.token_bytes(32)))
    os.environ.update(CAREERPILOT_DEMO='1', CAREERPILOT_ACCOUNTS_DIR=str(data / 'accounts'), CAREERPILOT_MASTER_KEY_FILE=str(key))
    origin = os.environ.get('CAREERPILOT_PUBLIC_ORIGIN') or os.environ.get('RENDER_EXTERNAL_URL')
    if origin:
        os.environ['CAREERPILOT_PUBLIC_ORIGIN'] = origin
    port = int(os.environ.get('PORT', '8004'))
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    import uvicorn
    print('Public demo:', origin or f'http://127.0.0.1:{port}', flush=True)
    uvicorn.run('workspace:app', host=os.environ.get('BIND_HOST') or ('0.0.0.0' if origin else '127.0.0.1'), port=port, access_log=False, proxy_headers=False, limit_concurrency=80)


if __name__ == '__main__':
    main()
