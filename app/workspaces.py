"""Resolve private workspace IDs within the signed account."""
import csv
import hashlib
import io
import json
import uuid
import re
from pathlib import Path
import unicodedata
from functools import lru_cache
from fastapi import HTTPException
from .lab import Flow, fixture
from .store import Store
from .detection import metrics

# Colon cannot occur in a registered username.
ADMIN_SPACE="admin:personal"


SCHEMA="""
CREATE TABLE IF NOT EXISTS pending_space_deletion(owner TEXT NOT NULL,id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS named_spaces(
    id TEXT PRIMARY KEY, owner TEXT NOT NULL, title TEXT NOT NULL,
    normalized TEXT NOT NULL, UNIQUE(owner, normalized)
);
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS space_migrations(version INTEGER PRIMARY KEY);
INSERT OR IGNORE INTO named_spaces(id,owner,title,normalized)
SELECT 'personal:'||name,name,'Personal workspace','personal workspace'
FROM (SELECT 'admin' AS name UNION SELECT name FROM accounts)
WHERE NOT EXISTS(SELECT 1 FROM space_migrations WHERE version=1);
INSERT OR IGNORE INTO space_migrations VALUES(1);
CREATE TRIGGER IF NOT EXISTS default_personal AFTER INSERT ON accounts
BEGIN
    INSERT INTO named_spaces VALUES('personal:'||NEW.name,NEW.name,'Personal workspace','personal workspace');
END;
COMMIT;
"""


def registry_id(owner,uid):
    return "personal:"+owner if uid=="personal" else uid


def storage_key(owner,uid):
    if uid=="personal:"+owner:
        return ADMIN_SPACE if owner=="admin" else owner
    return owner+":"+uid


def private_keys(db):
    for owner,uid in db.execute("select owner,id from named_spaces"):
        yield storage_key(owner,uid)


def listing(db,owner):
    return [dict(id="personal" if uid=="personal:"+owner else uid,title=title)
            for uid,title in db.execute("select id,title from named_spaces where owner=? order by rowid",(owner,))]


def validate_title(title):
    title=" ".join(unicodedata.normalize("NFC",title).split())
    key=unicodedata.normalize("NFKC",title).casefold()
    if not 1<=len(title)<=48 or any(unicodedata.category(c) in ("Cc","Cs") for c in title):
        raise HTTPException(422,"Enter a workspace name of 1–48 characters.")
    if key=="discussion lab":
        raise HTTPException(409,"Choose a different workspace name.")
    return title,key


def create(store,name,title):
    title,key=validate_title(title)
    uid=uuid.uuid4().hex
    with store.db() as db:
        if not db.execute("insert or ignore into named_spaces values(?,?,?,?)",
                          (uid,name,title,key)).rowcount:
            raise HTTPException(409,"You already have a workspace with that name.")
    return {"id":uid,"title":title}


def rename(store,owner,uid,title):
    title,key=validate_title(title)
    with store.db() as db:
        db.execute("begin immediate")
        if not db.execute("update or ignore named_spaces set title=?,normalized=? where owner=? and id=?",
                          (title,key,owner,registry_id(owner,uid))).rowcount:
            raise HTTPException(409,"Choose a different workspace name.")
    return {"id":uid,"title":title}


def detach(store,owner,uid,expected):
    uid=registry_id(owner,uid)
    with store.db() as db:
        db.execute("begin immediate")
        if not db.execute("delete from named_spaces where owner=? and id=? and title=?",
                          (owner,uid,expected)).rowcount:
            raise HTTPException(409,"Workspace changed. Check the name and confirm again.")
        db.execute("insert into pending_space_deletion values(?,?)",(owner,uid))


def database_path(root,name):
    key=hashlib.sha256(name.encode()).hexdigest()
    return Path(root)/f"workspace-{key}.db"


def purge(store,root,owner,uid):
    uid=registry_id(owner,uid)
    if uid!="personal:"+owner and not re.fullmatch("[a-f0-9]{32}",uid):
        raise ValueError("Invalid workspace ID")
    path=database_path(root,storage_key(owner,uid))
    for suffix in ("-wal","-shm","-journal",""):
        path.with_name(path.name+suffix).unlink(missing_ok=True)
    with store.db() as db:
        db.execute("delete from pending_space_deletion where owner=? and id=?",(owner,uid))


def select(store,name,uid):
    if name=="admin" and uid in (None,"","discussion"):
        return name
    if name=="viewer" and not uid:
        return name
    with store.db() as db:
        if not uid:
            row=db.execute("""select id from named_spaces where owner=?
                order by (id='personal:'||owner) desc,rowid limit 1""",(name,)).fetchone()
            return storage_key(name,row[0]) if row else name+":empty"
        if uid!="personal" and not re.fullmatch("[a-f0-9]{32}",uid):
            raise HTTPException(404,"Workspace unavailable.")
        key=registry_id(name,uid)
        if name=="viewer" or not db.execute("select 1 from named_spaces where owner=? and id=?",
                                            (name,key)).fetchone():
            raise HTTPException(404,"Workspace unavailable.")
    return storage_key(name,key)


@lru_cache(maxsize=64)
def personal(root, engine, name):
    return Store(str(database_path(root,name)), engine, False, private=True)


def add_event(space, db, f, label):
    space.ingest(uuid.uuid4().hex, label, f.model_dump(), db)


def simulate(space, device, case):
    with space.db() as db:
        db.execute("begin immediate")
        add_event(space, db, fixture(device, case), case)


def upload(space, text):
    fields = {"device","rate","sizes","proto","ports","failures","binding_changed","denied","label"}
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")), strict=True)
    rows = []
    try:
        header = reader.fieldnames or []
        if not {"device","rate","sizes"} <= set(header) <= fields or len(set(header))!=len(header):
            raise ValueError
        for row in reader:
            if len(rows)>=500 or None in row or None in row.values():
                raise ValueError
            label = row.pop("label","") or "Unlabelled"
            if label not in ("Normal","Suspicious","Unlabelled"):
                raise ValueError
            sizes = [int(x) for x in row.pop("sizes").split(";")]
            if not all(1<=size<=65535 for size in sizes):
                raise ValueError
            flow = Flow(source="192.0.2.1",sizes=sizes,**{k:v for k,v in row.items() if v})
            rows.append((flow,label))
        if not rows:
            raise ValueError
    except (ValueError,csv.Error,TypeError):
        raise HTTPException(422,f"Invalid CSV near line {reader.line_num}. Check the template and 500-row limit.")
    with space.db() as db:
        db.execute("begin immediate")
        restricted = {r[0] for r in db.execute("select device from devices where state='isolated'")}
        if any(f.device in restricted for f,_ in rows):
            raise HTTPException(409,"Restore isolated devices before importing.")
        for f,label in rows:
            add_event(space, db, f, label)
    return {"imported":len(rows)}


def evaluate(space):
    with space.db() as db:
        rows = [(label!="Normal",json.loads(result)) for label,result in
                db.execute("select label,result from events where label!='Unlabelled'")]
    scores = {k:metrics([y for y,_ in rows],[r[k]>=.85 if k in ("RF","XGB") else bool(r[k])
              for _,r in rows]) for k in ("rule","RF","XGB","ML","behavior","hybrid")} if rows else {}
    return {"private":True,"lab":{"All":scores}}
