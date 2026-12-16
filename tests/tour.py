"""Record the isolated demonstration workspace, with Arabic explanatory captions."""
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
        #arabic {position:fixed;z-index:100000;bottom:18px;left:6%;width:88%;box-sizing:border-box;
        padding:16px 18px;text-align:center;font:bold 29px/1.4 Arial,sans-serif;direction:rtl;
        border-radius:12px;background:#07151df7;color:#f7fffc;border:2px solid #56e6c2;pointer-events:none}
        body{padding-bottom:240px}html{scroll-behavior:smooth}
        dialog{margin-top:10vh}
        """)
    p.route("**/style.css",css)
    p.goto(url)
    p.evaluate("async data=>{await api('login',data);await refresh()}",account)
    expect(p.locator("#devices .card")).to_have_count(3)
    def caption(text):
        p.evaluate("""text=>{
        const el=document.getElementById('arabic')||document.createElement('div')
        el.id='arabic';el.textContent=text
        ;(document.querySelector('dialog[open]')||document.body).appendChild(el)
        }""",text)
    def focus(sel):
        p.locator(sel).first.evaluate("el=>el.scrollIntoView({block:'center'})")
    def hold(seconds):
        p.wait_for_timeout(seconds*1000)
    caption("هافن بيراقب نشاط أجهزة البيت الذكي وينبّهك لو ظهر سلوك غير معتاد.")
    hold(4)
    p.screenshot(path="/demo/preview.png")
    focus("#discovery")
    caption("هنا بتظهر الخدمات اللي بتعلن عن نفسها على الواي فاي. ده مثال تجريبي.")
    hold(4)
    p.locator("#nearList button").first.click()
    focus("#wifiPanel")
    caption("اختار الخدمة، وهافن هيملأ العنوان تلقائيًا. راجع الإعدادات قبل الربط.")
    hold(4)
    p.click("#cancelPair")
    p.click("#menuToggle")
    p.click('#pages a[href="#home"]')
    focus("#devices")
    caption("في المحاكاة، الكاميرا واللمبة والفيشة بيبعتوا بيانات من دوكر كل ٤ ثواني.")
    hold(5)
    p.click("#menuToggle")
    p.click('#pages a[href="#traffic"]')
    focus("#simulate")
    p.select_option("#case",label="DoS · camera")
    caption("هنجرّب زيادة مفاجئة في حركة بيانات الكاميرا، داخل المحاكاة فقط.")
    hold(3)
    p.click("#run")
    p.click("#menuToggle")
    p.click('#pages a[href="#traffic"]')
    expect(p.locator("#alerts")).to_contain_text("DoS",timeout=9000)
    focus("#plot")
    caption("لاحظ القفزة في الرسم البياني. النظام سجّل تنبيه عالي الخطورة.")
    hold(5)
    p.locator("#alerts button").first.click()
    p.click("#explain")
    caption("التنبيه بيجمع نتيجة القواعد وتوقّعات النموذجين ومدى اختلاف النشاط عن الطبيعي.")
    hold(6)
    p.screenshot(path="/demo/alert-preview.png")
    p.click('[data-action="isolated"]')
    p.click("#menuToggle")
    p.click('#pages a[href="#home"]')
    focus("#devices")
    caption("عزلنا الكاميرا الافتراضية. آخر قراءة ليها ثابتة وباقي الأجهزة مستمرة.")
    hold(6)
    p.click("#menuToggle")
    p.click('#pages a[href="#responses"]')
    p.locator("#actions button").first.click()
    p.click('[data-action="active"]')
    focus("#actions")
    caption("رجّعنا الكاميرا للخدمة. سجلّ الاستجابة بيحفظ القرار ووقت تنفيذه.")
    hold(4)
    focus("header")
    p.click("#evaluate")
    caption("هنا بنقارن طرق الكشف باستخدام البيانات المصنّفة في حساب التجربة.")
    hold(5)
    p.click("#close")
    focus("header")
    caption("من أعلى الصفحة تقدر تنزّل تقرير الحماية أو سجلّ البيانات.")
    hold(4)
    video=p.video
    ctx.close()
    video.save_as("/demo/walkthrough.webm")
    b.close()
