import json
import tempfile
import time
import unittest
from unittest.mock import patch

from app import roku_insights as insights
from app.roku import Question, respond
from app.store import Store


class Insights(unittest.TestCase):
    def test_local_topics(self):
        result=insights.retrieve("Explain the CICIoT dataset",False,"admin","")
        self.assertIn("5,655",result["answer"])
        self.assertIn("142",insights.retrieve("ليه؟",True,"user",result["focus"])["answer"])
        self.assertIn("96",insights.retrieve("benchmark",False,"user","")["answer"])
        self.assertIn("85",insights.retrieve("XGBoost",True,"user","")["answer"])
        self.assertIsNone(insights.retrieve("Block",False,"user",""))
        with patch("app.roku.httpx.post") as post:
            post.return_value.json.return_value={"choices":[{"message":{"content":"Test"}}]}
            respond(Question(question="Explain the Haven dataset",previous="secret-context"),"admin",None,"fixture",passage=result)
            payload=str(post.call_args.kwargs["json"])
            self.assertIn("5,655",payload)
            self.assertNotIn("secret-context",payload)

    def test_operator_uses_only_supplied_workspace(self):
        items=[dict(id="b",name="Lamp",history=[dict(ts=time.time(),values="hidden")],connection="Paused",audit=["Unencrypted link · enable TLS or use a trusted gateway"])]
        result=insights.assist(Question(question="Why?",previous="sensor:a"),object(),lambda:items,"user",None,None)
        self.assertIn("TLS",result["answer"])
        self.assertIn("1 retained",result["answer"])
        self.assertNotIn("hidden",str(result))
        self.assertNotIn("review",result)

    def test_live_recommendations(self):
        with tempfile.TemporaryDirectory() as tmp:
            s=Store(tmp+"/lab.db",None,False)
            evidence=json.dumps(dict(rule="test",behavior=True,ML=True,RF=.93,XGB=.94))
            with s.db() as db:
                db.execute("insert into devices values('camera',0,'active','[]')")
                for i,title in enumerate(["DoS","Brute force","expired"],1):
                    t=time.time()-(4000 if i==3 else i)
                    db.execute("insert into events values(?,?,?,'camera','test',?,?)",(i,str(i),t,json.dumps(dict(rate=500)),evidence))
                    db.execute("insert into alerts values(?,'camera',?,?,'High','','')",(i,t,title))
            def ask(q,previous=""):
                return insights.assist(Question(question=q,previous=previous),s,lambda:[],"admin",None,None)
            first=ask("Riskiest device?")
            self.assertEqual(first["focus"],"camera")
            self.assertIn("Isolate",first["answer"])
            self.assertIn("60/100",first["answer"])
            self.assertIn("30",ask("Why?",first["focus"])["answer"])
            self.assertNotIn("review",insights.overview(s,None,False,True))
            for i in [1,2]:
                with s.db() as db:
                    db.execute("insert into actions values(?,?,'camera',?,'admin','blocked')",(i,i,time.time()))
                updated=ask("Should I isolate it?",first["focus"])
                if i==1:
                    self.assertIn("Block",updated["answer"])
                    self.assertEqual(updated["review"],2)
                else:
                    self.assertNotIn("review",updated)
                    self.assertIn("2 responses",updated["answer"])
