"""Disposable QA server only, with a simulated mail transport and /mail test outbox."""
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
import secrets
import os

url="https://haven-signup-test:8443"
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path="/usr/bin/chromium",args=["--no-sandbox"])
    for admin in (True,False):
        ctx=browser.new_context(ignore_https_errors=True,viewport={"width":390,"height":844})
        p=ctx.new_page()
        p.set_default_timeout(6500)
        name="admin" if admin else "qa_"+secrets.token_hex(5)
        email=name+"@example.com"
        old=os.environ["TEST_ADMIN_PASSWORD"] if admin else "A!"+secrets.token_hex(10)
        new="B!"+secrets.token_hex(9)
        def post(path,**data):
            return ctx.request.post(url+"/api/"+path,headers={"X-Lab":"1"},data=data)
        if not admin:
            assert post("register",name=name,password=old,email=email).ok
        assert post("login",name=name,password=old).ok
        p.goto(url)
        def login(password):
            p.fill("#name",name)
            p.fill("#password",password)
            p.click("#submitAuth")
            expect(p.locator("#identity")).to_have_text(name)
        login(old)
        p.click("#settings")
        if admin:
            p.click("#deliveryTitle")
            p.fill("#mailSender","DDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDD")
            p.fill("#mailKey","a"*64)
            p.fill("#mailConfirm",old)
            p.click("#deliveryForm button")
            expect(p.locator("#deliveryTitle")).to_contain_text("Connected")
        else:
            expect(p.locator("#delivery")).to_be_hidden()
            assert post("admin/mail",deployment=email,api_key="mock",password=old).status==403
        assert post("account/forgot").status==403
        p.click("#addressTitle")
        p.fill("#bindAddress",email)
        expect(p.locator("#bindSecret")).to_be_hidden()
        p.click("#saveEmail")
        expect(p.locator("#changeCode")).to_be_visible()
        code=Path("/mail",email).read_text().splitlines()[2]
        assert code.isdigit() and len(code)==8
        assert post("account/email/activate",code=code).status==400
        p.fill("#changeCode","wrong")
        p.click("#saveEmail")
        expect(p.locator("#emailError")).to_contain_text("Invalid")
        p.fill("#changeCode",code)
        p.click("#saveEmail")
        expect(p.locator("#settingsStatus")).to_contain_text("Email saved")
        assert p.evaluate("state.emailVerified")
        p.click("#passwordDetails summary")
        p.click("#settingsForgot")
        expect(p.locator("#currentPass")).to_be_hidden()
        assert post("account/forgot",email="other@example.com").status==422
        p.click("#passwordSubmit")
        expect(p.locator("#settingsCode")).to_be_visible()
        code=Path("/mail",email).read_text().splitlines()[2]
        assert post("account/forgot/verify",code=code).status==400
        p.fill("#settingsCode","invalid")
        p.click("#passwordSubmit")
        expect(p.locator("#changeError")).to_contain_text("Invalid")
        expect(p.locator("#changedPass")).to_be_hidden()
        p.fill("#settingsCode",code)
        p.click("#passwordSubmit")
        expect(p.locator("#changedPass")).to_be_visible()
        p.fill("#changedPass",new)
        p.fill("#repeatPass",new)
        p.click("#passwordSubmit")
        expect(p.locator("#login")).to_be_visible()
        assert ctx.request.get(url+"/api/state").status==401
        assert post("login",name=name,password=old).status==401
        login(new)
        assert p.evaluate("state.accountEmail")==email
        print("PASS Settings reset, saved address, wrong code, session isolation, forced re-login",name)
    browser.close()
