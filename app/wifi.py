"""Read-only telemetry from explicitly selected private network endpoints."""
import asyncio
import ipaddress
import json
import os
import re
import secrets
import socket
import time
from pathlib import Path
from typing import Literal

import httpx
import paho.mqtt.client as mqtt
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException
from pydantic import BaseModel, Field, SecretStr

from . import live


def router_info(path=Path("/nearby/router.json")):
    try:
        if time.time()-path.stat().st_mtime>100:
            return None
        data=json.loads(path.read_text(encoding="utf-8-sig"))
        info={"connected":data["connected"] is True,"model":str(data["model"])[:96]}
        info["ap"]=str(data.get("ap",""))[:96]
        info["medium"]=data.get("medium") if data.get("medium") in ("Wi-Fi","Ethernet") else ""
        return info
    except (OSError,TypeError,KeyError,ValueError):
        return None


def network_control(c):
    if c.mode!="Home Assistant" or not c.tls:
        return None
    match=re.fullmatch(r"switch[.]haven_(block|isolate)_([a-z0-9][a-z0-9_]*)",c.target)
    return match[1] if match else None


def inventory(c,items):
    controls=[]
    devices=[]
    for item in items:
        kind=network_control(c.model_copy(update={"target":item["id"]}))
        if kind:
            controls.append(dict(item,control=kind))
        elif not item["id"].startswith("switch.haven_"):
            devices.append(item)
    return controls,devices


async def policy_switches(c):
    if c.mode!="Home Assistant" or not c.tls:
        return []
    items=await choices(c)
    return [dict(item,control=kind) for item in items
            if (kind:=network_control(c.model_copy(update={"target":item["id"]})))]


async def set_network_control(c, enabled):
    if not network_control(c):
        raise HTTPException(403,"Use a dedicated HTTPS Home Assistant router switch.")
    c.checked()
    action="turn_on" if enabled else "turn_off"
    try:
        async with httpx.AsyncClient(trust_env=False,timeout=6) as client:
            response=await client.post(f"https://{c.host}:8123/api/services/switch/{action}",
                headers={"Authorization":"Bearer "+c.secret.get_secret_value()},json={"entity_id":c.target})
            response.raise_for_status()
        result=await asyncio.wait_for(fetch(c),8)
        if result["entity_id"]==c.target and result["state"]==("on" if enabled else "off"):
            return {"enabled":enabled}
    except (httpx.HTTPError,TimeoutError,ValueError,TypeError,KeyError):
        pass
    raise HTTPException(502,"Switch state unconfirmed. Check Home Assistant before retrying.")


def nearby(path=Path("/nearby/devices.json")):
    try:
        if time.time()-path.stat().st_mtime>90:
            return None
        rows=json.loads(path.read_text(encoding="utf-8-sig"))
        return [{"host":item["host"],"mode":item["mode"]} for item in rows[:64]
                if item["mode"] in ("Home Assistant","MQTT","Shelly")
                and any(ipaddress.IPv4Address(item["host"]) in net for net in NETWORKS)]
    except (OSError,TypeError,KeyError,ValueError):
        return None

