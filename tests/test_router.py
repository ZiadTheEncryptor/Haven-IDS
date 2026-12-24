import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException
from app import wifi


class RouterTests(unittest.IsolatedAsyncioTestCase):
    async def test_policy(self):
        c=wifi.Config(mode="Home Assistant",host="192.168.1.20",name="Demo",
                      target="switch.haven_isolate_demo",tls=True,secret="fixture")
        client=MagicMock()
        client.post=AsyncMock(return_value=MagicMock())
        with patch.object(wifi.Config,"checked"), patch.object(wifi.httpx,"AsyncClient") as factory, patch.object(wifi,"fetch",new_callable=AsyncMock) as read:
            factory.return_value.__aenter__.return_value=client
            for enabled in (True,False):
                read.return_value={"entity_id":c.target,"state":"on" if enabled else "off"}
                self.assertEqual(await wifi.set_network_control(c,enabled),{"enabled":enabled})
                self.assertEqual(client.post.call_args.kwargs["json"],{"entity_id":c.target})
                self.assertTrue(client.post.call_args.args[0].endswith("turn_on" if enabled else "turn_off"))
            with self.assertRaises(HTTPException):
                await wifi.set_network_control(c,True)
            for target,tls in (("switch.plug",True),("switch.haven_block_x",False)):
                c.target,c.tls=target,tls
                with self.assertRaises(HTTPException):
                    await wifi.set_network_control(c,True)
            self.assertEqual(client.post.await_count,3)

    async def test_automatic_policy_filter(self):
        c=wifi.Config(mode="Home Assistant",host="192.168.1.20",tls=True)
        with patch.object(wifi,"choices",new_callable=AsyncMock) as choices:
            choices.return_value=[{"id":x} for x in ("switch.haven_block_demo","switch.light","sensor.haven_isolate_x")]
            rows=await wifi.policy_switches(c)
            self.assertEqual(rows,[{"id":"switch.haven_block_demo","control":"block"}])
            c.tls=False
            self.assertEqual(await wifi.policy_switches(c),[])

    def test_gateway_profile(self):
        import json, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"router.json"
            profile=path.with_name("router-profile.json")
            host="192.168.22.1"
            path.write_text(json.dumps(dict(connected=True,model="",gateways=[host])))
            self.assertNotIn("manualGateway",wifi.router_info(path))
            for candidate in (host,"192.168.23.1","invalid","8.8.8.8"):
                profile.write_text(json.dumps(dict(model="DG8045",gateway=candidate)))
                self.assertEqual(wifi.router_info(path).get("manualGateway"),host if candidate==host else None)
