"""Private sensor readings and Docker simulation scheduling."""
import asyncio
import json
import logging
import secrets
import time
from threading import Lock
from fastapi import HTTPException
from .lab import DEVICES, Flow
from . import workspaces


LIMITS = {"temperature":(-273.15,1500),"humidity":(0,100),"battery":(0,100),
          "power":(-1e7,1e7),"voltage":(0,1e6),"pressure":(0,1e7),
          "light":(0,1e9),"state":(0,1),"energy":(0,1e12),"current":(-1e6,1e6),
          "motion":(0,1),"door":(0,1),"leak":(0,1),"smoke":(0,1),"co2":(0,1e6),
          "pm25":(0,1e6),"pm10":(0,1e6),"moisture":(0,100),"brightness":(0,100),
          "speed":(0,100),"distance":(0,1e7),"rssi":(-200,0),"gas":(0,1e6),
          "lock":(0,1),"camera":(0,1),"valve":(0,1),"presence":(0,1),"cleaning":(0,1)}


def pair(space, data, blob):
    name=data.name.strip()
    if not name:
        raise HTTPException(422,"Choose a device name")
    uid=secrets.token_hex(16)
    with space.db() as db:
        db.execute("begin immediate")
        if db.execute("select count(*) from sensors").fetchone()[0]>=32:
            raise HTTPException(409,"Remove a device before adding another")
        transport="Wi-Fi · "+data.mode
        db.execute("insert into sensors values(?,?,?)",(uid,name,transport))
        db.execute("insert into wifi values(?,?,1)",(uid,blob))
        return uid


def record(space, uid, values, wifi=True):
    if not values:
        raise ValueError("Empty reading")
    for key,value in values.items():
        if key not in LIMITS or not LIMITS[key][0]<=value<=LIMITS[key][1] or (LIMITS[key]==(0,1) and value not in (0,1)):
            raise HTTPException(422,"Unsupported metric or value outside range")
    with space.db() as db:
        db.execute("begin immediate")
        if not db.execute("select 1 from sensors where id=?",(uid,)).fetchone():
            raise HTTPException(404,"Device unavailable")
        link=db.execute("select enabled from wifi where id=?",(uid,)).fetchone()
        if (link is not None)!=wifi or (link and not link[0]):
            raise HTTPException(403,"Device source mismatch")
        db.execute("insert into readings values(?,?,?)",(uid,time.time(),json.dumps(values)))
        db.execute("delete from readings where sensor=? and rowid not in (select rowid from readings where sensor=? order by ts desc limit 60)",(uid,uid))
    return {"saved":True}


def sensors(space,status=None):
    with space.db() as db:
        result=[]
        for row in db.execute("select sensors.* from sensors join wifi using(id)"):
            history=[dict(ts=t,values=json.loads(v)) for t,v in db.execute(
                "select ts,payload from readings where sensor=? order by ts desc",(row["id"],))]
            link=db.execute("select enabled from wifi where id=?",(row["id"],)).fetchone()
            info=dict(row,history=history)
            if link:
                info.update(enabled=bool(link[0]),connection=(status or {}).get((space.path,row["id"]),"Paused"))
            result.append(info)
        return result


class Fleet:
    def __init__(self):
        self.active={}
        self.pending={}
        self.lock=Lock()
        self.reply="personal/data/"+secrets.token_hex(16)

    def load(self,store,root,engine):
        with store.db() as db:
            for name in workspaces.private_keys(db):
                space=workspaces.personal(root,engine,name)
                with space.db() as personal:
                    for (device,) in personal.execute("select device from virtual"):
                        self.active[name,device]=space

    async def run(self,client):
        while True:
            if client.is_connected():
                with self.lock:
                    self.pending={k:v for k,v in self.pending.items() if v[2]>time.monotonic()}
                for (_,device),space in list(self.active.items()):
                    try:
                        if space.policy().get(device)=="isolated":
                            continue
                        uid=secrets.token_hex(16)
                        with self.lock:
                            self.pending[uid]=(space,device,time.monotonic()+12)
                        client.publish("personal/request",json.dumps([self.reply,uid,device]),qos=1)
                    except Exception:
                        logging.exception("Virtual device update failed")
            await asyncio.sleep(4)

    def forget(self,role,path):
        with self.lock:
            for key in list(self.active):
                if key[0]==role:
                    del self.active[key]
            self.pending={k:v for k,v in self.pending.items() if v[0].path!=path}

    def receive(self,payload):
        uid,raw=json.loads(payload)
        with self.lock:
            pending=self.pending.pop(uid,None)
            if not pending:
                return
            space,d,deadline=pending
            flow=Flow.model_validate(raw)
            if d in DEVICES and flow.device==d and deadline>time.monotonic():
                with space.db() as db:
                    db.execute("begin immediate")
                    if db.execute("select 1 from virtual where device=?",(d,)).fetchone():
                        space.ingest(uid,"Normal",flow.model_dump(),db)
