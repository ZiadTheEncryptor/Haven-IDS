import csv
import hashlib
import sqlite3
from pathlib import Path
import re
from weakref import WeakValueDictionary
import httpx
import asyncio
from .channels import Channels
from . import live, wifi, recovery, roku, roku_local, roku_insights, roku_tools
import io
import json
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from typing import Literal

import uvicorn
from fastapi import BackgroundTasks, FastAPI, Depends, HTTPException, Request, Response, Query
from fastapi.staticfiles import StaticFiles
from pydantic import SecretStr, BaseModel, Field

from . import security, services, workspaces
from .detection import Engine
from .lab import connect, CASES, LAB_CASES, DEMOS, DRILLS, PERSONAL_CASES, DeviceKind, DEVICES
from .store import Store

ROOT = os.getenv("STATE_DIR","/state")
users = security.accounts()
engine = Engine()
evaluation = engine.evaluate()
store = Store(ROOT+"/home.db",engine,os.getenv("AUTO_ISOLATE")=="true")
worker = ThreadPoolExecutor(max_workers=1)
fleet = live.Fleet()
channels = Channels(ROOT)


def email_alert(owner,path,aid,uid,ts):
    try:
        started=time.perf_counter()
        result=recovery.notify_high(store,app.state.wifi.cipher,owner,aid,ts)
        if result=="off":
            return
        result+=f" ({(time.perf_counter()-started)*1000:.0f} ms)"
        # A workspace or device can disappear while delivery is in progress.
        db=sqlite3.connect(Path(path).as_uri()+"?mode=rw",uri=True,timeout=10)
        try:
            with db:
                db.execute("""update alerts set notification='email '||?
                    where id=? and exists(select 1 from events where id=? and uid=?)""",(result,aid,aid,uid))
        finally:
            db.close()
    except Exception:
        logging.warning("Security notification unavailable")


def telegram_alert(owner,path,aid,uid,level,title):
    try:
        if not channels.state(owner)["bot"]:
            return
        started=time.perf_counter()
        status=channels.alert(owner,level,title)
        status+=f" ({(time.perf_counter()-started)*1000:.0f} ms)"
        db=sqlite3.connect(Path(path).as_uri()+"?mode=rw",uri=True,timeout=10)
        try:
            with db:
                db.execute("""update alerts set notification=case when notification like 'email %'
                    then notification||' · '||? else ? end
                    where id=? and exists(select 1 from events where id=? and uid=?)""",
                    ("Telegram "+status,"Telegram "+status,aid,aid,uid))
        finally:
            db.close()
    except Exception:
        logging.warning("Telegram dispatch unavailable")


def enable_dispatch(space,owner):
    if space.on_high is None:
        path=space.path
        space.on_alert=lambda *event:worker.submit(telegram_alert,owner,path,*event)
        space.on_high=lambda *event:worker.submit(email_alert,owner,path,*event)
    return space


def deliver(aid, text):
    status = services.notify(text)
    with store.db() as db:
        db.execute("""update alerts set notification=case when notification like 'email %'
            then notification else ? end where id=?""",("Telegram "+status if status!="disabled" else status,aid))


def lab_alert(alert):
    if not channels.state("admin")["bot"]:
        worker.submit(deliver,*alert)


@asynccontextmanager
async def lifespan(app):
    with store.db() as db:
        pending=db.execute("select owner,id from pending_space_deletion").fetchall()
    for owner,uid in pending:
        workspaces.purge(store,ROOT,owner,uid)
    enable_dispatch(store,"admin")
    fleet.load(store,ROOT,engine)
    bridge=wifi.Wifi(ROOT)
    app.state.wifi=bridge
    bridge.restore(store)
    with store.db() as db:
        for name in workspaces.private_keys(db):
            bridge.restore(workspace(name))
    fleet.on_alert=lab_alert
    client = connect(None,[])
    app.state.client = client
    task=asyncio.create_task(fleet.run(client))
    yield
    task.cancel()
    jobs=list(bridge.tasks.values())
    for job in jobs:
        job.cancel()
    await asyncio.gather(*jobs,return_exceptions=True)
    await asyncio.gather(task,return_exceptions=True)
    client.disconnect()
    client.loop_stop()


app = FastAPI(lifespan=lifespan,openapi_url=None)
app.state.accounts=store
with store.db() as db:
    db.executescript(recovery.SCHEMA+workspaces.SCHEMA)
    db.execute("create table if not exists account_theme(owner text primary key, theme text not null)")
    db.execute("create table if not exists retired_builtin(name text primary key check(name='viewer'))")
    if db.execute("select 1 from retired_builtin where name='viewer'").fetchone():
        users.pop("viewer",None)
    db.execute("delete from settings_resets")
    db.execute("delete from activation")


