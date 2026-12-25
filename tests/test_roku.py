import json
import unittest
from unittest.mock import patch
from app.roku import Question, evidence, respond


class RokuTest(unittest.TestCase):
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
