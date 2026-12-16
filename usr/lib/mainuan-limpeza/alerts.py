#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""MAINUAN LIMPEZA - avisos: notificação quando for altura de limpar (nunca limpa sozinho).

Desligados por omissão; enquanto estiverem desligados não há nenhum serviço. Ao ligar, cria
~/.config/mainuan-limpeza/alerts.json e um temporizador systemd do utilizador que corre
"mainuan-limpeza --check".

Licença: GPL-3+.
"""
import os
import json
import time
import shutil

import util

UNIT = "mainuan-limpeza-alerts"


def config_dir():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(util.user_home(), ".config")
    return os.path.join(base, util.APP_ID)


def settings_file():
    return os.path.join(config_dir(), "alerts.json")


def units_dir():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(util.user_home(), ".config")
    return os.path.join(base, "systemd", "user")


def defaults():
    return {"byTime": True, "timeValue": 2, "timeUnit": "weeks", "byWeight": True, "weightValue": 1,
            "weightUnit": "GB", "checkValue": 1, "checkUnit": "days", "enabledAtUnix": None}


def load():
    try:
        with open(settings_file(), encoding="utf-8") as f:
            d = json.load(f)
        base = defaults()
        base.update(d.get("settings", {}))
        return base, d.get("texts", {}), True
    except (OSError, ValueError, AttributeError):
        return defaults(), {}, False


def validate(s):
    if not s.get("byTime") and not s.get("byWeight"):
        return "Turn on at least one rule"
    if s.get("byTime"):
        v, u = s.get("timeValue"), s.get("timeUnit")
        if not isinstance(v, int) or (u == "days" and not 1 <= v <= 365) or (u == "weeks" and not 1 <= v <= 52) or \
                u not in ("days", "weeks"):
            return "The time rule needs 1 to 365 days or 1 to 52 weeks"
    if s.get("byWeight"):
        v, u = s.get("weightValue"), s.get("weightUnit")
        if not isinstance(v, int) or v < 1 or u not in ("MB", "GB") or (u == "MB" and v > 10 ** 7) or \
                (u == "GB" and v > 10 ** 5):
            return "The size rule needs a size in MB or GB"
    v, u = s.get("checkValue"), s.get("checkUnit")
    if not isinstance(v, int) or u not in ("hours", "days") or (u == "hours" and not 1 <= v <= 2160) or \
            (u == "days" and not 1 <= v <= 90):
        return "The check frequency needs 1 to 2160 hours or 1 to 90 days"
    return None


def _systemctl(*args):
    return util.run(["systemctl", "--user"] + list(args), timeout=60, env=os.environ.copy())


def enable(settings, texts):
    err = validate(settings)
    if err:
        raise ValueError(err)
    settings = dict(settings)
    old, _t, was = load()
    settings["enabledAtUnix"] = old.get("enabledAtUnix") if was and old.get("enabledAtUnix") else int(time.time())
    os.makedirs(config_dir(), exist_ok=True)
    with open(settings_file(), "w", encoding="utf-8") as f:
        json.dump({"settings": settings, "texts": texts}, f, ensure_ascii=False, indent=1)
    hours = settings["checkValue"] * (24 if settings["checkUnit"] == "days" else 1)
    exe = shutil.which(util.APP_ID) or "/usr/bin/" + util.APP_ID
    os.makedirs(units_dir(), exist_ok=True)
    with open(os.path.join(units_dir(), UNIT + ".service"), "w") as f:
        f.write("[Unit]\nDescription=MAINUAN LIMPEZA: check whether a cleanup is due (notifies only)\n"
                "ConditionPathExists=%s\n\n[Service]\nType=oneshot\nExecStart=%s --check\nNice=19\n"
                "IOSchedulingClass=idle\n" % (settings_file(), exe))
    with open(os.path.join(units_dir(), UNIT + ".timer"), "w") as f:
        f.write("[Unit]\nDescription=MAINUAN LIMPEZA: periodic check whether a cleanup is due\n\n[Timer]\n"
                "OnBootSec=15min\nOnUnitActiveSec=%dh\nRandomizedDelaySec=10min\n\n[Install]\n"
                "WantedBy=timers.target\n" % hours)
    _systemctl("daemon-reload")
    rc, so, se = _systemctl("enable", "--now", UNIT + ".timer")
    if rc != 0:
        raise RuntimeError((se or so).strip() or "systemctl: %d" % rc)
    _systemctl("restart", UNIT + ".timer")
    return settings


def disable():
    _systemctl("disable", "--now", UNIT + ".timer")
    for fn in (UNIT + ".service", UNIT + ".timer"):
        try:
            os.unlink(os.path.join(units_dir(), fn))
        except OSError:
            pass
    try:
        os.unlink(settings_file())
    except OSError:
        pass
    _systemctl("daemon-reload")


def service_active():
    rc, so, _se = _systemctl("is-active", UNIT + ".timer")
    return so.strip() == "active"


def notify(title, body):
    """Notificação do ambiente de trabalho (D-Bus; notify-send como alternativa)."""
    gdbus = shutil.which("gdbus")
    if gdbus:
        rc, so, se = util.run([gdbus, "call", "--session", "--dest", "org.freedesktop.Notifications",
                               "--object-path", "/org/freedesktop/Notifications", "--method",
                               "org.freedesktop.Notifications.Notify", util.APP_NAME, "0", util.APP_ID, title, body,
                               "[]", "{'desktop-entry': <'%s'>, 'urgency': <byte 1>}" % util.APP_ID, "15000"],
                              timeout=15, env=os.environ.copy())
        if rc == 0:
            return None
    ns = shutil.which("notify-send")
    if ns:
        rc, so, se = util.run([ns, "-a", util.APP_NAME, "-i", util.APP_ID, title, body], timeout=15,
                              env=os.environ.copy())
        if rc == 0:
            return None
        return (se or so).strip() or "notify-send: %d" % rc
    return "could not send the notification"


def check():
    """Corre a partir do temporizador: só lê e, se for altura, envia uma notificação."""
    s, texts, present = load()
    if not present:
        return 0
    import stats
    now = time.time()
    d = stats.load()
    last = stats.last_cleanup_unix(d) or s.get("enabledAtUnix") or now
    days = int((now - last) // 86400)
    title = texts.get("title") or util.APP_NAME
    if s.get("byTime"):
        need = s["timeValue"] * (7 if s["timeUnit"] == "weeks" else 1)
        if days >= need:
            notify(title, (texts.get("time") or "Days since the last cleanup: {days}.").replace("{days}", str(days)))
            return 0
    if s.get("byWeight"):
        import categories as C
        rows = C.scan_all()
        safe = sum(C.total(r, "safe") for r in rows.values())
        need = s["weightValue"] * (1024 ** 3 if s["weightUnit"] == "GB" else 1024 ** 2)
        if safe >= need:
            notify(title, (texts.get("weight") or "Ready to clean: {size}.").replace("{size}", util.fmt_size(safe)))
    return 0