@app.middleware("http")
async def protect(request: Request, call_next):
    if request.method=="POST" and request.headers.get("x-lab")!="1":
        return Response(status_code=403)
    response = await call_next(request)
    response.headers.update({"Cache-Control":"no-store","X-Content-Type-Options":"nosniff",
        "Referrer-Policy":"no-referrer","X-Frame-Options":"DENY",
        "Content-Security-Policy":"default-src 'self'; frame-ancestors 'none'; object-src 'none'"})
    return response


class Credentials(BaseModel):
    model_config = {"extra":"forbid"}
    name: str = Field(max_length=30)
    password: str = Field(max_length=256)


class Registration(Credentials):
    email:str=Field(max_length=254)


class Email(BaseModel):
    email:str=Field(max_length=254)


class Reset(BaseModel):
    code:str=Field(max_length=64)
    password:str=Field(max_length=256)


class PasswordChange(BaseModel):
    model_config = {"extra":"forbid"}
    current: SecretStr=Field(min_length=1,max_length=256)
    new: SecretStr=Field(min_length=1,max_length=256)


@app.post("/api/account/password")
def change_password(data:PasswordChange,response:Response,request:Request,name=Depends(security.user)):
    current=data.current.get_secret_value()
    password=data.new.get_secret_value()
    security.check_password(password)
    if current==password:
        raise HTTPException(422,"Choose a different password.")
    recovery.limit(store,"confirm:"+name,10)
    with store.db() as db:
        db.execute("begin immediate")
        try:
            security.login(store,users,name,current)
        except HTTPException:
            raise HTTPException(403,"Incorrect current password.")
        recovery.replace_password(db,name,password)
    response.delete_cookie(security.session_name(request),secure=True,httponly=True,samesite="strict")
    return {"changed":True}


class CurrentPassword(BaseModel):
    password: SecretStr=Field(max_length=256)


class AccountEmail(Email):
    model_config={"extra":"forbid"}
    password:SecretStr=Field(default=SecretStr(""),max_length=256)
    ticket:SecretStr=Field(default=SecretStr(""),max_length=64)


class EmailCode(BaseModel):
    code:SecretStr=Field(max_length=32)


def confirm_password(name,password):
    try:
        security.login(store,users,name,password)
    except HTTPException:
        raise HTTPException(403,"Incorrect current password.")


def session_key(request):
    return recovery.fingerprint(request.cookies[security.session_name(request)])


@app.post("/api/account/email/request")
def email_request(data:CurrentPassword,request:Request,name=Depends(security.user)):
    recovery.limit(store,"confirm:"+name,10)
    confirm_password(name,data.password.get_secret_value())
    recovery.request_change(store,app.state.wifi.cipher,name,session_key(request))
    return {"sent":True}


@app.post("/api/account/email/verify")
def email_verify(data:EmailCode,request:Request,name=Depends(security.user)):
    ticket=recovery.verify_change(store,name,session_key(request),data.code.get_secret_value())
    return {"ticket":ticket}


@app.post("/api/account/email")
def account_email(data:AccountEmail,request:Request,name=Depends(security.user)):
    with store.db() as db:
        active=recovery.verified(db,name)
    if not active and time.time()-request.state.signed_in>600:
        if not data.password.get_secret_value():
            raise HTTPException(403,"Confirm your Haven password or sign in again.")
        recovery.limit(store,"confirm:"+name,10)
        confirm_password(name,data.password.get_secret_value())
    recovery.activate_request(store,app.state.wifi.cipher,name,session_key(request),
                              data.email,data.ticket.get_secret_value())
    return {"sent":True}


@app.post("/api/account/email/activate")
def activate_address(data:EmailCode,request:Request,name=Depends(security.user)):
    recovery.activate(store,name,session_key(request),data.code.get_secret_value())
    return {"verified":True}


class MailSetup(BaseModel):
    deployment:str=Field(max_length=200)
    api_key:SecretStr=Field(max_length=512)
    password:SecretStr=Field(max_length=256)


@app.post("/api/admin/mail")
def configure_mail(data:MailSetup,name=Depends(security.user)):
    if name!="admin":
        raise HTTPException(403,"Administrator only.")
    recovery.limit(store,"confirm:"+name,10)
    confirm_password(name,data.password.get_secret_value())
    recovery.configure(store,app.state.wifi.cipher,data.deployment,data.api_key.get_secret_value())
    return {"saved":True}


class RecoveryDestination(BaseModel):
    model_config={"extra":"forbid"}


