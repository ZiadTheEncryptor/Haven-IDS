"""Google Apps Script recovery. Only the one-way digest of a reset code is persisted."""
import hashlib
import json
import logging
import re
import secrets
import httpx
import time
import hmac
from fastapi import HTTPException
from cryptography.fernet import InvalidToken

SCHEMA = """
CREATE TABLE IF NOT EXISTS security_mail(name TEXT PRIMARY KEY,recipient BLOB NOT NULL,enabled_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS security_sends(account BLOB,recipient BLOB,sent INTEGER);

CREATE TABLE IF NOT EXISTS recovery(name TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    reset_hash BLOB UNIQUE, expires INTEGER, requested INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS builtin_passwords(name TEXT PRIMARY KEY, salt BLOB, password_hash BLOB);
CREATE TABLE IF NOT EXISTS verified_email(name TEXT PRIMARY KEY,email TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS activation(name TEXT PRIMARY KEY,session BLOB,previous TEXT,
    email TEXT,code BLOB,sent INTEGER,expires INTEGER);
CREATE TABLE IF NOT EXISTS delivery_log(account BLOB,recipient BLOB,sent INTEGER);
CREATE TABLE IF NOT EXISTS mail_delivery(id INTEGER PRIMARY KEY CHECK(id=1), config BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS email_changes(name TEXT PRIMARY KEY, old TEXT, session BLOB,
    code BLOB, ticket BLOB, sent INTEGER, expires INTEGER);
CREATE TABLE IF NOT EXISTS settings_resets(name TEXT PRIMARY KEY,session BLOB,email TEXT,
    first_email INTEGER,code BLOB,ticket BLOB,config BLOB,sent INTEGER,expires INTEGER);
CREATE TABLE IF NOT EXISTS recovery_limits(bucket TEXT PRIMARY KEY, start INTEGER, hits INTEGER);
"""


