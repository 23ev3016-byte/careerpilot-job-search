"""Provision and run independent loopback-only beta instances. Never expose directly."""
import argparse, json, os, re, secrets, subprocess, sys
from getpass import getpass
from pathlib import Path
from cryptography.fernet import Fernet

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from private_auth import password_hash

def validate(root, name):
    if not re.fullmatch(r'[a-z][a-z0-9-]{0,31}',name):raise ValueError('Use a short lowercase instance ID')
    if name=='public-catalogue':raise ValueError('Reserved instance ID')
    root=Path(root).expanduser().resolve()
    if root==ROOT or ROOT in root.parents:raise ValueError('Instance storage must be outside the source repository')
    target=root/name
    if target.is_symlink():raise ValueError('Symlink instance directories are not allowed')
    return target

def private_write(path, content):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as f:f.write(content)

def provision(root,name,port,password):
    target=validate(root,name)
    if not 1024<=port<=65535:raise ValueError('Invalid unprivileged port')
    if not 16<=len(password)<=256:raise ValueError('Password must be 16–256 characters')
    target.mkdir(mode=0o700,parents=True,exist_ok=False)
    salt=secrets.token_bytes(16)
    private_write(target/'owner.auth.json',json.dumps({'username':name,'salt':salt.hex(),'hash':password_hash(password,salt)}).encode())
    private_write(target/'vault.key',Fernet.generate_key())
    private_write(target/'library.key',Fernet.generate_key())
    private_write(target/'instance.json',json.dumps({'name':name,'port':port}).encode())
    return target

def instance_env(root,name,shared_catalogue=False):
    target=validate(root,name)
    for filename in ('instance.json','owner.auth.json','vault.key','library.key','workspace.sqlite3','workspace.sqlite3.oauth.enc'):
        if (target/filename).is_symlink():raise ValueError('Symlink files are not allowed')
    config=json.loads((target/'instance.json').read_text())
    port=config['port']
    if config['name']!=name or type(port)!=int or not 1024<=port<=65535:raise ValueError('Invalid instance configuration')
    for filename in ('owner.auth.json','vault.key','library.key'):
        if not (target/filename).is_file():raise ValueError('Missing instance security configuration')
    # Inherit runtime environment, never another workspace's OAuth or encryption config.
    env={k:v for k,v in os.environ.items() if not k.startswith('CAREERPILOT_') and k not in ('GOOGLE_CLIENT_ID','GOOGLE_CLIENT_SECRET')}
    env.update(CAREERPILOT_DB=str(target/'workspace.sqlite3'),
               CAREERPILOT_AUTH_FILE=str(target/'owner.auth.json'),
               CAREERPILOT_VAULT_KEY_FILE=str(target/'vault.key'),
               CAREERPILOT_LIBRARY_KEY_FILE=str(target/'library.key'),
               CAREERPILOT_GOOGLE_REDIRECT=f'http://127.0.0.1:{port}/api/workspace/google/callback',
               CAREERPILOT_AUTO_RESTORE='0')
    if shared_catalogue:
        env['CAREERPILOT_PUBLIC_CACHE_DIR']=str(target.parent/'public-catalogue')
    return port,env

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--root',type=Path,default=Path.home()/'.careerpilot-beta')
    sub=cli.add_subparsers(dest='command',required=True)
    init=sub.add_parser('create');init.add_argument('name');init.add_argument('--port',type=int,required=True)
    run=sub.add_parser('run');run.add_argument('name');run.add_argument('--shared-catalogue',action='store_true')
    args=cli.parse_args()
    try:
        if args.command=='create':
            p=getpass('Instance password: ')
            if p!=getpass('Repeat password: '):raise ValueError('Passwords differ')
            provision(args.root,args.name,args.port,p)
            print('Private beta instance created. Keep its directory and password private.')
        else:
            port,env=instance_env(args.root,args.name,args.shared_catalogue)
            print(f'Private instance: http://127.0.0.1:{port}/workspace',flush=True)
            return subprocess.call([sys.executable,'-m','uvicorn','workspace:app','--host','127.0.0.1','--port',str(port),'--workers','1','--no-access-log','--no-proxy-headers'],cwd=ROOT,env=env)
    except (ValueError,OSError,KeyError) as exc:cli.exit(1,str(exc)+'\n')
if __name__=='__main__':sys.exit(main())