class VerifiedPassword(BaseModel):
    ticket:SecretStr=Field(max_length=64)
    password:SecretStr=Field(max_length=256)


@app.post("/api/account/forgot")
def settings_forgot(data:RecoveryDestination,request:Request,name=Depends(security.user)):
    recovery.request_settings_reset(store,app.state.wifi.cipher,name,session_key(request))
    return {"sent":True}


@app.post("/api/account/forgot/verify")
def settings_code(data:EmailCode,request:Request,name=Depends(security.user)):
    ticket=recovery.verify_settings_reset(store,name,session_key(request),data.code.get_secret_value())
    return {"ticket":ticket}


@app.post("/api/account/forgot/reset")
def settings_reset(data:VerifiedPassword,request:Request,response:Response,name=Depends(security.user)):
    recovery.finish_settings_reset(store,name,session_key(request),data.ticket.get_secret_value(),
                                   data.password.get_secret_value())
    response.delete_cookie(security.session_name(request),secure=True,httponly=True,samesite="strict")
    return {"changed":True}


@app.post("/api/forgot")
def forgot(data:Email,tasks:BackgroundTasks):
    email=recovery.address(data.email)
    with store.db() as db:
        if not db.execute("select 1 from mail_delivery").fetchone():
            raise HTTPException(503,"Email recovery is not configured. Ask the administrator to connect Google Apps Script.")
    recovery.limit(store,"send",20)
    tasks.add_task(recovery.send,store,app.state.wifi.cipher,email)
    return {"accepted":True}


@app.post("/api/reset")
def reset(data:Reset):
    recovery.limit(store,"reset",30)
    recovery.reset(store,data.code,data.password)
    return {"changed":True}


@app.post("/api/register", status_code=201)
def register(data: Registration):
    name = data.name.strip().lower()
    recovery.limit(store,"signup",10)
    security.register(store,name,data.password,data.email)
    return {"name":name,"role":"user"}


@app.post("/api/login")
def login(request: Request,data: Credentials, response: Response):
    name = data.name.strip().lower()
    recovery.limit(store,"login-global",100)
    recovery.limit(store,"login:"+name,15)
    token = security.login(store,users,name,data.password)
    with store.db() as db:
        db.execute("delete from recovery_limits where bucket=?",("login:"+name,))
    response.set_cookie(security.session_name(request),token,secure=True,httponly=True,samesite="strict",max_age=7200)
    return {"role":security.role(name)}


@app.post("/api/theme")
def set_theme(value:Literal["light","dark"],name=Depends(security.operator)):
    with store.db() as db:
        db.execute("insert or replace into account_theme values(?,?)",(name,value))
    return {"theme":value}


@app.post("/api/logout")
def logout(request: Request,response: Response):
    response.delete_cookie(security.session_name(request),secure=True,httponly=True,samesite="strict")


class NewSpace(BaseModel):
    model_config={"extra":"forbid"}
    title:str=Field(max_length=96)


@app.post("/api/workspaces",status_code=201)
def create_workspace(data:NewSpace,name=Depends(security.operator)):
    return workspaces.create(store,name,data.title)


space_locks=WeakValueDictionary()


async def selected_space(request:Request,name=Depends(security.user)):
    uid=request.headers.get("x-haven-space")
    lock=space_locks.setdefault(name,asyncio.Lock())
    async with lock:
        role=workspaces.select(store,name,uid)
        if role.endswith(":empty") and request.url.path not in ("/api/state","/api/roku"):
            raise HTTPException(409,"Create a workspace first.")
        yield role


def editable_space(role=Depends(selected_space)):
    if role=="viewer":
        raise HTTPException(403,"Read-only account")
    return role


class DeleteSpace(BaseModel):
    title:str
    confirmed:Literal[True]


def named_target(role,uid):
    owner,_,selected=role.partition(":")
    if not selected and role!="admin":
        selected="personal"
    if selected!=uid or (uid!="personal" and not re.fullmatch("[a-f0-9]{32}",uid)):
        raise HTTPException(403,"Only the active private workspace can be changed.")
    return owner


@app.post("/api/workspaces/{uid}/rename")
def rename_space(uid:str,data:NewSpace,role=Depends(editable_space)):
    return workspaces.rename(store,named_target(role,uid),uid,data.title)


