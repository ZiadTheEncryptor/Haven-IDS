import json
import sqlite3
import time
from contextlib import contextmanager
from .lab import DEVICES, LAB_CASES, PERSONAL_CASES, Flow

SCHEMA = """
CREATE TABLE IF NOT EXISTS response_policy(id INTEGER PRIMARY KEY CHECK(id=1),mode TEXT NOT NULL);


CREATE TABLE IF NOT EXISTS sensors(id TEXT PRIMARY KEY,name TEXT,transport TEXT);
CREATE TABLE IF NOT EXISTS router_link(id INTEGER PRIMARY KEY CHECK(id=1), config BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS wifi(id TEXT PRIMARY KEY REFERENCES sensors(id) ON DELETE CASCADE,config BLOB,enabled INTEGER);
CREATE TABLE IF NOT EXISTS readings(sensor TEXT REFERENCES sensors(id) ON DELETE CASCADE,ts REAL,payload TEXT);
CREATE INDEX IF NOT EXISTS sensor_time ON readings(sensor,ts);
CREATE TABLE IF NOT EXISTS docker_identity(id INTEGER PRIMARY KEY CHECK(id=1), username TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS virtual(device TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS paused(device TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS accounts(name TEXT PRIMARY KEY COLLATE NOCASE, salt BLOB NOT NULL, password_hash BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS devices(device TEXT PRIMARY KEY, seen REAL, state TEXT, baseline TEXT);
CREATE TABLE IF NOT EXISTS lab_reset(id INTEGER PRIMARY KEY CHECK(id=1), last_event INTEGER);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, uid TEXT UNIQUE, ts REAL, device TEXT,
 label TEXT, flow TEXT, result TEXT);
CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY REFERENCES events, device TEXT,
 ts REAL, title TEXT, severity TEXT, technique TEXT, notification TEXT);
CREATE TABLE IF NOT EXISTS actions(id INTEGER PRIMARY KEY, alert INTEGER REFERENCES alerts,
 device TEXT, ts REAL, actor TEXT, state TEXT);
CREATE TABLE IF NOT EXISTS restrictions(
 device TEXT NOT NULL, scope TEXT NOT NULL, alert INTEGER UNIQUE REFERENCES alerts ON DELETE CASCADE,
 PRIMARY KEY(device,scope));
CREATE TABLE IF NOT EXISTS drops(uid TEXT PRIMARY KEY, alert INTEGER NOT NULL REFERENCES alerts ON DELETE CASCADE,
 ts REAL NOT NULL, reason TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS drop_time ON drops(alert,ts DESC);
CREATE TABLE IF NOT EXISTS explanations(alert INTEGER REFERENCES alerts, actor TEXT, ts REAL, content TEXT);
CREATE TABLE IF NOT EXISTS reports(actor TEXT, ts REAL);
CREATE INDEX IF NOT EXISTS action_alert ON actions(alert);
CREATE INDEX IF NOT EXISTS device_recent ON events(device,id DESC);
CREATE INDEX IF NOT EXISTS recent ON alerts(device, ts);
"""


class Connection(sqlite3.Connection):
    """Collect high alerts for dispatch only after a successful commit."""


