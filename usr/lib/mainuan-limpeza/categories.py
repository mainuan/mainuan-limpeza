#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""MAINUAN LIMPEZA - categorias de limpeza e linhas mostradas em cada página.

Cada linha: id, name/detail/extra (textos por chave ou literais), sizeBytes, risk
('safe', 'review' ou 'protected'), noteKey e, quando aplicável, count, packages e payload.

Licença: GPL-3+.
"""
import json
import time
import gettext
import threading
from concurrent.futures import ThreadPoolExecutor

import util
import scans
import hardware
import i18n
from i18n import t

GIB = 1024 ** 3
MIB = 1024 * 1024
JOURNAL_DAYS = [7, 14, 30, 90]
JOURNAL_SIZES = [100, 250, 500, 1024]
JOURNAL = {"mode": "time", "value": 7}

CATEGORIES = [
    dict(id="trash", icon="trash", labelKey="overview.trash.title", titleKey="overview.trash.title",
         descriptionKey="app.tabs.trash.description", admin=False, command="gio trash --empty",
         headers=["cols.item", "cols.contents", "cols.location"], conceptKey="categories.trash.concept",
         keepKey="categories.trash.keep"),
    dict(id="cache", icon="folder", labelKey="overview.cache.title", titleKey="overview.cache.title",
         descriptionKey="app.tabs.cache.description", admin=False, command="rm -rf ~/.cache/<directory>",
         headers=["cols.item", "cols.path"], conceptKey="categories.cache.concept", keepKey="categories.cache.keep"),
    dict(id="flatpak", icon="package", labelKey="app.tabs.flatpak.label", titleKey="overview.flatpak.title",
         descriptionKey="app.tabs.flatpak.description", admin=True, command="flatpak uninstall --unused -y",
         headers=["cols.item", "cols.reference"], conceptKey="categories.flatpak.concept",
         keepKey="categories.flatpak.keep"),
    dict(id="apps", icon="apps", labelKey="overview.apps.title", titleKey="overview.apps.title",
         descriptionKey="app.tabs.apps.description", admin=True,
         command="apt-get remove -y <package> | flatpak uninstall <app> | snap remove <name> | rm <file>.AppImage",
         headers=["cols.item", "cols.description", "cols.source"], conceptKey="categories.apps.concept",
         keepKey="categories.apps.keep"),
    dict(id="temp", icon="clock", labelKey="system.temp.title", titleKey="system.temp.title",
         descriptionKey="app.tabs.temp.description", admin=True, command="rm -rf -- <path>",
         headers=["cols.path", "cols.type", "cols.age"], conceptKey="categories.temp.concept",
         keepKey="categories.temp.keep"),
    dict(id="aptCache", icon="pkgdown", labelKey="system.aptCache.title", titleKey="system.aptCache.title",
         descriptionKey="app.tabs.aptCache.description", admin=True,
         command="rm -- /var/cache/apt/archives/<package>.deb", headers=["cols.item", "cols.path"],
         conceptKey="categories.aptCache.concept", keepKey="categories.aptCache.keep"),
    dict(id="orphans", icon="unlink", labelKey="orphans.title", titleKey="orphans.title",
         descriptionKey="orphans.description", admin=True, command="apt-get remove -y <package>",
         headers=["cols.item", "cols.description"], conceptKey="orphans.concept", keepKey="orphans.keep"),
    dict(id="residual", icon="filex", labelKey="residual.title", titleKey="residual.title",
         descriptionKey="residual.description", admin=True, command="apt-get purge -y <package>",
         headers=["cols.item", "cols.description"], conceptKey="residual.concept", keepKey="residual.keep"),
    dict(id="leftovers", icon="ghost", labelKey="leftovers.title", titleKey="leftovers.title",
         descriptionKey="leftovers.description", admin=False, command="gio trash -- <folder>",
         headers=["cols.path", "leftovers.colReason"], conceptKey="leftovers.concept", keepKey="leftovers.keep"),
    dict(id="logs", icon="doc", labelKey="system.logs.title", titleKey="system.logs.title",
         descriptionKey="app.tabs.logs.description", admin=True, command="journalctl --vacuum-time=7d",
         headers=["cols.item", "cols.retention"], conceptKey="categories.logs.concept",
         keepKey="categories.logs.keep"),
    dict(id="kernels", icon="layers", labelKey="kernels.title", titleKey="kernels.title",
         descriptionKey="kernels.description", admin=True,
         command="apt-get purge -y -- linux-image-<version> linux-headers-<version>",
         headers=["kernels.colVersion", "kernels.colPackages", "cols.state"], conceptKey="kernels.concept",
         keepKey="kernels.keep"),
    dict(id="snapshots", icon="camera", labelKey="snapshots.title", titleKey="snapshots.title",
         descriptionKey="snapshots.description", admin=True,
         command="timeshift --delete --snapshot <name> | snapper -c <config> delete <number>",
         headers=["cols.item", "cols.description", "snapshots.colSource"], conceptKey="snapshots.concept",
         keepKey="snapshots.keep"),
    dict(id="drivers", icon="plug", labelKey="drivers.title", titleKey="drivers.title",
         descriptionKey="drivers.description", admin=True, command="apt-get purge -y -- <package>",
         headers=["cols.item", "cols.description", "drivers.colVendor"], conceptKey="drivers.concept",
         keepKey="drivers.keep"),
    dict(id="firmware", icon="chip", labelKey="firmware.title", titleKey="firmware.title",
         descriptionKey="firmware.description", admin=True, command="rm -rf /lib/firmware/<family>",
         headers=["cols.item", "firmware.colPackage", "firmware.colRemoval"], conceptKey="firmware.concept",
         keepKey="firmware.keep"),
    dict(id="languages", icon="globe", labelKey="languages.title", titleKey="languages.title",
         descriptionKey="languages.description", admin=True, command="rm -rf /usr/share/{locale,help,man}/<language>",
         headers=["languages.colLanguage", "languages.colCodes", "languages.colContent"],
         conceptKey="languages.concept", keepKey="languages.keep"),
    dict(id="docs", icon="book", labelKey="docs.title", titleKey="docs.title", descriptionKey="docs.description",
         admin=True, command="rm -rf /usr/share/doc/<package>/*", headers=["cols.item", "cols.path", "docs.colKeeps"],
         conceptKey="docs.concept", keepKey="docs.keep"),
]
BY_ID = {c["id"]: c for c in CATEGORIES}
IDS = [c["id"] for c in CATEGORIES]


def cat(cid):
    return BY_ID[cid]


def command_for(cid):
    if cid == "logs":
        return ("journalctl --vacuum-time=%dd" % JOURNAL["value"] if JOURNAL["mode"] == "time"
                else "journalctl --vacuum-size=%dM" % JOURNAL["value"])
    return BY_ID[cid]["command"]


# ======================================================================= nomes de idiomas
_ISO = None


def _iso_names():
    global _ISO
    if _ISO is None:
        _ISO = {}
        for fn, key in (("iso_639-3.json", "639-3"), ("iso_639-2.json", "639-2")):
            try:
                with open("/usr/share/iso-codes/json/" + fn, encoding="utf-8") as f:
                    for e in json.load(f).get(key, []):
                        for k in ("alpha_2", "alpha_3"):
                            if e.get(k):
                                _ISO.setdefault(e[k], (e["name"], fn.split(".")[0]))
            except (OSError, ValueError):
                pass
    return _ISO


def language_name(code):
    info = _iso_names().get(code)
    if not info:
        return code
    name, domain = info
    lang = {"pt-PT": ["pt_PT", "pt"], "pt-BR": ["pt_BR", "pt"], "es": ["es"], "fr": ["fr"], "en": []}[i18n.get_lang()]
    if lang:
        for dom in (domain, "iso_639-3", "iso_639"):
            try:
                tr = gettext.translation(dom, "/usr/share/locale", languages=lang)
                v = tr.gettext(name)
                if v != name:
                    name = v
                    break
            except OSError:
                continue
    return name[:1].upper() + name[1:]


# ======================================================================= textos das linhas
def resolve(spec):
    if not spec:
        return ""
    if "key" in spec:
        return t(spec["key"], **(spec.get("values") or {}))
    if "keys" in spec:
        return " + ".join(t(k) for k in spec["keys"])
    if "language" in spec:
        return language_name(spec["language"])
    return spec.get("text", "")


def total(rows, risk=None):
    return sum(r["sizeBytes"] for r in rows if (risk is None or r["risk"] == risk) and r["sizeBytes"] > 0)


def count_items(rows):
    return sum(r.get("count", 1) for r in rows)


def health_score(safe_bytes):
    import math
    return int(round(100 * math.exp(-safe_bytes / GIB / 5)))


# ======================================================================= construtores
class Ctx:
    def __init__(self):
        self._lock = threading.Lock()
        self._opened = None
        self._hw = None

    def opened(self):
        with self._lock:
            if self._opened is None:
                self._opened = scans.open_paths()
            return self._opened

    def hw(self):
        with self._lock:
            if self._hw is None:
                self._hw = hardware.scan_hardware()
            return self._hw


SHADER_RE = __import__("re").compile(r"shader|nvidia|dxvk|vkd3d|mesa|fontconfig", __import__("re").I)


def b_trash(ctx):
    r = scans.scan_trash()
    if not r["itemCount"]:
        return []
    return [dict(id="trash", name={"key": "overview.trash.title"},
                 detail={"key": "overview.trash.description", "values": {"count": r["itemCount"]}},
                 extra={"text": "~/.local/share/Trash"}, sizeBytes=r["sizeBytes"], risk="safe", count=r["itemCount"])]


def b_cache(ctx):
    rows = []
    for e in scans.scan_user_cache(ctx.opened()):
        slow = bool(SHADER_RE.search(e["name"]))
        pr = e["protectedReason"]
        note = {"open": "notes.cacheOpen", "lock": "notes.cacheLock"}.get(pr, "notes.cacheSocket") if pr else (
            "notes.slowRebuild" if slow else None)
        rows.append(dict(id=e["path"], name={"text": e["name"]}, detail={"text": "~/.cache/" + e["name"]},
                         sizeBytes=e["sizeBytes"], risk="protected" if pr else ("review" if slow else "safe"),
                         noteKey=note))
    return rows


def b_flatpak(ctx):
    return [dict(id=e["reference"], name={"text": e["name"]}, detail={"text": e["reference"]}, sizeBytes=e["sizeBytes"],
                 risk="safe", payload={"installation": "user" if e["user"] else "system"})
            for e in scans.scan_flatpak_unused()]


def b_apps(ctx):
    rows = []
    for o in scans.scan_installed_apps():
        rows.append(dict(id="apt:" + o["name"], name={"text": o["name"]}, detail={"text": o["summary"]},
                         extra={"text": "APT"}, sizeBytes=o["sizeBytes"], risk="review", noteKey="notes.manualApp",
                         packages=[o["name"]], payload={"kind": "apt", "name": o["name"], "base": o["base"]}))
    for o in scans.scan_flatpak_apps():
        rows.append(dict(id="flatpak:" + o["reference"], name={"text": o["name"] or o["reference"]},
                         detail={"text": o["reference"]}, extra={"text": "Flatpak"}, sizeBytes=o["sizeBytes"],
                         risk="review", noteKey="notes.flatpakApp",
                         payload={"kind": "flatpak", "reference": o["reference"], "origin": o["origin"],
                                  "installation": "user" if o["user"] else "system"}))
    for o in scans.scan_snap_apps():
        rows.append(dict(id="snap:" + o["name"], name={"text": o["name"]},
                         detail={"text": o["version"] + (" · classic" if o["classic"] else "")},
                         extra={"text": "Snap"}, sizeBytes=o["sizeBytes"], risk="review", noteKey="notes.snapApp",
                         payload={"kind": "snap", "name": o["name"], "classic": o["classic"]}))
    for o in scans.scan_appimages():
        rows.append(dict(id="appimage:" + o["file"], name={"text": o["name"]},
                         detail={"text": ("%s · %s" % (o["version"], o["file"])) if o["version"] else o["file"]},
                         extra={"text": "AppImage"}, sizeBytes=o["sizeBytes"], risk="review",
                         noteKey="notes.appImageApp",
                         payload={"kind": "appimage", "file": o["file"], "name": o["name"], "version": o["version"],
                                  "url": o["updateUrl"]}))
    rows.sort(key=lambda r: -r["sizeBytes"])
    return rows


def b_temp(ctx):
    return [dict(id=e["path"], name={"text": e["path"]}, detail={"key": "rows.folder" if e["isDir"] else "rows.file"},
                 extra={"key": "rows.recent" if e["recent"] else "rows.olderThanDay"}, sizeBytes=e["sizeBytes"],
                 risk="review" if e["recent"] else "safe", noteKey="notes.recentTemp" if e["recent"] else None)
            for e in scans.scan_temp_files()]


def b_apt(ctx):
    return [dict(id=e["name"], name={"text": e["name"]}, detail={"text": "/var/cache/apt/archives"},
                 sizeBytes=e["sizeBytes"], risk="safe") for e in scans.scan_apt_debs()]


def b_orphans(ctx):
    return [dict(id=e["name"], name={"text": e["name"]}, detail={"text": e["summary"]}, sizeBytes=e["sizeBytes"],
                 risk="review", noteKey="orphans.note", packages=[e["name"]]) for e in scans.scan_orphan_packages()]


def b_residual(ctx):
    return [dict(id=e["name"], name={"text": e["name"]},
                 detail={"text": ("%s · %s" % (e["version"], e["summary"])) if e["summary"] else e["version"]},
                 sizeBytes=e["sizeBytes"], risk="protected" if e["systemCritical"] else "review",
                 noteKey="residual.noteSystem" if e["systemCritical"] else "residual.note")
            for e in scans.scan_residual_configs()]


def b_leftovers(ctx):
    rows = []
    for e in scans.scan_leftovers(ctx.opened()):
        if e["reason"] == "package":
            detail = ({"key": "leftovers.reason.packageOn", "values": {"package": e["package"], "date": e["removedOn"]}}
                      if e["removedOn"] else {"key": "leftovers.reason.package", "values": {"package": e["package"]}})
        else:
            detail = {"key": "leftovers.reason." + e["reason"]}
        pr = e["protectedReason"]
        rows.append(dict(id=e["path"], name={"text": e["display"]}, detail=detail, sizeBytes=e["sizeBytes"],
                         risk="protected" if pr else "review",
                         noteKey=("leftovers.notes." + pr) if pr else ("leftovers.notes." + e["reason"])))
    return rows


def journal_estimate(j, ret=None):
    ret = ret or JOURNAL
    if not j["files"]:
        return None
    arch = [f for f in j["files"] if f["archived"]]
    if ret["mode"] == "size":
        s = sum(f["sizeBytes"] for f in arch)
        return min(s, max(0, j["sizeBytes"] - ret["value"] * MIB))
    limit = time.time() - ret["value"] * 86400
    return sum(f["sizeBytes"] for f in arch if f["modifiedUnix"] < limit)


def b_logs(ctx):
    j = scans.scan_journald()
    if j["sizeBytes"] == 0:
        return []
    est = journal_estimate(j)
    if est == 0:
        return []
    known = est is not None
    detail = ({"key": "rows.keepsDays", "values": {"days": JOURNAL["value"]}} if JOURNAL["mode"] == "time"
              else {"key": "journal.keepsSize", "values": {"size": util.fmt_size(JOURNAL["value"] * MIB)}})
    return [dict(id="logs", name={"text": "journald · /var/log/journal"}, detail=detail,
                 sizeBytes=est if known else j["sizeBytes"], risk="safe" if known else "review",
                 noteKey="journal.estimateNote" if known else "journal.unknownNote", count=0)]


def _kparts(pkgs):
    out = []
    if any(p.startswith("linux-image-") for p in pkgs):
        out.append("image")
    if any(p.startswith("linux-headers-") for p in pkgs):
        out.append("headers")
    if any(p.startswith("linux-source-") for p in pkgs):
        out.append("source")
    if any(p.startswith("linux-modules-") for p in pkgs):
        out.append("modules")
    return " + ".join(out)


def b_kernels(ctx):
    k = scans.scan_kernels()
    rows = []
    for n in k["kernels"]:
        if not n["packages"]:
            continue
        prot = n["running"] or n["reserve"]
        rows.append(dict(id=n["version"], name={"text": n["version"]}, detail={"text": _kparts(n["packages"])},
                         extra={"key": "kernels.running" if n["running"] else "kernels.reserve" if n["reserve"]
                                else "kernels.old"}, sizeBytes=n["sizeBytes"],
                         risk="protected" if prot else "review",
                         noteKey="kernels.noteRunning" if n["running"] else "kernels.noteReserve" if n["reserve"]
                         else "kernels.noteOld", count=len(n["packages"]), packages=n["packages"],
                         payload={"kind": "kernel"}))
    for d in k["orphanDirs"]:
        rows.append(dict(id=d["path"], name={"text": d["path"]}, detail={"key": "kernels.orphanDir"},
                         extra={"key": "kernels.leftover"}, sizeBytes=d["sizeBytes"], risk="review",
                         noteKey="kernels.noteOrphanDir", payload={"kind": "dir"}))
    for d in k["orphanKbuild"]:
        rows.append(dict(id=d["name"], name={"text": d["name"]}, detail={"key": "kernels.orphanKbuild"},
                         extra={"key": "kernels.leftover"}, sizeBytes=d["sizeBytes"], risk="review",
                         noteKey="kernels.noteOrphanKbuild", packages=[d["name"]], payload={"kind": "kbuild"}))
    return rows


def b_drivers(ctx):
    d = hardware.scan_drivers(ctx.hw())
    rows = [dict(id=p["name"], name={"text": p["name"]}, detail={"text": p["description"]},
                 extra={"text": p["vendor"]}, sizeBytes=p["sizeBytes"], risk="review", noteKey="drivers.noteAbsent",
                 packages=[p["name"]], payload={"kind": "driver"}) for p in d["packages"]]
    if not d["detectionOk"]:
        rows.append(dict(id="detection", name={"key": "detection.driversRow"},
                         detail={"text": "pciutils, usbutils, kmod"}, sizeBytes=0, risk="protected",
                         noteKey="detection.driversNote"))
    for m in d["dkms"]:
        rows.append(dict(id="%s/%s" % (m["module"], m["version"]), name={"text": "%s %s" % (m["module"], m["version"])},
                         detail={"key": "drivers.dkmsFor", "values": {"kernels": ", ".join(m["kernels"])}},
                         extra={"text": "DKMS"}, sizeBytes=m["sizeBytes"], risk="review", noteKey="drivers.noteDkms",
                         payload={"kind": "dkms", "module": m["module"], "version": m["version"]}))
    return rows


def b_firmware(ctx):
    rows = []
    for e in hardware.scan_firmware(ctx.hw()):
        by = e["protectedBy"]
        rows.append(dict(id=e["family"], name={"text": e["family"]},
                         detail={"text": e["owner"]} if e["owner"] else {"key": "firmware.noOwner"},
                         extra={"key": "firmware.temporary" if e["temporary"] else "firmware.permanent"},
                         sizeBytes=e["sizeBytes"], risk="protected" if by else "review",
                         noteKey={"detection": "detection.firmwareNote", "hardware": "firmware.noteHardware",
                                  "driver": "firmware.noteDriver"}.get(by, "firmware.noteUnused"),
                         payload={"kind": "firmware"}))
    return rows


def b_languages(ctx):
    rows = []
    for e in scans.scan_languages():
        prot = e["protectedBy"] is not None
        rows.append(dict(id=e["base"], name={"language": e["base"]},
                         detail={"text": ", ".join(e["keepCodes"] if prot else e["removeCodes"])},
                         extra={"keys": ["languages.place." + p for p in e["places"]]}, sizeBytes=e["sizeBytes"],
                         risk="protected" if prot else "review",
                         noteKey="languages.noteActive" if e["protectedBy"] == "active" else
                         "languages.noteEnglish" if e["protectedBy"] == "english" else
                         "languages.noteKeeps" if e["keepCodes"] else "languages.noteUnused",
                         payload={"kind": "language", "keep": e["keepCodes"]}))
    return rows


def b_docs(ctx):
    rows = []
    for e in scans.scan_docs():
        is_pkg = e["id"].startswith("pkg:")
        rows.append(dict(id=e["id"], name={"text": e["id"][4:]} if is_pkg else {"key": "docs.item." + e["id"]},
                         detail={"text": e["path"]},
                         extra={"key": "docs.keepsCopyright"} if is_pkg else (
                             {"key": "docs.keepsIndex"} if e["keeps"] else {"text": "—"}),
                         sizeBytes=e["sizeBytes"], risk="review", noteKey="docs.noteBack", payload={"kind": "docs"}))
    return rows


# --------------------------------------------------------------------- snapshots (lidos como root)
SNAP_STATE = {"loaded": False, "loading": False, "failed": False, "listedAt": None, "rows": [], "targets": []}


def snapshot_rows(snaps):
    rows = []
    for e in snaps:
        same = sorted((s["id"] for s in snaps if s["tool"] == e["tool"] and s["config"] == e["config"]),
                      key=lambda x: int(x) if e["tool"] == "snapper" and x.isdigit() else x)
        newest = same[-1] == e["id"]
        desc = " ".join(x for x in [e["kind"] if e["tool"] == "snapper" else "",
                                    "[%s]" % e["tags"] if e.get("tags") else "", e.get("description") or ""] if x)
        src = ({"key": "snapshots.source.snapper", "values": {"config": e["config"]}} if e["tool"] == "snapper" else
               {"key": "snapshots.source.timeshiftBtrfs" if e["kind"] == "btrfs" else "snapshots.source.timeshiftRsync"})
        rows.append(dict(id="%s:%s:%s" % (e["tool"], e["config"], e["id"]), name={"text": e["date"]},
                         detail={"text": desc}, extra=src, sizeBytes=e.get("sizeBytes", -1),
                         risk="protected" if newest else "review",
                         noteKey="snapshots.noteNewest" if newest else "snapshots.noteReview",
                         payload={"tool": e["tool"], "config": e["config"], "id": e["id"]}))
    rows.sort(key=lambda r: r["name"]["text"], reverse=True)
    return rows


def b_snapshots(ctx):
    return list(SNAP_STATE["rows"])


BUILDERS = {"trash": b_trash, "cache": b_cache, "flatpak": b_flatpak, "apps": b_apps, "temp": b_temp,
            "aptCache": b_apt, "orphans": b_orphans, "residual": b_residual, "leftovers": b_leftovers,
            "logs": b_logs, "kernels": b_kernels, "snapshots": b_snapshots, "drivers": b_drivers,
            "firmware": b_firmware, "languages": b_languages, "docs": b_docs}


def scan_one(cid, ctx=None):
    try:
        return BUILDERS[cid](ctx or Ctx())
    except Exception as e:  # noqa: BLE001
        import sys
        sys.stderr.write("mainuan-limpeza: scan failed for %s: %s\n" % (cid, e))
        return []


def scan_all(progress=None):
    ctx = Ctx()
    res = {c: [] for c in IDS}
    order = ["trash", "cache", "temp", "aptCache", "logs", "flatpak", "residual", "orphans", "kernels", "languages",
             "docs", "apps", "leftovers", "drivers", "firmware", "snapshots"]
    done = [0]
    lock = threading.Lock()

    def job(cid):
        rows = scan_one(cid, ctx)
        with lock:
            done[0] += 1
            if progress:
                progress(done[0] / float(len(order)))
        return cid, rows

    with ThreadPoolExecutor(max_workers=6) as ex:
        for cid, rows in ex.map(job, order):
            res[cid] = rows
    return res
