"""Read-only Roku tools. Mutations stay in Haven's existing confirmation UI."""
import json
import re
import time
from . import roku, roku_local, roku_insights


def investigation(space, target, ar, viewer):
    since=time.time()-3600
    with space.db() as db:
        db.execute("begin")
        row=db.execute("select state from devices where device=?",(target,)).fetchone()
        if not row:
            return roku_local.reply("الجهاز مش موجود هنا." if ar else "Device unavailable in this workspace.")
        events=db.execute("""select a.id,a.ts,a.title,a.severity,e.result,
            (select state from actions where alert=a.id order by id desc limit 1) decision
            from alerts a join events e on e.id=a.id
            where a.device=? and a.ts>? and severity!='Manual' order by a.ts,a.id""",(target,since)).fetchall()
    score=min(100,sum({"High":30,"Medium":15,"Low":5}.get(e["severity"],0) for e in events))
    lines=[f"{target} · {row['state']} · {score}/100"]
    if events:
        start=time.strftime("%H:%M:%S UTC",time.gmtime(events[0]["ts"]))
        lines.append(("أول تنبيه في آخر ساعة " if ar else "First alert in the last hour · ")+start)
        if len(events)>5:
            lines.append("آخر 5 تنبيهات" if ar else "Latest 5 alerts")
        for e in events[-5:]:
            flags=json.loads(e["result"])
            signals=" + ".join(label for key,label in (("rule","Signature"),("behavior","Behavior"),("ML","ML")) if flags.get(key))
            status=e["decision"] or ("للمراجعة" if ar else "pending")
            stamp=time.strftime("%H:%M:%S",time.gmtime(e["ts"]))
            lines.append(f"{stamp} · #{e['id']} {e['title']} · {e['severity']} · {signals} · {status}")
    report=roku_insights.overview(space,target,ar,viewer)
    report["answer"]="\n".join(lines)+"\n\n"+report["answer"]
    return report


