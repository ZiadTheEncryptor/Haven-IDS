import os
import json
import logging
from io import BytesIO
from datetime import datetime, timezone
import httpx
from reportlab.pdfgen.canvas import Canvas


def notify(text):
    token, chat = os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return "disabled"
    try:
        r = httpx.post(f"https://api.telegram.org/bot{token}/sendMessage",
                       json=dict(chat_id=chat,text=text),timeout=8)
        return "sent" if r.is_success and r.json()["ok"] else "failed"
    except Exception:
        logging.warning("Telegram delivery failed")
        return "failed"


ALERT_REASONS = {"Port scanning":"One source contacted many services.",
               "Brute force":"The device recorded repeated rejected logins.",
               "ARP spoofing":"The network address binding changed unexpectedly.",
               "DoS":"The traffic volume could overwhelm this device.",
               "Unauthorized MQTT":"The broker recorded a message without permission.",
               "Unusual traffic rate":"Traffic differs from this device's normal range.",
               "ML anomaly":"Both models flagged this traffic pattern as unusual."}


def explain(row, external=True, gemini=None):
    title = row["title"]
    key = gemini or os.getenv("LLM_API_KEY")
    url = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions" if gemini else os.getenv("LLM_URL","")
    model = "gemini-3.1-flash-lite" if gemini else os.getenv("LLM_MODEL")
    if row["severity"] not in ("High","Medium","Low"):
        external=False
    if external and key and url.startswith("https://"):
        try:
            r = httpx.post(url,headers={"Authorization":"Bearer "+key},
                           json={"model":model,"messages":[{"role":"user",
                           "content":"Explain this lab alert in plain English. Cover impact, one benign cause to check, evidence to verify, and when to contain. No commands, links or claims of compromise. "
                           +title+" "+row["severity"]+" "+ALERT_REASONS[title]}]}, timeout=15)
            r.raise_for_status()
            return "Roku · "+r.json()["choices"][0]["message"]["content"][:1400]
        except Exception:
            logging.warning("Explanation provider unavailable")
    summary="Roku · "+ALERT_REASONS[title]
    if "result" in row.keys():
        result=json.loads(row["result"])
        flow=json.loads(row["flow"])
        votes=sum(result[k]>=.85 for k in ("RF","XGB"))
        summary+=f" {votes} of 2 models crossed the 85% threshold (Random Forest {result['RF']:.1%}, XGBoost {result['XGB']:.1%})."
        if result["behavior"]:
            summary+=f" The observed rate was {flow['rate']:.1f} packets/s, {result['deviation']:.1f} standard deviations from baseline."
        summary+=" "+{"Brute force":"Check who attempted to sign in and review access controls.",
            "Unauthorized MQTT":"Review the publisher and topic permissions.",
            "ARP spoofing":"Check whether the address change was expected.",
            "DoS":"Compare the burst with planned activity before isolating the device.",
            "Port scanning":"Check whether a scheduled inventory job explains this activity."}.get(title,
            "Compare this reading with the device’s normal activity.")
    return summary