def address(value):
    value=value.strip().lower()
    local,_,domain=value.partition("@")
    if (len(value)>254 or len(local)>64 or not re.fullmatch(r"[a-z0-9_+%.'-]+",local)
            or local.startswith(".") or local.endswith(".") or ".." in local
            or "." not in domain or not domain.split(".")[-1].isalpha()
            or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?",x) for x in domain.split("."))):
        raise HTTPException(422,"Enter a valid email address.")
    return value


def bind(db,name,email):
    if not db.execute("insert or ignore into recovery(name,email) values(?,?)",(name,address(email))).rowcount:
        raise HTTPException(409,"This account or email is already linked.")


def change_email(db,name,email):
    email=address(email)
    if db.execute("select 1 from recovery where email=? and name<>?",(email,name)).fetchone():
        raise HTTPException(409,"This email is already in use.")
    previous=db.execute("select email from recovery where name=?",(name,)).fetchone()
    if previous and previous[0]==email:
        raise HTTPException(422,"Enter a different email address.")
    db.execute("delete from security_mail where name=?",(name,))
    db.execute("delete from activation where name=?",(name,))
    db.execute("delete from settings_resets where name=?",(name,))
    db.execute("delete from email_changes where name=?",(name,))
    db.execute("""insert into recovery(name,email) values(?,?)
        on conflict(name) do update set email=excluded.email,reset_hash=NULL,expires=NULL,requested=0""",
        (name,email))


def limit(store,bucket,maximum):
    now=int(time.time())
    with store.db() as db:
        db.execute("begin immediate")
        db.execute("delete from recovery_limits where start<=?",(now-600,))
        db.execute("insert into recovery_limits values(?,?,1) on conflict(bucket) do update set hits=hits+1",(bucket,now))
        hits=db.execute("select hits from recovery_limits where bucket=?",(bucket,)).fetchone()[0]
    if hits>maximum:
        raise HTTPException(429,"Too many attempts. Try again in 10 minutes.")


def reserve(db,name,email,now):
    local,domain=email.lower().split("@")
    if domain in ("gmail.com","googlemail.com"):
        local,domain=local.split("+")[0].replace(".",""),"gmail.com"
    account=fingerprint(name)
    recipient=fingerprint(local+"@"+domain)
    db.execute("delete from delivery_log where sent<=?",(now-86400,))
    total,users,targets,last=db.execute("""select count(*),sum(account=?),sum(recipient=?),
        max(case when account=? or recipient=? then sent end) from delivery_log""",
        (account,recipient,account,recipient)).fetchone()
    if last is not None and now-last<60:
        raise HTTPException(429,"Wait one minute before requesting another code.")
    if total>=60 or (users or 0)>=6 or (targets or 0)>=6:
        raise HTTPException(429,"Daily email limit reached. Try again later.")
    db.execute("insert into delivery_log values(?,?,?)",(account,recipient,now))


def deliver(deployment,secret,to="",kind="check",code=""):
    if not re.fullmatch(r"[A-Za-z0-9_-]{30,200}",deployment) or not re.fullmatch("[a-f0-9]{64}",secret):
        raise ValueError("Invalid configuration")
    nonce=secrets.token_hex(16)
    payload=json.dumps(dict(to=to,kind=kind,code=code,ts=int(time.time()),nonce=nonce),separators=(",",":"))
    signature=hmac.new(secret.encode(),payload.encode(),hashlib.sha256).hexdigest()
    with httpx.Client(timeout=20,trust_env=False,follow_redirects=False) as client:
        result=client.post(f"https://script.google.com/macros/s/{deployment}/exec",
                           json={"payload":payload,"signature":signature})
        if result.status_code in (302,303):
            url=httpx.URL(result.headers.get("location",""))
            if url.scheme!="https" or url.host!="script.googleusercontent.com" or url.port or url.userinfo:
                raise ValueError("Unexpected redirect")
            result=client.get(url)
        result.raise_for_status()
        if result.json()!={"ok":True,"nonce":nonce}:
            raise ValueError("Missing receipt")


def configure(store,cipher,deployment,secret):
    sender=deployment.strip()
    secret=secret.strip()
    try:
        deliver(sender,secret)
    except (httpx.HTTPError,ValueError,KeyError,TypeError):
        raise HTTPException(502,"Unable to verify Google Apps Script. Check the deployment ID, signing key and network.")
    blob=cipher.encrypt(json.dumps([sender,secret]).encode())
    with store.db() as db:
        db.execute("insert or replace into mail_delivery values(1,?)",(blob,))


def verified(db,name):
    return bool(db.execute("""select 1 from verified_email v join recovery r
        on v.name=r.name and v.email=r.email where r.name=?""",(name,)).fetchone())


def alert_address(db,name):
    if not verified(db,name):
        return None
    return db.execute("select email from recovery where name=?",(name,)).fetchone()[0]


def enable_alerts(store,name,enabled):
    with store.db() as db:
        db.execute("begin immediate")
        db.execute("delete from security_mail where name=?",(name,))
        if enabled:
            email=alert_address(db,name)
            if not email or not db.execute("select 1 from mail_delivery").fetchone():
                raise HTTPException(409,"A verified account email and configured delivery are required.")
            db.execute("insert into security_mail values(?,?,?)",(name,fingerprint(email),time.time()))


def alert_enabled(db,name,ts=None):
    email=alert_address(db,name)
    return bool(email and db.execute("select 1 from security_mail where name=? and recipient=? and enabled_at<=?",
                (name,fingerprint(email),time.time() if ts is None else ts)).fetchone())


def notify_high(store,cipher,name,aid,ts):
    now=int(time.time())
    with store.db() as db:
        db.execute("begin immediate")
        config=db.execute("select config from mail_delivery").fetchone()
        if not config or not alert_enabled(db,name,ts):
            return "off"
        email=alert_address(db,name)
        account,recipient=fingerprint(name),fingerprint(email)
        db.execute("delete from security_sends where sent<=?",(now-86400,))
        total,count,last=db.execute("""select count(*),sum(account=? or recipient=?),
            max(case when account=? or recipient=? then sent end) from security_sends""",
            (account,recipient,account,recipient)).fetchone()
        if total>=15 or (count or 0)>=3 or (last is not None and now-last<600):
            return "limited"
        db.execute("insert into security_sends values(?,?,?)",(account,recipient,now))
    try:
        deployment,secret=json.loads(cipher.decrypt(config[0]))
        deliver(deployment,secret,email,"alert",str(aid))
        return "sent"
    except (httpx.HTTPError,InvalidToken,ValueError):
        return "failed"


def activate_request(store,cipher,name,session,email,ticket=""):
    limit(store,"activate:"+name,6)
    email=address(email)
    now=int(time.time())
    code=f"{secrets.randbelow(100000000):08d}"
    key=fingerprint("activate:"+code)
    with store.db() as db:
        db.execute("begin immediate")
        row=db.execute("select email from recovery where name=?",(name,)).fetchone()
        previous=row[0] if row else ""
        if verified(db,name):
            check_ticket(db,name,session,ticket)
            if email==previous:
                raise HTTPException(422,"Enter a different address.")
        if db.execute("select 1 from recovery where email=? and name<>?",(email,name)).fetchone():
            raise HTTPException(409,"This address is unavailable.")
        config=db.execute("select config from mail_delivery").fetchone()
        if not config:
            raise HTTPException(503,"Email delivery is not set up. Ask the administrator to connect Google Apps Script.")
        if db.execute("select 1 from activation where name=? and sent>?",(name,now-60)).fetchone():
            raise HTTPException(429,"Wait one minute before requesting another code.")
        reserve(db,name,email,now)
        db.execute("insert or replace into activation values(?,?,?,?,?,?,?)",
                   (name,session,previous,email,key,now,now+600))
    try:
        sender,secret=json.loads(cipher.decrypt(config[0]))
        deliver(sender,secret,email,"verify",code)
    except (httpx.HTTPError,InvalidToken,ValueError):
        with store.db() as db:
            db.execute("delete from activation where name=? and code=?",(name,key))
        raise HTTPException(502,"Google Apps Script could not send the verification code.")


def activate(store,name,session,code):
    limit(store,"activate-code:"+name,6)
    with store.db() as db:
        db.execute("begin immediate")
        row=db.execute("""select previous,email from activation where name=? and session=?
                and code=? and expires>?""",(name,session,fingerprint("activate:"+code),int(time.time()))).fetchone()
        if not row:
            raise HTTPException(400,"Invalid or expired verification code.")
        previous,email=row
        current=db.execute("select email from recovery where name=?",(name,)).fetchone()
        if (current[0] if current else "")!=previous:
            raise HTTPException(409,"Account changed. Request another code.")
        if previous!=email:
            change_email(db,name,email)
        db.execute("insert or replace into verified_email values(?,?)",(name,email))
        db.execute("delete from activation where name=?",(name,))


def fingerprint(code):
    return hashlib.sha256(code.strip().upper().encode()).digest()


def request_change(store,cipher,name,session):
    code=secrets.token_hex(5).upper()
    key=fingerprint(code)
    now=int(time.time())
    with store.db() as db:
        db.execute("begin immediate")
        row=db.execute("select email from recovery where name=?",(name,)).fetchone()
        if not row:
            raise HTTPException(409,"Add an email first.")
        config=db.execute("select config from mail_delivery").fetchone()
        if not config:
            raise HTTPException(503,"Ask the administrator to enable email delivery first.")
        current=row[0]
        if db.execute("select 1 from email_changes where name=? and sent>?",(name,now-60)).fetchone():
            raise HTTPException(429,"Please wait one minute before requesting another code.")
        reserve(db,name,current,now)
        db.execute("insert or replace into email_changes values(?,?,?,?,?,?,?)",
                   (name,current,session,key,None,now,now+600))
    try:
        sender,password=json.loads(cipher.decrypt(config[0]))
        deliver(sender,password,current,"change",code)
    except (httpx.HTTPError,InvalidToken,ValueError):
        with store.db() as db:
            db.execute("delete from email_changes where name=? and code=?",(name,key))
        raise HTTPException(502,"Email could not be sent. Check Google Apps Script delivery.")


def verify_change(store,name,session,code):
    limit(store,"verify-email:"+name,5)
    ticket=secrets.token_hex(32)
    with store.db() as db:
        if not db.execute("""update email_changes set code=NULL,ticket=?
              where name=? and session=? and code=? and expires>?
              and old=(select email from recovery where name=?)""",
              (fingerprint(ticket),name,session,fingerprint(code),int(time.time()),name)).rowcount:
            raise HTTPException(400,"Invalid or expired verification code.")
    return ticket


def check_ticket(db,name,session,ticket):
    if not db.execute("""select 1 from email_changes where name=? and session=? and ticket=?
            and expires>? and old=(select email from recovery where name=?)""",
            (name,session,fingerprint(ticket),int(time.time()),name)).fetchone():
        raise HTTPException(403,"Verify your current email first.")


def request_settings_reset(store,cipher,name,session):
    limit(store,"settings-send:"+name,5)
    now=int(time.time())
    code=secrets.token_hex(6).upper()
    key=fingerprint(code)
    with store.db() as db:
        db.execute("begin immediate")
        db.execute("delete from settings_resets where expires<=?",(now,))
        if not verified(db,name):
            raise HTTPException(403,"Verify your email in Settings first.")
        email=db.execute("select email from recovery where name=?",(name,)).fetchone()[0]
        config=db.execute("select config from mail_delivery").fetchone()
        if not config:
            raise HTTPException(503,"Ask the administrator to connect Google Apps Script.")
        if db.execute("select 1 from settings_resets where name=? and sent>?",(name,now-60)).fetchone():
            raise HTTPException(429,"Wait one minute before requesting another code.")
        reserve(db,name,email,now)
        db.execute("insert or replace into settings_resets values(?,?,?,?,?,?,?,?,?)",
                   (name,session,email,0,key,None,None,now,now+900))
    try:
        sender,password=json.loads(cipher.decrypt(config[0]))
        deliver(sender,password,email,"settings",code)
    except (httpx.HTTPError,InvalidToken,ValueError) as exc:
        with store.db() as db:
            db.execute("delete from settings_resets where name=? and code=?",(name,key))
        raise HTTPException(502,"Could not send the code. Check Google Apps Script delivery.")


def verify_settings_reset(store,name,session,code):
    limit(store,"settings-code:"+name,8)
    ticket=secrets.token_hex(32)
    with store.db() as db:
        if not db.execute("""update settings_resets set code=NULL,ticket=?
                where name=? and session=? and code=? and expires>?""",
                (fingerprint(ticket),name,session,fingerprint(code),int(time.time()))).rowcount:
            raise HTTPException(400,"Invalid or expired code.")
    return ticket


def finish_settings_reset(store,name,session,ticket,password):
    from .security import check_password
    check_password(password)
    with store.db() as db:
        db.execute("begin immediate")
        row=db.execute("""select email,first_email,config from settings_resets
            where name=? and session=? and ticket=? and expires>?""",
            (name,session,fingerprint(ticket),int(time.time()))).fetchone()
        if not row:
            raise HTTPException(400,"Verification expired. Request a new code.")
        if not verified(db,name) or not db.execute("select 1 from recovery where name=? and email=?",(name,row[0])).fetchone():
            raise HTTPException(409,"Email changed. Request another code.")
        replace_password(db,name,password)


def send(store,cipher,email):
    now=int(time.time())
    code="".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(16))
    key=fingerprint(code)
    with store.db() as db:
        db.execute("begin immediate")
        row=db.execute("""select r.name from recovery r join verified_email v
            on v.name=r.name and v.email=r.email where r.email=? and r.requested<?""",(email,now-60)).fetchone()
        if not row:
            return
        try:
            reserve(db,row[0],email,now)
        except HTTPException:
            return
        if not db.execute("""update recovery set reset_hash=?,expires=?,requested=?
                where email=? and requested<? and exists (select 1 from verified_email v where v.name=recovery.name and v.email=recovery.email)""",(key,now+900,now,email,now-60)).rowcount:
            return
        blob=db.execute("select config from mail_delivery").fetchone()[0]
    try:
        sender,password=json.loads(cipher.decrypt(blob))
        deliver(sender,password,email,"forgot",code)
    except (httpx.HTTPError,InvalidToken,ValueError):
        with store.db() as db:
            db.execute("update recovery set reset_hash=NULL,requested=0 where reset_hash=?",(key,))
        logging.warning("Google Apps Script recovery delivery failed")


def reset(store,code,password):
    from .security import check_password
    check_password(password)
    key=fingerprint(code)
    with store.db() as db:
        db.execute("begin immediate")
        row=db.execute("select name from recovery where reset_hash=? and expires>? and exists (select 1 from verified_email v where v.name=recovery.name and v.email=recovery.email)",(key,int(time.time()))).fetchone()
        if not row:
            raise HTTPException(400,"This code is invalid or has expired. Request a new one.")
        name=row[0]
        replace_password(db,name,password)


def replace_password(db,name,password):
    from .security import digest
    salt=secrets.token_bytes(16)
    hashed=digest(password,salt)
    if name in ("admin","viewer"):
        db.execute("insert or replace into builtin_passwords values(?,?,?)",(name,salt,hashed))
    else:
        db.execute("update accounts set salt=?,password_hash=? where name=?",(salt,hashed,name))
    db.execute("delete from activation where name=?",(name,))
    db.execute("delete from settings_resets where name=?",(name,))
    db.execute("delete from email_changes where name=?",(name,))
    db.execute("update recovery set reset_hash=NULL,expires=NULL where name=?",(name,))
