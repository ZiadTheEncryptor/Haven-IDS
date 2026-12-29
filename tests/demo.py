"""Record a live lab demonstration with the signed-in dashboard only."""
import os
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path="/usr/bin/chromium",args=["--no-sandbox"])
    size=dict(width=1440,height=960)
    ctx=browser.new_context(ignore_https_errors=True,viewport=size,
                            record_video_dir="/tmp/demo",record_video_size=size)
    root="https://api:8443"
    api=ctx.request
    login=api.post(root+"/api/login",headers={"X-Lab":"1"},
                   data=dict(name="admin",password=os.environ["ADMIN_PASSWORD"]))
    assert login.ok
    p=ctx.new_page()
    p.goto(root)
    p.evaluate("async data=>{await api('login',data);await refresh()}",dict(name="admin",password=os.environ["ADMIN_PASSWORD"]))
    expect(p.locator("#devices .card")).to_have_count(3)
    def pause(seconds=3):
        p.wait_for_timeout(seconds*1000)
    def focus(selector):
        p.locator(selector).first.evaluate("el=>el.scrollIntoView({block:'center',behavior:'smooth'})")
        pause(1)
    pause()
    p.screenshot(path="/demo/dashboard.png")
    if p.locator("#menuToggle").is_visible():
        p.click("#menuToggle")
    p.click('#pages a[href="#traffic"]')
    p.select_option("#case",label="DoS · camera")
    pause(2)
    p.click("#run")
    if p.locator("#menuToggle").is_visible():
        p.click("#menuToggle")
    p.click('#pages a[href="#traffic"]')
    pause(3)
    if p.locator("#menuToggle").is_visible():
        p.click("#menuToggle")
    p.click('#pages a[href="#traffic"]')
    focus("#alerts")
    p.fill("#q","DoS")
    pause(2)
    p.locator("#alerts button").first.click()
    pause()
    p.wait_for_selector("#explain")
    pause(4)
    p.click('[data-action="isolated"]')
    if p.locator("#menuToggle").is_visible():
        p.click("#menuToggle")
    p.click('#pages a[href="#home"]')
    focus("#devices")
    expect(p.locator("#devices")).to_contain_text("isolated")
    pause(4)
    p.evaluate("()=>location.hash='#responses'")
    p.locator("#actions .row").filter(has_text="camera ·").first.locator("[data-edit]").click()
    p.click('[data-action="active"]')
    expect(p.locator("#modal")).to_be_hidden()
    p.evaluate("()=>location.hash='#home'")
    if p.locator("#menuToggle").is_visible():
        p.click("#menuToggle")
    p.click('#pages a[href="#responses"]')
    focus("#actions")
    pause()
    focus("header")
    pause()
    p.click("#evaluate")
    pause(5)
    p.select_option("#sample",label="CICIoT2023 · All")
    pause(4)
    p.click("#close")
    pause(2)
    Path("/demo/report.pdf").write_bytes(api.get(root+"/api/report.pdf").body())
    Path("/demo/labels.csv").write_bytes(api.get(root+"/api/labels.csv").body())
    Path("/demo/evaluation.json").write_text(json.dumps(api.get(root+"/api/evaluation").json(),indent=2))
    video=p.video
    ctx.close()
    video.save_as("/demo/walkthrough.webm")
    browser.close()
    print("Demo exported")
