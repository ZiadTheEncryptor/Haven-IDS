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


def explain(row, external=True, gemini=None):
    title = row["title"]
    reasons = {"Port scanning":"One source contacted many services.",
               "Brute force":"The device recorded repeated rejected logins.",
               "ARP spoofing":"The network address binding changed unexpectedly.",
               "DoS":"The traffic volume could overwhelm this device.",
               "Unauthorized MQTT":"The broker recorded a message without permission.",
               "Unusual traffic rate":"Traffic differs from this device's normal range.",
               "ML anomaly":"Both models flagged this traffic pattern as unusual."}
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
                           +title+" "+row["severity"]+" "+reasons[title]}]}, timeout=15)
            r.raise_for_status()
            return ("Gemini · " if gemini else "AI · ")+r.json()["choices"][0]["message"]["content"][:1400]
        except Exception:
            logging.warning("Explanation provider unavailable")
    summary="Local summary · "+reasons[title]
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
    buf = BytesIO()
    c = Canvas(buf, pagesize=(595,842))
    c.setTitle("Smart Home IDS | Security report")
    def header():
        c.setFillColorRGB(.04,.12,.18)
        c.rect(0,755,595,87,fill=1,stroke=0)
        c.setFillColorRGB(1,1,1)
        c.setFont("Helvetica-Bold",18)
        c.drawString(36,795,"Haven   /   Smart Home IDS security report")
        c.setFont("Helvetica",10)
        c.drawString(36,774,datetime.now(timezone.utc).strftime("%d %b %Y   %H:%M UTC"))
        c.setFillColorRGB(.05,.13,.19)
        c.setFont("Helvetica",10)
    header()
    y=728
    def line(text):
        nonlocal y
        if y<40:
            c.showPage()
            header()
            y=728
        c.drawString(36,y,text)
        y-=18
    line(f"Home risk {state['risk']}/100    |    {state['total']} observations    |    {state['count']} alerts")
    for d in state["devices"]:
        line(f"{d['name']}   /   {d['status']}   /   Risk {d['risk']}   /   "+", ".join(d["findings"]))
        check=d.get("assessment")
        if check:
            line(f"   Last {check['samples']} samples: {len(check['signals'])} observed warning patterns")
            for signal in check["signals"]:
                line("   - "+signal)
    line(" ")
    line(("Workspace" if "private" in evaluation else "Synthetic")+" evaluation    /    Precision     Recall     F1     FPR")
    for name, m in evaluation["lab"]["All"].items():
        line(name+"     "+"     ".join(f"{m[k]:.2%}" for k in ("precision","recall","F1","FPR")))
    line(" ")
    line("Latest 30 alerts    /    UTC")
    for a in state["alerts"]:
        ts=datetime.fromtimestamp(a["ts"],timezone.utc).strftime("%Y-%m-%d %H:%M")
        line(f"{ts}   #{a['id']}   {a['device']}   {a['severity']}   {a['title']}    {a['technique']}")
    c.save()
    return buf.getvalue()


def response_guide(row):
    result=json.loads(row["result"])
    signals=[label for label,k in (("signature","rule"),("rate deviation","behavior"),("model agreement","ML")) if result.get(k)]
    advice="Isolate if the device itself may be compromised." if row["severity"]=="High" else "Verify the activity before restricting traffic."
    return (f"\n\nWhy {row['severity']} · "+", ".join(signals)+". "+advice+
        "\n1. Check the time, source and usual rate against expected activity."
        "\n2. Choose Block to drop samples flagged by hybrid detection in Discussion lab. Clean samples continue."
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
