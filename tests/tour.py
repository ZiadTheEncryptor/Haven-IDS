"""Record the isolated demonstration workspace, with English explanatory captions."""
import re
import os
import time
from playwright.sync_api import sync_playwright, expect

url="https://api:8443"
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path="/usr/bin/chromium",args=["--no-sandbox"])
    size=dict(width=1280,height=1024)
    ctx=b.new_context(ignore_https_errors=True,locale="en-US",timezone_id="UTC",viewport=size,record_video_dir="/tmp/record",record_video_size=size)
    assert os.environ.get("DISPOSABLE_TOUR")=="yes"
    account=dict(name="admin",password=os.environ["ADMIN_PASSWORD"])
    headers={"X-Lab":"1","X-Haven-Space":"personal"}
    assert ctx.request.post(url+"/api/login",data=account,headers=headers).ok
    def post(route):
        assert ctx.request.post(url+"/api/"+route,data={},headers=headers).ok
    for d in ("camera","plug","light"):
        post("device?device="+d)
    time.sleep(12)
    p=ctx.new_page()
    def css(route):
        res=route.fetch()
        route.fulfill(response=res,body=res.text()+"""
        #tourCaption {position:fixed;z-index:100000;bottom:0;left:0;width:100%;box-sizing:border-box;
        padding:20px 28px;text-align:center;font:600 23px/1.35 Arial,sans-serif;
        background:#07151d;color:#f7fffc;border-top:3px solid #56e6c2;pointer-events:none}
        body{padding-bottom:240px}html{scroll-padding-bottom:90px}
        dialog{margin-top:10vh}
        """)
    p.route("**/style.css",css)
    p.goto(url)
    p.evaluate("async data=>{tabHeaders['X-Haven-Space']='personal';await api('login',data);await refresh()}",account)
    expect(p.locator("#devices .card")).to_have_count(3)
    def caption(text):
        p.evaluate("""text=>{
        const el=document.getElementById('tourCaption')||document.createElement('div')
        el.id='tourCaption';el.textContent=text
        ;(document.querySelector('dialog[open]')||document.body).appendChild(el)
        }""",text)
    def focus(sel):
        p.locator(sel).first.evaluate("el=>el.scrollIntoView({block:'center'})")
    def hold(seconds):
        check_screen()
        p.wait_for_timeout(seconds*1000)
    def check_screen():
        assert not re.search(r"[\w.+-]+@[\w.-]+|https?://|[A-Za-z]:\\",p.locator("body").inner_text())
        assert not p.locator('input[type=password]:visible').count()
    def capture(name):
        check_screen()
        p.screenshot(path="/demo/"+name+".png")
    caption("Haven compares live device traffic with each device’s usual rate.")
    hold(4)
    capture("preview")
    p.click('#pages a[href="#lab"]')
    caption("Build a private lab with virtual devices running in Docker.")
    hold(4)
    p.click('#pages a[href="#traffic"]')
    p.select_option("#case",label="DoS · camera")
    caption("Run a simulated denial of service scenario on the camera.")
    hold(3)
    p.click("#run")
    expect(p.locator("#scenarioReview")).to_be_visible(timeout=15000)
    caption("The camera’s traffic spikes. The chart and alert show when it happened.")
    hold(5)
    capture("traffic")
    p.click("#scenarioReview")
    expect(p.locator("#explain")).to_be_visible()
    caption("Compare the packet rate with the baseline and review the detection evidence.")
    hold(5)
    capture("alert-preview")
    p.click('[data-action="isolated"]')
    expect(p.locator("#modal")).to_be_hidden()
    p.click('#pages a[href="#home"]')
    focus("#devices")
    caption("Isolation pauses the camera while the other devices keep sending readings.")
    hold(6)
    p.evaluate("()=>location.hash='#responses'")
    p.locator("#actions .row").filter(has_text="camera ·").first.locator("[data-edit]").click()
    p.click('[data-action="active"]')
    expect(p.locator("#modal")).to_be_hidden()
    p.evaluate("()=>location.hash='#home'")
    p.click('#pages a[href="#responses"]')
    focus("#actions")
    caption("Restore the camera, then open History to review both decisions.")
    hold(2)
    p.locator("[data-history]").first.click()
    expect(p.locator("#modal")).to_be_visible()
    caption("History shows when the camera was isolated and restored.")
    hold(3)
    p.click("#close")
    caption("The response log keeps one entry per alert and a history of each change.")
    hold(4)
    video=p.video
    ctx.close()
    video.save_as("/demo/walkthrough.webm")
    b.close()