def route(data,space,sensors,role,device):
    q=data.question.strip().strip("؟?!. ")
    ar=roku.language(q)=="Egyptian Arabic"
    def reply(en,arabic,**extra):
        return dict(source="Dashboard",answer=arabic if ar else en,**extra)
    def match(pattern):
        return re.search(pattern,q,re.I)
    academic=match(r"quiz me|quiz answer|اختبرني|[إا]جابة المثال|مناقش|للدكتور|دفاع|defen[cs]e|examiner|limitations?$|^قيود المشروع|^عيوب هيفن|why.*(hybrid|forest|xgboost|models|single detector)|ليه.*(هجين|هايبرد|موديل|فورست|xgboost)")
    if role=="admin" and (data.discussion or academic):
        lesson=discussion(q,ar)
        if lesson:
            return lesson
    investigate=match(r"investigat|incident timeline|حقّ?ق|تحقيق|حلل (?:ال)?جهاز|افحص")
    command=match(r"^(?:please |ممكن |يا روكو )?(block|isolate|restore|احظر|اعزل|رجع|استعد|اعمل بلوك|اعمل عزل)(?:\s|$)")
    if not investigate and not command:
        if match(r"^(?:please |ممكن )?(?:go to|open|take me to|show|filter|list|export|generate|download|افتح|اعرض|فلتر|وريني|وديني|نزّل|نزل|صدّر|طلع|اعمل تقرير)\b"):
            if match(r"high.risk|خطور.*عالي|عالية الخطورة") and match(r"devices|أجهزة|اجهزة"):
                if role=="user" or not space:
                    return reply("Live connections have no numerical risk. Check connection warnings.","الأجهزة الحقيقية ملهاش درجة رقمية. راجع تحذيرات الاتصال.")
                with space.db() as db:
                    scores=db.execute("""select device,sum(case severity when 'High' then 30 when 'Medium' then 15 when 'Low' then 5 else 0 end) points
                        from alerts where ts>? group by device having points>=70 order by points desc""",(time.time()-3600,)).fetchall()
                lines="\n".join(f"{d} · {min(100,n)}/100" for d,n in scores)
                return reply("Risk ≥ 70 · last hour\n"+(lines or "None"),"خطورة 70 أو أكتر آخر ساعة\n"+(lines or "مفيش"))
            for pattern,page in [(r"response log|سجل الاستجاب","responses"),(r"report|pdf|تقرير","pdf"),
                                 (r"private lab|المعمل","lab"),(r"alerts?|تنبيه|تنبيهات","alerts"),
                                 (r"traffic|ترافيك","traffic"),(r"home|الرئيسية","home")]:
                if not match(pattern):
                    continue
                if (role=="user" and page in ("responses","alerts","pdf")) or (page=="lab" and role!="admin"):
                    return reply("This view is unavailable for your role.","الصفحة دي مش متاحة للحساب ده.")
                level=next((name for pattern,name in [(r"high|عالي|خطير","High"),(r"medium|متوسط","Medium"),(r"low|منخفض","Low")] if match(pattern)),"")
                return reply("Opening "+page+(" · "+level if level else ""),"هفتح "+page+(" · "+level if level else ""),page=page,level=level)
        return
    if not space:
        return reply("Create a workspace first.","اعمل مساحة عمل الأول.")
    if command and role!="admin":
        return reply("Chat cannot change this device. Network controls require a linked policy and password.","الشات مش هيغيّر الجهاز. التحكم في الشبكة محتاج سياسة مربوطة وباسورد.")
    items=sensors()
    named=[s for s in items if s["name"].casefold() in q.casefold()]
    if role=="user" or named or data.previous.startswith("sensor:"):
        if command:
            return reply("Use the verified router controls for physical devices.","استخدم تحكم الراوتر الموثّق للأجهزة الحقيقية.")
        chosen=named or [s for s in items if s["id"]==data.previous[7:]] or items
        lines=[roku_local.physical(chosen,ar)]
        for s in chosen[:8]:
            recent=[r["ts"] for r in s["history"] if r["ts"]>time.time()-3600]
            stamp=time.strftime("%H:%M UTC",time.gmtime(max(recent))) if recent else "—"
            lines.append(f"{s['name']} · {s['connection']} · "+(f"{len(recent)} قراءة محفوظة آخر ساعة · أحدث قراءة {stamp}" if ar else f"{len(recent)} retained readings this hour · latest {stamp}"))
        return reply("\n".join(lines),"\n".join(lines),focus="sensor:"+(chosen[0]["id"] if len(chosen)==1 else ""))
    with space.db() as db:
        devices=[r[0] for r in db.execute("select device from devices")]
        names=[d for d in devices if match(r"(?<![a-z])(?:"+roku_local.DEVICE.get(d,re.escape(d))+r")(?![a-z])")]
        if len(names)>1:
            return reply("Choose one device at a time.","اختار جهاز واحد كل مرة.")
        target=names[0] if names else device or (data.previous if data.previous in devices else None)
        if investigate:
            if target:
                return investigation(space,target,ar,role=="viewer")
            return {"answer":("اختار جهاز للتحقيق · " if ar else "Choose a device to investigate · ")+", ".join(devices)}
        verb=command[1].lower()
        action="active" if verb in ("restore","رجع","استعد") else "isolated" if verb in ("isolate","اعزل","اعمل عزل") else "blocked"
        number=match(r"(?:#|alert\s*|تنبيه\s*)([0-9]{1,15})\b")
        aid=int(number[1]) if number else data.alert
        if action=="active":
            sql="""select a.id,a.device,a.title,x.id from restrictions r join alerts a on a.id=r.alert
                join actions x on x.alert=a.id where 1=1"""
            order=" order by x.id desc"
        else:
            sql="""select a.id,a.device,a.title,null from alerts a where a.severity!='Manual'
                and not exists(select 1 from actions where alert=a.id)"""
            order=" order by a.id desc"
        latest=match(r"\blast\b|\blatest\b|آخر|اخر")
        if not aid and not target and not (latest and action=="active"):
            return reply("Specify a device or alert #.","حدد جهاز أو رقم التنبيه.")
        if action=="active" and match(r"blocked|محظور|بلوك"):
            sql+=" and r.scope!='*'"
        if action=="active":
            sql+=" and x.id=(select max(id) from actions where alert=a.id)"
        rows=db.execute(sql+" and (? is null or a.device=?) and (? is null or a.id=?)"+order+" limit 2",(target,target,aid,aid)).fetchall()
    if not rows or (len(rows)>1 and not latest):
        return reply("No unique match. Check the list and specify an alert #.","مفيش نتيجة واحدة محددة. راجع القائمة وحدد رقم التنبيه.")
    aid,d,title,revision=rows[0]
    label={"blocked":"Block","isolated":"Isolate","active":"Restore"}[action]
    detail=f"{label} · {d} · #{aid} · {title}"
    return reply(detail+"\nReview before confirming. Nothing has changed.",detail+"\nراجع القرار قبل التأكيد. مفيش أي تغيير حصل.",focus=d,
                 proposal=dict(id=aid,device=d,action=action,label=label,revision=revision))


