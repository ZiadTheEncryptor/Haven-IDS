"""Use the isolated signup service with a disposable admin and a simulated lab camera."""
import os
import secrets
from playwright.sync_api import sync_playwright,expect

url="https://haven-signup-test:8443"
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path="/usr/bin/chromium",args=["--no-sandbox"])
    ids=[]
    foreign=None
    for admin in (False, True):
        ctx=browser.new_context(ignore_https_errors=True,viewport={"width":390 if not admin else 1440,"height":860})
        p=ctx.new_page()
        p.set_default_timeout(9000)
        name="admin" if admin else "test_"+secrets.token_hex(6)
        password=os.environ["TEST_ADMIN_PASSWORD"] if admin else "A!"+secrets.token_hex(7)
        auth=dict(name=name,password=password)
        headers={"X-Lab":"1"}
        def post(route,data):
            return ctx.request.post(url+"/api/"+route,headers=headers,data=data)
        if not admin:
            assert post("register",dict(auth,email=name+"@example.com")).ok
        assert post("login",auth).ok
        p.goto(url)
        p.fill("#name",name)
        p.fill("#password",password)
        p.click("#submitAuth")
        expect(p.locator("#newSpace")).to_be_visible()
        if admin:
            expect(p.locator("#devices")).to_contain_text("Entry camera")
            assert ctx.request.get(url+"/api/state",headers={"X-Haven-Space":ids[0]}).status==404
        def manage(uid,action,body):
            return ctx.request.post(url+"/api/workspaces/"+uid+"/"+action,
                headers={**headers,"X-Haven-Space":uid},data=body)
        for uid in ("discussion",):
            assert manage(uid,"delete",{"title":"Discussion lab","confirmed":True}).status in (403,404)
            assert manage(uid,"rename",{"title":"Forbidden"}).status in (403,404)
        if admin:
            assert manage(foreign,"delete",{"title":"Work","confirmed":True}).status==404
            assert manage(foreign,"rename",{"title":"Forbidden"}).status==404
        if admin:
            expect(p.locator("#deleteSpace")).to_be_hidden()
        else:
            expect(p.locator("#deleteSpace")).to_be_visible()
        def create(title):
            p.click("#newSpace")
            p.fill("#spaceName",title)
            p.click("#createSpace")
            expect(p.locator("#overview")).to_have_text(title)
            assert p.evaluate("state.name")==name
            return p.evaluate("state.spaceId")
        title="البيت "+secrets.token_hex(2) if not admin else homeTitle
        homeTitle=title
        home=create(title)
        assert home not in ids
        ids.append(home)
        assert post("workspaces",{"title":"  "+title+" "}).status==409
        if not admin:
            expect(p.locator('#pages a[href="#lab"]')).to_be_hidden()
            expect(p.locator("#physical")).to_be_visible()
            assert post("device?device=camera",{}).status==403
            foreign=create("Work")
            p.select_option("#spaceList",value=home)
            expect(p.locator("#overview")).to_have_text(title)
            ctx.close()
            continue
        if p.locator("#menuToggle").is_visible():
            p.click("#menuToggle")
        p.click('#pages a[href="#lab"]')
        p.select_option("#kind","thermostat")
        p.click("#addDevice")
        expect(p.locator("#devices")).to_contain_text("Latest rate",timeout=14000)
        work=create("Work "+secrets.token_hex(2))
        expect(p.locator("#devices .card")).to_have_count(0)
        assert p.evaluate("state.total")==0
        assert len(ctx.request.get(url+"/api/labels.csv",headers={"X-Haven-Space":work}).body().splitlines())==1
        assert not p.locator("#privateLab").count()
        expect(p.locator("#spaceList option[value=personal]")).to_have_text("Personal workspace")
        p.select_option("#spaceList",value="personal")
        expect(p.locator("#overview")).to_have_text("Personal workspace")
        p.select_option("#spaceList",value=home)
        expect(p.locator("#overview")).to_have_text(title)
        p.reload()
        expect(p.locator("#devices")).to_contain_text("Smart thermostat")
        assert len(ctx.request.get(url+"/api/labels.csv",headers={"X-Haven-Space":home}).body().splitlines())>1
        p.click("#renameSpace")
        renamed="بيتي "+secrets.token_hex(3)
        p.fill("#spaceName",renamed)
        p.click("#createSpace")
        expect(p.locator("#overview")).to_have_text(renamed)
        assert p.evaluate("state.spaceId")==home
        expect(p.locator("#devices")).to_contain_text("Smart thermostat")
        p.click("#deleteSpace")
        expect(p.locator("#spaceDescription")).to_contain_text(renamed)
        p.click("#cancelSpace")
        expect(p.locator("#overview")).to_have_text(renamed)
        assert manage(home,"delete",{"title":renamed}).status==422
        assert manage(home,"delete",{"title":title,"confirmed":True}).status==409
        p.click("#deleteSpace")
        p.click("#createSpace")
        expect(p.locator("#spaceList")).to_have_value("personal")
        assert ctx.request.get(url+"/api/state",headers={"X-Haven-Space":home}).status==404
        assert ctx.request.get(url+"/api/state",headers={"X-Haven-Space":work}).ok
        assert p.evaluate("state.spaces.some(s=>s.id==='"+home+"')")==False
        expect(p.locator("#renameSpace")).to_be_visible()
        expect(p.locator("#deleteSpace")).to_be_visible()
        foreign=work
        print("PASS rename preserves devices, cancel, confirmation, stale name and protected spaces")
        expect(p.locator("#spaceList")).to_have_value("personal")
        expect(p.locator("#devices .card")).to_have_count(0)
        p.click("#addDevice")
        expect(p.locator("#devices .card")).to_have_count(1)
        p.click("#renameSpace")
        p.fill("#spaceName","My personal home")
        p.click("#createSpace")
        expect(p.locator("#spaceList option:checked")).to_have_text("My personal home")
        p.reload()
        expect(p.locator("#devices .card")).to_have_count(1)
        p.click("#deleteSpace")
        expect(p.locator("#spaceDescription")).to_contain_text("My personal home")
        p.click("#cancelSpace")
        expect(p.locator("#devices .card")).to_have_count(1)
        p.click("#deleteSpace")
        p.click("#createSpace")
        expect(p.locator("#spaceList option[value=personal]")).to_have_count(0)
        expect(p.locator("#spaceList")).to_have_value(work)
        expect(p.locator("#devices .card")).to_have_count(0)
        assert ctx.request.get(url+"/api/state",headers={"X-Haven-Space":"personal"}).status==404
        if not admin:
            foreign=create("Extra")
            p.select_option("#spaceList",value=work)
            expect(p.locator("#spaceList")).to_have_value(work)
        p.click("#deleteSpace")
        p.click("#createSpace")
        if admin:
            expect(p.locator("#discussionLab")).to_have_attribute("aria-pressed","true")
            expect(p.locator("#deleteSpace")).to_be_hidden()
            expect(p.locator("#renameSpace")).to_be_hidden()
            expect(p.locator("#devices")).to_contain_text("Entry camera")
        else:
            expect(p.locator("#overview")).to_have_text("Extra")
            p.click("#deleteSpace")
            p.click("#createSpace")
            expect(p.locator("#spaceHint")).to_contain_text("No workspaces")
            p.reload()
            expect(p.locator("#spaceHint")).to_contain_text("No workspaces")
            foreign=create("Replacement")
            expect(p.locator("#devices .card")).to_have_count(0)
        print("PASS Personal rename, cancel, delete and last-space fallback")
        if admin:
            p.click("#discussionLab")
            expect(p.locator("#devices")).to_contain_text("Entry camera")
        print("PASS", "admin" if admin else "user", "named spaces, duplicate protection, device separation, reload, CSV and original workspace")
    browser.close()
