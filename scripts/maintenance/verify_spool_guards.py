"""Replay both sides of the add-on using a non-networked inventory fixture."""
import asyncio
from copy import deepcopy
import json
import logging
from pathlib import Path
from types import ModuleType, SimpleNamespace as NS
import sys
from unittest.mock import Mock

from verify_gate_edits import fixture, get_classes


def load_bridge(path):
    manager = ModuleType("fake_mmu.file_manager")
    manager.file_manager = NS(METADATA_SCRIPT="")
    sys.modules[manager.__name__] = manager
    module = ModuleType("fake_mmu.mmu_server")
    module.__package__, module.__file__ = "fake_mmu", str(path)
    exec(compile(path.read_text(), str(path), 'exec'), module.__dict__)
    return module.MmuServer


def row(sid, owner="", gate=-1, archived=False):
    return {"id": sid, "archived": archived,
            "extra": {"printer_name": json.dumps(owner), "mmu_gate_map": str(gate)}}


class Pair:
    def __init__(self, classes, server_cls, count):
        mmu, self.cmd = classes
        self.m = m = fixture(mmu, count)
        self.rows = [row(44, "test", count-1), row(49), row(51), row(37, archived=True),
                     row(41, "elsewhere", 2), row(52, "test"), row(53,"",0)]
        self.server = bridge = server_cls.__new__(server_cls)
        bridge.spoolman = NS(spoolman_url="http://offline.invalid/api")
        bridge.klippy_apis = bridge.http_client = self
        bridge.printer_hostname = "test"
        bridge.spoolman_has_extras = True
        bridge.spool_location = {35: ('', -1, {})}  # stale cache must be ignored
        self.failure = None
        self.checks = self.reads = 0
        self.queued = None
        m.gate_selected = 0
        m.pending_spool_id, m.pending_spool_id_timeout = -1, 20
        m.pending_spool_id_timer = object()
        m._spool_check = None
        m.log_always = Mock()
        m.log_info = Mock()
        m.check_if_spoolman_enabled = lambda: False
        m.default_gate_spool_id = [-1]*count
        m.reactor = NS(completion=self.completion, monotonic=lambda: 10., NEVER=99., update_timer=Mock())
        m.printer = NS(lookup_object=lambda name,*args: self if name=='webhooks' else None)

    def completion(self):
        self.result = None
        return NS(wait=self.wait, test=lambda:self.result is not None,
                  complete=lambda s:setattr(self,"result",s))

    def call_remote_method(self, name, **params):
        if name == "spoolman_validate_ids":
            self.checks += 1
            if self.failure == 'absent':
                raise ValueError("no method")
            self.queued = params
        else:
            self.m.calls.append((name, params["gate_ids"]))

    def wait(self, deadline):
        assert 10. < deadline <= 14.
        if self.failure != 'timeout':
            asyncio.run(self.server.validate_spool_ids(**self.queued))
        return self.result

    async def _send_klippy_request(self, endpoint, params):
        assert endpoint=="mmu/spoolman_validation"
        assert set(params)=={"token","status"}
        if self.failure=="stale":
            params.update(token="old")
        if self.failure=="disabled":
            self.m.is_enabled=False
        self.m._spoolman_validation_reply(NS(get_str=params.__getitem__))

    async def get(self, url, **kwargs):
        assert url=="http://offline.invalid/api/v1/spool"
        assert kwargs["enable_cache"] is False
        self.reads += 1
        if self.failure=="disconnected":
            raise OSError("no route")
        if self.failure=="malformed":
            return NS(has_error=lambda:False,json=lambda:[{"id":49}])
        return NS(has_error=lambda:self.failure=="offline",json=lambda:deepcopy(self.rows))

    def issue(self, **params):
        args = {k:str(v) for k,v in params.items()}
        self.m.cmd_MMU_GATE_MAP(self.cmd(Mock(), "MMU_GATE_MAP", "MMU_GATE_MAP",
                                         dict(QUIET="1", **args), False))
        assert self.m._spool_check is None

    def state(self):
        m = self.m
        return deepcopy((m.pending_spool_id, m.gate_spool_id, m.gate_temperature, m.gate_filament_name,
                         m.gate_material, m.gate_color, m.gate_status, m.gate_speed_override,
                         m.calls, m.record, m.write_variables.call_count, m.reactor.update_timer.call_count))

    def refuse(self, **kwargs):
        before = self.state()
        try:
            self.issue(**kwargs)
        except ValueError:
            assert before == self.state(), kwargs
            assert self.m._spool_check is None
            return
        raise AssertionError(f"Unexpectedly accepted {kwargs}")


