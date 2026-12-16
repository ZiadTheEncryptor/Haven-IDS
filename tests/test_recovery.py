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
        recovery.configure(self.store,self.cipher,"sender@example.com","a"*16)
        self.smtp.reset_mock()

    def activate(self,name,email):
        recovery.activate_request(self.store,self.cipher,name,b"s",email)
        code=self.smtp.call_args.args[2].get_content().splitlines()[2]
        recovery.activate(self.store,name,b"s",code)
        self.smtp.reset_mock()

    def test_activation_required(self):
        security.register(self.store,"pending",self.password,self.email)
        recovery.send(self.store,self.cipher,self.email)
        self.smtp.assert_not_called()
        recovery.activate_request(self.store,self.cipher,"pending",b"s",self.email)
        code=self.smtp.call_args.args[2].get_content().splitlines()[2]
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
        self.assertEqual(msg["To"],self.email)
        code=msg.get_content().splitlines()[2]
        self.assertIn("#reset="+code,msg.get_content())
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
        code=self.smtp.call_args.args[2].get_content().splitlines()[2]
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
        self.assertEqual(msg["To"],self.email)
        code=msg.get_content().splitlines()[2]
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
        code=self.smtp.call_args.args[2].get_content().splitlines()[2]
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

    def test_existing_admin(self):
        with self.store.db() as db:
            recovery.bind(db,"admin",self.email)
        self.exercise("admin",{"admin":security.digest(self.password)})


class Transport(unittest.TestCase):
    def test_brevo(self):
        import httpx,json
        from email.message import EmailMessage
        calls=[]
        def serve(req):
            self.assertEqual(req.headers['api-key'],'test-only')
            calls.append(str(req.url))
            if req.method=='GET':
                return httpx.Response(200,json={'senders':[{'active':True,'email':'site@example.org'}]})
            payload=json.loads(req.content)
            self.assertEqual(payload['to'],[{'email':'person@example.net'}])
            self.assertEqual(payload['sender']['email'],'site@example.org')
            return httpx.Response(201,json={'messageId':'test'})
        client=httpx.Client
        with patch.object(recovery.httpx,'Client',side_effect=lambda **kw:client(transport=httpx.MockTransport(serve),**kw)):
            recovery.deliver('site@example.org','test-only')
            msg=EmailMessage()
            msg['To']='person@example.net'
            msg['Subject']='Test'
            msg.set_content('Test code')
            recovery.deliver('site@example.org','test-only',msg)
        self.assertEqual(calls,['https://api.brevo.com/v3/senders','https://api.brevo.com/v3/smtp/email'])
