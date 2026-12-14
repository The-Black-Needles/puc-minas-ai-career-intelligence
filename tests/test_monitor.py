"""Monitor com cliente, tempos e estados sintéticos, sem acessar Docker ou Prefect."""
import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as Obj
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import validar


def module():
    spec = importlib.util.spec_from_file_location("demo_isolated", Path(validar.ROOT)/"aici/demo.py")
    part = importlib.util.module_from_spec(spec)
    imports = ("prefect.client.orchestration", "prefect.client.schemas.filters",
               "aici.connection", "aici.register")
    with patch.dict("sys.modules", {key: MagicMock() for key in imports}):
        spec.loader.exec_module(part)
    return part


demo = module()
BASE = datetime(2026, 12, 14, 12, 20, 53, tzinfo=timezone.utc)


def run(uid, seconds=247, state="Scheduled", auto=True, dep="D"):
    expected = BASE+timedelta(seconds=seconds)
    return Obj(id=uid, deployment_id=dep, auto_scheduled=auto, expected_start_time=expected,
               start_time=expected, end_time=expected+timedelta(seconds=1),
               state=Obj(name=state, is_scheduled=lambda: state=="Scheduled",
                         is_completed=lambda: state=="Completed",
                         is_final=lambda: state in ("Completed", "Failed")))


class Monitor(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.d = Obj(id="D", paused=True, schedules=[Obj(id="sched", active=True,
                     schedule=MagicMock(), slug="demo-5m")])
        self.c = AsyncMock()
        self.c.read_deployment.return_value = self.d
        self.c.read_deployment_by_name.return_value = self.d
        self.c.set_deployment_paused_state.return_value = None
        self.c.read_flow_run.return_value = run("right",state="Completed")
        self.rows = []
        self.enterContext(patch.object(demo, "emit", self.rows.append))
        self.enterContext(patch.object(demo, "_utc", side_effect=[BASE]+[BASE+timedelta(seconds=248)]*10))
        self.enterContext(patch.object(demo.asyncio, "sleep", new_callable=AsyncMock))

    def pages(self, *data):
        self.recent = self.enterContext(patch.object(demo, "recent", AsyncMock(side_effect=data)))

    async def pair(self, reverse, started):
        two = [run("right",state="Running" if started else "Scheduled"),run("far",847)]
        self.pages([],two[::-1] if reverse else two,[])
        result = await demo.natural(self.c,self.d)
        self.assertEqual(result.id,"right")
        self.c.read_flow_run.assert_awaited_once_with("right")
        self.assertEqual(self.rows[-1],dict(paused=True, future=[], active=[], deployment="D"))

    async def test_forward(self): await self.pair(False,False)
    async def test_reverse(self): await self.pair(True,False)
    async def test_forward_started(self): await self.pair(False,True)
    async def test_reverse_started(self): await self.pair(True,True)

    async def test_finished_between_polls_and_caller(self):
        old = run("old",10,"Completed")
        self.pages([old], [run("far",847)], [old,run("wrong",1,dep="X"),run("manual",2,auto=False),
                   run("past",-1),run("right",state="Completed"),run("later",320)],[])
        with patch.object(demo,"get_client") as client:
            client.return_value.__aenter__.return_value=self.c
            await demo.main(["agenda"])
        data = "\n".join(json.dumps(x,default=str) for x in self.rows)
        self.assertEqual(validar.monitor_result(data,"D")["id"],"right")
        with self.assertRaises(RuntimeError): validar.monitor_result(data,"X")
        with self.assertRaises(RuntimeError): validar.monitor_result(data.splitlines()[-1],"D")
        self.assertEqual(self.rows[-1]["event"],"monitor_complete")

    async def test_initially_active(self):
        self.d.paused=False
        with self.assertRaises(ValueError): await demo.natural(self.c,self.d)
        self.c.set_deployment_paused_state.assert_not_awaited()

    async def test_previous_pending(self):
        self.pages([run("old")])
        with self.assertRaises(ValueError): await demo.natural(self.c,self.d)
        self.c.set_deployment_paused_state.assert_not_awaited()

    async def test_wrong_terminal_origin(self):
        self.pages([], [run("right")], [])
        self.c.read_flow_run.return_value=run("right",state="Completed",dep="other")
        with self.assertRaises(RuntimeError): await demo.natural(self.c,self.d)
        self.assertTrue(self.rows[-1]["paused"])

    async def test_unavailable_timeout(self):
        self.pages([], [run("far",847)], [])
        with patch.object(demo,"time",Obj(monotonic=MagicMock(side_effect=[0,1,397]))):
            with self.assertRaises(TimeoutError): await demo.natural(self.c,self.d)
        self.c.read_flow_run.assert_not_awaited()
        self.assertTrue(self.rows[-1]["paused"])

    async def test_worker_timeout(self):
        self.pages([], [run("right")], [])
        with patch.object(demo,"wait",AsyncMock(side_effect=TimeoutError)) as waited:
            with self.assertRaises(TimeoutError): await demo.natural(self.c,self.d)
        self.assertEqual(waited.await_args.args[-1],269)
        self.assertTrue(self.rows[-1]["paused"])

    async def test_uncleared_queue(self):
        self.pages([], [run("right")], [run("pending",847)])
        with self.assertRaises(RuntimeError): await demo.natural(self.c,self.d)
        self.assertEqual(self.rows[-1]["future"],["pending"])

    async def test_pause_error(self):
        self.pages([], [run("right")])
        self.c.set_deployment_paused_state.side_effect=[None,RuntimeError("API")]
        with self.assertRaises(RuntimeError): await demo.natural(self.c,self.d)
        self.assertIsNone(self.rows[-1]["paused"])

    async def test_inflight_on_pause(self):
        self.pages([], [run("right")], [run("late",state="Running")])
        with self.assertRaises(RuntimeError): await demo.natural(self.c,self.d)
        self.assertEqual(self.rows[-1]["active"],["late"])