def report(state, evaluation):
    """A bounded overview followed by any overflow from the report snapshot."""
    buf = BytesIO()
    c = Canvas(buf, pagesize=(595,842))
    c.setTitle("Haven | Security overview")
    ink, muted, teal, pale = "#102D40", "#456174", "#006F69", "#EFF5F7"
    stamp = datetime.now(timezone.utc).strftime("%d %b %Y   %H:%M UTC")
    def text(x,y,value,size=10,color=ink,bold=False,width=520):
        face = "Helvetica-Bold" if bold else "Helvetica"
        value = str(value)
        while size > 8 and c.stringWidth(value,face,size)>width:
            size -= .5
        if c.stringWidth(value,face,size)>width:
            while value and c.stringWidth(value+"...",face,size)>width:
                value = value[:-1]
            value += "..."
        c.setFont(face,size)
        c.setFillColor(color)
        c.drawString(x,y,value)
    def box(x,y,w,h,color):
        c.setFillColor(color)
        c.roundRect(x,y,w,h,min(6,h/2,w/2),stroke=0,fill=1)
    def frame(title):
        box(34,785,26,26,teal)
        text(41,792,"H",15,"#FFFFFF",True)
        text(69,793,"HAVEN   /   SECURITY REPORT",11,teal,True)
        text(411,793,stamp,10,muted)
        text(34,745,title,25,ink,True)
        box(34,46,527,1,pale)
        text(34,28,"Haven   /   Times in UTC   /   Risk reflects recorded alerts, including handled ones.",9,muted)
        text(522,28,f"{c.getPageNumber():02d}",10,teal,True)
    def clock(ts):
        return datetime.fromtimestamp(ts,timezone.utc).strftime("%d %b %H:%M")
    frame("Security overview")
    for i,(name,num) in enumerate([("Home risk",f"{state['risk']} / 100"),("Alerts to review",state["matched"]),
                                   ("Handled alerts",state["responseCount"]),("Samples saved",state["total"])]):
        x=34+134*i
        box(x,663,125,61,pale)
        text(x+10,704,name,10,muted,True)
        text(x+10,676,num,18,ink,True,106)
    alerts=state["alerts"]
    devices=sorted(state["devices"],key=lambda d:-d["risk"])
    actions=state["actions"]
    box(34,598,527,52,ink)
    text(46,630,"NEXT STEP",9,"#81E0D2",True)
    tip = "No alerts need review. Review device restrictions before restoring access."
    if alerts:
        a=alerts[0]
        tip=f"Review #{a['id']} on {a['device']} in Traffic & alerts. Check whether this activity was expected."
    elif not any(d["status"] in ("blocked","isolated") for d in devices):
        tip="No alerts need review. Check that devices are online and sending readings."
    text(46,611,tip,11,"#FFFFFF",False,500)
    def device(d,y):
        text(44,y,d["name"],11,ink,True,150)
        text(201,y,("Filtering" if d["status"]=="blocked" else d["status"].title()),10,muted)
        box(320,y-1,140,7,"#DAE6EB")
        if d["risk"]:
            box(320,y-1,1.4*d["risk"],7,"#B03F31" if d["risk"]>=60 else teal)
        text(476,y,f"{d['risk']} / 100",10,ink,True)
    def alert(a,y):
        r=a["result"]
        why=" + ".join(k for k,v in (("Rule",r["rule"]),("Rate",r["behavior"]),("ML",r["ML"])) if v)
        text(44,y,a["severity"],10,{"High":"#AE362A","Medium":"#915200"}.get(a["severity"],teal),True)
        text(110,y,f"#{a['id']}   {a['device']} / {a['title']}",10,ink,True,226)
        text(343,y,why,9,muted,False,116)
        text(469,y,clock(a["ts"]),9,muted)
    def action(a,y):
        text(44,y,f"#{a['alert']}   {a['device']}",10,ink,True,112)
        text(158,y,"Now "+a["current"],10,teal,True,92)
        reason=f"Samples blocked   {a['drop_count']}"
        text(262,y,reason,10,muted)
        text(469,y,clock(max(a["ts"],a["last_drop"] or 0)),9,muted)
    def section(title,rows,draw,y,limit):
        text(34,y,title,14,ink,True)
        for i,row in enumerate(rows[:limit]):
            pos=y-25-24*i
            if i%2==0:
                box(34,pos-6,527,22,pale)
            draw(row,pos)
        if not rows:
            text(44,y-25,"Nothing recorded yet.",10,muted)
    section("Devices by risk",devices,device,570,3)
    section("Alerts to review by priority",alerts,alert,450,5)
    text(34,302,"Rule = known pattern     /     Rate = unusual traffic     /     ML = both models agreed",9,muted)
    section("Recent responses",actions,action,270,5)
    text(34,118,"See Response log > History for the reason behind each blocked sample.",10,muted)
    if "bench" in evaluation:
        b=evaluation["bench"]
        text(34,104,f"Startup test    P95 {b['p95']:.2f} ms    {b['rate']:.1f} samples/s    CPU {b['cpu']:.1f}%    Peak {b['peak']:.1f} MiB",9,muted)
    box(34,59,527,40,pale)
    m=evaluation["lab"]["All"]["hybrid"]
    if "private" not in evaluation and "TP" in m:
        text(44,83,"Simulation test   /   Separate from your live activity",10,teal,True)
        text(44,68,f"Detected {m['TP']} of {m['TP']+m['FN']} simulated attacks. False alarms on {m['FP']} of {m['TN']+m['FP']} normal samples.",10)
    else:
        text(44,75,"Review lab responses before taking action on a real device.",10,teal,True)
    for title,rows,draw in [("More devices",devices[3:],device),("More alerts to review",alerts[5:],alert)]:
        for i in range(0,len(rows),25):
            c.showPage()
            frame(title)
            section("Risk order" if draw==device else "Priority order   /   Up to 30 alerts to review",rows[i:],draw,703,25)
    c.save()
    return buf.getvalue()


