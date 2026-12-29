"""Read-only responses computed from the authenticated workspace only."""
import re
import time
from . import roku
from .lab import LAB_CASES
from .services import ALERT_REASONS


RANK = r"أخطر|اخطر|الأخطر|الاخطر|اعلى|أعلى|خطر|خطير|خطورة|خطوره|riskiest|most at risk|danger|at risk|highest|worst|priority|most risky"
DATA = r"blocked attacks|attacks are blocked|الهجمات المحظورة|devices?|camera|plug|light|alerts?|device status|risk score|risk|inventory|home risk|جهاز|أجهز|اجهز|كاميرا|لمب|فيش|ريسك|سكور|تنبيه|محظور|معزول"
DEVICE = {"camera":r"camera|كاميرا","light":r"light|لمب|إضاءة","plug":r"plug|فيش|مقبس"}


def reply(answer):
    return dict(source="Dashboard",answer=answer)


def physical(items, ar):
    if not items:
        return "مفيش أجهزة مربوطة في المساحة دي. من Home اختار Scan again واربط جهاز متوافق." if ar else "No linked devices here. On Home choose Scan again and link a compatible device."
    issues = []
    for item in items:
        for note in item.get("audit",[]):
            for weight,en,arabic in (
                (4,"Credential on a plaintext link","بيانات اعتماد على اتصال مش مشفر. أوقف القراءات وفعّل TLS قبل الاستئناف."),
                (3,"Unencrypted link","اتصال غير مشفر. فعّل TLS أو استخدم بوابة موثوقة."),
                (2,"Configuration unreadable","تعذر قراءة الإعدادات. أعد ربط الجهاز."),
                (1,"No saved credential","مفيش بيانات اعتماد محفوظة. راجع صلاحيات الوصول.")):
                if note.startswith(en):
                    issues.append((weight,item["name"],arabic if ar else note))
    names=", ".join(s["name"] for s in items[:10])
    header = (f"الأجهزة المربوطة هنا {len(items)}. القراءات الحية ملهاش درجة خطورة محسوبة. " if ar else
              f"{len(items)} linked devices. Live readings have no calculated risk score. ")
    header+=names+"\n"
    if not issues:
        return header+("مفيش تحذيرات اتصال تحدد جهاز أخطر. ده مش ضمان للأمان." if ar else
                       "No connection warnings distinguish one as riskier. This does not prove safety.")
    top=max(i[0] for i in issues)
    return header+("راجع الأول\n" if ar else "Check these connections first\n")+"\n".join(
        f"{name} — {reason}" for weight,name,reason in issues if weight==top)[:1400]


