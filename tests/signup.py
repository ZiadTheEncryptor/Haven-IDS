import os
import secrets
import time
from playwright.sync_api import sync_playwright, expect

url = "https://haven-signup-test:8443"
headers = {"X-Lab":"1"}
name = "guest_" + secrets.token_hex(5)
password = "A!" + secrets.token_hex(3)
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path="/usr/bin/chromium",args=["--no-sandbox"])
    page = browser.new_context(ignore_https_errors=True).new_page()
    page.goto(url)
    def post(path, **body):
        if path=="register":
            body["email"]=name+"@example.com"
        return page.request.post(url+"/api/"+path,headers=headers,data=body)
    for weak in ["A!12345","lowercase!","Uppercase","Uppercase "]:
        assert post("register",name=name,password=weak).status == 422
    assert post("register",name="Admin",password=password).status == 409
    assert post("register",name=name,password=password,role="admin").status == 422
    page.click("#switchAuth")
    page.fill("#name",name)
    page.fill("#email",name+"@example.com")
    page.fill("#password",password)
    page.fill("#confirm",password+"a")
    page.click("#submitAuth")
    expect(page.locator("#authError")).to_contain_text("do not match")
    page.fill("#confirm",password)
    page.click("#submitAuth")
    expect(page.locator("#heading")).to_have_text("Welcome to Haven")
    assert post("register",name=name.upper(),password=password).status == 409
    assert post("login",name=name,password=password+"a").status == 401
    page.fill("#password",password)
    page.click("#submitAuth")
    expect(page.locator("#identity")).to_have_text(name)
    assert post("login",name=name,password=password).ok
    assert page.locator("#simulate").is_hidden()
    assert page.locator("#kind option").count()==0
    other=page.context.new_page()
    other.goto(url)
    expect(other.locator("#login")).to_be_visible()
    expect(other.locator("#main")).to_be_hidden()
    other.close()
    expect(page.locator("#physical")).to_be_visible()
    assert post("device?device=camera").status==403
    assert post("import",csv="dummy").status==403
    page.click("#logout")
    expect(page.locator("#login")).to_be_visible()
    guest,guest_password=name,password
    name,password="admin",os.environ["TEST_ADMIN_PASSWORD"]
    def admin_space():
        page.select_option("#spaceList",value="personal")
        expect(page.locator("#overview")).to_have_text("Personal workspace")
    page.fill("#name",name)
    page.fill("#password",password)
    page.click("#submitAuth")
    admin_space()
    headers["X-Haven-Space"]="personal"
    assert post("login",name=name,password=password).ok
    if page.locator("#menuToggle").is_visible():
        page.click("#menuToggle")
    page.click('#pages a[href="#lab"]')
    page.click("#dockerLink")
    page.fill("#dockerName","sample")
    page.fill("#dockerToken","invalid")
    page.click("#verifyDocker")
    expect(page.locator("#dockerError")).to_contain_text("personal access token")
    page.click("#dockerLink")
    with page.expect_download() as file:
        page.click('a[href="/api/report.pdf"]')
    assert file.value.path().read_bytes().startswith(b"%PDF")
    def state():
        return page.request.get(url+"/api/state",headers=headers).json()
    assert state()["role"]=="admin" and not state()["devices"]
    assert post("run?case=Unauthorized%20MQTT").status==409
    assert post("import",csv="device,rate,sizes\nlight,3,80;90\nplug,0,100;200").status==422
    assert not state()["devices"]
    page.click("#addDevice")
    expect(page.locator("#devices .card")).to_have_count(1)
    if page.locator("#menuToggle").is_visible():
        page.click("#menuToggle")
    page.click('#pages a[href="#traffic"]')
    page.select_option("#case",label="DoS · camera")
    page.click("#run")
    expect(page.locator("#alerts")).to_contain_text("DoS")
    aid=state()["alerts"][0]["id"]
    assert post(f"response/{aid}?state=isolated").ok
    assert state()["devices"][0]["status"]=="isolated"
    assert post(f"response/{aid}?state=active").status==422
    assert post("device/restore?device=camera").ok
    assert not state()["alerts"]
    if page.locator("#menuToggle").is_visible():
        page.click("#menuToggle")
    page.click('#pages a[href="#lab"]')
    page.set_input_files("#dataset",{"name":"test.csv","mimeType":"text/csv",
        "buffer":page.request.get(url+"/template.csv").body()})
    page.click("#importData")
    expect(page.locator("#devices .card")).to_have_count(2)
    assert b"Suspicious" in page.request.get(url+"/api/labels.csv",headers=headers).body()
    assert page.request.get(url+"/api/report.pdf",headers=headers).body().startswith(b"%PDF")
    second=browser.new_context(ignore_https_errors=True).request
    for route in ("register","login"):
        assert second.post(url+"/api/"+route,headers=headers,data=dict(name=guest+"b",password=guest_password,**({"email":guest+"b@example.com"} if route=="register" else {}))).ok
    assert not second.get(url+"/api/state?owner=admin").json()["devices"]
    for route in ("evaluation","labels.csv"):
        assert second.get(url+"/api/"+route).status==403
    for route in (f"response/{aid}?state=isolated",f"explain/{aid}","device?device=light"):
        assert second.post(url+"/api/"+route,headers=headers,data={}).status==403
    assert {d["device"] for d in state()["devices"]}=={"plug","camera"}
    assert post("sensors",name="old").status in (404,405)
    assert page.locator("#nearList").count()==1
    before=state()["total"]
    page.goto("about:blank")
    time.sleep(9)
    after=state()["total"]
    assert after>=before+2,(before,after)
    assert post("device/stop?device=camera").ok
    stopped=state()["total"]
    time.sleep(5)
    assert state()["total"]==stopped
    print("PASS Docker publishes with dashboard closed and stops on request",before,after)
    page.goto(url)
    expect(page.locator("#login")).to_be_visible()
    page.fill("#name",name)
    page.fill("#password",password)
    page.click("#submitAuth")
    expect(page.locator("#identity")).to_have_text(name)
    admin_space()
    page.once("dialog",lambda d:d.accept())
    page.click('#devices [data-remove="camera"]')
    expect(page.locator('#devices [data-remove="camera"]')).to_have_count(0)
    assert {a["device"] for a in state()["alerts"]}=={"plug"}
    assert state()["devices"][0]["device"]=="plug"
    if page.locator("#menuToggle").is_visible():
        page.click("#menuToggle")
    page.click('#pages a[href="#lab"]')
    page.select_option("#kind","thermostat")
    page.click("#addDevice")
    expect(page.locator("#devices")).to_contain_text("Smart thermostat")
    expect(page.locator("#devices .card").filter(has_text="Smart thermostat")).to_contain_text("Latest rate",timeout=12000)
    if page.locator("#menuToggle").is_visible():
        page.click("#menuToggle")
    page.click('#pages a[href="#traffic"]')
    page.select_option("#case",label="Traffic spike · thermostat")
    page.click("#run")
    expect(page.locator("#alerts")).to_contain_text("thermostat")
    if page.locator("#menuToggle").is_visible():
        page.click("#menuToggle")
    page.click('#pages a[href="#home"]')
    page.click("#scan",timeout=13000)
    expect(page.locator("#scan")).to_be_disabled()
    print("PASS separate tabs, login on reopen, download, deletion, new simulation and rescan")
    page.click("#logout")
    expect(page.locator("#login")).to_be_visible()
    print("PASS registration, virtual devices, CSV, actions, exports and two-account isolation")
    browser.close()