def response_guide(row):
    result=json.loads(row["result"])
    signals=[label for label,k in (("signature","rule"),("rate deviation","behavior"),("model agreement","ML")) if result.get(k)]
    advice="Isolate if the device itself may be compromised." if row["severity"]=="High" else "Verify the activity before restricting traffic."
    return (f"\n\nWhy {row['severity']} · "+", ".join(signals)+". "+advice+
        "\n1. Check the time, source and usual rate against expected activity."
        "\n2. Choose Block to drop detected repeats of this attack on this device in Discussion lab. Clean samples continue."
        "\n3. For full lab containment, choose Isolate. This stops lab samples only."
        "\n4. Review Response log. After verification, use Response log → Change response → Restore."
        "\nReal network changes require a separate verified router policy on Home. Block readings only stops collection.")


def router_guide(key,stage="setup"):
    focus={"setup":"No linked hub. Start with router compatibility and a supported Home Assistant integration.",
           "monitoring":"Monitoring works. Explain missing policy controls and how to verify router support.",
           "offline":"Saved hub offline. Check connectivity, HTTPS certificate and token permissions.",
           "controls":"Policies available. Review the client mapping and restoration procedure without triggering a live action."}[stage]
    steps=(
        "1. Open Home → Nearby on Wi-Fi. Choose Scan again on the network running Haven. Some routers do not advertise a model."
        "\n2. In Home Assistant → Settings → Devices & services, authorize a supported router integration. A tracker shows presence only."
        "\n3. In Haven → Settings → Router connection, enter the trusted Home Assistant IPv4 and its access token. HTTPS on port 8123 must validate. Choose Check and save."
        "\n4. On Home, select a discovered device to link readings. For network controls, the hub must already expose dedicated switch.haven_block_DEVICE or switch.haven_isolate_DEVICE policies. ON restricts, OFF restores. Never use a power switch."
        "\n5. Check the exact client before confirming. Never target your gateway or management device. Restore network access reverses that policy. If no policy exists, monitoring is still available.")
    steps=focus+"\n\n"+steps
    if key:
        try:
            r=httpx.post("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
                headers={"Authorization":"Bearer "+key},timeout=15,
                json={"model":"gemini-3.1-flash-lite","messages":[{"role":"user","content":
                    "In English, give a concise numbered walkthrough tailored to this stage. Include the exact English button names, a check after each step and a safe fallback if unsupported. Never request secrets, commands or links. Do not assume router support. No network changes. "+steps}]})
            r.raise_for_status()
            return "Gemini · "+r.json()["choices"][0]["message"]["content"][:2200]
        except Exception:
            logging.warning("Router guide provider unavailable")
    return steps+"\n\nLocal guide · Gemini is off, busy or unavailable."
