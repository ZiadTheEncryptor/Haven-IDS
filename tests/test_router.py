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

    def test_router_inventory(self):
        c=wifi.Config(mode="Home Assistant",host="192.168.1.20",tls=True)
        controls,devices=wifi.inventory(c,[{"id":"device_tracker.light","present":True},{"id":"switch.haven_isolate_light"}])
        self.assertEqual(controls[0]["control"],"isolate")
        self.assertTrue(devices[0]["present"])
        self.assertEqual(len(devices),1)
        from app.services import router_guide
        self.assertIn("Check and save",router_guide(None))

    def test_guide_stages(self):
        from app.services import router_guide
        for stage in ("setup","offline","monitoring","controls"):
            self.assertIn("Check and save",router_guide(None,stage))
        with patch("app.services.httpx.post") as send:
            send.return_value.json.return_value={"choices":[{"message":{"content":"Help"}}]}
            self.assertIn("Help",router_guide("fixture","monitoring"))
            prompt=send.call_args.kwargs["json"]["messages"][0]["content"]
            self.assertIn("Monitoring works",prompt)
            self.assertTrue(prompt.startswith("In English,"))
