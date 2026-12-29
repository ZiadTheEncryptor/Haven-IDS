"""Destructive test. Run only in the disposable havenreset24 Compose project."""
import os
import secrets
from playwright.sync_api import sync_playwright, expect

assert os.environ.get("DISPOSABLE_RESET_TEST") == "yes"
with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
    for role in ("viewer", "operator", "admin"):
        p = b.new_page(ignore_https_errors=True)
        p.goto("https://api:8443")
        if role == "operator":
            data = dict(name="test"+secrets.token_hex(4), password="Ax!"+secrets.token_hex(12))
            p.evaluate("data=>api('register',data)",dict(data,email=data["name"]+"@example.com"))
        else:
            data = dict(name=role, password=os.environ[role.upper()+"_PASSWORD"])
        p.evaluate("async data=>{await api('login',data);sessionStorage.setItem(tabKey,tabHeaders['X-Haven-Tab']);await refresh()}",data)
        assert p.evaluate("state.theme==='dark'")
        if role=="operator":
            p.click("#theme")
            p.wait_for_function("()=>!document.querySelector('#theme').disabled && document.documentElement.dataset.theme==='light'")
            assert p.evaluate("async()=> (await api('state')).theme==='light'")
        elif role=="viewer":
            assert p.evaluate("async()=> (await fetch('/api/theme?value=light',{method:'POST',headers:tabHeaders})).status===403")
        p.click("#rokuLaunch")
        expect(p.locator("#rokuHint")).to_have_text("Ask about anything")
        assert p.locator("#rokuPanel input[type=checkbox]").count()==0
        if role!="admin":
            assert "proposal" not in p.evaluate("()=>api('roku',{question:'Block camera',discussion:true})")
        p.fill("#rokuInput","Risk score")
        p.click("#rokuSend")
        expect(p.locator(".rokuThinking")).to_have_count(1)
        expect(p.locator(".rokuWriting")).to_have_count(1)
        expect(p.locator("#rokuLog")).to_contain_text("High adds 30")
        expect(p.locator(".rokuReply b").last).to_have_text("Roku")
        for question,part in [("Hi roku","Hi!"),("how haven works","Suricata"),("عامل ايه","تمام")]:
            assert part in p.evaluate("question=>api('roku',{question})",question)["answer"]
        p.click("#rokuClear")
        expect(p.locator("#rokuLog")).not_to_contain_text("High adds 30")
        p.emulate_media(reduced_motion="reduce")
        p.fill("#rokuInput","عامل ايه")
        p.click("#rokuSend")
        expect(p.locator(".rokuReply")).to_contain_text("تمام")
        assert p.locator(".rokuMine").evaluate("e=>getComputedStyle(e).animationName")=="none"
        p.click("#rokuClear")
        p.emulate_media(reduced_motion="no-preference")
        p.click("#rokuClose")
        if role!="admin":
            assert p.evaluate("""async()=> (await fetch('/api/roku/review?aid=1',
                {headers:tabHeaders})).status""")==403
        if role=="operator":
            result=p.evaluate("()=>api('roku',{question:'Riskiest device?'})")
            assert "No linked devices" in result["answer"]
            assert p.evaluate("""async()=> (await fetch('/api/roku',{method:'POST',
                headers:{...tabHeaders,'Content-Type':'application/json'},
                body:JSON.stringify({question:'Help',alert:1})})).status""")==403
        p.click("#settings")
        expect(p.locator("#rokuNotify")).to_be_checked()
        p.uncheck("#rokuNotify")
        p.check("#rokuNotify")
        if role=="viewer":
            expect(p.locator("#routerSettings")).to_be_hidden()
        else:
            p.click("#routerSettings summary")
            expect(p.locator("#routerHost")).to_be_visible()
            expect(p.locator("#openGemini")).to_be_visible()
            expect(p.locator("#routerSettings small")).to_have_count(0)
            expect(p.locator("#routerGuide")).to_have_text("Ask Roku")
            p.evaluate("""()=>{window.open=url=>window.lastDraft=url
                Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async t=>window.copied=t}})}""")
            p.click("#openGemini")
            expect(p.locator("#draftInstall")).to_be_visible()
            assert p.evaluate("copied.includes('Check and save') && lastDraft.endsWith('#haven-router=setup')")
            p.evaluate("()=>{navigator.clipboard.writeText=async()=>{throw Error()}}")
            p.click("#openGemini")
            expect(p.locator("#manualPrompt")).to_be_visible()
            p.evaluate("window.addEventListener('haven:check-draft',()=>window.dispatchEvent(new Event('haven:draft-ready')))")
            p.click("#openGemini")
            expect(p.locator("#draftInstall")).to_be_hidden()
            expect(p.locator("#manualPrompt")).to_be_hidden()
            p.click("#routerGuide")
            expect(p.locator("#emailSettings")).to_be_hidden()
            expect(p.locator("#rokuPanel")).to_be_visible()
            expect(p.locator(".rokuMine")).to_contain_text("connect my router")
            expect(p.locator(".rokuReply")).to_contain_text("Check and save")
            expect(p.locator(".rokuReply")).not_to_contain_text("Gemini ·")
            p.click("#rokuClose")
            p.click("#settings")
            expect(p.locator("#routerState")).to_contain_text("No supported connection")
            assert p.evaluate("async()=>!(await api('router')).saved")
        p.click("#closeSettings")
        def denied():
            expect(p.locator("#resetLab")).to_be_hidden()
            assert p.evaluate("""async()=> (await fetch('/api/discussion/reset',{
                method:'POST',headers:{...tabHeaders,'Content-Type':'application/json'},
                body:JSON.stringify({confirm:'RESET'})})).status""")==403
        if role == "operator":
            expect(p.locator('#pages a[href="#lab"]')).to_be_hidden()
            expect(p.locator("#physical")).to_be_visible()
            p.evaluate("location.hash='lab'")
            expect(p.locator('[data-page="lab"]')).to_be_hidden()
            p.click('#pages a[href="#streams"]')
            expect(p.locator("#streams")).to_be_visible()
            for route in ("device?device=camera","docker/unlink","run?case=test","import"):
                assert p.evaluate("""async route=> (await fetch('/api/'+route,{
                    method:'POST',headers:{...tabHeaders,'Content-Type':'application/json'},
                    body:JSON.stringify({csv:'dummy'})})).status""",route)==403
        if role != "admin":
            denied()
            continue
        expect(p.locator("#resetLab")).to_be_visible()
        p.evaluate("()=>tabHeaders['X-Haven-Space']='personal'")
        p.evaluate("()=>refresh()")
        denied()
        expect(p.locator('#pages a[href="#lab"]')).to_be_visible()
        p.evaluate("()=>api('device?device=camera',{})")
        with p.expect_navigation():
            p.click("#discussionLab")
        expect(p.locator("#devices .card")).to_have_count(3,timeout=20000)
        p.evaluate("()=>api('run?case='+encodeURIComponent('DoS · camera'),{})")
        assert p.evaluate("async()=> (await api('state')).count")>0
        assert p.evaluate("async()=> (await api('state')).risk>0")
        old = p.evaluate("async()=> (await api('state')).alerts.sort((a,b)=>b.id-a.id)[0].id")
        p.evaluate("()=>refresh()")
        p.evaluate("()=>location.hash='#traffic'")
        expect(p.locator("#rokuNotice")).to_contain_text("High alert")
        p.locator("#alerts [data-review]").first.click()
        expect(p.locator("#details summary").filter(has_text="TreeSHAP")).to_contain_text("TreeSHAP")
        p.evaluate('''()=>{window.open=u=>window.opened=u
        Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async t=>window.draft=t}})}''')
        p.click("#explain")
        expect(p.locator("#draftNotice")).to_contain_text("Question copied")
        assert p.evaluate("opened==='https://gemini.google.com/app' && draft.includes('Random Forest') && !draft.includes('192.0.2.')")
        p.evaluate("window.addEventListener('haven:check-alert',()=>window.dispatchEvent(new Event('haven:alert-ready')))")
        p.click("#explain")
        assert p.evaluate("opened.includes('#haven-alert=') && alertQuestion(opened.split('=')[1])===draft")
        expect(p.locator("#alertInstall")).to_be_hidden()
        p.click("#askRoku")
        expect(p.locator("#rokuLog .rokuMine")).to_have_text("YouWhy did this alert fire and what should I do next?")
        expect(p.locator("#rokuLog .rokuReply")).to_contain_text("overwhelm")
        expect(p.locator("#rokuLog .rokuReply")).to_contain_text("Use Isolate")
        expect(p.locator("#rokuLog")).to_contain_text("DoS")
        expect(p.locator("#rokuLog")).to_contain_text("Signature")
        expect(p.locator("#rokuLog button").last).to_contain_text("Review alert")
        summary=p.evaluate("()=>api('roku',{question:'What changed in the last hour?'})")
        assert "packets/s" in summary["answer"] and summary["focus"]=="camera"
        for q in ("Why?","أعزله؟","Should I isolate it?"):
            summary=p.evaluate("x=>api('roku',x)",dict(question=q,previous=summary["focus"]))
            assert summary["focus"]=="camera" and "DoS" in summary["answer"]
        assert "Research" in p.evaluate("()=>api('roku',{question:'Explain TreeSHAP'})")["reference"]
        p.set_viewport_size({"width":375,"height":720})
        assert p.locator("#rokuPanel").bounding_box()["width"]<=375
        p.set_viewport_size({"width":1280,"height":720})
        p.locator("#rokuLog button").last.click()
        expect(p.locator("#details")).to_contain_text("DoS")
        p.evaluate("()=>document.getElementById('modal').close()")
        p.click("#rokuLaunch")
        expect(p.locator("#rokuLog .rokuMine")).to_have_count(1)
        p.emulate_media(reduced_motion="reduce")
        queued=[]
        def cooldown(route):
            queued.append(1)
            route.fulfill(json=({"retryMs":120,"answer":"queued"} if len(queued)==1 else {"answer":"Finished automatically"}))
        p.route("**/api/roku",cooldown)
        p.fill("#rokuInput","A general question")
        p.click("#rokuSend")
        expect(p.locator(".rokuReply").last).to_contain_text("Finished automatically")
        assert len(queued)==2
        p.unroute("**/api/roku",cooldown)
        p.click("#rokuClear")
        def ask(text):
            p.fill("#rokuInput",text)
            p.click("#rokuSend")
            expect(p.locator("#rokuSend")).to_be_enabled()
        ask("Why hybrid detection?")
        expect(p.locator(".rokuReply").last).to_contain_text("96/96")
        ask("اختبرني")
        expect(p.locator(".rokuReply").last).to_contain_text("92")
        p.click("#rokuClear")
        ask("Investigate camera")
        expect(p.locator(".rokuReply").last).to_contain_text("First alert")
        ask("Isolate camera")
        p.locator("#rokuLog button",has_text="Cancel").click()
        assert p.evaluate("async()=> (await api('state')).alerts.length")>0
        ask("Block camera")
        p.locator("#rokuLog button",has_text="Confirm Block").click()
        expect(p.locator("#rokuLog")).to_contain_text("saved to Response log")
        ask("Restore last blocked attack")
        p.locator("#rokuLog button",has_text="Confirm Restore").click()
        expect(p.locator("#rokuLog")).to_contain_text("Restore · #")
        expect(p.locator("#rokuLog button",has_text="Confirm Restore")).to_have_count(0)
        assert p.evaluate("async()=> (await api('state')).devices.find(d=>d.device==='camera').status")=="active"
        p.evaluate("id=>api('response/'+id+'?state=blocked',{})",old)
        ask("Show high alerts")
        expect(p.locator("#level")).to_have_value("High")
        p.select_option("#level","")
        assert p.evaluate("async()=> (await api('run?case='+encodeURIComponent('DoS · camera'),{})).blocked")
        p.evaluate("()=>refresh()")
        expect(p.locator('#devices [data-restore]')).to_have_count(0)
        p.evaluate("()=>location.hash='#responses'")
        assert p.evaluate("""async()=>{const r=await fetch('/api/report.pdf',{headers:tabHeaders});
            return r.ok && (await r.text()).startsWith('%PDF')}""")
        expect(p.locator("#actions")).to_contain_text("Signature (DoS)")
        p.locator("#actions [data-history]").first.click()
        expect(p.locator("#details")).to_contain_text("Sample blocked")
        expect(p.locator("#details")).to_contain_text("Behavior")
        p.click("#close")
        p.locator("#actions [data-edit]").first.click()
        p.click('[data-action="active"]')
        p.wait_for_function("()=>state.actions[0].current==='active'")
        assert p.evaluate("id=>!state.alerts.some(a=>a.id===id)",old)
        p.evaluate("()=>location.hash='#home'")
        p.evaluate("id=>api('response/'+id+'?state=isolated',{})",old)
        assert p.evaluate("async()=> (await api('state')).actions.length")>0
        p.click("#resetLab")
        p.fill("#resetText","wrong")
        expect(p.locator("#resetConfirm")).to_be_disabled()
        p.click("#resetCancel")
        assert p.evaluate("async()=> (await api('state')).count")>0
        p.click("#resetLab")
        expect(p.locator("#resetText")).to_have_value("")
        p.fill("#resetText","RESET")
        with p.expect_navigation():
            p.click("#resetConfirm")
        expect(p.locator("#resetLab")).to_be_visible()
        expect(p.locator("#devices .card")).to_have_count(3,timeout=20000)
        assert p.evaluate("state.risk===0 && state.devices.every(d=>d.risk===0 && d.status==='active')")
        expect(p.locator("#devices progress[value='0']")).to_have_count(3)
        expect(p.locator("#kpis .number").first).to_have_text("0 / 100")
        assert p.evaluate("state.count===0 && !state.actions.length && state.events.every(e=>e.id>"+str(old)+")")
        p.evaluate("()=>api('run?case='+encodeURIComponent('DoS · camera'),{})")
        assert p.evaluate("async()=> (await api('state')).count")>0
        assert p.evaluate("async()=> (await api('state')).risk>0")
        p.evaluate("()=>refresh()")
        demos=p.evaluate("state.demos")
        assert len(demos)==10
        expect(p.locator('#case optgroup[label="Attack simulations"] option')).to_have_count(10)
        for case,expected in zip(demos,["M","B","S","BM","SM","SB","SBM"]):
            run="name=>api('run?case='+encodeURIComponent(name),{})"
            p.evaluate(run,case)
            alert=p.evaluate("async()=> (await api('state')).alerts.sort((a,b)=>b.id-a.id)[0]")
            p.evaluate("id=>api('response/'+id+'?state=blocked',{})",alert["id"])
            reason=p.evaluate(run,case)["reason"]
            actual="".join(k for k,name in zip("SBM",["Signature","Behavior","ML"]) if name in reason)
            assert actual==expected,(case,reason)
            p.evaluate("a=>api('device/restore?device='+a.device+'&alert='+a.id,{})",alert)
            print(case,reason)
        p.evaluate("()=>api('response-policy?mode=blocked',{})")
        pair=["DoS · camera","Camera stream overload · camera"]
        for name in pair:
            p.evaluate(run,name)
        rows=p.evaluate("async()=> (await api('state?page=1')).actions.slice(0,2)")
        assert {a["scenario"] for a in rows}==set(pair) and all(a["current"]=="blocked" for a in rows)
        for a in rows:
            assert p.evaluate(run,a["scenario"])["blocked"]
            p.evaluate("a=>api('device/restore?device='+a.device+'&alert='+a.alert,{})",a)
        p.evaluate("document.getElementById('evaluate').click()")
        expect(p.locator("#matrix")).to_contain_text("TP 5352")
        p.select_option("#cut","50")
        expect(p.locator("#matrix")).not_to_contain_text("TP 5352")
        p.keyboard.press("Escape")
        drills=demos[-3:]
        expect(p.locator('label[for="highPolicy"]')).to_have_text("Auto response")
        for case,mode in zip([demos[0],demos[1],drills[0]],["blocked","isolated","isolated"]):
            p.evaluate("mode=>api('response-policy?mode='+mode,{})",mode)
            p.evaluate(run,case)
            latest=p.evaluate("async()=> (await api('state?page=1')).actions[0]")
            assert latest["current"]==mode and latest["actor"]=="automatic"
            p.evaluate("a=>api('device/restore?device='+a.device+'&alert='+a.alert,{})",latest)
        p.evaluate("()=>api('response-policy?mode=manual',{})")
        for case,action in zip(drills,['blocked','isolated','blocked']):
            p.evaluate(run,case)
            snapshot=p.evaluate("async()=> await api('state?page=1')")
            a=max(snapshot['alerts'],key=lambda row: row['id'])
            assert a['severity']=='High' and all(a['result'][k] for k in ('ML','behavior','rule')),a
            assert next(d for d in snapshot['devices'] if d['device']==a['device'])['status']=='active'
            p.evaluate("x=>api('response/'+x.id+'?state='+x.action,{})",dict(id=a["id"],action=action))
            p.evaluate("a=>api('device/restore?device='+a.device+'&alert='+a.id,{})",a)
            print(case,action)
        result=p.evaluate("()=>api('roku',{question:'Riskiest device?'})")
        assert result['source']=='Dashboard' and 'camera' in result['answer']
        print("Reset, cancellation, isolation and replay passed")
    b.close()
