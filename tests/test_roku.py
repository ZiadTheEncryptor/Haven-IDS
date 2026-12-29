import json
import unittest
from unittest.mock import patch
from app.roku import Question, evidence, respond


class RokuTest(unittest.TestCase):
    def test_offline_thanks(self):
        from app.roku import small_talk
        with patch("app.roku.httpx.post") as post:
            for q in ("تمام شكرا يا روكو","تمام، شكراً يا روكو ❤️","يا روكو تسلم","شكرا جدا ليك"):
                self.assertEqual(respond(Question(question=q),"admin",None,"fixture",general=True)["answer"],"العفو!")
            self.assertEqual(small_talk("OK, thanks Roku!"),"You're welcome!")
            self.assertIsNone(small_talk("تمام شكرا يا روكو، إيه أخطر جهاز؟"))
            post.assert_not_called()

    def test_summary(self):
        row=dict(title="DoS",severity="High",device="private-name",flow="private-flow",
                 result=json.dumps(dict(rule="DoS",behavior=True,ML=True,RF=.93,XGB=.95)))
        with patch("app.roku.httpx.post") as post:
            post.return_value.json.return_value={"choices":[{"message":{"content":"Sample explanation"}}]}
            result=respond(Question(question="Explain"),"admin",evidence(row),"fixture")
            self.assertEqual(result["source"],"Gemini")
            payload=post.call_args.kwargs["json"]["messages"][-1]["content"]
            self.assertNotIn("private",payload)
            self.assertIn("DoS",payload)

    def test_local(self):
        with patch("app.roku.httpx.post") as post:
            self.assertIn("30",respond(Question(question="Risk score"),"user",None,None)["answer"])
            for q in ("test@example.com","password=example","192.0.2.1"):
                self.assertEqual(respond(Question(question=q),"user",None,"fixture")["source"],"Local guide")
            post.assert_not_called()

    def test_dashboard_advice(self):
        from app import roku_local
        import tempfile
        from app.store import Store
        with tempfile.TemporaryDirectory() as tmp:
            s=Store(tmp+"/lab.db",None,False)
            with s.db() as db:
                for d in ("camera","plug"):
                    db.execute("insert into devices values(?,0,'active','[]')",(d,))
            result=roku_local.dashboard("أخطر جهاز عندي",s,lambda:[])
            self.assertIn("مفيش جهاز",result["answer"])
            self.assertNotIn("camera",roku_local.dashboard("My devices",s,lambda:[],live_only=True)["answer"])
            self.assertIn("TLS",roku_local.physical([dict(name="Lamp",audit=["Unencrypted link · enable TLS"])],False))
            self.assertIsNone(roku_local.local(Question(question="Compare the models in depth"),"admin",None))

    def test_previous_stays_local(self):
        with patch("app.roku.httpx.post") as post:
            post.return_value.json.return_value={"choices":[{"message":{"content":"Details"}}]}
            respond(Question(question="Help",previous="private-device"),"admin",None,"fixture")
            self.assertNotIn("private-device",str(post.call_args.kwargs["json"]))
