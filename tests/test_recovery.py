import secrets
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from cryptography.fernet import Fernet
from fastapi import HTTPException
from app import security, recovery
from app.store import Store


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store=Store(directory.name+"/test.db",None,False)
        self.cipher=Fernet(Fernet.generate_key())
        self.email="user@example.com"
        self.password="A!"+secrets.token_hex(10)
        with self.store.db() as db:
            db.executescript(recovery.SCHEMA)
        smtp=patch.object(recovery,"deliver")
        self.smtp=smtp.start()
        self.addCleanup(smtp.stop)
        recovery.configure(self.store,self.cipher,"D"*40,"a"*64)
        self.smtp.reset_mock()

    def activate(self,name,email):
        with self.store.db() as db:
            db.execute("update delivery_log set sent=sent-61")
        recovery.activate_request(self.store,self.cipher,name,b"s",email)
        code=self.smtp.call_args.args[4]
        recovery.activate(self.store,name,b"s",code)
        with self.store.db() as db:
            db.execute("update delivery_log set sent=sent-61")
        self.smtp.reset_mock()

    def test_activation_required(self):
        security.register(self.store,"pending",self.password,self.email)
        recovery.send(self.store,self.cipher,self.email)
        self.smtp.assert_not_called()
        recovery.activate_request(self.store,self.cipher,"pending",b"s",self.email)
        code=self.smtp.call_args.args[4]
        with patch("app.recovery.time.time",return_value=9999999999):
            with self.assertRaises(HTTPException):
                recovery.activate(self.store,"pending",b"s",code)
        recovery.activate(self.store,"pending",b"s",code)
        with self.assertRaises(HTTPException):
            recovery.activate(self.store,"pending",b"s",code)

    def test_registration(self):
        for email in ("","a@b","@example.com","a b@example.com","one@a..com"):
            with self.assertRaises(HTTPException):
                security.register(self.store,"test",self.password,email)
        security.register(self.store,"test",self.password,self.email)
        with self.assertRaises(HTTPException):
            security.register(self.store,"other",self.password,self.email.upper())
        with self.store.db() as db:
            self.assertEqual(db.execute("select count(*) from accounts").fetchone()[0],1)
        recovery.send(self.store,self.cipher,"absent@example.com")
        self.smtp.assert_not_called()

    def exercise(self,name,users):
        self.activate(name,self.email)
        token=security.login(self.store,users,name,self.password)
        req=SimpleNamespace(cookies={"session":token},headers={},app=SimpleNamespace(state=SimpleNamespace(accounts=self.store)))
        self.assertEqual(security.user(req),name)
        recovery.send(self.store,self.cipher,self.email)
        recovery.send(self.store,self.cipher,self.email)
        self.smtp.assert_called_once()
        msg=self.smtp.call_args.args[2]
        self.assertEqual(msg,self.email)
        code=self.smtp.call_args.args[4]
        self.assertEqual(self.smtp.call_args.args[3],"forgot")
        with self.store.db() as db:
            self.assertNotIn(code,str(db.execute("select reset_hash from recovery").fetchone()[0]))
        new="New!"+secrets.token_hex(12)
        with self.assertRaises(HTTPException):
            recovery.reset(self.store,code,"weak")
        with patch("app.recovery.time.time",return_value=9999999999):
            with self.assertRaises(HTTPException):
                recovery.reset(self.store,code,new)
        recovery.reset(self.store,code,new)
        with self.assertRaises(HTTPException):
            recovery.reset(self.store,code,new)
        with self.assertRaises(HTTPException):
            security.user(req)
        with self.assertRaises(HTTPException):
            security.login(self.store,users,name,self.password)
        self.assertTrue(security.login(self.store,users,name,new))

    def test_replace_address(self):
        security.register(self.store,"test",self.password,self.email)
        security.register(self.store,"other",self.password,"taken@example.com")
        self.activate("test",self.email)
        recovery.send(self.store,self.cipher,self.email)
        code=self.smtp.call_args.args[4]
        with self.store.db() as db:
            with self.assertRaises(HTTPException):
                recovery.change_email(db,"test","TAKEN@example.com")
            recovery.change_email(db,"test","new@example.com")
            self.assertEqual(db.execute("select count(*) from recovery where name='test'").fetchone()[0],1)
        with self.assertRaises(HTTPException):
            recovery.reset(self.store,code,self.password)
        self.smtp.reset_mock()
        recovery.send(self.store,self.cipher,self.email)
        self.smtp.assert_not_called()
        self.activate("test","new@example.com")
        recovery.send(self.store,self.cipher,"new@example.com")
        self.smtp.assert_called_once()

    def test_change_code(self):
        security.register(self.store,"test",self.password,self.email)
        recovery.request_change(self.store,self.cipher,"test",b"session")
        msg=self.smtp.call_args.args[2]
        self.assertEqual(msg,self.email)
        code=self.smtp.call_args.args[4]
        with self.assertRaises(HTTPException):
            recovery.verify_change(self.store,"test",b"other",code)
        with patch("app.recovery.time.time",return_value=9999999999):
            with self.assertRaises(HTTPException):
                recovery.verify_change(self.store,"test",b"session",code)
        ticket=recovery.verify_change(self.store,"test",b"session",code)
        with self.assertRaises(HTTPException):
            recovery.verify_change(self.store,"test",b"session",code)
        with self.store.db() as db:
            recovery.check_ticket(db,"test",b"session",ticket)
            recovery.change_email(db,"test","changed@example.com")
            with self.assertRaises(HTTPException):
                recovery.check_ticket(db,"test",b"session",ticket)

    def test_settings_first_email(self):
        with self.store.db() as db:
            db.execute("insert into accounts values(?,?,?)",("legacy",b"test",b"hash"))
        with self.assertRaises(HTTPException):
            recovery.request_settings_reset(self.store,self.cipher,"legacy",b"s")
        self.activate("legacy",self.email)
        recovery.request_settings_reset(self.store,self.cipher,"legacy",b"s")
        code=self.smtp.call_args.args[4]
        with patch("app.recovery.time.time",return_value=9999999999):
            with self.assertRaises(HTTPException):
                recovery.verify_settings_reset(self.store,"legacy",b"s",code)
        ticket=recovery.verify_settings_reset(self.store,"legacy",b"s",code)
        with self.assertRaises(HTTPException):
            recovery.verify_settings_reset(self.store,"legacy",b"s",code)
        def finish(password):
            recovery.finish_settings_reset(self.store,"legacy",b"s",ticket,password)
        with self.assertRaises(HTTPException):
            finish("weak")
        finish(self.password)
        with self.assertRaises(HTTPException):
            finish(self.password)
        self.assertTrue(security.login(self.store,{},"legacy",self.password))
        with self.store.db() as db:
            self.assertEqual(db.execute("select email from recovery where name='legacy'").fetchone()[0],self.email)

    def test_new_account(self):
        security.register(self.store,"test",self.password,self.email)
        self.exercise("test",{})

    def test_security_emails(self):
        with self.store.db() as db:
            recovery.bind(db,"admin",self.email)
        with self.assertRaises(HTTPException):
            recovery.enable_alerts(self.store,"admin",True)
        self.activate("admin",self.email)
        recovery.enable_alerts(self.store,"admin",True)
        start=int(recovery.time.time())+1
        def notify(i):
            with patch("app.recovery.time.time",return_value=start+i):
                return recovery.notify_high(self.store,self.cipher,"admin",17,start+i)
        self.assertEqual(notify(-10),"off")
        self.assertEqual(notify(0),"sent")
        self.assertEqual(notify(1),"limited")
        self.assertEqual(notify(600),"sent")
        self.assertEqual(notify(1200),"sent")
        self.assertEqual(notify(1800),"limited")
        self.assertEqual(self.smtp.call_count,3)
        self.assertEqual(self.smtp.call_args.args[2:],(self.email,"alert","17"))
        recovery.enable_alerts(self.store,"admin",False)
        self.assertEqual(notify(86401),"off")

    def test_existing_admin(self):
        with self.store.db() as db:
            recovery.bind(db,"admin",self.email)
        self.exercise("admin",{"admin":security.digest(self.password)})

    def test_auth_buckets(self):
        with patch("app.recovery.time.time",return_value=1000):
            for bucket,count in (("login:admin",15),("login:tester",15),("signup",10)):
                for _ in range(count):
                    recovery.limit(self.store,bucket,count)
                with self.assertRaises(HTTPException) as err:
                    recovery.limit(self.store,bucket,count)
                self.assertEqual(err.exception.status_code,429)
        with patch("app.recovery.time.time",return_value=1601):
            recovery.limit(self.store,"login:admin",15)

    def test_limits(self):
        with self.store.db() as db:
            for i in range(6):
                recovery.reserve(db,"admin","a.b+lab@gmail.com",1000+i*60)
            for name,email,now in [("admin","other@example.org",1400),("other","ab@gmail.com",1400),
                                   ("other","ab@googlemail.com",1301)]:
                with self.assertRaises(HTTPException):
                    recovery.reserve(db,name,email,now)
            for i in range(54):
                recovery.reserve(db,str(i),f"{i}@example.org",1400)
            with self.assertRaises(HTTPException):
                recovery.reserve(db,"new","new@example.org",1500)
            recovery.reserve(db,"new","new@example.org",90000)


class Transport(unittest.TestCase):
    def test_signed_delivery(self):
        import hmac
        import json
        import httpx
        key=secrets.token_hex(32)
        calls=[]
        def receive(req):
            if req.method=="POST":
                self.assertEqual(req.url.host,"script.google.com")
                data=json.loads(req.content)
                self.assertEqual(data["signature"],hmac.digest(key.encode(),data["payload"].encode(),"sha256").hex())
                calls.append(json.loads(data["payload"]))
                return httpx.Response(302,headers={"location":"https://script.googleusercontent.com/macros/echo"})
            self.assertEqual(req.method,"GET")
            self.assertFalse(req.content)
            return httpx.Response(200,json={"ok":True,"nonce":calls[-1]["nonce"]})
        with patch.object(httpx,"Client",return_value=httpx.Client(transport=httpx.MockTransport(receive))):
            recovery.deliver("D"*40,key,"user@example.org","verify","12345678")
        self.assertEqual(len(calls),1)
        self.assertEqual(calls[0]["kind"],"verify")
        with self.assertRaises(ValueError):
            recovery.deliver("https://example.org/",key)
