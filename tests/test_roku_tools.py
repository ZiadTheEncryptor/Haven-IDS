import json
import tempfile
import time
import unittest
from unittest.mock import patch
import httpx
from app.roku import Question, respond
from app.roku_tools import route
from app.store import Store


class RokuTools(unittest.TestCase):
    @patch("app.roku.time.sleep")
    @patch("app.roku.httpx.post")
    def test_transient_recovery(self,post,sleep):
        q=Question(question="ليه السما زرقا؟")
        good=httpx.Response(200,request=httpx.Request("POST","https://example.org"),
            json={"choices":[{"message":{"content":"بسبب تشتت الضوء."}}]})
        for error in [httpx.ConnectError("offline"),httpx.ReadTimeout("timeout"),
                      httpx.Response(503,request=good.request)]:
            post.side_effect=[error,good]
            self.assertEqual(respond(q,"user",None,"fixture",general=True)["source"],"Gemini")
        post.side_effect=[httpx.ConnectError("offline")]*2
        self.assertTrue(respond(q,"user",None,"fixture",general=True)["retryable"])
        post.side_effect=[httpx.Response(429,request=good.request)]
        self.assertIn("حد استخدام",respond(q,"user",None,"fixture",general=True)["answer"])

    def test_general_errors(self):
        for code,part in [(429,"limit"),(403,"denied"),(503,"503")]:
            with patch("app.roku.httpx.post",return_value=httpx.Response(code,request=httpx.Request("POST","https://example.org"))):
                answer=respond(Question(question="What is gravity?"),"user",None,"fixture",general=True)
                self.assertIn(part,answer["answer"])
        self.assertIn("unavailable",respond(Question(question="Test"),"admin",None,None,general=True)["answer"])

    def test_role_controls(self):
        def ask(q,role="user"):
            return route(Question(question=q,discussion=True),object(),lambda:[],role,None)
        for role in ["viewer","user"]:
            self.assertNotIn("proposal",ask("اعزل الكاميرا",role))
            self.assertIsNone(ask("Quiz me",role))
        self.assertIn("Medium",ask("quiz answer","admin")["answer"])
        self.assertEqual(ask("Open Response log","admin")["page"],"responses")
        self.assertNotIn("page",ask("Open Response log"))
        self.assertEqual(ask("Generate a security report","admin")["page"],"pdf")
        self.assertEqual(ask("فلتر التنبيهات العالية","admin")["level"],"High")
        self.assertNotIn("proposal",ask("Block #1","viewer"))

    def test_investigate_and_confirm(self):
        with tempfile.TemporaryDirectory() as tmp:
            s=Store(tmp+"/lab.db",None,False)
            def ask(q):
                return route(Question(question=q),s,lambda:[],"admin",None)
            now=time.time()
            result=json.dumps(dict(rule="DoS",behavior=True,ML=True,RF=.98,XGB=.95))
            with s.db() as db:
                db.execute("insert into devices values('camera',0,'active','[]')")
                for i in (1,2,3):
                    db.execute("insert into events values(?,?,?,'camera','test',?,?)",(i,str(i),now,json.dumps(dict(rate=40)),result))
                    db.execute("insert into alerts values(?,'camera',?,'DoS','High','','')",(i,now))
            self.assertIn("90/100",ask("Investigate camera")["answer"])
            self.assertIn("camera",ask("Show high-risk devices")["answer"])
            self.assertNotIn("proposal",ask("Block camera"))
            self.assertEqual(ask("Isolate alert #2")["proposal"]["id"],2)
            self.assertEqual(s.policy()["camera"],"active")
            s.act(2,"isolated","admin",pending_only=True)
            with self.assertRaises(ValueError):
                s.act(2,"blocked","admin",pending_only=True)
            rev=ask("Restore camera")["proposal"]["revision"]
            with self.assertRaises(ValueError):
                s.restore_device("camera","admin",2,rev+1)
            s.restore_device("camera","admin",2,rev)
            self.assertEqual(s.policy()["camera"],"active")
