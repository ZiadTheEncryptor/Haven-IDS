"""Local, account-scoped integration settings. No credentials in workspace exports."""
import hashlib
import json
import logging
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path

import httpx
from cryptography.fernet import Fernet

LEVELS = ("Off", "High", "Medium", "Low")
TITLES = {"Port scanning", "Brute force", "ARP spoofing", "DoS", "Unauthorized MQTT",
          "Unusual traffic rate", "ML anomaly"}


class Channels:
    def __init__(self, root):
        self.root = Path(root)
        self.path = self.root / "channels.sqlite"
        with self.db() as db:
            db.execute("""create table if not exists prefs(
                owner text primary key, ai integer, level text, chat blob,
                challenge text, expires real default 0, last real default 0,
                checked real default 0, asked real default 0)""")

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            db.row_factory = sqlite3.Row
            yield db

    def cipher(self):
        return Fernet((self.root / "wifi.key").read_bytes())

    def secret(self, provider):
        return self.cipher().decrypt((self.root / (provider+".fernet")).read_bytes()).decode()

    def prefs(self, owner):
        with self.db() as db:
            row = db.execute("select * from prefs where owner=?", (owner,)).fetchone()
            if not row:
                admin = owner == "admin"
                db.execute("insert or ignore into prefs(owner,ai,level) values(?,?,?)",
                           (owner, admin, "High" if admin else "Off"))
                row = db.execute("select * from prefs where owner=?", (owner,)).fetchone()
            return row

    def state(self, owner):
        row = self.prefs(owner)
        bot = (self.root / "telegram.fernet").is_file()
        ai = (self.root / "gemini.fernet").is_file()
        return dict(ai=bool(row["ai"] and ai), available=ai, bot=bot,
                    linked=bool(bot and (owner=="admin" or row["chat"])), level=row["level"])

    def reserve(self, owner, field, seconds):
        now = time.time()
        with self.db() as db:
            return db.execute(f"update prefs set {field}=? where owner=? and {field}<?",
                              (now, owner, now-seconds)).rowcount

    def key(self, owner, *, assistant=False):
        try:
            if self.state(owner)["available" if assistant else "ai"] and self.reserve(owner, "asked", 10):
                return self.secret("gemini")
        except Exception:
            logging.warning("Gemini unavailable")
        return None

    def telegram(self, method, **params):
        token, _ = json.loads(self.secret("telegram"))
        r = httpx.post(f"https://api.telegram.org/bot{token}/{method}", json=params, timeout=8)
        data = r.json()
        if not data.get("ok"):
            raise ValueError("Telegram unavailable")
        return data["result"]

    def configure(self, owner, action):
        row = self.prefs(owner)
        with self.db() as db:
            if action in LEVELS:
                if action != "Off" and not self.state(owner)["linked"]:
                    raise ValueError()
                db.execute("update prefs set level=? where owner=?", (action, owner))
            elif action in ("local", "gemini"):
                db.execute("update prefs set ai=? where owner=?", (action=="gemini", owner))
            elif action == "unlink" and owner != "admin":
                db.execute("update prefs set chat=null,challenge=null,level='Off' where owner=?", (owner,))
            elif action == "pair" and owner != "admin" and not row["chat"]:
                if not self.reserve(owner, "checked", 5):
                    raise ValueError()
                username = self.telegram("getMe")["username"]
                code = secrets.token_urlsafe(18)
                db.execute("update prefs set challenge=?, expires=? where owner=?",
                           (hashlib.sha256(code.encode()).hexdigest(), time.time()+300, owner))
                return {"instruction":f"Send Haven {code} to @{username} in a private chat within 5 minutes, then select Confirm."}
            elif action == "confirm" and row["challenge"] and row["expires"]>time.time():
                if not self.reserve(owner, "checked", 4):
                    raise ValueError()
                for update in self.telegram("getUpdates", limit=100):
                    msg = update.get("message", {})
                    chat = msg.get("chat", {})
                    text = msg.get("text", "")
                    if chat.get("type")!="private" or not text.startswith("Haven "):
                        continue
                    if hashlib.sha256(text[6:].strip().encode()).hexdigest()!=row["challenge"]:
                        continue
                    encrypted = self.cipher().encrypt(str(chat["id"]).encode())
                    if db.execute("""update prefs set chat=?,challenge=null,level='High'
                                     where owner=? and challenge=? and expires>?""",
                                  (encrypted, owner, row["challenge"], time.time())).rowcount:
                        return {}
                raise ValueError()
            else:
                raise ValueError()
        return {}

    def alert(self, owner, level, title):
        try:
            row = self.prefs(owner)
            if level not in LEVELS[1:] or LEVELS.index(level)>LEVELS.index(row["level"]):
                return "off"
            if not self.state(owner)["linked"] or not self.reserve(owner, "last", 60):
                return "off"
            chat = (json.loads(self.secret("telegram"))[1] if owner=="admin"
                    else int(self.cipher().decrypt(row["chat"])))
            safe = title if title in TITLES else "Security alert"
            self.telegram("sendMessage", chat_id=chat,
                          text=f"Haven IDS | {level} severity | {safe}\nReview Alerts in Haven.")
            return "sent"
        except Exception:
            logging.warning("Telegram unavailable")
            return "failed"
