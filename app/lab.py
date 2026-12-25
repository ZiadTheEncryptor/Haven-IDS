"""The lab emits observations only. All addresses are simulated identities."""
import json
import os
import random
import re
import time

import paho.mqtt.client as mqtt
from pydantic import BaseModel, Field
from typing import Literal

DEVICES = {
    "camera": ("Entry camera", "192.0.2.11", 34, 850, ["Factory password", "Exposed service", "Plaintext stream"]),
    "light": ("Hall light", "192.0.2.12", 3, 90, ["Plaintext messages"]),
    "plug": ("Kitchen plug", "192.0.2.13", 7, 160, ["Exposed service"]),
}
EXTRA = {
    "thermostat": ("Smart thermostat",4,125), "lock": ("Smart lock",2,110),
    "doorbell": ("Video doorbell",25,690), "speaker": ("Smart speaker",16,440),
    "tv": ("Smart TV",42,990), "vacuum": ("Robot vacuum",8,240),
    "motion": ("Motion sensor",2,85), "smoke": ("Smoke detector",1,80),
    "fridge": ("Smart fridge",5,140), "fan": ("Smart fan",3,100),
    "ac": ("Air conditioner",6,175), "watch": ("Smart watch",9,210),
    "leak": ("Water leak sensor",1,78), "curtain": ("Smart curtains",3,98)
}
for i,(kind,(title,rate,size)) in enumerate(EXTRA.items(),20):
    DEVICES[kind]=(title,f"192.0.2.{i}",rate,size,[])
DeviceKind = Literal[*DEVICES]
CASES = {
    "Port scanning · camera": ("camera", dict(ports=22, rate=61)),
    "Port scanning · plug": ("plug", dict(ports=13, rate=21)),
    "Brute force · camera": ("camera", dict(failures=10, rate=36)),
    "Brute force · light": ("light", dict(failures=8, rate=10)),
    "ARP spoofing": ("plug", dict(binding_changed=True, proto="ARP")),
    "DoS · camera": ("camera", dict(rate=1200, proto="UDP")),
    "DoS · light": ("light", dict(rate=650)),
    "Unauthorized MQTT": ("plug", dict(denied=True)),
}


# Synthetic observations only. Keep curated teaching examples out of the benchmark.
DEMOS = {
    "Uniform UDP payloads · camera": ("camera", dict(rate=34, proto="UDP", sizes=[1024]*10)),
    "Telemetry surge · light": ("light", dict(rate=28, sizes=[90]*10)),
    "Rejected command · plug": ("plug", dict(rate=7, denied=True, sizes=[160]*10)),
    "Abnormal video burst · camera": ("camera", dict(rate=115, proto="UDP", sizes=[850]*10)),
    "Suspicious command payload · plug": ("plug", dict(rate=7, denied=True, proto="UDP", sizes=[512]*10)),
    "Login failure spike · light": ("light", dict(rate=25, failures=9, sizes=[90]*10)),
    "Multi-signal flood · camera": ("camera", dict(rate=1200, proto="UDP", sizes=[90]*10)),
}
# One synthetic observation per drill. Normal detection and policy enforcement apply.
DRILLS = {
    "Camera stream overload · camera": ("camera",dict(rate=900,proto="UDP",sizes=[850]*10)),
    "Repeated login failures · light": ("light",dict(rate=35,failures=12,proto="UDP",sizes=[512]*10)),
    "Rejected command burst · plug": ("plug",dict(rate=80,denied=True,proto="UDP",sizes=[512]*10)),
}
LAB_CASES = CASES | DEMOS | DRILLS


PERSONAL_CASES = {f"Traffic spike · {d}":(d,dict(rate=500)) for d in EXTRA}


class Flow(BaseModel):
    device: DeviceKind
    source: Literal["192.0.2.1", "192.0.2.50"]
    rate: float = Field(gt=0, le=5000)
    sizes: list[int] = Field(min_length=2, max_length=32)
    proto: Literal["TCP", "UDP", "ARP"] = "TCP"
    ports: int = Field(1, ge=1, le=100)
    failures: int = Field(0, ge=0, le=100)
    binding_changed: bool = False
    denied: bool = False


def fixture(device, case="Normal", rng=random):
    _, _, rate, size, _ = DEVICES[device]
    fields = dict(device=device, source="192.0.2.1", rate=rate * rng.uniform(.85, 1.15),
                  sizes=[round(size * rng.uniform(.8, 1.2)) for _ in range(10)])
    if case != "Normal":
        fields.update((LAB_CASES | PERSONAL_CASES)[case][1], source="192.0.2.50")
    return Flow(**fields)


def connect(handler, topics):
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.username_pw_set("haven",os.environ.pop("MQTT_PASSWORD"))
    client.on_connect = lambda c, *_: [c.subscribe(t, 1) for t in topics] and None
    client.on_message = handler
    client.connect_async("broker", 1883)
    client.loop_start()
    return client


PORT = 38861


def runtime_checks():
    from pathlib import Path
    status = dict(line.split(":",1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
    return dict(nonroot=os.geteuid()!=0, readonly=bool(os.statvfs("/").f_flag & os.ST_RDONLY),
                noCaps=int(status["CapEff"],16)==0, noPrivileges=status["NoNewPrivs"].strip()=="1")


def main():
    import socket
    role = os.environ["ROLE"]
    def receive(client, _, msg):
        if len(msg.payload)>512:
            return
        try:
            uid,device,case = json.loads(msg.payload)
            if not re.fullmatch("[a-f0-9]{32}",uid) or device not in DEVICES:
                return
            if role=="scenario":
                if (LAB_CASES | PERSONAL_CASES).get(case,(None,))[0]!=device:
                    return
            elif case!="Normal" or role not in ("personal",device):
                return
            body = dict(uid=uid,flow=fixture(device,case).model_dump(),checks=runtime_checks())
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
                sock.sendto(json.dumps(body).encode(),("api",PORT))
        except (ValueError,TypeError,OSError):
            return
    client=connect(receive,["lab/sample/"+role])
    while True:
        time.sleep(60)


if __name__ == "__main__":
    main()
