"""Local conversation focus, workspace evidence and source-backed answers."""
import re
import time
from . import roku, roku_local

FOLLOW = re.compile(r"^(?:and |then |so |و)?(?:why|what next|what should i do|what about it|should i (?:block|isolate|restore)(?: it)?|how come|tell me more|explain more|more details|ليه|ليه كده|اعمل ايه|أعمل إيه|اعزله|أعزله|احظره|أحظره|اتصرف ازاي|ازاي اتعامل معاه|وضح اكتر|كمل)[ ؟?!.]*$",re.I)
SUMMARY = r"last hour|what(?:'s| has)? changed|summary|overview|traffic|responses? today|recent responses?|last response|recommend|should i|آخر ساعة|اخر ساعه|آخر ساعه|اخر ساعة|حصل ايه|إيه اللي حصل|ملخص|ترافيك|تنصح|اعزله|أعزله"
# Reviewed bilingual passages. Only static text is indexed; no external embeddings.
DOCS = [
    (r"ciciot|dataset|holdout|5,?655|داتا سيت|الداتا العامة|بيانات التدريب", "TESTING · CICIoT2023",
     "The CICIoT2023 split held out 5,655 rows, only 142 benign. Related flows may overlap across splits. This is separate from the 144 synthetic observations. Check false positives and recall alongside accuracy.",
     "اختبار CICIoT2023 فيه 5,655 صف، منهم 142 طبيعي بس. ممكن تكون فيه تدفقات مرتبطة بين التدريب والاختبار. ده منفصل عن 144 عينة محاكاة. راجع الإنذارات الغلط والاستدعاء مع الدقة."),
    (r"random forest|xgboost|model vote|machine learning|تعلم الآلة|الموديلين", "Haven report · Detection / app/detection.py",
     "Random Forest and XGBoost each score a sample. The ML vote requires both to reach 85%. For example 92% and 80% give no ML vote, but a rule or behavior signal can still trigger an alert.",
     "كل موديل بيقيّم العينة. لازم Random Forest وXGBoost يوصلوا لـ85٪ كل واحد. مثلًا 92٪ و80٪ مش كفاية لصوت ML، لكن التوقيع أو السلوك ممكن يطلق تنبيه."),
    (r"hybrid|suricata|baseline|how (does )?haven|هيفن بيشتغل|هيفن شغال|الكشف الهجين", "Haven presentation · Hybrid detection",
     "Suricata checks known patterns. Behavior compares the rate with the device baseline. ML requires both models at 85% or higher. Any positive signal can trigger a lab alert. A signature with behavior or ML makes it High.",
     "Suricata بيراجع الأنماط المعروفة. السلوك بيقارن المعدل بخط أساس الجهاز. الـ ML محتاج الموديلين يوصلوا لـ85٪. أي إشارة ممكن تطلق تنبيه. توقيع مع السلوك أو الـ ML يخلي الخطورة عالية."),
    (r"treeshap|shap|feature contributions|تفسير الموديل", "README · Research tools",
     "Review shows how features move XGBoost's prediction in log-odds. A positive value pushes toward attack. Check the strongest contributors against expected use. This explains one model, not the final hybrid decision.",
     "في Review هتلاقي تأثير كل خاصية على XGBoost بوحدة log-odds. القيمة الموجبة بترجّح الهجوم. قارن أقوى العوامل بالاستخدام المتوقع. ده تفسير لموديل واحد بس."),
    (r"benchmark|evaluation|accuracy|144|دقة|نتائج الاختبار|تقييم", "README · What the tests showed",
     "The hybrid flagged 96 of 96 simulated incidents and 0 of 48 normal observations. Signatures also matched all constructed incidents. This small lab set cannot predict real-world accuracy.",
     "في الاختبار المعملي النظام اكتشف 96 من 96 حالة، ومن 48 عينة طبيعية مفيش إنذار غلط. التوقيعات كمان اكتشفت كل الحالات المصممة. النتيجة دي مش ضمان للدقة على شبكة حقيقية."),
    (r"fingerprint|flow matching|بصمة|same device|نفس الجهاز", "README · Architecture",
     "Lab Block checks the device and flow fingerprint on detected repeats. Scenario labels do not decide the match. Another pattern needs its own decision. Isolation stops all samples from that device.",
     "في اللاب الحظر بيطابق الجهاز وبصمة التدفق بعد الكشف. اسم السيناريو مش معيار. النمط المختلف محتاج قرار منفصل. العزل بيوقف كل عينات الجهاز."),
    (r"false positive|إنذار كاذب|انذار غلط", "README · What the tests showed",
     "A legitimate burst can look suspicious. Check planned activity first. A moderate otherwise clean TCP increase needs a second sample within 30 seconds.",
     "ارتفاع طبيعي ممكن يبان مريب. راجع النشاط المتوقع الأول. ارتفاع TCP المعتدل من غير مؤشر تاني محتاج عينة تأكيد خلال 30 ثانية."),
] + [(pattern, "Haven guide · "+topic, en, ar) for topic,(pattern,en,ar) in zip(
    ("Risk","Connections","Responses","Settings","Workspaces","Severity","Detection","Reports"),roku.FAQ)]


