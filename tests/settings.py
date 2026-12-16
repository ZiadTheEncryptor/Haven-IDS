"""Run only against the isolated disposable signup service."""
import secrets
from playwright.sync_api import sync_playwright, expect

url="https://haven-signup-test:8443"
name="qa_"+secrets.token_hex(5)
old="A!"+secrets.token_hex(8)
new="B!"+secrets.token_hex(8)
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path="/usr/bin/chromium",args=["--no-sandbox"])
    c=b.new_context(ignore_https_errors=True,viewport={"width":390,"height":844})
    p=c.new_page()
    p.set_default_timeout(6000)
    headers={"X-Lab":"1"}
    def post(path,**data):
        return c.request.post(url+"/api/"+path,headers=headers,data=data)
    assert post("register",name=name,password=old,email=name+"@example.com").ok
    assert post("login",name=name,password=old).ok
    p.goto(url)
    def login(password):
        p.fill("#name",name)
        p.fill("#password",password)
        p.click("#submitAuth")
        expect(p.locator("#identity")).to_have_text(name)
    login(old)
    p.click("#settings")
    p.click("#addressTitle")
    expect(p.locator("#linkedNotice")).to_contain_text(name+"@example.com")
    from pathlib import Path
    p.click("#saveEmail")
    expect(p.locator("#changeCode")).to_be_visible()
    p.fill("#changeCode",Path("/mail",name+"@example.com").read_text().splitlines()[2])
    p.click("#saveEmail")
    expect(p.locator("#settingsStatus")).to_contain_text("Email saved")
    p.click("#addressTitle")
    expect(p.locator("#bindAddress")).to_be_hidden()
    expect(p.locator("#delivery")).to_be_hidden()
    p.fill("#bindSecret","wrong")
    p.click("#saveEmail")
    expect(p.locator("#emailError")).to_contain_text("Incorrect current")
    assert post("account/email",password=old,email=name+"2@example.com").status==403
    p.fill("#bindSecret",old)
    p.click("#saveEmail")
    expect(p.locator("#changeCode")).to_be_visible()
    from pathlib import Path
    outbox=Path("/mail")
    code=(outbox/(name+"@example.com")).read_text().splitlines()[2]
    p.fill("#changeCode","invalid")
    p.click("#saveEmail")
    expect(p.locator("#emailError")).to_contain_text("Invalid")
    p.fill("#changeCode",code)
    p.click("#saveEmail")
    expect(p.locator("#bindAddress")).to_be_visible()
    assert post("account/email/verify",code=code).status==400
    p.fill("#bindAddress",name+"2@example.com")
    p.click("#saveEmail")
    expect(p.locator("#changeCode")).to_be_visible()
    assert p.evaluate("state.accountEmail")==name+"@example.com"
    p.fill("#changeCode",(outbox/(name+"2@example.com")).read_text().splitlines()[2])
    p.click("#saveEmail")
    expect(p.locator("#linkedNotice")).to_contain_text(name+"2@example.com")
    assert post("forgot",email=name+"2@example.com").ok
    import time
    for _ in range(30):
        if "#reset=" in (outbox/(name+"2@example.com")).read_text():break
        time.sleep(.1)
    assert "#reset=" in (outbox/(name+"2@example.com")).read_text()
    print("PASS password and old email confirmation, reset to new address")
    p.click("#passwordDetails summary")
    p.fill("#currentPass","incorrect")
    p.fill("#changedPass",new)
    p.fill("#repeatPass",new+"x")
    p.click("#passwordSubmit")
    expect(p.locator("#changeError")).to_contain_text("do not match")
    p.fill("#repeatPass",new)
    p.click("#passwordSubmit")
    expect(p.locator("#changeError")).to_contain_text("Incorrect current")
    assert post("account/password",current=old,new="weak").status==422
    assert post("account/password",current=old,new=old).status==422
    p.fill("#currentPass",old)
    p.click("#passwordSubmit")
    expect(p.locator("#login")).to_be_visible()
    assert c.request.get(url+"/api/state").status==401
    assert post("login",name=name,password=old).status==401
    login(new)
    print("PASS personal settings, mobile password change, validation and other session invalidation")
    b.close()
