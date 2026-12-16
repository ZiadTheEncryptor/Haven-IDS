import tempfile
import unittest
from pathlib import Path
from fastapi import HTTPException
from app.store import Store
from app import workspaces as w


class PersonalMigration(unittest.TestCase):
    def test_migrate_and_remove(self):
        with tempfile.TemporaryDirectory() as root:
            store=Store(root+"/home.db",None,False)
            with store.db() as db:
                db.execute("insert into accounts values('alice',?,?)",(b's',b'h'))
                db.executescript(w.SCHEMA)
                self.assertEqual(set(w.private_keys(db)),{"alice","admin:personal"})
                db.execute("insert into accounts values('bob',?,?)",(b's',b'h'))
            for owner in ("alice","admin"):
                key=w.select(store,owner,"personal")
                file=w.database_path(root,key)
                file.write_bytes(b"existing")
                w.rename(store,owner,"personal","Home")
                self.assertEqual(w.select(store,owner,"personal"),key)
                self.assertEqual(file.read_bytes(),b"existing")
                w.detach(store,owner,"personal","Home")
                w.purge(store,root,owner,"personal")
                self.assertFalse(file.exists())
                with store.db() as db:
                    db.executescript(w.SCHEMA)
                    self.assertFalse(db.execute("select 1 from pending_space_deletion").fetchone())
                with self.assertRaises(HTTPException):
                    w.select(store,owner,"personal")
            self.assertEqual(w.select(store,"admin",None),"admin")
            self.assertEqual(w.select(store,"alice",None),"alice:empty")
            self.assertEqual(w.select(store,"bob",None),"bob")
            self.assertTrue(Path(store.path).is_file())
            replacement=w.create(store,"alice","Personal workspace")
            self.assertEqual(w.select(store,"alice",None),"alice:"+replacement["id"])