NETWORKS = tuple(map(ipaddress.ip_network, ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")))
DOMAINS = {"sensor","binary_sensor","camera","light","switch","fan","climate","cover",
           "lock","vacuum","humidifier","water_heater","media_player","device_tracker","valve"}
METRICS = live.LIMITS
BINARY = {"on":1,"off":0,"true":1,"false":0,"open":1,"closed":0,"locked":1,
          "unlocked":0,"detected":1,"clear":0,"wet":1,"dry":0,"playing":1,"paused":0,
          "home":1,"not_home":0,"idle":0,"recording":1,"streaming":1,"cleaning":1,"docked":0}


class Config(BaseModel):
    model_config={"extra":"forbid"}
    host: str = Field(max_length=15)
    mode: Literal["Home Assistant","MQTT","Shelly"]
    tls: bool = True
    name: str = Field(default="",max_length=48)
    target: str = Field(default="",max_length=180)
    metric: str = Field(default="auto",max_length=24)
    field: str = Field(default="",max_length=64)
    username: str = Field(default="",max_length=100)
    secret: SecretStr = Field(default=SecretStr(""),max_length=2048)

    def checked(self,listing=False):
        try:
            ip=ipaddress.IPv4Address(self.host)
            if not any(ip in net for net in NETWORKS):
                raise ValueError
        except ValueError:
            raise HTTPException(422,"Enter a private IPv4 address on your home network.")
        if self.host in {socket.gethostbyname("broker"),socket.gethostbyname(socket.gethostname())}:
            raise HTTPException(422,"Use your own device or hub, not the lab network.")
        if self.mode=="Home Assistant":
            if not self.secret.get_secret_value().strip():
                raise HTTPException(422,"Enter the access token for your Home Assistant account.")
            if not listing and not entity(self.target):
                raise HTTPException(422,"Choose a supported Home Assistant entity.")
        elif self.mode=="MQTT":
            if not re.fullmatch(r"[A-Za-z0-9._/ :@-]{1,180}",self.target):
                raise HTTPException(422,"Enter one exact state topic without wildcards.")
            if self.secret.get_secret_value() and not self.username:
                raise HTTPException(422,"Enter your MQTT username.")
        elif self.target not in ("0","1","2","3"):
            raise HTTPException(422,"Select a Shelly switch channel.")
        if self.metric!="auto" and self.metric not in METRICS:
            raise HTTPException(422,"Unsupported metric")
        if not listing and not self.name.strip():
            raise HTTPException(422,"Give this device a name.")
        return self


def entity(key):
    return bool(re.fullmatch(r"[a-z_]+\.[a-z0-9_]+",key)) and key.split(".")[0] in DOMAINS


def numeric(value):
    s=str(value).strip().lower()
    return BINARY[s] if s in BINARY else float(value)


def convert(data,c):
    if c.mode=="Shelly":
        result={k:numeric(data[a]) for a,k in (("output","state"),("apower","power"),
                ("voltage","voltage"),("current","current")) if data.get(a) is not None}
        if "total" in data.get("aenergy",{}):
            result["energy"]=float(data["aenergy"]["total"])/1000
        return result
    if c.mode=="Home Assistant":
        if data.get("entity_id")!=c.target or data.get("state") in ("unavailable","unknown"):
            raise ValueError
        attrs=data.get("attributes",{})
        unit=attrs.get("unit_of_measurement","")
        kind=attrs.get("device_class","")
        metric=c.metric
        if metric=="auto":
            if c.target.startswith("climate."):
                return {"temperature":(float(attrs["current_temperature"])-32)*5/9 if attrs.get("temperature_unit")=="°F" else float(attrs["current_temperature"])}
            domain=c.target.split(".")[0]
            if domain in ("camera","lock","cover","valve","device_tracker","vacuum"):
                metric={"camera":"camera","lock":"lock","cover":"door","valve":"valve",
                        "device_tracker":"presence","vacuum":"cleaning"}[domain]
            elif c.target.startswith("binary_sensor."):
                metric={"moisture":"leak","opening":"door","window":"door","motion":"motion","smoke":"smoke","door":"door"}.get(kind,"state")
            else:
                metric={"illuminance":"light","carbon_dioxide":"co2","signal_strength":"rssi",
                        "atmospheric_pressure":"pressure"}.get(kind,kind)
                if metric not in METRICS:
                    metric={"W":"power","V":"voltage","A":"current","°C":"temperature","°F":"temperature","kWh":"energy","lx":"light"}.get(unit,"state")
        value=numeric(data["state"])
        if metric=="temperature" and unit=="°F":
            value=(value-32)*5/9
        else:
            value*= {("energy","Wh"):.001,("power","kW"):1000,("current","mA"):.001,
                     ("voltage","mV"):.001,("distance","ft"):.3048,("pressure","bar"):100000,
                     ("pressure","hPa"):100,("pressure","kPa"):1000,("distance","cm"):.01,
                     ("distance","mm"):.001}.get((metric,unit),1)
        result={metric:value}
        if c.target.startswith("light.") and attrs.get("brightness") is not None:
            result["brightness"]=round(attrs["brightness"]*100/255,1)
        if c.target.startswith("fan.") and attrs.get("percentage") is not None:
            result["speed"]=numeric(attrs["percentage"])
        return result
    if c.field:
        for part in c.field.split("."):
            data=data[part]
    if c.metric!="auto":
        return {c.metric:numeric(data)}
    if isinstance(data,dict):
        aliases={"illuminance":"light","occupancy":"motion","water_leak":"leak",
                 "soil_moisture":"moisture","pm2_5":"pm25","total":"energy"}
        result={}
        for key,value in data.items():
            if isinstance(value,dict):
                continue
            key=aliases.get(key.lower(),key.lower())
            if key in METRICS and value is not None:
                result[key]=numeric(value)
            elif key=="contact":
                result["door"]=1-numeric(value)
        return result
    return {"state":numeric(data)}


async def fetch(c,listing=False):
    scheme="https" if c.tls else "http"
    headers={"Accept-Encoding":"identity"}
    auth=None
    if c.mode=="Home Assistant":
        path=":8123/api/states"+("" if listing else "/"+c.target)
        headers["Authorization"]="Bearer "+c.secret.get_secret_value()
    else:
        path="/rpc/Switch.GetStatus?id="+c.target
        if c.secret.get_secret_value():
            auth=httpx.DigestAuth("admin",c.secret.get_secret_value())
    async with httpx.AsyncClient(trust_env=False,timeout=5,auth=auth) as client:
        async with client.stream("GET",f"{scheme}://{c.host}{path}",headers=headers) as r:
            r.raise_for_status()
            body=bytearray()
            async for block in r.aiter_raw():
                body.extend(block)
                if len(body)>(8_000_000 if listing else 65536):
                    raise ValueError
            return json.loads(body)


async def choices(c):
    if c.mode!="Home Assistant":
        raise HTTPException(422,"Choose Home Assistant first")
    c.checked(True)
    try:
        rows=await asyncio.wait_for(fetch(c,True),12)
        return [{"id":r["entity_id"],"present":r.get("state")=="home" if r["entity_id"].startswith("device_tracker.") else None,"name":str(r.get("attributes",{}).get("friendly_name",""))[:100]}
                for r in rows if entity(r["entity_id"])][:2000]
    except Exception:
        raise HTTPException(422,"Could not load devices. Check IP, TLS and Home Assistant token.")


class Wifi:
    def __init__(self,root):
        path=Path(root)/"wifi.key"
        if not path.exists():
            with open(path,"xb",opener=lambda p,f:os.open(p,f,0o600)) as out:
                out.write(Fernet.generate_key())
        self.cipher=Fernet(path.read_bytes())
        self.tasks={}
        self.status={}

    def assess(self,blob):
        try:
            c=Config.model_validate_json(self.cipher.decrypt(blob))
        except (InvalidToken,ValueError):
            return ["Configuration unreadable · reconnect this device"]
        notes=["TLS configured" if c.tls else "Unencrypted link · enable TLS or use a trusted gateway"]
        if not c.secret.get_secret_value():
            notes.append("No saved credential · review access controls")
        elif not c.tls:
            notes.append("Credential on a plaintext link · secure the connection before resuming")
        else:
            notes.append("Credential configured")
        return notes

    def restore(self,space):
        with space.db() as db:
            for uid,blob in db.execute("select id,config from wifi where enabled=1"):
                self.start(space,uid,blob)

    def add(self,space,c):
        c.checked()
        raw=c.model_dump()
        raw["secret"]=c.secret.get_secret_value()
        blob=self.cipher.encrypt(json.dumps(raw).encode())
        uid=live.pair(space,c,blob)
        self.start(space,uid,blob)
        return {"id":uid}

    def stop(self,space,uid):
        key=(space.path,uid)
        task=self.tasks.pop(key,None)
        if task:
            task.cancel()
        self.status.pop(key,None)

    def start(self,space,uid,blob):
        self.stop(space,uid)
        key=(space.path,uid)
        self.status[key]="Connecting"
        try:
            c=Config.model_validate_json(self.cipher.decrypt(blob))
        except (InvalidToken,ValueError):
            self.status[key]="Reconnect with new settings"
            return
        self.tasks[key]=asyncio.create_task(self.run(space,uid,key,c))

    async def run(self,space,uid,key,c):
        while True:
            try:
                c.checked()
                if c.mode=="MQTT":
                    await self.subscribe(space,uid,key,c)
                else:
                    data=await asyncio.wait_for(fetch(c),9)
                    live.record(space,uid,convert(data,c),wifi=True)
                    self.status[key]="Receiving"
            except (ValueError,KeyError,TypeError,HTTPException):
                self.status[key]="Check device, field or unit"
            except Exception:
                self.status[key]="Connection failed · retrying"
            await asyncio.sleep(5)

    async def subscribe(self,space,uid,key,c):
        loop=asyncio.get_running_loop()
        q=asyncio.Queue(maxsize=1)
        def push(payload):
            if q.full():
                q.get_nowait()
            q.put_nowait(payload)
        def connected(client,userdata,flags,code,props):
            if not code.is_failure:
                client.subscribe(c.target,0)
            else:
                loop.call_soon_threadsafe(push,None)
        def received(client,userdata,msg):
            if len(msg.payload)<=16384 and not msg.retain:
                loop.call_soon_threadsafe(push,msg.payload)
        client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        client.on_connect=connected
        client.on_message=received
        client.on_disconnect=lambda *_:loop.call_soon_threadsafe(push,None)
        if c.username:
            client.username_pw_set(c.username,c.secret.get_secret_value())
        if c.tls:
            client.tls_set()
        client.connect_async(c.host,8883 if c.tls else 1883,keepalive=30)
        client.loop_start()
        try:
            self.status[key]="Waiting for MQTT messages"
            while True:
                payload=await asyncio.wait_for(q.get(),90)
                if payload is None:
                    raise ConnectionError
                try:
                    try:
                        data=json.loads(payload)
                    except ValueError:
                        data=payload.decode()
                    live.record(space,uid,convert(data,c),wifi=True)
                    self.status[key]="Receiving"
                except (ValueError,TypeError,KeyError,HTTPException):
                    self.status[key]="Check MQTT field or unit"
                await asyncio.sleep(.5)
        finally:
            client.disconnect()
            await asyncio.to_thread(client.loop_stop)
