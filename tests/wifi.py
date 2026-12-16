"""Run on an internal Docker network with a separate test broker and publisher."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import json
import secrets
import socket
import time
from playwright.sync_api import sync_playwright, expect

token=secrets.token_hex(24)
host=socket.gethostbyname(socket.gethostname())
broker=socket.gethostbyname("haven-test-mqtt")
url="https://haven-signup-test:8443"
entity={"entity_id":"sensor.office","state":"77","attributes":{"friendly_name":"Office","unit_of_measurement":"°F","device_class":"temperature"}}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path=="/rpc/Switch.GetStatus?id=0":
            result={"output":True,"apower":56.7,"aenergy":{"total":1200}}
        elif self.headers.get("Authorization")!="Bearer "+token:
            return self.send_error(403)
        elif self.path=="/api/states":
            result=[entity,{"entity_id":"script.skip"}]
        elif self.path=="/api/states/sensor.office":
            result=entity
        else:
            return self.send_error(404)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(result).encode())

    def log_message(self,*args):
        pass


for port in [80,8123]:
    server=ThreadingHTTPServer(("0.0.0.0",port),Handler)
    Thread(target=server.serve_forever,daemon=True).start()

with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path="/usr/bin/chromium",args=["--no-sandbox"])
    def login():
        p=b.new_page(ignore_https_errors=True)
        data={"name":"w"+secrets.token_hex(5),"password":"A!"+secrets.token_hex(8)}
        for route in ["register","login"]:
            assert p.request.post(url+"/api/"+route,headers={"X-Lab":"1"},data=data if route=="login" else dict(data,email=data["name"]+"@example.com")).ok
        p.goto(url)
        p.evaluate("async data=>{await api('login',data);await refresh()}",data)
        return p
    p=login()
    p.locator("#nearList button").first.click()
    expect(p.locator("#wifiHost")).to_have_value("192.168.1.88")
    def choose(mode,addr):
        p.evaluate("([mode,host])=>updateNearby({...state,nearby:[{mode,host}]})",[mode,addr])
        p.locator("#nearList button").first.click()
    choose("Home Assistant",host)
    p.uncheck("#wifiTls")
    p.fill("#wifiSecret",token)
    p.click("#loadEntities")
    expect(p.locator("#wifiStatus")).to_have_text("1 entities found")
    p.select_option("#entities","sensor.office")
    p.click("#wifiLink")
    cards=p.locator("#sensorCards")
    expect(cards).to_contain_text("25 °C",timeout=9000)
    expect(p.locator("#savedEntities")).to_contain_text("Office")
    choose("Shelly",host)
    p.fill("#wifiName","Outlet")
    p.click("#wifiLink")
    expect(cards).to_contain_text("56.7 W",timeout=9000)
    choose("MQTT",broker)
    p.fill("#wifiName","Meter")
    p.fill("#wifiTarget","home/meter")
    p.select_option("#wifiMetric","power")
    p.uncheck("#wifiTls")
    p.click("#wifiLink")
    expect(cards).to_contain_text("42.5 W",timeout=10000)
    def sensors(page):
        res=page.request.get(url+"/api/state")
        assert token not in res.text()
        return res.json()["sensors"]
    assert len(sensors(p))==3
    second=login()
    assert not sensors(second)
    uid=sensors(p)[0]["id"]
    def post(page,route,data={}):
        return page.request.post(url+"/api/"+route,headers={"X-Lab":"1"},data=data)
    assert post(second,"wifi/"+uid+"/pause").status==404
    for addr in ["127.0.0.1","169.254.169.254","8.8.8.8",socket.gethostbyname("broker")]:
        assert post(p,"wifi",dict(name="bad",mode="MQTT",host=addr,target="test")).status==422
    assert post(p,"wifi",dict(name="bad",mode="MQTT",host=broker,target="#")).status==422
    p.goto("about:blank")
    time.sleep(6)
    assert all(len(x["history"])>=2 for x in sensors(p))
    assert post(p,"wifi/"+uid+"/pause").ok
    assert not sensors(p)[0]["enabled"]
    assert post(p,"wifi/"+uid+"/resume").ok
    for device in sensors(p):
        assert post(p,"sensors/"+device["id"]+"/remove").ok
    assert not sensors(p)
    print("PASS Home Assistant list and conversion, Shelly readings, MQTT streaming, background collection, privacy, validation, pause/resume, removal")
    b.close()