class Store:
    on_alert = None
    on_high = None

    def __init__(self, path, engine, auto, private=False):
        self.private = private
        self.path, self.engine, self.auto = path, engine, auto
        with self.db() as db:
            db.executescript(SCHEMA)
            db.execute("begin immediate")
            for aid,raw in db.execute("""select r.alert,e.flow from restrictions r join events e on e.id=r.alert
                    where r.scope!='*' and r.scope not like 'v1|%'""").fetchall():
                db.execute("update restrictions set scope=? where alert=?",(self.scope(Flow.model_validate_json(raw)),aid))
            # Migrate only the last effective legacy decision. Never replay historical blocks.
            for device,state,aid in db.execute("""select d.device,d.state,x.alert from devices d
                    join actions x on x.id=(select max(id) from actions where device=d.device)
                    where d.state in ('blocked','isolated') and x.state=d.state
                    and not exists(select 1 from restrictions r where r.device=d.device)""").fetchall():
                self.restrict(db,aid,device,state)

    @contextmanager
    def db(self):
        con = sqlite3.connect(self.path, timeout=10, factory=Connection)
        con.alerts=[]
        con.high=[]
        con.row_factory = sqlite3.Row
        try:
            with con:
                con.execute("PRAGMA foreign_keys=ON")
                yield con
        finally:
            con.close()
        if self.on_high:
            for event in con.high:
                self.on_high(*event)
        if self.on_alert:
            for event in con.alerts:
                self.on_alert(*event)

    def reset_discussion(self):
        if self.private:
            raise ValueError("Discussion lab only")
        with self.db() as db:
            db.execute("begin immediate")
            # Never let an old tab act on a reused alert ID.
            db.execute("""insert or replace into lab_reset select 1,
                coalesce(max(id),(select last_event from lab_reset),0) from events""")
            for table in ("explanations", "actions", "alerts", "events", "devices"):
                db.execute("delete from "+table)

    def response_mode(self, db):
        row=db.execute("select mode from response_policy where id=1").fetchone()
        return row[0] if row else ("isolated" if self.auto else "manual")

    def set_response_mode(self, mode):
        if mode not in ("manual","blocked","isolated"):
            raise ValueError("Invalid response policy")
        with self.db() as db:
            db.execute("insert or replace into response_policy values(1,?)",(mode,))

    @staticmethod
    def assess(db, device):
        # Use only local observation metadata, never probe a network target.
        rows=db.execute("select flow from events where device=? order by id desc limit 60",(device,))
        flows=[json.loads(row[0]) for row in rows]
        checks=[
            ("Repeated rejected logins",lambda f:f.get("failures",0)>=6),
            ("Unexpected address changes",lambda f:f.get("binding_changed")),
            ("Denied MQTT messages",lambda f:f.get("denied")),
            ("Unusual service activity",lambda f:f.get("ports",0)>=10),
            ("Traffic bursts",lambda f:f.get("rate",0)>=400)]
        return dict(samples=len(flows),signals=[title for title,test in checks if any(map(test,flows))])

    def policy(self):
        with self.db() as db:
            return dict(db.execute("select device,state from devices"))

    def restore_device(self, device, actor, alert=None, expected=None):
        with self.db() as db:
            db.execute("begin immediate")
            row = db.execute("select state from devices where device=?", (device,)).fetchone()
            if not row:
                raise LookupError
            if row[0] not in ("blocked", "isolated"):
                raise ValueError
            rows=db.execute("""select alert from restrictions where device=?
                and (? is null or alert=?)""",(device,alert,alert)).fetchall()
            if len(rows)!=1 or (expected is not None and db.execute(
                    "select max(id) from actions where alert=?",(alert,)).fetchone()[0]!=expected):
                raise ValueError
            self.change(db,rows[0][0],device,actor,"active")

    def act(self, alert, state, actor, pending_only=False):
        if state not in ("blocked", "isolated"):
            raise ValueError("Restore from Response log")
        with self.db() as db:
            db.execute("begin immediate")
            row = db.execute("select device from alerts where id=?", (alert,)).fetchone()
            if pending_only and (not row or db.execute("select 1 from actions where alert=?",(alert,)).fetchone()):
                raise ValueError("Decision changed")
            if not row:
                # Attach the explicit decision to the event for History and Restore.
                # Manual records never count as detections or contribute risk.
                row=db.execute("select device,label,result,ts from events where id=?",(alert,)).fetchone()
                if (not row or actor!="admin" or self.response_mode(db)!="manual"
                        or (row["label"] not in LAB_CASES and row["label"] not in PERSONAL_CASES)
                        or json.loads(row["result"])["hybrid"]):
                    raise LookupError
                db.execute("insert into alerts values(?,?,?,?,?,?,?)",
                           (alert,row["device"],row["ts"],"Manual review","Manual","Unmapped","disabled"))
            self.change(db, alert, row[0], actor, state)

    @staticmethod
    def scope(f):
        # Device is the other column in the key. Ignore random packet jitter.
        shape=f.sizes[0] if len(set(f.sizes))==1 else "variable"
        return f"v1|{f.source}|{f.proto}|{int(f.rate//50)}|{shape}|{f.ports}|{f.failures}|{int(f.binding_changed)}|{int(f.denied)}"

    @classmethod
    def restrict(cls,db,alert,d,state):
        db.execute("delete from restrictions where device=? and alert=?",(d,alert))
        if state!="active":
            raw,=db.execute("select flow from events where id=?",(alert,)).fetchone()
            scope="*" if state=="isolated" else cls.scope(Flow.model_validate_json(raw))
            db.execute("insert or replace into restrictions values(?,?,?)",(d,scope,alert))
        scopes={r[0] for r in db.execute("select scope from restrictions where device=?",(d,))}
        aggregate="isolated" if "*" in scopes else "blocked" if scopes else "active"
        db.execute("update devices set state=? where device=?",(aggregate,d))

    @classmethod
    def change(cls,db, alert, d, actor, state):
        cls.restrict(db,alert,d,state)
        db.execute("insert into actions values(NULL,?,?,?,?,?)", (alert,d,time.time(),actor,state))

    def ingest(self, uid, label, flow, connection=None):
        f = Flow.model_validate(flow)
        d = f.device
        if label not in ("Normal","Unlabelled","Suspicious") and (LAB_CASES | PERSONAL_CASES)[label][0] != d:
            raise ValueError("wrong device")
        now = time.time()
        if connection is None:
            with self.db() as db:
                db.execute("begin immediate")
                return self.ingest(uid,label,flow,db)
        if connection is not None:
            db = connection
            db.execute("insert or ignore into devices values(?,?,?,?)",
                       (d,now,"active",json.dumps(self.engine.reference[d])))
            row = db.execute("select * from devices where device=?", (d,)).fetchone()
            if row["state"] == "isolated":
                return
            history = json.loads(row["baseline"])
            previous = db.execute("select ts,result from events where device=? order by id desc limit 1",(d,)).fetchone()
            repeated = bool(previous and 0 <= now-previous[0] <= 30 and json.loads(previous[1]).get("pending"))
            tick=time.perf_counter()
            result = self.engine.detect(f, history, repeated)
            result["detect_ms"]=round((time.perf_counter()-tick)*1000,3)
            if result["hybrid"]:
                result["fingerprint"]=self.scope(f)
                result["shap"]=self.engine.explain_tree(f)
            # False signals a policy drop to the receiver. None is normal for clean samples.
            restriction=None
            if row["state"]=="blocked" and result["hybrid"] and label not in ("Unlabelled","Suspicious"):
                restriction=db.execute("select alert from restrictions where device=? and scope=?",
                                       (d,self.scope(f))).fetchone()
            if restriction:
                signals = []
                if result["rule"]:
                    signals.append("Signature ("+result["rule"]+")")
                if result["behavior"]:
                    signals.append("Behavior (rate anomaly)")
                if result["ML"]:
                    signals.append("ML (Random Forest + XGBoost)")
                db.drop_reason = " + ".join(signals)
                db.execute("insert or ignore into drops values(?,?,?,?)",
                           (uid,restriction[0],now,db.drop_reason))
                return False
            cursor = db.execute("""insert or ignore into events values(
                coalesce((select max(id) from events),(select last_event from lab_reset),0)+1,
                ?,?,?,?,?,?)""",
                                (uid,now,d,label,f.model_dump_json(),json.dumps(result)))
            if not cursor.rowcount:
                return
            if not result["hybrid"] and not result.get("pending"):
                history = (history + [f.rate])[-80:]
            db.execute("update devices set seen=?,baseline=? where device=?",
                       (now,json.dumps(history),d))
            if result["hybrid"]:
                aid = cursor.lastrowid
                title = result["rule"] or ("Unusual traffic rate" if result["behavior"] else "ML anomaly")
                db.execute("insert into alerts values(?,?,?,?,?,?,?)",
                           (aid,d,now,title,result["severity"],result["technique"],"disabled" if self.private else "pending"))
                db.alerts.append((aid,uid,result["severity"],title))
                if result["severity"] == "High":
                    db.high.append((aid,uid,now))
                mode=self.response_mode(db)
                if mode!="manual" and (label in LAB_CASES or label in PERSONAL_CASES):
                    self.change(db,aid,d,"automatic",mode)
                    result["response_ms"]=round((time.perf_counter()-tick)*1000,3)
                    db.execute("update events set result=? where id=?",(json.dumps(result),aid))
                return aid, f'{result["severity"]} | {DEVICES[d][0]} | {title} | {result["technique"]}'

    def snapshot(self, query="", level="", before=0, page=None, response_page=1,
                 since=0, until=0, danger="", action="", oldest=False, response_query="", report=False):
        with self.db() as db:
            devices = []
            for row in db.execute("select * from devices order by device"):
                d = row["device"]
                name, ip, _, _, findings = DEVICES[d]
                virtual = db.execute("select 1 from virtual where device=?",(d,)).fetchone()
                if self.private:
                    name, ip, findings = (name if d not in ("camera","light","plug") else d.title()), "Docker" if virtual else "CSV", []
                points = db.execute("""select coalesce(sum(case severity when 'High' then 30
                    when 'Medium' then 15 when 'Low' then 5 else 0 end),0) from alerts where device=? and ts>?""",
                    (d,time.time()-3600)).fetchone()[0]
                status = "offline" if row["state"] == "active" and time.time()-row["seen"]>15 else row["state"]
                if self.private and not virtual and row["state"]=="active":
                    status="imported"
                    if db.execute("select 1 from paused where device=?",(d,)).fetchone():
                        ip,status="Docker","paused"
                baseline = json.loads(row["baseline"])
                blocks=[r[0] for r in db.execute("select e.label from restrictions r join events e on e.id=r.alert where r.device=? and scope!='*'",(d,))]
                devices.append(dict(blocks=blocks,assessment=self.assess(db,d),device=d,name=name,ip=ip,findings=findings,status=status,
                                    seen=row["seen"],rate=round(sum(baseline)/len(baseline),1),
                                    risk=min(100,points)))
            filters = """ from alerts a where a.severity!='Manual' and (?=0 or a.id<?) and (?='' or a.severity=?)
                and (a.device||' '||title||' '||technique||' '||a.id) like ?"""
            args = (before,before,level,level,"%"+query+"%")
            if page is not None:
                filters += " and not exists(select 1 from actions where alert=a.id)"
            matched = db.execute("select count(*)"+filters,args).fetchone()[0]
            pages = max(1,(matched+4)//5)
            current = min(pages,max(1,page or 1))
            order = "a.id desc limit 30"
            if page is not None:
                order = """case a.severity when 'Critical' then 0 when 'High' then 1
                    when 'Medium' then 2 when 'Low' then 3 else 4 end, a.id desc limit 5 offset ?"""
                args += ((current-1)*5,)
            if report and page == 1:
                order = order.replace("limit 5", "limit 30")
            alerts = [dict(r) for r in db.execute("""select a.*,
                (select result from events where id=a.id) as result""" + filters+" order by "+order,args)]
            history = """ from actions x join devices d on x.device=d.device join alerts a on x.alert=a.id
                where (?=0 or x.ts>=?) and (?=0 or x.ts<?) and (?='' or a.severity=?) and (?='' or x.state=?)"""
            if page is not None:
                # Only the latest action per alert can match dashboard filters.
                # Restoring a device is an audit event, not a new alert decision.
                history += """ and x.id=(select coalesce(max(case when h.state!='active' then h.id end),max(h.id))
                              from actions h where h.alert=x.alert)"""
            activity = "max(x.ts,coalesce((select max(ts) from drops b where b.alert=x.alert),0))"
            history = history.replace("x.ts",activity)
            params = (since,since,until,until,danger,danger,action,action)
            if response_query:
                history += " and (a.device||' '||a.title||' '||a.technique||' '||a.id||' '||x.actor||' '||(select label from events where id=x.alert)) like ?"
                params += ("%"+response_query+"%",)
            count = db.execute("select count(*)"+history,params).fetchone()[0]
            rpages = max(1,(count+4)//5)
            rp = min(rpages,max(1,response_page))
            order = " order by x.ts,x.id" if oldest else " order by x.ts desc,x.id desc"
            order = order.replace("x.ts",activity)
            actions = [dict(r) for r in db.execute("""select x.*,
                (select count(*) from drops b where b.alert=x.alert) as drop_count,
                (select reason from drops b where b.alert=x.alert order by ts desc limit 1) as last_reason,
                (select max(ts) from drops b where b.alert=x.alert) as last_drop,d.state as device_state,
                coalesce((select case when scope='*' then 'isolated' else 'blocked' end from restrictions where alert=x.alert),'active') as current,
                (select alert from restrictions where alert=x.alert) as controlling,
                (select label from events where id=x.alert) as scenario,
                a.title,a.severity,(select result from events where id=x.alert) as evidence"""+
                history+order+" limit ? offset ?",params+(5 if page is not None else 20,(rp-1)*5))]
            for action_row in actions:
                verdict = json.loads(action_row.pop("evidence"))
                action_row["analysis"] = verdict
                action_row["detectors"] = [name for name,key in
                    (("Signature","rule"),("Behavior","behavior"),("ML","ML")) if verdict.get(key)]
            events = [dict(r) for r in db.execute("""select e.*,a.title,a.technique,a.severity,a.notification,
                (select x.state from actions x where x.alert=e.id order by x.id desc limit 1) as handled from events e left join alerts a on a.id=e.id and not exists(select 1 from actions where alert=e.id) order by e.id desc limit 60""")]
            for row in events + alerts:
                row["result"] = json.loads(row["result"])
                if "flow" in row:
                    row["flow"] = json.loads(row["flow"])
            mode=self.response_mode(db)
            priority=db.execute("""select id,device from alerts a where severity='High'
                and not exists(select 1 from actions where alert=a.id) order by a.id desc limit 1""").fetchone()
            return dict(priority=dict(priority) if priority else None,
                        devices=devices,alerts=alerts,events=events,auto=mode!="manual",responseMode=mode,
                        risk=round(sum(d["risk"] for d in devices)/max(1,len(devices))),
                        total=db.execute("select count(*) from events").fetchone()[0],
                        count=db.execute("select count(*) from alerts where severity!='Manual'").fetchone()[0],
                        actions=actions,responseCount=count,page=current,pages=pages,matched=matched,responsePage=rp,responsePages=rpages)
