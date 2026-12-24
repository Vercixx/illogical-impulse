import gettext
import json
import os
from functools import cache
from pathlib import Path
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

RULES = Path("/usr/share/X11/xkb/rules/evdev.xml")
SETTINGS = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "hypr/custom/shell.lua"
LOGIN = Path("/etc/ii-greeter/keyboard.conf")
HELPERS = (Path("/usr/share/ii/quickshell/ii-greeter/ii-greeter-keyboard"),
           Path("/usr/local/share/ii-greeter/ii-greeter-keyboard"))
MODS = {"Ctrl": 4, "Alt": 8, "Super": 64, "Shift": 1}
ERRORS = (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError)
BIND = 'hl.bind("{}", hl.dsp.exec_cmd("hyprctl switchxkblayout all next"), {{locked = true, description = "Keyboard: Switch layout"}})\n'
CUSTOM = re.compile(r"(?:Ctrl\+)?(?:Alt\+)?(?:Super\+)?(?:Shift\+)?code:([0-9]{1,3})")
NATIVE = {
    "grp:alt_shift_toggle": [(8, 50), (8, 62), (1, 64), (1, 108)],
    "grp:ctrl_shift_toggle": [(4, 50), (4, 62), (1, 37), (1, 105)],
    "grp:ctrl_alt_toggle": [(4, 64), (4, 108), (8, 37), (8, 105)],
    "grp:caps_toggle": [(0, 66)], "grp:shift_caps_toggle": [(1, 66)],
    "grp:alt_caps_toggle": [(8, 66)], "grp:ctrl_space_toggle": [(4, 65)],
    "grp:win_space_toggle": [(64, 65)], "grp:alt_space_toggle": [(8, 65)],
}


@cache
def catalog(language):
    rules = ET.parse(RULES)
    tr = gettext.translation("xkeyboard-config", languages=[language], fallback=True).gettext
    entries = []
    for layout in rules.findall("layoutList/layout"):
        name = layout.findtext("configItem/name")
        if name == "custom":
            continue
        for i, item in enumerate([layout.find("configItem"), *layout.findall("variantList/variant/configItem")]):
            code = name + ":" + item.findtext("name") if i else name
            title = item.findtext("description")
            entries.append(dict(path=code, label=tr(title), search=f"{tr(title)} {title} {code}"))
    names = {item.findtext("name"): tr(item.findtext("description"))
             for item in rules.findall("optionList/group/option/configItem") if item.findtext("name").startswith("grp:")}
    return dict(language=language, entries=entries, names=names)


def hypr(*args):
    return subprocess.check_output(["hyprctl", *args], text=True, timeout=8).strip()


def active():
    for device in json.loads(hypr("-j", "devices"))["keyboards"]:
        if device["main"]:
            return device
    raise ValueError("device")


def state(kb=None):
    if kb is None:
        kb = active()
    variants = kb["variant"].split(",")
    rows = [layout + (":" + variants[i] if i < len(variants) and variants[i] else "")
            for i, layout in enumerate(kb["layout"].split(","))]
    options = [opt.strip() for opt in kb["options"].split(",") if opt.strip()]
    groups = [opt for opt in options if opt.startswith("grp:")]
    text = SETTINGS.read_text() if SETTINGS.exists() else ""
    shortcut = next((key for line in text.splitlines() if (key := managed_key(line))), "")
    return dict(rows=rows, switchKey=shortcut or ",".join(groups),
                options=[opt for opt in options if not opt.startswith("grp:")])


def managed_key(line):
    match = re.match(r'^hl\.bind\("([^"]+)"', line)
    if match and line.rstrip() == BIND.format(match[1]).rstrip():
        return match[1]


def custom_key(shortcut):
    match = CUSTOM.fullmatch(shortcut)
    if not match or "+" not in shortcut or not 9 <= int(match[1]) <= 255:
        raise ValueError("invalid")
    return sum(MODS[m] for m in shortcut.split("+")[:-1]), int(match[1])


def parameters(rows, switch_key, options):
    if (not isinstance(rows, list) or not 1 <= len(rows) <= 4
            or not all(isinstance(row, str) for row in rows) or len(set(rows)) != len(rows)
            or not isinstance(switch_key, str)):
        raise ValueError("invalid")
    choices = catalog("en")
    if not set(rows) <= {entry["path"] for entry in choices["entries"]}:
        raise ValueError("invalid")
    shortcut = ""
    if switch_key.startswith("grp:"):
        groups = switch_key.split(",")
        if not set(groups) <= choices["names"].keys():
            raise ValueError("invalid")
        options = options + groups
    elif switch_key:
        custom_key(switch_key)
        shortcut = switch_key
    if any(not re.fullmatch(r"[a-zA-Z0-9_:+.-]+", opt) for opt in options):
        raise ValueError("invalid")
    return dict(layout=",".join(row.partition(":")[0] for row in rows),
                variant=",".join(row.partition(":")[2] for row in rows),
                options=",".join(options)), shortcut


def key_symbols(keymap):
    codes = {name: int(code) for name, code in re.findall(r"<(\w+)>\s*=\s*(\d+);", keymap)}
    symbols = {}
    for name, body in re.findall(r"key\s+<(\w+)>\s*\{(.*?)\};", keymap, re.S):
        if name in codes:
            symbols[codes[name]] = re.findall(r"(?:symbols\[\d+\]\s*=\s*|^\s*)\[\s*(\w+)", body)
    return symbols


