"""Optional private-instance password guard. No public internet deployment."""
import base64,binascii,hashlib,hmac,json,os,secrets
from pathlib import Path
from getpass import getpass

def password_hash(password,salt):
    return hashlib.scrypt(password.encode('utf-8'),salt=salt,n=16384,r=8,p=1,dklen=32).hex()

def check_header(header,path):
    try:
        config=json.loads(Path(path).read_text(encoding='utf-8'))
        scheme,encoded=header.split(' ',1)
        if scheme.casefold()!='basic' or len(encoded)>2048:return False
        username,password=base64.b64decode(encoded,validate=True).decode('utf-8').split(':',1)
        if len(password)>256:return False
        if not hmac.compare_digest(username.encode(),config['username'].encode()):return False
        salt=bytes.fromhex(config['salt'])
        if len(salt)!=16:return False
        return hmac.compare_digest(password_hash(password,salt),config['hash'])
    except (OSError,ValueError,KeyError,TypeError,AttributeError,binascii.Error):return False

def setup():
    import argparse
    parser=argparse.ArgumentParser(description='Create a password hash for a private CareerPilot instance')
    parser.add_argument('path',type=Path);parser.add_argument('--username',default='owner')
    args=parser.parse_args()
    if not args.username or ':' in args.username:raise SystemExit('Invalid username')
    first=getpass('New private instance password (at least 16 characters): ')
    if not 16<=len(first)<=256 or first!=getpass('Repeat password: '):raise SystemExit('Password too short, long or mismatch')
    salt=secrets.token_bytes(16)
    args.path.parent.mkdir(parents=True,exist_ok=True)
    fd=os.open(args.path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as stream:json.dump({'username':args.username,'salt':salt.hex(),'hash':password_hash(first,salt)},stream)
    print('Password hash file created. Keep it private. Configure CAREERPILOT_AUTH_FILE to enable.')
if __name__=='__main__':setup()
