#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""MAINUAN LIMPEZA - execução das limpezas.

O que pertence ao utilizador (lixo, ~/.cache, restos de programas, Flatpak do utilizador,
AppImages) é feito aqui, sem palavra-passe. O resto vai numa única chamada ao helper de
administrador (pkexec), com operações por nome que o helper volta a validar como root.

Licença: GPL-3+.
"""
import os
import re
import json
import time
import shutil
import tempfile
import subprocess

import util
import scans
import stats
import categories as C


class AuthCancelled(Exception):
    pass


# ======================================================================= helper de administrador
def run_privileged(ops, on_line=None):
    """Executa as operações como root. Devolve (lista_de_bool, texto_de_saída, cancelado)."""
    results = [False] * len(ops)
    if not ops:
        return results, "", False
    rundir = os.environ.get("XDG_RUNTIME_DIR")
    if not rundir or not os.path.isdir(rundir):
        rundir = "/tmp"
    fd, path = tempfile.mkstemp(prefix="mainuan-limpeza-ops-", suffix=".json", dir=rundir)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"ops": ops}, f)
    except OSError as e:
        return results, "Could not prepare the operations file: %s" % e, False
    pk = util.which("pkexec") or "pkexec"
    lines = []
    try:
        p = subprocess.Popen([pk, util.HELPER, "--run-ops", path], stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, errors="replace")
        for line in p.stdout:
            line = line.rstrip("\n")
            lines.append(line)
            m = re.match(r"^@@op (\d+) (ok|fail)$", line.strip())
            if m and int(m.group(1)) < len(results):
                results[int(m.group(1))] = m.group(2) == "ok"
            if on_line:
                on_line(line)
        rc = p.wait()
    except OSError as e:
        lines.append(str(e))
        rc = 1
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
    cancelled = rc in (126, 127) and not any(l.startswith("@@") for l in lines)
    return results, "\n".join(lines), cancelled


# ======================================================================= ações do utilizador
def empty_trash():
    t = scans.trash_dir()
    if util.which("gio"):
        util.run(["gio", "trash", "--empty"], timeout=600, env=os.environ.copy())
        try:
            if not os.listdir(os.path.join(t, "files")):
                return True
        except OSError:
            return True
    ok = True
    for sub in ("files", "info", "expunged"):
        d = os.path.join(t, sub)
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for n in names:
            ok = _rm(os.path.join(d, n)) and ok
    return ok


def _rm(p):
    try:
        if os.path.isdir(p) and not os.path.islink(p):
            shutil.rmtree(p)
        else:
            os.unlink(p)
        return True
    except FileNotFoundError:
        return True
    except OSError:
        return False


def delete_cache_entries(paths):
    root = os.path.realpath(scans.cache_home())
    opened = scans.open_paths()
    ok = True
    for p in paths:
        real = util.real_parent_join(p)
        if os.path.dirname(real) != root:
            ok = False
            continue
        if os.path.basename(real).lower() in scans.LIVE_CACHE or scans._in_use(real, opened):
            ok = False
            continue
        if os.path.isdir(real) and not os.path.islink(real) and scans._has_socket_or_lock(real) == "socket":
            ok = False
            continue
        ok = _rm(real) and ok
    return ok


def trash_leftovers(paths):
    if not util.which("gio"):
        return False
    home = os.path.realpath(util.user_home())
    allowed = [os.path.realpath(x) for x in (scans.config_home(), scans.data_home(), scans.state_home(),
                                             os.path.join(home, ".var/app"), os.path.join(home, "snap"), home)]
    opened = scans.open_paths()
    ok = True
    for p in paths:
        real = util.real_parent_join(p)
        if os.path.dirname(real) not in allowed or scans._in_use(real, opened):
            ok = False
            continue
        rc, _so, _se = util.run(["gio", "trash", "--", real], timeout=300, env=os.environ.copy())
        ok = ok and rc == 0
    return ok


def flatpak_uninstall_user(refs):
    refs = [r for r in refs if re.match(r"^[A-Za-z0-9_.\-/]+$", r)]
    if not refs:
        return True
    rc, _so, _se = util.run(["flatpak", "uninstall", "--user", "-y", "--noninteractive"] + refs, timeout=1800,
                            env=os.environ.copy())
    return rc == 0


def remove_appimages(files):
    dirs = [os.path.realpath(d) for d in scans.appimage_dirs()]
    apps = os.path.join(scans.data_home(), "applications")
    icons = os.path.realpath(os.path.join(scans.data_home(), "icons"))
    ok = True
    for f in files:
        real = util.real_parent_join(f)
        if os.path.dirname(real) not in dirs or not real.lower().endswith(".appimage"):
            ok = False
            continue
        target = os.path.realpath(f)
        try:
            for fn in os.listdir(apps):
                if not fn.endswith(".desktop"):
                    continue
                dp = os.path.join(apps, fn)
                txt = util.read(dp)
                if f in txt or target in txt:
                    m = re.search(r"^Icon=(.+)$", txt, re.M)
                    if m:
                        ic = m.group(1).strip()
                        cands = [ic] if os.path.isabs(ic) else []
                        for root, _d, names in os.walk(icons):
                            for n in names:
                                if os.path.splitext(n)[0] == ic:
                                    cands.append(os.path.join(root, n))
                        for c in cands:
                            if os.path.realpath(c).startswith(icons + "/"):
                                _rm(c)
                    _rm(dp)
        except OSError:
            pass
        ok = _rm(f) and ok
    return ok


# ======================================================================= operações por categoria
def build_ops(cid, rows, journal):
    def kind(*k):
        return [r for r in rows if (r.get("payload") or {}).get("kind") in k]

    ops = []
    if cid == "flatpak":
        refs = [r["id"] for r in rows if (r.get("payload") or {}).get("installation") != "user"]
        return [{"op": "flatpak-unused", "refs": refs}] if refs else []
    if cid == "apps":
        apt = [r["payload"]["name"] for r in kind("apt")]
        fl = [r["payload"]["reference"] for r in kind("flatpak") if r["payload"].get("installation") != "user"]
        sn = [r["payload"]["name"] for r in kind("snap")]
        if apt:
            ops.append({"op": "apt-remove", "names": apt})
        if fl:
            ops.append({"op": "flatpak-unused", "refs": fl})
        if sn:
            ops.append({"op": "snap-apps", "names": sn})
        return ops
    if cid == "orphans":
        return [{"op": "orphan-packages", "names": [r["id"] for r in rows]}]
    if cid == "residual":
        return [{"op": "purge-residual", "names": [r["id"] for r in rows]}]
    if cid == "temp":
        return [{"op": "delete-temp", "paths": [r["id"] for r in rows]}]
    if cid == "aptCache":
        return [{"op": "apt-cache-debs", "names": [r["id"] for r in rows]}]
    if cid == "logs":
        return [{"op": "journal-vacuum", "mode": journal["mode"], "value": journal["value"]}]
    if cid == "kernels":
        pk = [p for r in kind("kernel", "kbuild") for p in (r.get("packages") or [])]
        dirs = [r["id"] for r in kind("dir")]
        if pk:
            ops.append({"op": "kernel-purge", "packages": pk})
        if dirs:
            ops.append({"op": "orphan-dirs", "paths": dirs})
        return ops
    if cid == "drivers":
        pk = [p for r in kind("driver") for p in (r.get("packages") or [])]
        dk = [{"module": r["payload"]["module"], "version": r["payload"]["version"]} for r in kind("dkms")]
        if pk:
            ops.append({"op": "driver-purge", "packages": pk})
        if dk:
            ops.append({"op": "dkms-remove", "items": dk})
        return ops
    if cid == "firmware":
        return [{"op": "firmware-remove", "families": [r["id"] for r in rows]}]
    if cid == "languages":
        keep = sorted(set(c for r in rows for c in (r.get("payload") or {}).get("keep", [])) |
                      scans.active_language_codes())
        return [{"op": "language-remove", "codes": [r["id"] for r in rows], "keep": keep}]
    if cid == "docs":
        return [{"op": "docs-remove", "ids": [r["id"] for r in rows]}]
    if cid == "snapshots":
        return [{"op": "snapshot-delete", "items": [{"tool": r["payload"]["tool"], "config": r["payload"]["config"],
                                                     "id": r["payload"]["id"]} for r in rows]}]
    raise ValueError("Category %s does not run privileged operations" % cid)


def _journal_size():
    try:
        return scans.scan_journald()["sizeBytes"]
    except Exception:  # noqa: BLE001
        return 0


def clean(groups, kind="manual", on_line=None):
    """groups: [(id_categoria, linhas)]. Devolve [{id, ok, freedBytes}] e regista o histórico."""
    t0 = time.time()
    res = {}
    groups = [(cid, rows) for cid, rows in groups if rows]
    for cid, rows in groups:
        if C.cat(cid)["admin"]:
            continue
        if cid == "trash":
            ok = empty_trash()
        elif cid == "leftovers":
            ok = trash_leftovers([r["id"] for r in rows])
        else:
            ok = delete_cache_entries([r["id"] for r in rows])
        res[cid] = {"ok": ok, "freedBytes": 0 if cid == "leftovers" else C.total(rows)}
    flat_ok = True
    apps_ok = True
    for cid, rows in groups:
        if cid == "flatpak":
            refs = [r["id"] for r in rows if (r.get("payload") or {}).get("installation") == "user"]
            flat_ok = flatpak_uninstall_user(refs)
        if cid == "apps":
            refs = [r["payload"]["reference"] for r in rows
                    if (r.get("payload") or {}).get("kind") == "flatpak" and r["payload"].get("installation") == "user"]
            files = [r["payload"]["file"] for r in rows if (r.get("payload") or {}).get("kind") == "appimage"]
            apps_ok = flatpak_uninstall_user(refs) and (remove_appimages(files) if files else True)
    admin = [(cid, rows) for cid, rows in groups if C.cat(cid)["admin"]]
    cancelled = False
    if admin:
        journal = dict(C.JOURNAL)
        has_logs = any(cid == "logs" for cid, _r in admin)
        before = _journal_size() if has_logs else 0
        plan = [(cid, rows, build_ops(cid, rows, journal)) for cid, rows in admin]
        all_ops = [o for _c, _r, ops in plan for o in ops]
        results, _out, cancelled = run_privileged(all_ops, on_line) if all_ops else ([], "", False)
        after = _journal_size() if has_logs else 0
        i = 0
        for cid, rows, ops in plan:
            ok = all(results[i:i + len(ops)])
            if not ops and cid not in ("flatpak", "apps"):
                ok = False
            if cid == "flatpak":
                ok = ok and flat_ok
            if cid == "apps":
                ok = ok and apps_ok
            i += len(ops)
            res[cid] = {"ok": ok, "freedBytes": max(0, before - after) if cid == "logs" else C.total(rows)}
    dur = int((time.time() - t0) * 1000)
    out = []
    for cid, rows in groups:
        r = res[cid]
        if not (r["ok"] and cid == "logs" and r["freedBytes"] == 0):
            stats.record_cleanup(C.cat(cid)["titleKey"], r["freedBytes"], C.count_items(rows), kind, dur, r["ok"],
                                 C.command_for(cid), [C.resolve(x["name"]) for x in rows])
        out.append({"id": cid, "ok": r["ok"], "freedBytes": r["freedBytes"]})
    return out, cancelled


# ======================================================================= snapshots e disco
def snapshot_list():
    results, outp, cancelled = run_privileged([{"op": "snapshot-list"}])
    snaps, targets = [], []
    for line in outp.splitlines():
        s = line.strip()
        if s.startswith("@@snapshot "):
            try:
                snaps.append(json.loads(s[11:]))
            except ValueError:
                pass
        elif s == "@@tool timeshift":
            targets.append({"tool": "timeshift", "config": ""})
        elif s.startswith("@@tool snapper "):
            targets.append({"tool": "snapper", "config": s[15:]})
    return bool(results and results[0]), snaps, targets, cancelled


def snapshot_create(tool, config, comment):
    results, _o, cancelled = run_privileged([{"op": "snapshot-create", "tool": tool, "config": config,
                                              "comment": comment}])
    return bool(results and results[0]), cancelled


def disk_list_admin(path):
    results, outp, cancelled = run_privileged([{"op": "disk-list", "path": path}])
    for line in outp.splitlines():
        if line.startswith("@@disk "):
            try:
                return json.loads(line[7:]), cancelled
            except ValueError:
                break
    return None, cancelled


# ======================================================================= script de reinstalação
def reinstall_script(rows):
    apt = sorted(r["payload"]["name"] for r in rows if r.get("payload", {}).get("kind") == "apt")
    fl = [r["payload"] for r in rows if r.get("payload", {}).get("kind") == "flatpak"]
    sn = [r["payload"] for r in rows if r.get("payload", {}).get("kind") == "snap"]
    ai = [r["payload"] for r in rows if r.get("payload", {}).get("kind") == "appimage"]
    lines = ["#!/bin/sh", "# %s %s - reinstall script (%s)" % (util.APP_NAME, util.VERSION,
                                                               time.strftime("%Y-%m-%d %H:%M")),
             "set -e", ""]
    if apt:
        lines += ["# APT", "sudo apt-get update",
                  "sudo apt-get install -y " + " ".join(apt), ""]
    if fl:
        lines += ["# Flatpak"]
        for p in fl:
            ref = p["reference"]
            app = ref.split("/")[0]
            scope = "--user" if p.get("installation") == "user" else "--system"
            origin = p.get("origin") or "flathub"
            lines.append("flatpak install %s -y %s %s" % (scope, origin, app))
        lines.append("")
    if sn:
        lines += ["# Snap"]
        for p in sn:
            lines.append("sudo snap install %s%s" % (p["name"], " --classic" if p.get("classic") else ""))
        lines.append("")
    if ai:
        lines += ["# AppImage"]
        for p in ai:
            lines.append("# %s %s: %s" % (p.get("name", ""), p.get("version", ""), p.get("url") or "—"))
        lines.append("")
    return "\n".join(lines) + "\n", len(apt) + len(fl) + len(sn) + len(ai)
