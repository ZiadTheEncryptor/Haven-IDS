"""Private sensor readings and Docker simulation scheduling."""
import json
import secrets
import time
from fastapi import HTTPException
from .gateway import Fleet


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
        link=db.execute("select enabled,config from wifi where id=?",(uid,)).fetchone()
        if (link is not None)!=wifi or (link and not link[0]):
            raise HTTPException(403,"Device source mismatch")
        db.execute("insert into readings values(?,?,?)",(uid,time.time(),json.dumps(values)))
        db.execute("delete from readings where sensor=? and rowid not in (select rowid from readings where sensor=? order by ts desc limit 60)",(uid,uid))
    return {"saved":True}


def sensors(space,status=None,assess=None):
    with space.db() as db:
        result=[]
        for row in db.execute("select sensors.* from sensors join wifi using(id)"):
            history=[dict(ts=t,values=json.loads(v)) for t,v in db.execute(
                "select ts,payload from readings where sensor=? order by ts desc",(row["id"],))]
            link=db.execute("select enabled,config from wifi where id=?",(row["id"],)).fetchone()
            info=dict(row,history=history)
            if link and assess:
                info["audit"]=assess(link[1])
            if link:
                info.update(enabled=bool(link[0]),connection=(status or {}).get((space.path,row["id"]),"Paused"))
            result.append(info)
        return result
