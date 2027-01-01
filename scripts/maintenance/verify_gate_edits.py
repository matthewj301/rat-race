"""Exercise actual Happy Hare gate editing and Kalico argument parsing without hardware."""
import ast
from pathlib import Path
import re
from secrets import token_hex
from types import SimpleNamespace as NS
from unittest.mock import Mock
import sys


def read_class(path, name, methods):
    src = Path(path).read_text()
    cls = next(k for k in ast.parse(src).body if isinstance(k, ast.ClassDef) and k.name == name)
    def include(k):
        if isinstance(k, ast.FunctionDef):
            return k.name in methods or k.name in {
                "active_filament", "_check_gate_edits", "_verify_spool_ids", "cmd_MMU_SPOOLMAN",
                "_spoolman_validation_reply", "_check_pending_spool_id"
            }
        if isinstance(k, ast.ClassDef):
            return k.name == 'sentinel'
        if isinstance(k, ast.Assign):
            return isinstance(k.value, ast.Constant) or getattr(k.value, "id", "") == "CommandError"
        return False
    cls.body = [k for k in cls.body if include(k)]
    assert methods <= {k.name for k in cls.body if isinstance(k, ast.FunctionDef)}
    scope = dict(ast=ast, re=re, token_hex=token_hex, CommandError=ValueError)
    exec(compile(ast.Module(body=[cls], type_ignores=[]), str(path), 'exec'), scope)
    return scope[name]


def get_classes(hh, kalico):
    return (read_class(hh, 'Mmu', {
        'cmd_MMU_GATE_MAP', 'assign_spool_id', '_renew_gate_map', '_persist_gate_map',
        'safe_int', '_validate_color', '_update_gate_color_rgb', '_color_to_rgb_hex',
        '_color_to_rgb_tuple', '_moonraker_push_lane_data', '_spoolman_push_gate_map',
        'check_if_disabled'
    }), read_class(kalico, 'GCodeCommand', {'__init__', 'get_commandline', 'get', 'get_int'}))


def fixture(mmu_class, count):
    m = mmu_class()
    m.num_gates, m.is_enabled, m.spoolman_support = count, True, 'push'
    m.gate_spool_id = [-1] * (count-1) + [44]
    m.gate_temperature = [260+i for i in range(count)]
    m.default_extruder_temp = 250.0
    m.gate_material, m.gate_filament_name = ['ABS']*count, ['Blue']*count
    m.gate_color, m.gate_status, m.gate_speed_override = ['2fb3be']*count, [1]*count, [98]*count
    m.w3c_colors = {}
    m.led_manager, m.mmu_event_macro = Mock(), '_MMU_EVENT'
    m.record = {}
    m.save_variable = lambda k,v: m.record.__setitem__(k,v.copy())
    m.calls = []
    m._spool_check = None
    # This suite isolates gate editing. The paired test supplies a real
    # bridge method, reactor completion, response validation and fake HTTP.
    m.reactor = NS(completion=lambda: NS(wait=lambda _: 'ok'), monotonic=lambda: 0.)
    hooks = NS(call_remote_method=lambda k,**kw: k == 'spoolman_validate_ids' or m.calls.append((k,kw['gate_ids'])))
    m.printer = NS(lookup_object=lambda name, *args: hooks if name == 'webhooks' else None)
    for name in ['_wakeup','log_to_file','log_debug','log_error','_update_t_macros','write_variables']:
        setattr(m, name, Mock())
    return m


def run(path, kalico, legacy=False):
    Mmu, Cmd = get_classes(path, kalico)
    def issue(m, **params):
        m.calls.clear()
        args = dict(QUIET='1')
        args.update({k:str(v) for k,v in params.items()})
        m.cmd_MMU_GATE_MAP(Cmd(Mock(), 'MMU_GATE_MAP', 'MMU_GATE_MAP', args, False))
        assert not m.log_error.called
        assert m.record[m.VARS_MMU_GATE_SPOOL_ID] == m.gate_spool_id
        assert m.record[m.VARS_MMU_GATE_TEMPERATURE] == m.gate_temperature
        return dict(m.calls)
    for count in (1,2,4,8):
        last = count-1
        m = fixture(Mmu,count)
        m.gate_selected = last
        before = m.gate_temperature.copy()
        if not legacy:
            assert m.active_filament['spool_id'] == 44
        clear = issue(m, GATE=last, SPOOLID=-1)
        assert m.gate_spool_id == [-1]*count
        if legacy:
            assert len(clear['spoolman_push_gate_map']) == count
            assert m.gate_temperature[last] == 250
            continue
        assert m.active_filament['spool_id'] == -1
        assert m.active_filament['temperature'] == before[last]
        assert clear == {'spoolman_push_gate_map': [(last,-1)], 'moonraker_push_lane_data': [(last,-1)]}
        assert m.gate_temperature == before
        assert not issue(m, GATE=last, SPOOLID=-1)
        assert m.gate_temperature == before
        reassigned = issue(m, GATE=last, SPOOLID=49, AVAILABLE=1, MATERIAL='ABS', COLOR='2fb3be')
        assert m.active_filament['spool_id'] == 49
        assert reassigned['spoolman_push_gate_map'] == [(last,49)]
        assert m.gate_temperature == before
        if count > 1:
            moved = issue(m, GATE=0, SPOOLID=49)
            assert moved['spoolman_push_gate_map'] == [(0,49),(last,-1)]
            assert m.gate_spool_id == [49]+[-1]*(count-1)
            assert m.gate_temperature == before
        m.gate_selected = 0
        assert not issue(m,GATE=0,TEMP=271)
        assert m.active_filament['temperature'] == 271
        m.gate_selected = -2
        assert m.active_filament == {}
        m.gate_selected = -1
        assert m.active_filament == {}
        assert m.gate_temperature == [271]+before[1:]
        assert not issue(m,GATE=0,TEMP=0)
        assert m.gate_temperature == [271]+before[1:]
        m = fixture(Mmu,count)
        bulk = {i:dict(spool_id=-1, temp=t, name='Blue', color='2fb3be', material='ABS', status=1) for i,t in enumerate(before)}
        assert issue(m, MAP=bulk)['spoolman_push_gate_map']==[(last,-1)]
        assert m.gate_temperature == before
        m = fixture(Mmu,count)
        m.gate_spool_id[last] = -1  # Metadata echo after explicit local detach
        assert 'spoolman_push_gate_map' not in issue(m, MAP={last:{'spool_id':-1}}, FROM_SPOOLMAN=1)
        assert m.gate_temperature == before
        assert m.gate_spool_id == [-1]*count
        m = fixture(Mmu,count)
        assert not issue(m,GATES=','.join(str(i) for i in range(count)),AVAILABLE=0)
        assert m.gate_temperature == before
        for gate in (-1,count):
            try:
                issue(m,GATE=gate,SPOOLID=55)
            except ValueError:
                continue
            raise AssertionError('out-of-range gate accepted')
    print(path, 'legacy bug reproduced' if legacy else 'PASS scalar clear, no-op, move, temperature, bulk map, feedback, gate bounds', '1/2/4/8 gates')


if __name__ == '__main__':
    run(sys.argv[1],sys.argv[2], '--legacy' in sys.argv)
