import os
import time
import json
import base64
import urllib.request
from playwright.sync_api import sync_playwright, expect

url="https://api:8443"
headers={"X-Lab":"1"}
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path="/usr/bin/chromium",args=["--no-sandbox"])
    ctx=browser.new_context(ignore_https_errors=True,viewport={"width":1440,"height":950})
    p=ctx.new_page()
    errors=[]
    p.on("pageerror",lambda exc: errors.append(str(exc)))
    p.goto(url)
    req=ctx.request
    assert req.get(url+"/api/state").status==401
    def login(role):
        assert req.post(url+"/api/login",headers=headers,data=dict(name=role,password=os.environ[role.upper()+"_PASSWORD"])).ok
        p.fill("#name",role)
        p.fill("#password",os.environ[role.upper()+"_PASSWORD"])
        p.click("#submitAuth")
        expect(p.locator("#identity")).to_have_text(role)
        expect(p.locator("#devices .card")).to_have_count(3 if role=="admin" else 0)
    def state():
        return req.get(url+"/api/state").json()
    login("viewer")
    assert req.post(url+"/api/device/restore?device=plug",headers=headers).status==403
    assert p.locator("#simulate").is_hidden()
    p.click("#logout")
    expect(p.locator("#login")).to_be_visible()
    login("admin")
    print("HTTPS, login, viewer restrictions, inventory OK")
    if p.locator("#menuToggle").is_visible():
        p.click("#menuToggle")
    p.click('#pages a[href="#traffic"]')
    for case in state()["cases"]:
        previous=state()
        count=previous["count"]
        last_id=max((e["id"] for e in previous["events"]),default=0)
        p.select_option("#case",label=case)
        p.click("#run")
        for _ in range(50):
            s=state()
            if s["count"]>count:
                break
            time.sleep(.2)
        # Alerts are sorted by severity. Match the new scenario by its event ID.
        a=next(e for e in s["events"] if e["id"]>last_id and e["label"]==case)
        assert s["count"]>count and a["title"]==case.split(" · ")[0],case
        if s["auto"]:
            req.post(url+"/api/device/restore?device="+a["device"],headers=headers)
        print(case,"OK")
    if p.locator("#menuToggle").is_visible():
        p.click("#menuToggle")
    p.click('#pages a[href="#traffic"]')
    p.fill("#q","Unauthorized MQTT")
    p.locator('[data-review="'+str(a["id"])+'"]').click()
    p.evaluate('''()=>{window.open=u=>window.opened=u
    Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async t=>window.draft=t}})}''')
    p.click("#explain")
    expect(p.locator("#draftNotice")).to_contain_text("Question copied")
    assert p.evaluate("opened==='https://gemini.google.com/app' && draft.includes('Random Forest') && !draft.includes('192.0.2.')")
    p.evaluate("window.addEventListener('haven:check-alert',()=>window.dispatchEvent(new Event('haven:alert-ready')))")
    p.click("#explain")
    assert p.evaluate("opened.includes('#haven-alert=') && alertQuestion(opened.split('=')[1])===draft")
    expect(p.locator("#alertInstall")).to_be_hidden()
    expect(p.locator('[data-action="active"]')).to_have_count(0)
    p.click('[data-action="blocked"]')
    expect(p.locator("#devices")).to_contain_text("blocked")
    assert req.post(url+"/api/response/"+str(a["id"])+"?state=active",headers=headers).status==422
    assert req.post(url+"/api/run?case=Unauthorized%20MQTT",headers=headers).json()["blocked"]
    if p.locator("#menuToggle").is_visible():
        p.click("#menuToggle")
    p.click('#pages a[href="#responses"]')
    p.locator("#actions button").first.click()
    p.click('[data-action="isolated"]')
    expect(p.locator("#devices")).to_contain_text("isolated")
    def seen():
        return next(d["seen"] for d in state()["devices"] if d["device"]=="plug")
    t=seen()
    time.sleep(5)
    assert seen()==t
    if p.locator("#menuToggle").is_visible():
        p.click("#menuToggle")
    p.click('#pages a[href="#home"]')
    p.evaluate("()=>location.hash='#responses'")
    p.locator("#actions .row").filter(has_text="plug ·").first.locator("[data-edit]").click()
    p.click('[data-action="active"]')
    expect(p.locator("#modal")).to_be_hidden()
    p.evaluate("()=>location.hash='#home'")
    time.sleep(5)
    assert seen()>t
    p.click("#evaluate")
    expect(p.locator("#scores")).to_contain_text("hybrid")
    p.click("#close")
    assert req.get(url+"/api/report.pdf").body().startswith(b"%PDF")
    assert b"Unauthorized MQTT" in req.get(url+"/api/labels.csv").body()
    assert not errors,errors
    print("Search, explanation, isolation, restore, metrics, PDF and CSV OK")
    p.set_viewport_size({"width":390,"height":844})
    assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
    print("Mobile width OK")
    browser.close()

def get(path,auth=False):
    r=urllib.request.Request(path)
    if auth:
        value=base64.b64encode(("admin:"+os.environ["GRAFANA_PASSWORD"]).encode()).decode()
        r.add_header("Authorization","Basic "+value)
    return json.load(urllib.request.urlopen(r,timeout=6))

assert get("http://prometheus:9090/api/v1/query?query=home_events")["data"]["result"]
home=get("http://grafana:3000/api/dashboards/home",True)
if "redirectUri" in home:
    assert home["redirectUri"].startswith("/d/default-home-dashboard/")
    home=get("http://grafana:3000/api/dashboards/uid/default-home-dashboard",True)
assert len(home["dashboard"]["panels"])==3
assert get("http://grafana:3000/api/datasources/proxy/uid/lab/api/v1/query?query=home_events",True)["data"]["result"]
print("Grafana panels and Prometheus data OK")