def retrieve(q, ar, role, previous, extended=False):
    if FOLLOW.fullmatch(q) and previous.startswith("guide:"):
        q=previous[6:]
    elif not extended and not re.search(r"how|what|explain|why|فرق|يعني|شرح|ازاي|إزاي|ليه|بيتحسب",q,re.I) and len(q.split())>4:
        return
    if not extended and re.search(r"\b(my|mine|current|today)\b|عندي|دلوقتي|how many|what should|how do i|اتصرف|اعمل ايه|auto response|compare|قارن",q,re.I):
        return
    hits=[]
    for i,(pattern,ref,en,arabic) in enumerate(DOCS):
        if ref=="Haven guide · Responses" and role!="admin":
            continue
        terms=set(re.findall(pattern,q.lower()))
        if terms:
            hits.append((len(terms)+(4 if i<len(DOCS)-len(roku.FAQ) else 0),-i,ref,arabic if ar else en))
    if hits:
        selected=sorted(hits,reverse=True)[:2 if extended or re.search(r"\band\b| و",q) else 1]
        return dict(source="Local guide",focus="guide:"+q[:590],
                    reference=" · ".join(dict.fromkeys(x[2] for x in selected)),
                    answer="\n\n".join(x[3] for x in selected))


def overview(space, target, ar, viewer, alert=None):
    since=time.time()-3600
    where=" and device=?" if target else ""
    args=(since,target) if target else (since,)
    with space.db() as db:
        db.execute("begin")
        n,avg,peak=db.execute("select count(*),avg(json_extract(flow,'$.rate')),max(json_extract(flow,'$.rate')) from events where ts>?"+where,args).fetchone()
        actions=db.execute("select state from actions where ts>?"+where+" order by ts desc",args).fetchall()
        rows=db.execute("""select a.id,a.device,a.severity,e.result,a.title,
            exists(select 1 from actions where alert=a.id) handled
            from alerts a join events e on a.id=e.id where a.severity!='Manual' and a.ts>?"""
            +(" and a.device=?" if target else "")+
            " order by case severity when 'High' then 0 when 'Medium' then 1 else 2 end,a.ts desc",args).fetchall()
        pending=[r for r in rows if not r["handled"]]
        choice=next((r for r in pending if not alert or r["id"]==alert),None)
        states=dict(db.execute("select device,state from devices"))
    lines=[("آخر ساعة" if ar else "Last hour")+(" · "+target if target else ""),
           (f"{n} عينة · {len(rows)} تنبيه · {len(pending)} للمراجعة · {len(actions)} إجراء" if ar else
            f"{n} samples · {len(rows)} alerts · {len(pending)} to review · {len(actions)} responses")]
    if n and avg is not None:
        lines.append((f"متوسط المعدل {avg:.1f} وأعلى معدل {peak} حزمة/ث" if ar else f"Mean {avg:.1f} · peak {peak} packets/s"))
    if actions:
        lines.append(("آخر إجراء " if ar else "Latest response · ")+actions[0][0])
    result=dict(source="Dashboard",focus=target or "overview")
    if choice:
        d=choice["device"]
        result["focus"]=d
        f=roku.evidence(choice)
        lines.append(f"#{choice['id']} · {d} · {choice['title']} · {choice['severity']}")
        votes=", ".join(k for k in ("signature","behavior","ml") if f[k])
        lines.append(f"{votes} · RF {f['RF']}% · XGBoost {f['XGB']}%")
        high={r["title"] for r in pending if r["device"]==d and r["severity"]=="High"}
        if viewer:
            advice=("اطلب من الأدمن مراجعة الأدلة.","Ask the administrator to review the evidence.")
        elif states.get(d)=="isolated":
            advice=("الجهاز معزول. راجع السجل قبل الاستعادة.","Already isolated. Check Response log before restoring.")
        elif len(high)>1:
            advice=("فيه أكتر من نوع تنبيه عالي على الجهاز. لو النشاط مش متوقع وفيه دليل اختراق، فكّر في العزل.","Multiple high-severity alert types on this device. Consider Isolate if unexpected activity suggests compromise.")
        elif choice["severity"]=="High":
            advice=("تنبيه عالي بأكتر من مؤشر. لو النشاط مش متوقع، استخدم Block للنمط ده بس.","High severity with multiple signals. If unexpected, use Block for this pattern only.")
        else:
            advice=("راجع النشاط المتوقع وتكرار النمط قبل أي تقييد.","Check for planned activity and repeated patterns before restricting access.")
        lines.append(advice[int(not ar)])
        if not viewer:
            result["review"]=choice["id"]
    else:
        lines.append(("مفيش تنبيه مطابق محتاج قرار في الفترة دي. راجع سجل الاستجابات قبل تغيير أي تقييد." if ar else
                      "No matching alert needs a decision in this window. Check Response log before changing restrictions."))
    result["answer"]="\n".join(lines)
    return result