@app.post("/api/workspaces/{uid}/delete")
async def delete_space(uid:str,data:DeleteSpace,role=Depends(editable_space)):
    owner=named_target(role,uid)
    workspaces.detach(store,owner,uid,data.title)
    path=str(workspaces.database_path(ROOT,role))
    fleet.forget(role,path)
    bridge=app.state.wifi
    tasks=[]
    for key,task in list(bridge.tasks.items()):
        if key[0]==path:
            tasks.append(task)
            task.cancel()
            bridge.tasks.pop(key,None)
    await asyncio.gather(*tasks,return_exceptions=True)
    for key in list(bridge.status):
        if key[0]==path:
            bridge.status.pop(key,None)
    workspaces.purge(store,ROOT,owner,uid)
    return {"deleted":True}


def workspace(name):
    return store if name=="admin" else enable_dispatch(workspaces.personal(ROOT,engine,name),name.partition(":")[0])


@app.post("/api/wifi/scan")
async def scan(role=Depends(editable_space)):
    from pathlib import Path
    try:
        Path("/requests/browse").touch()
    except OSError:
        raise HTTPException(503,"Wi-Fi helper unavailable")
    return {"requested":True}


@app.post("/api/wifi/list")
async def list_entities(data:wifi.Config,role=Depends(editable_space)):
    return await wifi.choices(data)


@app.get("/api/wifi/saved")
async def saved_devices(role=Depends(editable_space)):
    space=workspace(role)
    bridge=app.state.wifi
    with space.db() as db:
        rows=db.execute("select id,config from wifi where enabled=1").fetchall()
    hubs={}
    for uid,blob in rows:
        try:
            cfg=wifi.Config.model_validate_json(bridge.cipher.decrypt(blob))
        except (ValueError,wifi.InvalidToken):
            continue
        if cfg.mode=="Home Assistant":
            hubs.setdefault(cfg.host,(uid,cfg))
    result=[]
    for uid,cfg in list(hubs.values())[:4]:
        try:
            for item in await wifi.choices(cfg):
                result.append(dict(item,hub=uid))
        except HTTPException:
            continue
    return result


@app.post("/api/wifi/saved/{uid}/link")
async def link_saved(uid:str,target:str,role=Depends(editable_space)):
    space=workspace(role)
    bridge=app.state.wifi
    with space.db() as db:
        row=db.execute("select config from wifi where id=? and enabled=1",(uid,)).fetchone()
    cfg=router_sources(space).get(uid) if uid.startswith("saved-") else (
        wifi.Config.model_validate_json(bridge.cipher.decrypt(row[0])) if row else None)
    if not cfg:
        raise HTTPException(404,"Hub unavailable")
    for item in await wifi.choices(cfg):
        if item["id"]==target:
            cfg.target=target
            cfg.name=(item["name"] or target)[:48]
            cfg.metric="auto"
            return bridge.add(space,cfg)
    raise HTTPException(404,"Entity unavailable")


@app.post("/api/wifi")
async def link_wifi(data:wifi.Config,role=Depends(editable_space)):
    return app.state.wifi.add(workspace(role),data)


def router_sources(space):
    cipher=app.state.wifi.cipher
    with space.db() as db:
        rows=db.execute("select 'saved',config from router_link union all select id,config from wifi where enabled=1").fetchall()
    hubs={}
    for uid,blob in rows:
        try:
            cfg=wifi.Config.model_validate_json(cipher.decrypt(blob))
        except (ValueError,wifi.InvalidToken):
            continue
        if cfg.mode=="Home Assistant" and cfg.tls:
            key="saved-"+hashlib.sha256(blob).hexdigest()[:24] if uid=="saved" else uid
            hubs.setdefault(cfg.host,(key,cfg))
    return dict(hubs.values())


@app.post("/api/router/guide")
def router_guide(stage:Literal["setup","monitoring","offline","controls"]="setup",role=Depends(editable_space)):
    return {"text":services.router_guide(channels.key(role.partition(":")[0]),stage)}


@app.get("/api/router")
async def router_status(role=Depends(editable_space)):
    hubs=router_sources(workspace(role))
    controls=[]
    devices=[]
    connected=0
    for uid,cfg in list(hubs.items())[:4]:
        try:
            policies,items=wifi.inventory(cfg,await wifi.choices(cfg))
            connected+=1
            controls.extend(dict(item,hub=uid) for item in policies)
            devices.extend(dict(item,hub=uid) for item in items)
        except HTTPException:
            continue
    return {"saved":any(k.startswith("saved-") for k in hubs),"controls":controls,"devices":devices,"connected":connected}


@app.post("/api/router")
async def connect_router(data:wifi.Config,role=Depends(editable_space)):
    if not data.tls or data.mode!="Home Assistant":
        raise HTTPException(422,"Use HTTPS Home Assistant.")
    controls,_=wifi.inventory(data,await wifi.choices(data))
    raw=data.model_dump()
    raw["secret"]=data.secret.get_secret_value()
    blob=app.state.wifi.cipher.encrypt(json.dumps(raw).encode())
    with workspace(role).db() as db:
        db.execute("insert or replace into router_link values(1,?)",(blob,))
    return {"count":len(controls)}