def dashboard(q, space, sensors, previous="", viewer=False, live_only=False):
    ar=roku.language(q)=="Egyptian Arabic"
    follow = re.fullmatch(r"(why|what next|ليه|ليه كده|اعمل ايه|أعمل إيه|ازاي اتعامل معاه|وإزاي أتعامل معاه)[؟?!. ]*",q,re.I)
    if follow and previous:
        q=previous
    match=lambda expr: bool(re.search(r"(?<![a-z])(?:"+expr+r")(?![a-z])",q,re.I))
    if re.fullmatch(r"risk scores?|how (?:is|does).*risk.*|.*بيتحسب.*",q,re.I):
        return None
    if match(r"how (does )?haven|هيفن بيشتغل|هافن بيشتغل|ازاي.*هيفن"):
        return None
    if not match(RANK) and match(r"compare|in depth|قارن|بالتفصيل|connect|password|set up|how (?:to|do|can)|ازاي|إزاي|باسورد|ربط|simulation|manual|report|export"):
        return None
    if not match(DATA+"|"+RANK) or match(r"how (?:do i|to) (?:add|connect)|اربط|أربط|اضيف|أضيف|how does|ازاي بيشتغل|severity"):
        return None
    if space is None:
        return reply("اعمل مساحة عمل الأول." if ar else "Create a workspace first.")
    items=sensors()
    if live_only or match(r"wi.?fi|sensor|real device|physical|حقيقي|واي فاي"):
        return reply(physical(items,ar))
    since=time.time()-3600
    with space.db() as db:
        db.execute("begin")
        rows = db.execute("""select d.device,d.state,
            sum(case when a.severity='High' then 1 else 0 end) h,
            sum(case when a.severity='Medium' then 1 else 0 end) m,
            sum(case when a.severity='Low' then 1 else 0 end) l
            from devices d left join alerts a on a.device=d.device and a.ts>?
            group by d.device order by d.device""",(since,)).fetchall()
        if not rows:
            return reply(physical(items,ar))
        scores={r["device"]:min(100,30*r["h"]+15*r["m"]+5*r["l"]) for r in rows}
        highest=max(scores.values())
        home=round(sum(scores.values())/len(scores))
        unhandled=db.execute("select count(*) from alerts a where not exists(select 1 from actions where alert=a.id)").fetchone()[0]
        if match(r"home risk|خطورة البيت|ريسك البيت") and not match(r"why|ليه|explain"):
            return reply(f"خطورة البيت {home}/100." if ar else f"Home risk is {home}/100.")
        if match(r"alert|تنبيه|تنبيهات") and match(r"how many|count|كام|عدد"):
            return reply(f"عندك {unhandled} تنبيهات للمراجعة." if ar else f"Alerts to review · {unhandled}")
        rank=match(RANK)
        intro=""
        named=[d for d in scores if match(DEVICE.get(d,re.escape(d)))]
        if rank and not highest:
            return reply(("مفيش جهاز أعلى خطورة حاليًا." if ar else "No device stands out for risk."))
        elif rank and not named:
            intro+=("الأعلى " if ar else "Highest risk · ")+", ".join(d for d in scores if scores[d]==highest)
        lines=[intro] if intro else []
        focus=[r for r in rows if r["device"] in named] if named else [r for r in rows if scores[r["device"]]==highest]
        for r in sorted(rows,key=lambda r:-scores[r["device"]]):
            d=r["device"]
            if (named and d not in named) or (rank and r not in focus):
                continue
            titles=db.execute("""select title,count(*) from alerts where severity!='Manual' and device=? and ts>?
                group by title order by count(*) desc,title limit 3""",(d,since))
            reasons=", ".join(f"{t} ×{n}" for t,n in titles)
            state=r["state"]
            blocks=[x[0] for x in db.execute("select e.label from restrictions r join events e on e.id=r.alert where r.device=? and scope!='*' order by scope",(d,))]
            if blocks:
                state=("isolated" if state=="isolated" else "active")+(" · هجمات محظورة " if ar else " · filtered attacks ")+", ".join(blocks)
            lines.append(f"{d} · {scores[d]}/100 · {state}\nHigh {r['h']} / Medium {r['m']} / Low {r['l']}"+("\n"+reasons if reasons else ""))
    if not match(r"what (should|can)|recommend|how to|أتعامل|اتعامل|أعمل|اعمل|تصرف|نصيحة|next|action"):
        return dict(reply("\n".join(lines)),focus=focus[0]["device"] if len(focus)==1 else "overview")
    if not viewer and any(r["state"]!="active" for r in focus):
        lines.append("فيه تقييد على الجهاز أو على هجوم محدد. راجع History في Response log. استخدم Change response لتعديل القرار أو Restore بعد التأكد إن السبب انتهى." if ar else
                     "A selected device is already restricted. Check History in Response log. Change response lets you adjust the restriction or restore access after verification.")
    elif not viewer and highest:
        lines.append(("راجع النشاط المتوقع في Traffic & alerts. لو الترافيك مشبوه اختار Review ثم Block. لو الجهاز نفسه مش موثوق اختار Isolate. لو عليه تقييد بالفعل راجعه في Response log ثم Change response قبل الاستعادة." if ar else
            "Verify expected activity in Traffic & alerts. Use Review → Block for that specific attack or Isolate if the device may be compromised. For existing restrictions, check Response log → Change response before restoring."))
    return reply("\n\n".join(lines))