def assist(data,space,sensors,role,facts,device):
    q=data.question
    ar=roku.language(q)=="Egyptian Arabic"
    follow=FOLLOW.fullmatch(q)
    viewer=role=="viewer"
    if facts:
        base=roku_local.local(data,role,facts)
        if base and space and re.search(r"should|recommend|next|block|isolat|اعمل|أعمل|عزل|بلوك|تنصح|أعزله|اعزله",q,re.I):
            result=overview(space,device,ar,viewer,data.alert)
            result["answer"]=base["answer"]+"\n\n"+result["answer"]
            return result
        return base
    if not follow or data.previous.startswith("guide:"):
        if not re.search(r"scenario|simulation|manual|history|router setup|connect my|سيناريو|محاكاة|سجل الاستجابات",q,re.I):
            doc=retrieve(q,ar,role,data.previous)
            if doc and (follow or re.search(r"^(how|what is|why does|explain|يعني|اشرح|إزاي بيت|ازاي بيت)|بيتحسب|shap|benchmark|evaluation|fingerprint|بصمة|false positive|^risk score$|دقة|تقييم",q,re.I)) and not re.search(r"how many|how risky|how safe|اخطر|أخطر|riskiest",q,re.I):
                return doc
    if not space or not (follow or re.search(SUMMARY+"|"+roku_local.RANK+"|"+roku_local.DATA,q,re.I)):
        return
    items=sensors()
    if role=="user" or re.search(r"physical|wi.?fi|real devices?|حقيقي|واي فاي",q,re.I) or (follow and data.previous.startswith("sensor:")):
        if not follow and not re.search(SUMMARY+"|"+roku_local.RANK+"|my devices|أجهزتي|اجهزتي",q,re.I) and not any(i["name"].lower() in q.lower() for i in items):
            return
        named=[i for i in items if (i["id"]==data.previous[7:] if follow else i["name"].lower() in q.lower())]
        chosen=named or items
        lines=[roku_local.physical(chosen,ar)]
        for item in chosen[:8]:
            recent=sum(r["ts"]>time.time()-3600 for r in item["history"])
            lines.append(f"{item['name']} · {item['connection']} · {recent} "+("قراءة محفوظة آخر ساعة" if ar else "retained readings in the last hour"))
        if chosen:
            lines.append("راجع الاتصال قبل أي تغيير. إيقاف القراءات مش عزل للشبكة." if ar else "Verify connectivity first. Pausing readings does not isolate a device.")
        return dict(source="Dashboard",answer="\n".join(lines),focus="sensor:"+(chosen[0]["id"] if len(chosen)==1 else ""))
    with space.db() as db:
        devices=[r[0] for r in db.execute("select device from devices")]
    if not devices:
        if items:
            return assist(data,space,lambda:items,"user",None,None)
        return
    target=next((d for d in devices if re.search(r"(?<![a-z])(?:"+roku_local.DEVICE.get(d,re.escape(d))+r")(?![a-z])",q,re.I)),None)
    if follow:
        if data.previous in devices:
            target=data.previous
        elif data.previous!="overview":
            return
    if not (follow or target or re.search(SUMMARY+"|"+roku_local.RANK,q,re.I)):
        return
    base=roku_local.dashboard(target or q,space,lambda:items,viewer=viewer)
    if not target and base and re.search(roku_local.RANK,q,re.I):
        if base.get("focus") in devices:
            target=base["focus"]
    result=overview(space,target,ar,viewer)
    if follow and target and re.search(r"why|ليه",q,re.I):
        result["answer"]=roku.FAQ[0][2 if ar else 1]+"\n"+result["answer"]
    if base and (target or not re.search(SUMMARY,q,re.I)):
        result["answer"]=base["answer"]+"\n\n"+result["answer"]
    return result