@app.post("/api/router/forget")
def forget_router(role=Depends(editable_space)):
    with workspace(role).db() as db:
        db.execute("delete from router_link")
    return {"saved":False}


class RouterCommand(CurrentPassword):
    target: str=Field(default="",max_length=180)
    enabled: bool


@app.post("/api/router/{uid}")
async def router_command(uid:str,data:RouterCommand,role=Depends(editable_space)):
    owner=role.partition(":")[0]
    recovery.limit(store,"confirm:"+owner,10)
    confirm_password(owner,data.password.get_secret_value())
    if data.target:
        cfg=router_sources(workspace(role)).get(uid)
        if not cfg or not any(x["id"]==data.target for x in await wifi.policy_switches(cfg)):
            raise HTTPException(403,"Policy unavailable. Refresh the router connection.")
        cfg.target=data.target
        return await wifi.set_network_control(cfg,data.enabled)
    with workspace(role).db() as db:
        row=db.execute("select config from wifi where id=? and enabled=1",(uid,)).fetchone()
    if not row:
        raise HTTPException(404,"Router control unavailable")
    cfg=wifi.Config.model_validate_json(app.state.wifi.cipher.decrypt(row[0]))
    return await wifi.set_network_control(cfg,data.enabled)


def connected_sensors(space,role):
    rows=live.sensors(space,app.state.wifi.status,app.state.wifi.assess)
    if role!="viewer":
        with space.db() as db:
            links=dict(db.execute("select id,config from wifi where enabled=1"))
        for item in rows:
            if item["id"] in links:
                try:
                    cfg=wifi.Config.model_validate_json(app.state.wifi.cipher.decrypt(links[item["id"]]))
                    kind=wifi.network_control(cfg)
                    if kind:
                        item.update(control=kind,entity=cfg.target)
                except (ValueError,wifi.InvalidToken):
                    continue
    return rows


@app.post("/api/wifi/{uid}/{action}")
async def toggle_wifi(uid:str,action:Literal["pause","resume"],role=Depends(editable_space)):
    space=workspace(role)
    with space.db() as db:
        row=db.execute("select config from wifi where id=?",(uid,)).fetchone()
        if not row:
            raise HTTPException(404,"Device unavailable")
        db.execute("update wifi set enabled=? where id=?",(action=="resume",uid))
    if action=="pause":
        app.state.wifi.stop(space,uid)
    else:
        app.state.wifi.start(space,uid,row[0])
    return {"action":action}


@app.post("/api/sensors/{uid}/remove")
async def remove_sensor(uid:str,role=Depends(editable_space)):
    with workspace(role).db() as db:
        if not db.execute("delete from sensors where id=?",(uid,)).rowcount:
            raise HTTPException(404,"Device unavailable")
    app.state.wifi.stop(workspace(role),uid)
    return {"removed":True}


def personal_only(role):
    if security.role(role)!="user":
        raise HTTPException(403,"Personal workspace only")
    return workspace(role)


def lab_admin(role=Depends(editable_space)):
    if role.partition(":")[0] != "admin":
        raise HTTPException(403,"Simulation is available to administrators only.")
    return role


@app.post("/api/docker/link")
async def link_docker(data:Credentials,role=Depends(lab_admin)):
    space=personal_only(role)
    name=data.name.strip().lower()
    if not name.isascii() or not name.isalnum() or not data.password.startswith("dckr_pat_"):
        raise HTTPException(422,"Use a Docker ID and a personal access token.")
    try:
        async with httpx.AsyncClient(timeout=10,trust_env=False) as client:
            res=await client.post("https://hub.docker.com/v2/auth/token",
                                  json={"identifier":name,"secret":data.password})
            if res.status_code in (400,401,403):
                raise HTTPException(422,"Docker Hub could not verify these credentials.")
            res.raise_for_status()
            if not res.json().get("access_token"):
                raise ValueError
    except (httpx.HTTPError,ValueError):
        raise HTTPException(502,"Docker Hub unavailable. Try again later.")
    with space.db() as db:
        db.execute("insert or replace into docker_identity values(1,?)",(name,))
    return {"linked":name}


@app.post("/api/docker/unlink")
def unlink_docker(role=Depends(lab_admin)):
    with personal_only(role).db() as db:
        db.execute("delete from docker_identity")
    return {"linked":None}


