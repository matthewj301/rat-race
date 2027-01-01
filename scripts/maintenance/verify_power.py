"""Replay KlipperScreen power discovery, screensaver and JSON RPCs without hardware."""
import ast
import json
import logging
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

root = Path(sys.argv[1])
legacy = "--legacy" in sys.argv


def load(path, cls, methods):
    """Load the real methods without importing Gtk or initializing a connection."""
    source = (root / path).read_text()
    compile(source, path, "exec")
    tree = ast.parse(source)
    target = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls)
    methods = set(methods.split())
    target.body = [n for n in target.body if isinstance(n, ast.FunctionDef) and n.name in methods]
    assert {n.name for n in target.body} == methods
    target.bases, target.decorator_list = [], []
    env = dict(logging=logging, json=json, Gtk=MagicMock(), GLib=MagicMock())
    exec(compile(ast.Module(body=[target], type_ignores=[]), path, "exec"), env)
    return env[cls]()


screen = load("screen.py", "KlipperScreen", "search_power_devices power_devices")
printer = load("ks_includes/printer.py", "Printer", "configure_power_devices get_power_devices")
ws = load("ks_includes/KlippyWebsocket.py", "KlippyWebsocket", "send_method")
ws.api = load("ks_includes/MoonrakerApi.py", "MoonrakerApi", "power_device_on power_device_off")
ws.api._ws = ws
ws.connected, ws.closing, ws._req_id = True, False, 0
sent = []
ws.ws = SimpleNamespace(send=lambda msg: sent.append(json.loads(msg)))
screen.state = SimpleNamespace(connected=True)
screen._ws = ws
screen.printer = printer
screen.gtk = screen.overlay = MagicMock()
screen.uninhibit_idle = screen.get_window = screen.remove_keyboard = screen.close_popup_message = MagicMock()
screen.blanking_time, screen.width, screen.height = 600, 800, 480
screen.dialogs, screen.show_cursor, screen.use_dpms = [], False, False


def cycle(selection, detected, expected=(), connected=True, has_printer=True):
    sent.clear()
    screen.state.connected = connected
    printer.configure_power_devices({"devices": [{"device": d, "status": "off"} for d in detected]})
    screen.printer = printer if has_printer else None
    saver = load("ks_includes/widgets/screensaver.py", "ScreenSaver", "is_showing show close delayed_wake")
    cfg = {"screen_on_devices": selection, "screen_off_devices": selection} if selection is not None else {}
    saver.config = SimpleNamespace(get_main_config=lambda: cfg)
    saver.screen = screen
    saver.blackbox = saver.delayed = saver.screensaver_timeout = None
    saver.delayed_seconds = 1
    assert saver.show() is False and saver.is_showing
    assert saver.close() is False and saver.delayed is not None
    result = [(msg["method"], msg["params"]) for msg in sent]
    wanted = [("machine.device_power." + mode, dict.fromkeys(expected))
              for mode in ("off", "on")] if (expected or legacy) else []
    assert result == wanted, (selection, detected, result, wanted)


cycle(None, [])
print("No configured targets:", [(x["method"], x["params"]) for x in sent])
cycle("", ["lights"])
cycle(" ", ["lights"])
cycle("missing", [])
cycle("offline", ["lights"])
cycle("lights", ["lights"], connected=False)
cycle("lights", ["lights"], has_printer=False)
cycle("lights", ["lights"], ["lights"])
cycle(" lights, , unknown,relay,lights ", ["relay", "lights"], ["lights", "relay"])
cycle("lights", [])
cycle("lights", ["lights"], ["lights"])
print("PASS", "original bug reproduced" if legacy else "no empty power requests", "11 screensaver cycles including valid on/off and rediscovery")
