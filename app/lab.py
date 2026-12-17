"""The lab emits observations only. All addresses are simulated identities."""
import json
import os
import random
import re
import time
import uuid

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
        fields.update((CASES | PERSONAL_CASES)[case][1], source="192.0.2.50")
    return Flow(**fields)


def connect(handler, topics):
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.username_pw_set("haven",os.environ.pop("MQTT_PASSWORD"))
    client.on_connect = lambda c, *_: [c.subscribe(t, 1) for t in topics] and None
    client.on_message = handler
    client.connect_async("broker", 1883)
    client.loop_start()
    return client


def main():
    role = os.environ["ROLE"]
    policy = {}
    def receive(client, _, msg):
        if role=="personal":
            try:
                reply,uid,d=json.loads(msg.payload)
                if re.fullmatch(r"personal/data/[a-f0-9]{32}",reply) and re.fullmatch(r"[a-f0-9]{32}",uid) and d in DEVICES:
                    client.publish(reply,json.dumps([uid,fixture(d).model_dump()]),qos=1)
            except (ValueError,TypeError):
                return
        elif msg.topic == "lab/policy":
            policy.update(json.loads(msg.payload))
        elif role == "scenario":
            case = msg.payload.decode()
            if case in CASES:
                send(client, CASES[case][0], case)

    def send(client, device, case):
        state = policy.get(device)
        if state == "isolated" or (state == "blocked" and case != "Normal"):
            return
        body = dict(uid=uuid.uuid4().hex, label=case, flow=fixture(device, case).model_dump())
        client.publish("lab/flows", json.dumps(body), qos=1)
        print(device, case, body["uid"])

    topics = ["lab/policy"] + (["lab/run"] if role == "scenario" else [])
    if role=="personal":
        topics=["personal/request"]
    client = connect(receive, topics)
    while True:
        if client.is_connected() and role in DEVICES:
            send(client, role, "Normal")
        time.sleep(4)


if __name__ == "__main__":
    main()