@app.post("/api/device/remove")
async def remove_device(device:DeviceKind,role=Depends(lab_admin)):
    space=personal_only(role)
    with space.db() as db:
        db.execute("begin immediate")
        if not db.execute("delete from devices where device=?",(device,)).rowcount:
            raise HTTPException(404,"Device unavailable")
        db.execute("delete from explanations where alert in (select id from alerts where device=?)",(device,))
        for table in ("virtual","paused","actions","alerts","events"):
            db.execute(f"delete from {table} where device=?",(device,))
    fleet.active.pop((role,device),None)
    fleet.remove(space,device)
    return {"removed":device}


@app.post("/api/device")
async def add_device(device:DeviceKind, role=Depends(lab_admin)):
    if role=="admin":
        raise HTTPException(409,"Admin devices are managed by Docker")
    space=workspace(role)
    if space.policy().get(device,"active")!="active":
        raise HTTPException(409,"Restore device first")
    with space.db() as db:
        db.execute("insert or ignore into virtual values(?)",(device,))
        db.execute("delete from paused where device=?",(device,))
        db.execute("insert or ignore into devices values(?,?,?,?)",
                   (device,0,"active",json.dumps(engine.reference[device])))
    fleet.active[role,device]=space
    return {"device":device}


@app.post("/api/device/stop")
async def stop_device(device:DeviceKind,role=Depends(lab_admin)):
    if role=="admin":
        raise HTTPException(403)
    with workspace(role).db() as db:
        if db.execute("delete from virtual where device=?",(device,)).rowcount:
            db.execute("insert or ignore into paused values(?)",(device,))
    fleet.active.pop((role,device),None)
    return {"stopped":True}


class Upload(BaseModel):
    csv: str = Field(max_length=200000)


@app.post("/api/import")
def upload(data:Upload, role=Depends(lab_admin)):
    if role=="admin":
        raise HTTPException(409,"Use a personal workspace to import CSV")
    return workspaces.upload(workspace(role),data.csv)


@app.post("/api/channels")
def channel_settings(action:str,name=Depends(security.operator)):
    try:
        return channels.configure(name,action)
    except Exception:
        raise HTTPException(400,"Check the private message and try again in a few seconds.") from None


@app.post("/api/security-email")
def security_email(enabled:bool,name=Depends(security.operator)):
    recovery.enable_alerts(store,name,enabled)
    return {"enabled":enabled}


@app.post("/api/response-policy")
def response_policy(mode:Literal["manual","blocked","isolated"],role=Depends(lab_admin)):
    workspace(role).set_response_mode(mode)
    return {"mode":mode}


@app.get("/api/state")
def state(q: str=Query("",max_length=100), level: str="", before: int=0, page: int=1, response_page: int=1,
          since: int=0, until: int=0, danger: Literal["","High","Medium","Low"]="",
          action: str="", oldest: bool=False, response_query: str=Query("",max_length=100), role=Depends(selected_space)):
    account,_,space_id=role.partition(":")
    space_id=space_id or ("discussion" if role=="admin" else "personal")
    with store.db() as db:
        custom=workspaces.listing(db,account)
        theme=db.execute("select theme from account_theme where owner=?",(account,)).fetchone()
        theme=theme[0] if theme else "dark"
        email=db.execute("select email from recovery where name=?",(account,)).fetchone()
        active=recovery.verified(db,account)
        alerts_enabled=recovery.alert_enabled(db,account)
        configured=bool(db.execute("select 1 from mail_delivery").fetchone())
    if space_id=="empty":
        return dict(name=account,role=security.role(account),spaceId="empty",spaces=custom,
                    accountEmail=email[0] if email else None,emailVerified=active,channels=channels.state(account),securityEmail=alerts_enabled,theme=theme,mailReady=configured,kinds={})
    space=workspace(role)
    if security.role(account)=="user":
        return dict(name=account,role="user",spaceId=space_id,spaces=custom,personal=True,
                    accountEmail=email[0] if email else None,emailVerified=active,
                    channels=channels.state(account),securityEmail=alerts_enabled,theme=theme,mailReady=configured,
                    kinds={},cases=[],devices=[],sensors=connected_sensors(space,role),router=wifi.router_info() if role!="viewer" else None,
                    nearby=wifi.nearby(),connected=None)
    devices=space.policy()
    with space.db() as db:
        identity=db.execute("select username from docker_identity").fetchone()
    choices=CASES | PERSONAL_CASES if space.private else LAB_CASES
    cases=[case for case,(device,_) in choices.items() if device in devices]
    return dict(**space.snapshot(q,level,before,page,response_page,since,until,danger,action,oldest,response_query),role=security.role(account),name=account,spaceId=space_id,spaces=custom,personal=space.private,accountEmail=email[0] if email else None,emailVerified=active,channels=channels.state(account),securityEmail=alerts_enabled,theme=theme,mailReady=configured,cases=cases,demos=[] if space.private else list(DEMOS | DRILLS),dockerId=identity[0] if identity else None,kinds={k:v[0] for k,v in DEVICES.items()},capture=fleet.view(space),sensors=connected_sensors(space,role),router=wifi.router_info() if role!="viewer" else None,
                nearby=wifi.nearby() if role!="viewer" else [],
                connected=app.state.client.is_connected() if not space.private else None)