def matching_bind(bind, mask, code, symbols):
    if bind.get("mouse") or bind.get("submap") or bind.get("description") in ("Keyboard: Switch layout", "Installer: Switch layout"):
        return False
    if bind["modmask"] != mask and not bind.get("ignore_mods"):
        return False
    names = symbols.get(code, [])
    if code == 66:
        names = [*names, "Caps_Lock"]
    return bind.get("keycode") == code or bind.get("key", "").lower() in [s.lower() for s in names]


def check(rows, switchKey, options=(), mock=False):
    params, shortcut = parameters(rows, switchKey, list(options))
    compiled = subprocess.check_output(["xkbcli", "compile-keymap", "--layout", params["layout"],
                                        "--variant", params["variant"], "--options", params["options"]],
                                       text=True, timeout=5)
    keys = [custom_key(shortcut)] if shortcut else NATIVE.get(switchKey, [])
    if not keys:
        return {}
    symbols = key_symbols(compiled)
    if shortcut and not symbols.get(keys[0][1]):
        raise ValueError("invalid")
    if not mock:
        for bind in json.loads(hypr("-j", "binds")):
            if any(matching_bind(bind, mask, code, symbols) for mask, code in keys):
                return dict(error="conflict", detail=bind.get("description", ""))
    return {}


def key_names():
    symbols = key_symbols(subprocess.check_output(["xkbcli", "compile-keymap", "--layout", "us", "--options", ""],
                                                   text=True, timeout=5))
    return {code: syms[0].upper() if len(syms[0]) == 1 else syms[0].replace("_", " ")
            for code, syms in symbols.items() if syms}


def read(language):
    result = catalog(language).copy()
    result["keys"] = key_names()
    result["current"] = state()
    result["login"] = any(helper.is_file() for helper in HELPERS)
    return result


def sync(current):
    helper = next((path for path in HELPERS if path.is_file()), None)
    if not helper:
        return {}
    try:
        if state() != current:
            return dict(error="stale")
        params, shortcut = parameters(current["rows"], current["switchKey"], current["options"])
        existing = LOGIN.read_text() if LOGIN.is_file() else ""
        expected = {**{"Xkb" + k.title(): v for k, v in params.items()}, "Shortcut": shortcut}
        if all(f'"{key}" "{value}"' in existing for key, value in expected.items()):
            return {}
        args = [current["rows"], params["options"], shortcut]
        subprocess.run(["pkexec", str(helper), json.dumps(args)], check=True)
        return {}
    except ERRORS:
        return dict(error="login")


def updated(text, params, shortcut):
    from hyprconfigurator import NEW_FILE_HEADER, generate_config_line
    lines = text.splitlines(keepends=True) if text is not None else NEW_FILE_HEADER
    result = []
    for line in lines:
        if re.fullmatch(r'hl\.config\(\{input=\{kb_(layout|variant|options)="[^"]*"\}\}\)\s*', line):
            continue
        if managed_key(line):
            continue
        result.append(line)
    if result and not result[-1].endswith("\n"):
        result.append("\n")
    for key, value in params.items():
        result.append(generate_config_line("input:kb_" + key, value))
    if shortcut:
        result.append(BIND.format(shortcut))
    return "".join(result)


def verify(params, shortcut, index=0):
    hypr("reload")
    for _ in range(25):
        time.sleep(0.1)
        if hypr("configerrors"):
            continue
        kb = active()
        if any(kb[k].rstrip(",") != v.rstrip(",") for k, v in params.items()):
            continue
        managed = [b for b in json.loads(hypr("-j", "binds")) if b.get("description") == "Keyboard: Switch layout"]
        if [(b["modmask"], b["keycode"], b["locked"]) for b in managed] != ([(*custom_key(shortcut), True)] if shortcut else []):
            continue
        hypr("switchxkblayout", "all", str(index))
        if active()["active_layout_index"] == index:
            return
    raise ValueError("reload")


def apply(previous, rows, switchKey):
    from hyprconfigurator import write_config
    options = previous["options"]
    result = check(rows, switchKey, options)
    if result:
        return result
    params, shortcut = parameters(rows, switchKey, options)
    kb = active()
    settings = SETTINGS.resolve()
    before = settings.read_text() if settings.exists() else None
    if previous != state(kb):
        return dict(error="stale")
    text = updated(before, params, shortcut)
    if SETTINGS.resolve() != settings or (settings.read_text() if settings.exists() else None) != before:
        return dict(error="stale")
    write_config(settings, [text])
    try:
        verify(params, shortcut)
    except ERRORS:
        try:
            if SETTINGS.resolve() != settings or not settings.exists() or settings.read_text() != text:
                return dict(error="stale")
            if before is None:
                settings.unlink()
            else:
                write_config(settings, [before])
            old = {k: kb[k] for k in params}
            bind = previous["switchKey"]
            verify(old, bind if CUSTOM.fullmatch(bind) else "", kb["active_layout_index"])
        except ERRORS:
            return dict(error="rollback")
        return dict(error="reload")
    current = dict(rows=rows, switchKey=switchKey, options=options)
    return dict(current=current, **sync(current))


if __name__ == "__main__":
    try:
        action = {"read": read, "catalog": catalog, "keys": key_names, "check": check, "apply": apply, "sync": sync}[sys.argv[1]]
        response = action(**json.loads(sys.argv[2]))
    except ValueError as exc:
        response = dict(error=str(exc) if str(exc) in ("device", "invalid") else "failed")
    except ERRORS:
        response = dict(error="failed")
    print(json.dumps(response))
