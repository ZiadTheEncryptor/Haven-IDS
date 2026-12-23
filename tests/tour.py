"""Record the isolated demonstration workspace, with English explanatory captions."""
import secrets
from playwright.sync_api import sync_playwright, expect

url="https://haven-signup-test:8443"
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path="/usr/bin/chromium",args=["--no-sandbox"])
    size=dict(width=1280,height=900)
    ctx=b.new_context(ignore_https_errors=True,viewport=size,record_video_dir="/tmp/record",record_video_size=size)
    account=dict(name="demo_"+secrets.token_hex(3),password="Ax!"+secrets.token_hex(12))
    for action in ("register","login"):
        assert ctx.request.post(url+"/api/"+action,data=account if action=="login" else dict(account,email=account["name"]+"@example.com"),headers={"X-Lab":"1"}).ok
    def post(route):
        assert ctx.request.post(url+"/api/"+route,data={},headers={"X-Lab":"1"}).ok
    for d in ("camera","plug","light"):
        post("device?device="+d)
    import time
    time.sleep(5)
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
    p.evaluate("async data=>{await api('login',data);await refresh()}",account)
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
        p.wait_for_timeout(seconds*1000)
    caption("Haven monitors smart home devices and flags unusual activity.")
    hold(4)
    p.screenshot(path="/demo/preview.png")
    focus("#discovery")
    caption("This demo uses a simulated MQTT service to show how Wi-Fi discovery works.")
    hold(4)
    p.locator("#nearList button").first.click()
    focus("#wifiPanel")
    caption("Select a service to fill in its address. Check the details before connecting.")
    hold(4)
    p.click("#cancelPair")
    if p.locator("#menuToggle").is_visible():
        p.click("#menuToggle")
    p.click('#pages a[href="#home"]')
    focus("#devices")
    caption("The simulated camera, light and plug send readings every four seconds.")
    hold(5)
    if p.locator("#menuToggle").is_visible():
        p.click("#menuToggle")
    p.click('#pages a[href="#traffic"]')
    focus("#simulate")
    p.select_option("#case",label="DoS · camera")
    caption("Run a camera traffic spike inside the lab to see how Haven responds.")
    hold(3)
    p.click("#run")
    if p.locator("#menuToggle").is_visible():
        p.click("#menuToggle")
    p.click('#pages a[href="#traffic"]')
    expect(p.locator("#alerts")).to_contain_text("DoS",timeout=9000)
    focus("#plot")
    caption("The camera jumps to 1,200 packets per second. Haven flags a high-severity alert.")
    hold(6)
    p.screenshot(path="/demo/traffic.png")
    p.locator("#alerts button").first.click()
    p.click("#explain")
    caption("Review the matched rule, model scores and deviation from the usual traffic rate.")
    hold(6)
    p.screenshot(path="/demo/alert-preview.png")
    p.click('[data-action="isolated"]')
    expect(p.locator("#modal")).to_be_hidden()
    if p.locator("#menuToggle").is_visible():
        p.click("#menuToggle")
    p.click('#pages a[href="#home"]')
    focus("#devices")
    caption("Isolation pauses the camera while the other devices keep sending readings.")
    hold(6)
    p.click('#devices [data-restore="camera"]')
    if p.locator("#menuToggle").is_visible():
        p.click("#menuToggle")
    p.click('#pages a[href="#responses"]')
    focus("#actions")
    caption("Restore the camera, then open History to review both decisions.")
    hold(2)
    p.locator("[data-history]").first.click()
    expect(p.locator("#modal")).to_be_visible()
    caption("History shows when the camera was isolated and restored.")
    hold(3)
    p.click("#close")
    focus("header")
    p.click("#evaluate")
    expect(p.locator("#modal")).to_be_visible()
    caption("Compare detection methods using labelled observations from this workspace.")
    hold(5)
    p.click("#close")
    focus("header")
    caption("Export a PDF report or download the labelled observations as a CSV file.")
    hold(4)
    video=p.video
    ctx.close()
    video.save_as("/demo/walkthrough.webm")
    b.close()