class LabReset(BaseModel):
    confirm: Literal["RESET"]


@app.post("/api/discussion/reset")
def reset_discussion(data: LabReset, role=Depends(lab_admin)):
    if role != "admin":
        raise HTTPException(403,"Select the admin Discussion lab first.")
    store.reset_discussion()
    with fleet.lock:
        fleet.recent.pop(store.path,None)
    return {"reset": True}


@app.post("/api/run")
async def run(case: str, role=Depends(lab_admin)):
    choices=CASES | PERSONAL_CASES if security.role(role)=="user" else LAB_CASES
    if case not in choices:
        raise HTTPException(422,"Unknown scenario")
    d = choices[case][0]
    space=workspace(role)
    if case in DRILLS and role!="admin":
        raise HTTPException(403,"Choose Discussion lab.")
    if space.policy().get(d) not in ("active","blocked"):
        raise HTTPException(409,"Restore the device first")
    try:
        outcome = await fleet.request(app.state.client,space,d,case)
        if isinstance(outcome,dict):
            return outcome
        if not outcome:
            raise HTTPException(409,"Sample rejected. Check device policy and Docker.")
    except (TimeoutError,OSError):
        raise HTTPException(503,"Scenario service unavailable. Check Docker.")
    return {"queued":case}


@app.post("/api/device/restore")
def restore_device(device: DeviceKind, alert:int|None=None, expected:int|None=None, role=Depends(lab_admin)):
    space=workspace(role)
    try:
        space.restore_device(device,role.partition(":")[0],alert,expected)
    except LookupError:
        raise HTTPException(404,"Device missing")
    except ValueError:
        raise HTTPException(409,"Refresh Response log and choose the specific restriction to restore.")
    return {"state":space.policy()[device]}


def lab_reader(role=Depends(selected_space)):
    if role.partition(":")[0] not in ("admin","viewer"):
        raise HTTPException(403,"Lab access required")
    return role


@app.get("/api/response/{aid}/history")
def response_history(aid:int, role=Depends(lab_reader)):
    with workspace(role).db() as db:
        return [dict(row) for row in db.execute(
            """select ts,actor,state from actions where alert=?
            union all select ts,reason,'drop' from drops where alert=? order by ts desc""",(aid,aid))]


@app.post("/api/response/{aid}")
def respond(aid:int, state:Literal["blocked","isolated"], pending_only:bool=False, role=Depends(lab_admin)):
    space=workspace(role)
    try:
        space.act(aid,state,role.partition(":")[0],pending_only)
    except ValueError:
        raise HTTPException(409,"Decision changed. Review Response log.")
    except LookupError:
        raise HTTPException(404,"Alert missing")
    return {"state":state}


@app.get("/api/roku/review")
def roku_review(aid:int,role=Depends(lab_admin)):
    with workspace(role).db() as db:
        row=db.execute("""select a.*,e.result from alerts a join events e on a.id=e.id
            where a.id=? and a.severity!='Manual' and not exists
            (select 1 from actions where alert=a.id)""",(aid,)).fetchone()
    if not row:
        raise HTTPException(404,"Alert no longer pending. Check Response log.")
    return {**dict(row),"result":json.loads(row["result"])}