def run(root, parser):
    classes = get_classes(root/"extras/mmu/mmu.py", parser)
    server = load_bridge(root/"components/mmu_server.py")
    for n in (1,2,4,8,12):
        p = Pair(classes, server, n)
        # Push mode cannot replace the remote map behind the local owner.
        def send_remote(**params):
            args = {k: str(v) for k,v in params.items()}
            p.m.cmd_MMU_SPOOLMAN(p.cmd(Mock(), "MMU_SPOOLMAN", "MMU_SPOOLMAN", args, False))
        for params in (dict(GATE=n-1, SPOOLID=35), dict(GATE=n-1,SPOOLID=44,CLEAR=1),
                       dict(GATE=-1,SPOOLID=44)):
            try:
                send_remote(**params)
            except ValueError:
                assert not p.m.calls and not p.m.record
            else:
                raise AssertionError("Remote-only gate setter bypass")
        send_remote(GATE=n-1,SPOOLID=44)
        assert p.m.calls == [("spoolman_push_gate_map", [(n-1,44)])]
        p.m.calls.clear()
        for sid in (0, -2, 35, 37, 41, 52, 53):
            p.refuse(GATE=0,SPOOLID=sid,COLOR="123456",MATERIAL="ABS",AVAILABLE=1)
            p.refuse(NEXT_SPOOLID=sid)
            p.refuse(MAP={0:dict(spool_id=sid,material="PLA",temp=200)})
        for value in (True, 49.8, "-1.0", None):
            p.refuse(MAP={0:dict(spool_id=value)})
        for failure in ('absent','offline','malformed','timeout','stale','disconnected','disabled'):
            p.failure = failure
            p.refuse(GATE=0,SPOOLID=49)
            p.m.is_enabled=True
        p.failure=None
        p.refuse(MAP={0:dict(spool_id=49)}, REPLACE=1)
        p.refuse(MAP={0:dict(spool_id=49)}, FROM_SPOOLMAN=1)
        p.refuse(GATE=0,SPOOLID=49,FROM_SPOOLMAN=1)
        p.refuse(GATE=0,SPOOLID=49,NEXT_SPOOLID=35)
        p.refuse(GATES=f'0,{n}',SPOOLID=49)
        p.refuse(MAP={0:dict(spool_id=49),n:dict(spool_id=51)})
        if n>1:
            p.refuse(GATES="0,1",SPOOLID=49)
            p.refuse(MAP={0:dict(spool_id=49),1:dict(spool_id=49)})
            p.refuse(MAP={0:dict(spool_id=49,temp=265),1:dict(spool_id=35,temp=280)})
        p.issue(GATE=0,SPOOLID=49,AVAILABLE=1,MATERIAL="ABS",COLOR="123456")
        assert p.m.gate_spool_id[0]==49 and p.m.gate_temperature[0]==260
        calls=p.checks
        p.issue(MAP={0:dict(spool_id=49,name='blue',temp=270,color='0000ff')},FROM_SPOOLMAN=1)
        assert p.checks==calls and p.m.gate_temperature[0]==270
        p.issue(GATE=0,SPOOLID=-1)
        assert p.checks==calls and p.m.gate_spool_id[0]==-1
        p.issue(NEXT_SPOOLID=49)
        assert p.m.pending_spool_id==49
        p.rows=[r for r in p.rows if r['id']!=49]
        before=p.m.gate_spool_id.copy()
        p.m._check_pending_spool_id(0)
        assert p.m.gate_spool_id==before and p.m.pending_spool_id==-1
        p.issue(NEXT_SPOOLID=51)
        p.m._check_pending_spool_id(0)
        assert p.m.gate_spool_id[0]==51
        p = Pair(classes, server, n)
        bulk = {g:dict(spool_id=-1,material="ABS",temp=260,name="Grey",speed_override=100,status=1,color="888888") for g in range(n)}
        bulk[0]["spool_id"] = "49"
        p.issue(MAP=bulk)
        assert p.reads==1 and p.m.gate_spool_id == [49]+[-1]*(n-1)
        p = Pair(classes, server, n)
        p.m.spoolman_support="off"
        p.issue(GATE=0,SPOOLID=35)
        assert p.checks==0
        print(f"{n} gates PASS scalar, full edit, pending, stale reply, outages, cross-printer, malformed and disabled cases")


if __name__=="__main__":
    logging.disable(logging.CRITICAL)
    run(Path(sys.argv[1]), Path(sys.argv[2]))
