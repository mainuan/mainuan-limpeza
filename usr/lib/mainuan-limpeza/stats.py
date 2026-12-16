#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""MAINUAN LIMPEZA - histórico e estatísticas (~/.local/share/mainuan-limpeza/stats.json).

Partilhado pela versão básica e pela avançada: o que uma limpa aparece no resumo da outra.

Licença: GPL-3+.
"""
import os
import csv
import json
import time
import datetime

import util

SCHEMA = 2
MAX_ACTIVITY = 2000


def path():
    base = os.environ.get("XDG_DATA_HOME") or os.path.join(util.user_home(), ".local/share")
    return os.path.join(base, util.APP_ID, "stats.json")


def _empty():
    return {"schemaVersion": SCHEMA, "totalBytesRecovered": 0, "totalItemsCleaned": 0, "lastScanUnix": None,
            "activity": []}


def load():
    try:
        with open(path(), encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict):
            return _empty()
        base = _empty()
        base.update({k: d.get(k, base[k]) for k in base})
        if not isinstance(base["activity"], list):
            base["activity"] = []
        return base
    except (OSError, ValueError):
        return _empty()


def save(d):
    p = path()
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, p)
    except OSError:
        pass


def record_scan():
    d = load()
    d["lastScanUnix"] = int(time.time())
    save(d)
    return d


def record_cleanup(label, bytes_, items, kind, duration_ms, ok, command, details):
    d = load()
    entry = {"atUnix": int(time.time()), "label": label, "bytes": int(bytes_ if ok else 0), "items": int(items),
             "kind": kind, "durationMs": int(duration_ms), "ok": bool(ok), "command": command,
             "details": [str(x) for x in (details or [])][:500]}
    d["activity"].insert(0, entry)
    del d["activity"][MAX_ACTIVITY:]
    if ok:
        d["totalBytesRecovered"] = int(d.get("totalBytesRecovered") or 0) + entry["bytes"]
        d["totalItemsCleaned"] = int(d.get("totalItemsCleaned") or 0) + entry["items"]
    save(d)
    return d


def last_cleanup_unix(d=None):
    d = d or load()
    for a in d["activity"]:
        if a.get("ok"):
            return a.get("atUnix")
    return None


def week_bars(activity, now=None):
    """Bytes libertados por dia nos últimos 7 dias (do mais antigo para hoje)."""
    now = now or time.time()
    today = datetime.date.fromtimestamp(now)
    days = [today - datetime.timedelta(days=i) for i in range(6, -1, -1)]
    totals = {d: 0 for d in days}
    for a in activity:
        if not a.get("ok"):
            continue
        d = datetime.date.fromtimestamp(a.get("atUnix", 0))
        if d in totals:
            totals[d] += int(a.get("bytes") or 0)
    return [(d, totals[d]) for d in days]


def export_csv(file_path, activity, header, label_fn, kind_fn, result_fn):
    with open(file_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        for a in activity:
            dt = datetime.datetime.fromtimestamp(a.get("atUnix", 0))
            w.writerow([dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M:%S"), kind_fn(a.get("kind")),
                        label_fn(a.get("label")), result_fn(a.get("ok")), a.get("items", 0), a.get("bytes", 0),
                        a.get("durationMs", 0), a.get("command", "")])
