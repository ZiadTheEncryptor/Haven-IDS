"""Receive only requested UDP samples from internal Compose peers."""
import asyncio
import json
import logging
import secrets
import socket
import time
from collections import deque
from threading import Lock

from . import workspaces
from .lab import Flow, PORT


def allowed(state, peer, expected, private_scenario):
    return peer == expected and (state == "active" or (state == "blocked" and not private_scenario))


class Fleet:
    def __init__(self):
        self.active = {}
        self.pending = {}
        self.lock = Lock()
        self.recent = {}
        self.on_alert = lambda alert: None

    def load(self, store, root, engine):
        self.store = store
        with store.db() as db:
            for name in workspaces.private_keys(db):
                if name.partition(":")[0] != "admin":
                    continue
                space = workspaces.personal(root, engine, name)
                with space.db() as personal:
                    for (device,) in personal.execute("select device from virtual"):
                        self.active[name, device] = space

    def forget(self, role, path):
        with self.lock:
            for key in list(self.active):
                if key[0] == role:
                    del self.active[key]
            self.recent.pop(path, None)
            for uid, item in list(self.pending.items()):
                if item[0].path == path:
                    del self.pending[uid]

    def remove(self, space, device):
        with self.lock:
            self.recent[space.path] = deque((x for x in self.recent.get(space.path, ())
                                            if x["device"] != device), maxlen=240)
            for uid, item in list(self.pending.items()):
                if item[0].path == space.path and item[1] == device:
                    del self.pending[uid]

    def view(self, space):
        with self.lock:
            rows = [x for x in self.recent.get(space.path, ()) if x["ts"] > time.time()-60]
        return dict(count=len(rows), size=sum(x["size"] for x in rows),
                    denied=sum(x["denied"] for x in rows), latest=rows[-4:][::-1],
                    checks={x["device"]:x["checks"] for x in rows
                            if x["role"]!="scenario" and not x["denied"]})

    async def request(self, client, space, device, case="Normal"):
        role = "scenario" if case!="Normal" else ("personal" if space.private else device)
        if not client.is_connected() or role not in {"camera","plug","light","personal","scenario"}:
            return False
        loop = asyncio.get_running_loop()
        # Resolve the service on every request. Compose may change IPs on restart.
        ip = await asyncio.wait_for(loop.run_in_executor(None,socket.gethostbyname,role), 3)
        if space.private and case=="Normal" and not any(
                key[1]==device and current.path==space.path for key,current in self.active.items()):
            return False
        uid = secrets.token_hex(16)
        response = loop.create_future()
        with self.lock:
            self.pending[uid] = (space, device, case, role, ip, response)
        try:
            if client.publish("lab/sample/"+role,json.dumps([uid,device,case]),qos=1).rc:
                return False
            return await asyncio.wait_for(response, 12 if case!="Normal" else 4)
        finally:
            with self.lock:
                self.pending.pop(uid,None)

    def accept(self, item, uid, raw, ip, size, detailed=False):
        space,device,case,role,expected,_ = item
        flow = Flow.model_validate(raw["flow"])
        if flow.device != device or flow.source != ("192.0.2.1" if case=="Normal" else "192.0.2.50"):
            return False
        checks = {k: raw["checks"].get(k) is True for k in ("nonroot","readonly","noCaps","noPrivileges")}
        with space.db() as db:
            db.execute("begin immediate")
            row = db.execute("select state from devices where device=?", (device,)).fetchone()
            if space.private and (not row or (case=="Normal" and not db.execute(
                    "select 1 from virtual where device=?", (device,)).fetchone())):
                return False
            ok = allowed(row[0] if row else "active",ip,expected,space.private and case!="Normal")
            dropped = False
            if ok:
                alert = space.ingest(uid,case,flow.model_dump(),db)
                dropped = db.drop_reason if alert is False else None
                ok = not dropped
        with self.lock:
            self.recent.setdefault(space.path,deque(maxlen=240)).append(dict(
                ts=time.time(), device=device, role=role, size=size, denied=not ok, checks=checks))
        if ok and alert and not space.private:
            self.on_alert(alert)
        if detailed and ok is False and dropped:
            return {"blocked":True,"reason":dropped}
        return ok

    async def listen(self, sock):
        loop = asyncio.get_running_loop()
        while True:
            packet,(ip,_) = await loop.sock_recvfrom(sock,4097)
            if len(packet)>4096:
                continue
            try:
                raw = json.loads(packet)
                uid = raw["uid"]
                with self.lock:
                    item = self.pending.get(uid)
                    if not item or ip!=item[4]:
                        continue
                    del self.pending[uid]
                try:
                    result = await asyncio.to_thread(self.accept,item,uid,raw,ip,len(packet),True)
                except Exception:
                    logging.warning("Unable to process sample")
                    result = False
                if not item[-1].done():
                    item[-1].set_result(result)
            except Exception:
                logging.warning("Invalid lab sample or unavailable workspace")

    async def run(self, client):
        while True:
            try:
                while not client.is_connected():
                    await asyncio.sleep(1)
                with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as route:
                    route.connect(("broker",1883))
                    address = route.getsockname()[0]
                with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
                    sock.bind((address,PORT))
                    sock.setblocking(False)
                    reader = asyncio.create_task(self.listen(sock))
                    try:
                        while not reader.done():
                            jobs = [(d,self.store) for d in ("camera","plug","light")]
                            jobs.extend((d,s) for (_,d),s in list(self.active.items()))
                            policies = {}
                            for _,space in jobs:
                                if space.path not in policies:
                                    policies[space.path] = space.policy()
                            await asyncio.gather(*(self.request(client,s,d) for d,s in jobs
                                if policies[s.path].get(d)!="isolated"),return_exceptions=True)
                            await asyncio.sleep(4)
                        await reader
                    finally:
                        reader.cancel()
                        await asyncio.gather(reader,return_exceptions=True)
            except Exception:
                logging.warning("Reconnecting lab receiver")
                await asyncio.sleep(3)