def local(data,role,facts):
    q=data.question
    ar=roku.language(q)=="Egyptian Arabic"
    greeting=roku.small_talk(q)
    if greeting:
        return reply(greeting)
    if re.search(r"(?:هيفن|هافن) (?:بيشتغل|شغال)|كيف يعمل (?:هيفن|هافن)",q):
        return reply(roku.FAQ[6][2 if ar else 1])
    if re.search(r"more detail|in depth|تفصيل|قارن|compare|gemini please",q,re.I):
        return None
    if facts:
        if re.search("check|اعمل|أعمل|اتعامل|أتعامل",q,re.I):
            return reply("قارن وقت التنبيه بنشاط الجهاز المتوقع، وراجع الترافيك قبل تقييد الجهاز." if ar else
                         "Compare the alert time with planned activity and check the device traffic before restricting it.")
        if re.search("block|isolate|restore|بلوك|عزل",q,re.I):
            return roku.respond(data,role,None,None)
        signals=" + ".join(label for label,k in (("Signature","signature"),("Behavior","behavior"),("ML","ml")) if facts[k])
        evidence=(f"{facts['category']} · {facts['severity']}\n{signals}\nRandom Forest {facts['RF']}% · XGBoost {facts['XGB']}%")
        if not ar and "what should i do next" in q.lower():
            reason=ALERT_REASONS.get(facts["category"],"Haven detected unusual activity.")
            advice="Compare the alert time with expected activity in Traffic & alerts."
            if role=="admin":
                advice+=" If suspicious, use Block for detected repeats of this attack. Use Isolate if the whole device may be compromised."
            else:
                advice+=" Ask the lab administrator to review suspicious activity."
            return reply(f"{evidence}\n{reason}\n{advice}")
        return reply(evidence)
    if re.search(r"false positive|false alarm|إنذار كاذب|انذار كاذب",q,re.I):
        return reply("الإنذار الكاذب نشاط سليم اتصنف بالخطأ. قارن الوقت بالنشاط المتوقع. الارتفاع المعتدل في TCP بدون مؤشر تاني محتاج عينة تأكيد خلال 30 ثانية." if ar else
                     "A false positive flags legitimate activity. Compare the time with expected device activity. A moderate, otherwise clean TCP increase needs confirmation within 30 seconds.")
    if re.search(r"history|السجل|سجل الاستجابات",q,re.I) and role=="admin":
        return reply("في Response log اختار History جنب القرار لمراجعة التعديلات والعينات الممنوعة. استخدم Change response لتعديل القرار." if ar else
                     "In Response log choose History beside a decision for previous changes and dropped samples. Use Change response to revise the decision.")
    if role=="user" and re.search(r"block|isolate|restore|حظر|بلوك|عزل",q,re.I):
        return reply("Block readings بيوقف جمع القراءات بس. التحكم الفعلي محتاج ربط سياسة مخصصة من Settings ثم Router connection. راجع الجهاز قبل أي تغيير." if ar else
                     "Block readings only pauses collection. Actual network controls require a dedicated policy in Settings → Router connection. Verify the target before acting.")
    if role=="admin":
        for name,(device,values) in LAB_CASES.items():
            if name.lower() in q.lower() or (device in q.lower() and name.split(" · ")[0].lower() in q.lower()):
                details=", ".join(f"{key}={value}" for key,value in values.items() if key!="sizes")
                return reply(f"{name} · {device} · {details}\n"+("عينة محاكاة. راجع إشارات الكشف في Review. الحظر بيتطبق على نفس الجهاز وبصمة الترافيك عند تكرار الكشف." if ar else "Synthetic sample. Open Review for detector evidence. Block matches detected repeats by device and traffic fingerprint."))
    if re.search(r"auto response|manual|scenario|simulation|سيناريو|محاكاة|يدوي|تلقائي",q,re.I):
        if role!="admin":
            return reply("المحاكاة متاحة للأدمن فقط." if ar else "Simulations are available to the admin only.")
        return reply("في Traffic & alerts اختار Auto response. مع Ask me first القرار ليك، وBlock أو Isolate بيتنفّذ تلقائيًا لأي كشف. السيناريوهات الجديدة في Attack simulations." if ar else
                     "In Traffic & alerts, choose Auto response. Ask me first leaves decisions to you. Block or Isolate applies to every detected scenario. Find the new cases in Attack simulations.")
    if re.search(r"^(hi|hello|hey|أهلا|اهلا|سلام|مرحبا)[! .]*$",q,re.I):
        return reply("أهلاً!" if ar else "Hi!")
    if len(q.split())>8 or re.search(r"explain .* in|step by step|خطوة بخطوة",q,re.I):
        return None
    if any(re.search(pattern,q,re.I) for pattern,_,_ in roku.FAQ):
        return roku.respond(data,role,None,None)
