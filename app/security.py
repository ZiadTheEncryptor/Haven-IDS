import os
import secrets
import hashlib
import hmac
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
import ipaddress
import jwt
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException, Request

KEY = secrets.token_bytes(48)
SALT = secrets.token_bytes(16)


def digest(value, salt=SALT):
    return hashlib.scrypt(value.encode(), salt=salt,n=16384,r=8,p=1)


def accounts():
    users = {}
    for name in ("admin","viewer"):
        password = os.environ.pop(name.upper()+"_PASSWORD")
        if len(password)<14:
            raise RuntimeError("Use passwords with 14+ characters")
        users[name] = digest(password)
    return users


def role(name):
    return name if name in ("admin","viewer") else "user"


def check_password(password):
    if (len(password)<8 or not re.search("[A-Z]", password)
            or not any(unicodedata.category(c)[0] in "PS" for c in password)):
        raise HTTPException(422,"Use at least 8 characters, one uppercase letter (A–Z) and one special character.")


def register(store, name, password,email):
    if not re.fullmatch(r"[a-z0-9_.-]{3,30}", name):
        raise HTTPException(422,"Use 3–30 English letters, digits, dots, underscores or hyphens.")
    check_password(password)
    if name in ("admin","viewer","automatic"):
        raise HTTPException(409,"Username unavailable")
    salt = secrets.token_bytes(16)
    hashed = digest(password, salt)
    with store.db() as db:
        if not db.execute("insert or ignore into accounts values(?,?,?)",(name,salt,hashed)).rowcount:
            raise HTTPException(409,"Username unavailable")
        from .recovery import bind
        bind(db,name,email)


def credentials(store,users,name):
    builtin=name in ("admin","viewer")
    table="builtin_passwords" if builtin else "accounts"
    with store.db() as db:
        row=db.execute(f"select salt,password_hash from {table} where name=?", (name,)).fetchone()
    return tuple(row) if row else (SALT,users.get(name))


def login(store, users, name, password):
    salt, expected=credentials(store,users,name)
    if not hmac.compare_digest(digest(password,salt),expected or b""):
        raise HTTPException(401,"Incorrect username or password. Please try again.")
    return jwt.encode({"sub":name,"iat":datetime.now(timezone.utc),"jti":secrets.token_hex(16),"version":salt.hex(),"exp":datetime.now(timezone.utc)+timedelta(hours=2)},KEY,algorithm="HS256")


def session_name(request):
    tab=request.headers.get("x-haven-tab")
    if tab is None:
        return "session"  # Non-browser integration clients
    if not re.fullmatch("[0-9a-f-]{36}",tab):
        raise HTTPException(400,"Invalid tab")
    return "__Host-haven-"+tab


def user(request: Request):
    try:
        claims=jwt.decode(request.cookies.get(session_name(request),""),KEY,algorithms=["HS256"])
        if hasattr(request,"state"):
            request.state.signed_in=claims["iat"]
        name=claims["sub"]
        salt,_=credentials(request.app.state.accounts,{},name)
        if claims.get("version")!=salt.hex():
            raise HTTPException(401,"Sign in again")
        return name
    except jwt.InvalidTokenError:
        raise HTTPException(401,"Sign in again")


def operator(request: Request):
    name = user(request)
    if name == "viewer":
        raise HTTPException(403,"Read-only account")
    return name


def tls(root):
    cert, key = Path(root)/"localhost.crt", Path(root)/"localhost.key"
    current = x509.load_pem_x509_certificate(cert.read_bytes()) if cert.exists() else None
    hosts = x509.SubjectAlternativeName([x509.DNSName("haven.local"), x509.DNSName("localhost"),
                                         x509.IPAddress(ipaddress.ip_address("127.0.0.1"))])
    if (not current or not key.exists() or current.not_valid_after_utc <= datetime.now(timezone.utc)
            or current.extensions.get_extension_for_class(x509.SubjectAlternativeName).value != hosts):
        private = rsa.generate_private_key(public_exponent=65537,key_size=2048)
        name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,"haven.local")])
        now = datetime.now(timezone.utc)
        signed = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                  .public_key(private.public_key()).serial_number(x509.random_serial_number())
                  .not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(days=365))
                  .add_extension(hosts,critical=False)
                  .add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True)
                  .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]),critical=False)
                  .sign(private,hashes.SHA256()))
        key.write_bytes(private.private_bytes(serialization.Encoding.PEM,
                        serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
        key.chmod(0o600)
        cert.write_bytes(signed.public_bytes(serialization.Encoding.PEM))
    return str(cert),str(key)