def discussion(q,ar):
    lessons=[
        (r"limitation|weakness|constraints|قيود|عيوب|نقاط الضعف",
         "Our controlled results do not guarantee detection on real networks. Only 142 of 5,655 held-out rows were benign. Lab controls affect simulated traffic. Real isolation requires a verified network policy.",
         "نتائج المعمل مش ضمان على شبكة حقيقية. من 5,655 صف اختبار فيه 142 طبيعي بس. العزل في اللاب خاص بالمحاكاة، والعزل الحقيقي محتاج سياسة شبكة موثقة."),
        (r"why.*(?:forest|xgboost|models)|ليه.*(?:موديل|فورست|xgboost)",
         "Random Forest aggregates trees. XGBoost builds trees sequentially to correct errors. Requiring both scores at 85% reduces single-model triggers but can miss attacks. A rule or behavioral signal can still raise an alert.",
         "Random Forest بيجمع قرارات أشجار، وXGBoost بيضيف أشجار بالتتابع لتصحيح الأخطاء. شرط 85٪ للموديلين بيقلل الاعتماد على موديل واحد وممكن يفوّت حالات، عشان كده التوقيع أو السلوك كفاية للتنبيه."),
        (r"hybrid|single detector|هجين|هايبرد",
         "We combine signatures, deviations from a device baseline and a two-model vote. A High alert needs a signature plus behavior or ML. In 144 lab samples both signatures alone and hybrid caught 96/96 with 0/48 false alarms. This test does not prove superiority. Demonstrate a behavior-only case separately.",
         "بنجمع التوقيعات والسلوك وتصويت موديلين. العالي محتاج توقيع مع السلوك أو التصويت. في 144 عينة التوقيعات لوحدها والنظام الهجين اكتشفوا 96 من 96 من غير إنذار غلط على 48 عينة طبيعية. ده مش إثبات تفوق. اعرض حالة سلوكية منفصلة."),
        (r"false positive|إنذار غلط|انذار كاذب",
         "For a moderate clean TCP increase at least four standard deviations above baseline but below twice the mean, Haven waits for a second sample within 30 seconds. This reduces transient alarms but may miss a single anomalous burst.",
         "لو ارتفاع TCP نظيف وصل لأربع انحرافات معيارية وأقل من ضعف المتوسط، بنستنى عينة تأكيد خلال 30 ثانية. ده بيقلل الإنذارات الغلط لكن ممكن يفوّت ارتفاع لحظي."),
    ]
    for pattern,en,arabic in lessons:
        if re.search(pattern,q,re.I):
            return dict(source="Discussion",answer=arabic if ar else en,reference="Defense notes · Detection and evaluation")
    if re.search(r"quiz me|اختبرني",q,re.I):
        return roku_local.reply("لو RF وصل 92٪ وXGBoost وصل 80٪ مع توقيع ومن غير تغير سلوكي، التصنيف إيه؟ اكتب «إجابة المثال» للمراجعة." if ar else
                                "RF is 92%, XGBoost is 80%, a signature matched and behavior is normal. What severity applies? Ask for the quiz answer.")
    if re.search(r"quiz answer|إجابة المثال|اجابة المثال",q,re.I):
        return roku_local.reply("متوسط. صوت ML محتاج الاتنين يوصلوا لـ85٪، فالتوقيع لوحده إيجابي." if ar else
                                "Medium. Both models must reach 85% for ML, so only the signature is positive.")
