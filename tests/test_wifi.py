import asyncio
import tempfile
import unittest
from unittest.mock import patch

from app import live, wifi
from app.store import Store


class WifiTests(unittest.IsolatedAsyncioTestCase):
    def test_connection_review(self):
        with tempfile.TemporaryDirectory() as root:
            bridge=wifi.Wifi(root)
            c=wifi.Config(host="192.168.1.20",mode="MQTT",tls=False)
            notes=bridge.assess(bridge.cipher.encrypt(c.model_dump_json().encode()))
            self.assertIn("Unencrypted",notes[0])
            self.assertIn("No saved credential",notes[1])
            self.assertNotIn(c.host,str(notes))
            self.assertIn("unreadable",bridge.assess(b"invalid")[0])

    def test_conversions(self):
        c=wifi.Config(host="192.168.1.20",mode="Home Assistant")
        for key,value,attributes,expected in [
            ("lock.entry","locked",{},{"lock":1}),
            ("camera.entry","streaming",{},{"camera":1}),
            ("binary_sensor.water","on",{"device_class":"moisture"},{"leak":1}),
            ("sensor.power","1.5",{"unit_of_measurement":"kW","device_class":"power"},{"power":1500}),
            ("light.room","on",{"brightness":255},{"state":1,"brightness":100}),
            ("fan.room","on",{"percentage":30},{"state":1,"speed":30})]:
            c.target=key
            self.assertEqual(wifi.convert(dict(entity_id=key,state=value,attributes=attributes),c),expected)
        c.mode="MQTT"
        self.assertEqual(wifi.convert(dict(occupancy=True,battery=45,contact=False),c),
                         {"motion":1,"battery":45,"door":1})
        c.field="ENERGY.Power"
        c.metric="power"
        self.assertEqual(wifi.convert({"ENERGY":{"Power":82}},c),{"power":82})

    async def test_restore(self):
        with tempfile.TemporaryDirectory() as root:
            db=Store(root+"/test.db",None,False)
            c=wifi.Config(host="192.168.1.20",mode="Home Assistant",name="Meter",
                          target="sensor.power",secret="fixture-token")
            async def fetch(_):
                return dict(entity_id="sensor.power",state="3",attributes={"device_class":"power"})
            with patch("app.wifi.fetch",fetch),patch("app.wifi.socket.gethostbyname",return_value="172.18.0.2"):
                a=wifi.Wifi(root)
                uid=a.add(db,c)["id"]
                await asyncio.sleep(.1)
                a.stop(db,uid)
                with db.db() as con:
                    self.assertNotIn(b"fixture-token",con.execute("select config from wifi").fetchone()[0])
                b=wifi.Wifi(root)
                b.restore(db)
                await asyncio.sleep(.1)
                self.assertEqual(len(live.sensors(db)[0]["history"]),2)
                b.stop(db,uid)
