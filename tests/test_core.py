import os
import tempfile
import unittest
from unittest.mock import patch
import httpx
from app.detection import Engine, metrics
from app.lab import CASES, DEVICES, fixture
from app.store import Store
from app.services import notify, explain


class Pipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Engine()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.s = Store(tmp.name+"/test.db",self.engine,False)

    def send(self,d,case="Normal",uid="abc"):
        return self.s.ingest(uid,case,fixture(d,case).model_dump())

    def test_private_channels(self):
        from app.channels import Channels
        from pathlib import Path
        from cryptography.fernet import Fernet
        root=Path(self.s.path).parent
        key=Fernet.generate_key()
        (root/"wifi.key").write_bytes(key)
        (root/"telegram.fernet").write_bytes(Fernet(key).encrypt(b'["mock",11]'))
        (root/"gemini.fernet").write_bytes(Fernet(key).encrypt(b"mock"))
        c=Channels(root)
        self.assertTrue(c.state("admin")["ai"])
        self.assertFalse(c.state("alice")["ai"])
        self.assertIsNone(c.key("alice"))
        self.assertEqual(c.key("admin"),"mock")
        self.assertIsNone(c.key("admin"))
        with patch.object(c,"telegram") as bot:
            self.assertEqual(c.alert("alice","High","DoS"),"off")
            self.assertEqual(c.alert("admin","Low","DoS"),"off")
            bot.assert_not_called()
            bot.return_value={"username":"example_bot"}
            msg=c.configure("alice","pair")["instruction"].split(" to @")[0][5:]
            with c.db() as db:
                db.execute("update prefs set checked=0")
            bot.return_value=[{"message":{"chat":{"type":"private","id":22},"text":msg}}]
            c.configure("alice","confirm")
            self.assertEqual(c.alert("alice","High","DoS"),"sent")
            self.assertEqual(bot.call_args.kwargs["chat_id"],22)
            self.assertEqual(c.alert("alice","High","DoS"),"off")
            c.configure("alice","unlink")
            self.assertFalse(c.state("alice")["linked"])
            self.s.on_alert=lambda aid,uid,level,title:c.alert("admin",level,title)
            self.send("camera","DoS · camera")
            self.assertEqual(bot.call_args.kwargs["chat_id"],11)

    def test_gateway_enforces_policy(self):
        from app.gateway import Fleet
        from pathlib import Path
        gateway=Fleet()
        source="192.0.2.7"
        def submit(uid,case="Normal",peer=source):
            item=(self.s,"camera",case,"camera" if case=="Normal" else "scenario",source,None)
            payload={"flow":fixture("camera",case).model_dump(),"checks":{"nonroot":True}}
            return gateway.accept(item,uid,payload,peer,200)
        scenario="DoS · camera"
        self.assertTrue(submit("case",scenario))
        aid=self.s.snapshot()["alerts"][0]["id"]
        self.s.act(aid,"blocked","admin")
        self.assertFalse(submit("dropped",scenario))
        self.assertTrue(submit("normal"))
        self.assertFalse(submit("wrong-peer",peer="192.0.2.8"))
        self.s.act(aid,"isolated","admin")
        self.assertFalse(submit("quarantined"))
        self.s.restore_device("camera","admin")
        self.assertTrue(submit("resumed"))
        self.assertEqual(self.s.snapshot()["total"],3)
        self.assertEqual(gateway.view(self.s)["denied"],3)
        other=Store(str(Path(self.s.path).parent/"other.db"),self.engine,False)
        self.assertEqual(gateway.view(other)["count"],0)
        gateway.remove(self.s,"camera")
        self.assertEqual(gateway.view(self.s)["count"],0)

    def test_hybrid_independent_of_scenario(self):
        from app.gateway import Fleet
        gateway=Fleet()
        case="DoS · camera"
        aid,_=self.send("camera",case)
        self.s.act(aid,"blocked","admin")
        def accept(label, sample, uid):
            flow=fixture("camera",sample).model_dump()
            flow["source"]=fixture("camera",label).source
            item=(self.s,"camera",label,"camera" if label=="Normal" else "scenario","peer",None)
            return gateway.accept(item,uid,{"flow":flow,"checks":{}},"peer",200)
        self.assertTrue(accept("Normal",case,"bad"))
        self.assertFalse(accept(case,case,"repeat"))
        self.assertTrue(accept(case,"Normal","good"))
        import numpy as np
        scores=np.array([[.09,.91]])
        with patch.object(self.engine.models["RF"],"predict_proba",return_value=scores), patch.object(
                self.engine.models["XGB"],"predict_proba",return_value=scores):
            self.assertTrue(accept("Normal","Normal","ml-only"))
        self.assertEqual(self.s.snapshot()["total"],4)
        row=self.s.snapshot(page=1)["actions"][0]
        self.assertEqual(row["drop_count"],1)
        self.assertIn("Signature",row["last_reason"])
        with self.assertRaises(ValueError):
            self.s.restore_device("camera","admin",aid+1)
        self.s.restore_device("camera","admin",aid)
        self.assertTrue(accept("Normal",case,"after"))

    def test_migrate_and_stack(self):
        first="DoS · camera"
        second="Camera stream overload · camera"
        a,_=self.send("camera",first)
        self.s.act(a,"blocked","admin")
        with self.s.db() as db:
            db.execute("drop table restrictions")
        self.s=Store(self.s.path,self.engine,False)
        with self.s.db() as db:
            db.execute("update restrictions set scope=?",(first,))
        self.s=Store(self.s.path,self.engine,False)
        # Same observed flow under a different valid camera label.
        self.assertIs(self.s.ingest("renamed",second,fixture("camera",first).model_dump()),False)
        b,_=self.send("camera",second,"new")
        self.s.act(b,"blocked","admin")
        self.s.act(b,"isolated","admin")
        self.s.restore_device("camera","admin",b)
        camera=next(d for d in self.s.snapshot()["devices"] if d["device"]=="camera")
        self.assertEqual(camera["blocks"],[first])

    def test_roku_general(self):
        from app import roku,roku_local
        for q in ("Hi roku","how are u","how haven works"):
            answer=roku_local.local(roku.Question(question=q),"admin",None)["answer"]
            self.assertTrue(roku.valid_language(answer,"English"),answer)
        q=roku.Question(question="What is the capital of Italy?")
        with patch.object(roku.httpx,"post") as post:
            post.return_value.json.return_value={"choices":[{"message":{"content":"Rome"}}]}
            self.assertEqual(roku.respond(q,"admin",{"private":1},"dummy",general=True)["answer"],"Rome")
            self.assertEqual(post.call_args.kwargs["json"]["messages"][1]["content"],q.question)

    def test_normal(self):
        for d in ("camera","light","plug"):
            self.assertIsNone(self.send(d,uid=d))
        state=self.s.snapshot()
        self.assertEqual(state["risk"],0)
        self.assertEqual(len(state["devices"]),3)
        self.assertEqual(state["count"],0)

    def test_personal_catalog(self):
        self.assertEqual(len(DEVICES),17)
        self.s.private=True
        for d in DEVICES:
            self.assertIsNone(self.send(d,uid=d))
        self.assertEqual(len(self.s.snapshot()["devices"]),17)
        self.assertEqual(self.s.snapshot()["risk"],0)

    def test_demo_verdicts(self):
        from app.lab import DEMOS
        self.assertEqual(len(DEMOS),7)
        for label,(device,_) in DEMOS.items():
            aid,_=self.send(device,label,label)
            self.s.act(aid,"blocked","admin")
            self.assertIs(self.send(device,label,label+" replay"),False)
            row=self.s.snapshot(page=1)["actions"][0]
            self.assertEqual(row["drop_count"],1)
            for signal in ("Signature","Behavior","ML"):
                self.assertEqual(signal in row["detectors"],signal in row["last_reason"])
            self.s.restore_device(device,"admin",aid)

    def test_rules(self):
        for case,(d,_) in CASES.items():
            self.assertTrue(self.send(d,case,case))
            alert=self.s.snapshot()["alerts"][0]
            self.assertEqual(alert["title"],case.split(" · ")[0])
            self.assertTrue(alert["technique"].startswith("T"))
        self.assertEqual(self.s.snapshot()["count"],8)

    def test_auto(self):
        self.s.auto=True
        aid,_=self.send("camera","DoS · camera")
        self.assertEqual(self.s.policy()["camera"],"isolated")
        self.send("camera",uid="during")
        self.assertEqual(self.s.snapshot()["total"],1)
        with self.assertRaises(ValueError):
            self.s.act(aid,"active","admin")
        self.s.restore_device("camera","admin")
        self.send("camera",uid="after")
        self.assertEqual(self.s.snapshot()["total"],2)

    def test_block(self):
        aid,_=self.send("plug","Unauthorized MQTT")
        self.s.act(aid,"blocked","admin")
        self.send("plug","Unauthorized MQTT","second")
        self.send("plug",uid="normal")
        self.send("plug",uid="normal")
        self.assertEqual(self.s.snapshot()["total"],2)
        self.assertEqual(self.s.snapshot()["devices"][0]["risk"],15)

    def test_device_restore_preserves_decision(self):
        aid,_=self.send("plug","Unauthorized MQTT")
        level=self.s.snapshot()["alerts"][0]["severity"]
        self.s.act(aid,"blocked","admin")
        self.s.restore_device("plug","admin")
        with self.assertRaises(ValueError):
            self.s.restore_device("plug","admin")
        view=self.s.snapshot(page=1,danger=level)
        self.assertFalse(view["alerts"])
        self.assertEqual(view["responseCount"],1)
        self.assertEqual(view["actions"][0]["state"],"blocked")
        self.assertEqual(view["actions"][0]["current"],"active")
        other="Low" if level!="Low" else "High"
        self.assertEqual(self.s.snapshot(page=1,danger=other)["responseCount"],0)
        self.assertTrue(self.send("plug","Unauthorized MQTT","new-event"))

    def test_all_severities_auto(self):
        from app.lab import DEMOS
        for i,label in enumerate(list(DEMOS)[:3]+[list(DEMOS)[-1]]):
            device=DEMOS[label][0]
            for mode in ("blocked","isolated"):
                self.s.set_response_mode(mode)
                aid,_=self.send(device,label,mode+str(i))
                self.assertEqual(self.s.policy()[device],mode)
                self.assertEqual(self.s.snapshot(page=1)["actions"][0]["actor"],"automatic")
                self.s.restore_device(device,"admin",aid)
        self.assertIsNone(self.send("camera",uid="heartbeat"))
        self.assertEqual(self.s.policy()["camera"],"active")

    def test_review_without_detection(self):
        case="DoS · camera"
        with patch.object(self.engine,"detect",return_value=dict(hybrid=False,ML=False,behavior=False,rule="",severity="Normal")):
            self.send("camera",case)
            self.send("camera",uid="normal")
        self.s.act(1,"isolated","admin")
        view=self.s.snapshot(page=1)
        self.assertEqual((view["count"],view["risk"],view["matched"]),(0,0,0))
        self.assertEqual(view["actions"][0]["severity"],"Manual")
        self.s.restore_device("camera","admin",1)
        with self.assertRaises(LookupError):
            self.s.act(2,"blocked","admin")

    def test_policy_and_assessment(self):
        sent=[]
        self.s.on_high=lambda *event:sent.append(event)
        self.s.set_response_mode("blocked")
        aid,_=self.send("camera","DoS · camera")
        self.assertEqual(sent[0][0],aid)
        self.assertEqual(self.s.policy()["camera"],"blocked")
        view=self.s.snapshot(page=1,response_query="DoS")
        self.assertEqual(view["responseMode"],"blocked")
        self.assertEqual(view["responseCount"],1)
        self.assertEqual(self.s.snapshot(page=1,response_query="plug")["responseCount"],0)
        self.assertIn("Traffic bursts",view["devices"][0]["assessment"]["signals"])
        with self.assertRaises(RuntimeError):
            with self.s.db() as db:
                db.high.append((123,"rollback",0))
                raise RuntimeError()
        self.assertEqual(len(sent),1)

    def test_rate_confirmation(self):
        f=fixture("camera")
        f.rate=55
        self.assertIsNone(self.s.ingest("burst","Normal",f.model_dump()))
        self.assertTrue(self.s.snapshot()["events"][0]["result"]["pending"])
        self.assertTrue(self.s.ingest("again","Normal",f.model_dump()))
        f.rate=125
        self.assertTrue(self.engine.detect(f,self.engine.reference["camera"])["behavior"])

    def test_evaluation(self):
        self.assertEqual(metrics([1,0,0,1],[1,0,1,0])["F1"],.5)
        self.assertEqual(metrics([],[])["FPR"],0)
        import math
        f=fixture("camera","DoS · camera")
        self.assertEqual(Store.scope(f), Store.scope(fixture("camera","Multi-signal flood · camera").model_copy(update={"sizes":f.sizes})))
        self.assertNotEqual(Store.scope(f), Store.scope(fixture("camera","Camera stream overload · camera")))
        tree=self.engine.explain_tree(f)
        prob=1/(1+math.exp(-tree["base"]-sum(tree["effects"].values())))
        self.assertAlmostEqual(prob,self.engine.detect(f,self.engine.reference["camera"])["XGB"],places=5)
        results = self.engine.evaluate()
        self.assertGreater(results["bench"]["rate"],0)
        self.assertEqual(results["analysis"]["thresholds"]["85"]["FP"],2)
        print(results["lab"]["All"],results["CICIoT2023"]["XGB"]["All"])
        self.assertEqual(results["lab"]["All"]["hybrid"]["TP"],96)
        self.assertEqual(results["lab"]["All"]["hybrid"]["FP"],0)

    def test_integrations(self):
        row={"title":"DoS","severity":"High"}
        with patch.dict(os.environ,{},clear=True):
            self.assertEqual(notify("test"),"disabled")
            self.assertIn("Roku",explain(row))
        with patch.dict(os.environ,dict(TELEGRAM_TOKEN="test",TELEGRAM_CHAT_ID="lab",
                        LLM_API_KEY="test",LLM_URL="https://example.invalid",LLM_MODEL="test")):
            with patch("app.services.httpx.post",return_value=httpx.Response(200,json={"ok":True})):
                self.assertEqual(notify("test"),"sent")
            with patch("app.services.httpx.post",side_effect=httpx.TimeoutException("offline")):
                self.assertEqual(notify("test"),"failed")
                self.assertIn("Roku",explain(row))
            with patch("app.services.httpx.post",return_value=httpx.Response(200,
                       request=httpx.Request("POST","https://example.invalid"),
                       json={"choices":[{"message":{"content":"Summary"}}]})):
                self.assertEqual(explain(row),"Roku · Summary")