@app.post("/api/roku")
def ask_roku(data:roku.Question,role=Depends(selected_space)):
    owner=role.partition(":")[0]
    facts=None
    if data.alert is not None:
        if owner not in ("admin","viewer"):
            raise HTTPException(403,"Lab access required")
        with workspace(role).db() as db:
            row=db.execute("""select a.title,a.severity,e.result,a.device from alerts a
                              join events e on a.id=e.id where a.severity!='Manual' and a.id=?""",(data.alert,)).fetchone()
        if not row:
            raise HTTPException(404,"Alert unavailable. Start a new chat.")
        facts=roku.evidence(row)
    if facts and not re.search(r"alert|this|that|severity|risk|attack|detector|signal|evidence|block|isolat|restore|why|what should|تنبيه|اليرت|ده|دا|ليه|خطورة|هجوم|اعمل|أعمل|عزل|بلوك",data.question,re.I):
        facts=None
    space=None if role.endswith(":empty") else workspace(role)
    tool=roku_tools.route(data,space,lambda:connected_sensors(space,role),
                          security.role(owner),row["device"] if data.alert else None)
    if tool:
        return tool
    if data.alert and roku_insights.FOLLOW.fullmatch(data.question):
        facts=roku.evidence(row)
    if re.search(r"riskiest|highest risk|أخطر|اخطر",data.question,re.I):
        facts=None
    insight=roku_insights.assist(data,space,lambda:connected_sensors(space,role),
                                security.role(owner),facts,row["device"] if facts else None)
    if insight:
        return insight
    if not facts:
        result=roku_local.dashboard(data.question,space,
            lambda:connected_sensors(space,role),data.previous,owner=="viewer",security.role(owner)=="user")
        if result:
            return result
    result=roku_local.local(data,security.role(owner),facts)
    if result:
        return result
    key=channels.key(owner,assistant=True) if owner!="viewer" else None
    if not key and owner!="viewer" and channels.state(owner)["available"]:
        remaining=channels.prefs(owner)["asked"]+10-time.time()
        if 0<remaining<=10:
            return dict(source="Queue",retryMs=int(remaining*1000)+150,
                        answer="لسه فيه طلبات متقاربة. المساعدة المحلية شغالة." if roku.language(data.question)=="Egyptian Arabic" else "Several requests are competing for a turn. Local help is available.")
    general=not facts and not re.search(r"haven|هيفن|هافن|workspace|discussion lab|response log|risk score|auto response|سيناريو|الداشبورد",data.question,re.I)
    # Retrieval supplies only reviewed public passages. Never pass chat focus or sensor rows.
    passage=roku_insights.retrieve(data.question,False,security.role(owner),"",extended=True) if not general else None
    if passage and roku.language(data.question)=="Egyptian Arabic":
        passage=roku_insights.retrieve(data.question,True,security.role(owner),"",extended=True)
    return roku.respond(data,security.role(owner),facts,key,general=general,passage=passage)


@app.post("/api/explain/{aid}")
def explain(aid:int, role=Depends(lab_reader)):
    with workspace(role).db() as db:
        row = db.execute("select a.*,e.result,e.flow from alerts a join events e on a.id=e.id where a.severity!='Manual' and a.id=?",(aid,)).fetchone()
        if not row:
            raise HTTPException(404,"Alert missing")
        owner=role.partition(":")[0]
        key=channels.key(owner)
        text = services.explain(row,external=bool(key) or (role=="admin" and not channels.state(owner)["available"]),gemini=key)
        if role!="viewer":
            text+=services.response_guide(row)
        db.execute("insert into explanations values(?,?,?,?)",(aid,role.partition(":")[0],time.time(),text))
        return {"text":text}


@app.get("/api/evaluation")
def scores(role=Depends(lab_reader)):
    return evaluation if role=="admin" else workspaces.evaluate(workspace(role))


@app.get("/api/labels.csv")
def labels(role=Depends(lab_reader)):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["event","timestamp","device","label","prediction","severity"])
    with workspace(role).db() as db:
        for i,t,d,label,result in db.execute("select id,ts,device,label,result from events"):
            r = json.loads(result)
            writer.writerow([i,t,d,label,r["hybrid"],r["severity"]])
    return Response(buf.getvalue(),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=labels.csv"})


@app.get("/api/report.pdf")
def pdf(role=Depends(lab_reader)):
    content = services.report(workspace(role).snapshot(page=1,report=True),evaluation)
    with workspace(role).db() as db:
        db.execute("insert into reports values(?,?)",(role.partition(":")[0],time.time()))
    return Response(content,media_type="application/pdf")


@app.get("/metrics")
def metrics(request: Request):
    if request.headers.get("authorization")!="Bearer "+os.environ["METRICS_KEY"]:
        raise HTTPException(403)
    s = store.snapshot()
    bench="".join(f"haven_bench_{k} {v}\n" for k,v in evaluation["bench"].items())
    return Response(bench+f"home_risk {s['risk']}\nhome_events {s['total']}\nhome_alerts {s['count']}\n",
                    media_type="text/plain; version=0.0.4")


app.mount("/",StaticFiles(directory="web",html=True))

if __name__=="__main__":
    cert,key = security.tls(ROOT)
    uvicorn.run(app,host="0.0.0.0",port=8443,ssl_certfile=cert,ssl_keyfile=key,access_log=False)
