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
