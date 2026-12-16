#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""MAINUAN LIMPEZA - operações de administrador (executado como root via pkexec).

Uso interno:  pkexec /usr/lib/mainuan-limpeza/helper.py --run-ops FICHEIRO

O ficheiro tem uma lista de operações com nome (nunca comandos ou scripts). Cada operação é
validada de novo aqui, como root, antes de correr; o que não passar é recusado. Várias
operações seguem numa única chamada, por isso uma palavra-passe chega para uma limpeza inteira.
Para cada operação é escrita uma linha "@@op N ok" ou "@@op N fail".

Licença: GPL-3+.
"""
import os
import re
import sys
import json
import stat
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import util  # noqa: E402

APT_ENV = dict(util.C_ENV, DEBIAN_FRONTEND="noninteractive", NEEDRESTART_MODE="a")
APT_OPTS = ["-y", "-o", "DPkg::Lock::Timeout=120", "-o", "Dpkg::Use-Pty=0"]


def say(*parts):
    print(" ".join(str(p) for p in parts), flush=True)


def run(cmd, timeout=3600, env=None):
    say("$ " + " ".join(cmd))
    rc, so, se = util.run(cmd, timeout=timeout, env=env or util.C_ENV)
    text = (so + se).strip()
    if text:
        for line in text.splitlines()[-40:]:
            say("  " + line)
    return rc


def fail(msg):
    say("error: " + msg)
    return False


# ======================================================================= estado a preservar
class Guard:
    """Guarda o ficheiro /etc/default/grub e o atalho do gestor de sessão; repõe se uma limpeza os apagar."""

    def __init__(self):
        self.grub = util.read("/etc/default/grub", None) if os.path.exists("/etc/default/grub") else None
        dm = "/etc/systemd/system/display-manager.service"
        self.dm = os.readlink(dm) if os.path.islink(dm) else None

    def restore(self):
        if self.grub is not None and not os.path.exists("/etc/default/grub"):
            try:
                with open("/etc/default/grub", "w") as f:
                    f.write(self.grub)
                say("mainuan-limpeza: restored /etc/default/grub")
            except OSError:
                pass
        dm = "/etc/systemd/system/display-manager.service"
        if self.dm and not os.path.lexists(dm) and os.path.exists(self.dm):
            try:
                os.symlink(self.dm, dm)
                util.run(["systemctl", "daemon-reload"], timeout=60)
                say("mainuan-limpeza: restored " + dm)
            except OSError:
                pass


# ======================================================================= apoio
def rm_tree(path):
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return True
    try:
        if stat.S_ISDIR(st.st_mode):
            shutil.rmtree(path)
        else:
            os.unlink(path)
        return True
    except OSError as e:
        say("error: %s: %s" % (path, e))
        return False


def empty_dir(path, keep=()):
    ok = True
    try:
        names = os.listdir(path)
    except OSError as e:
        return fail("%s: %s" % (path, e))
    for n in names:
        if n in keep:
            continue
        ok = rm_tree(os.path.join(path, n)) and ok
    return ok


def apt(action, pkgs):
    pkgs = util.valid_pkgs(pkgs)
    if not pkgs:
        return fail("Invalid package list")
    return run(["apt-get", action] + APT_OPTS + pkgs, env=APT_ENV) == 0


def rebuild_initramfs():
    if util.which("update-initramfs"):
        return run(["update-initramfs", "-u", "-k", "all"]) == 0
    if util.which("dracut"):
        return run(["dracut", "-f", "--regenerate-all"]) == 0
    return True


def update_grub():
    if util.which("update-grub"):
        return run(["update-grub"]) == 0
    if util.which("grub-mkconfig") and os.path.isdir("/boot/grub"):
        return run(["grub-mkconfig", "-o", "/boot/grub/grub.cfg"]) == 0
    return True


def remove_module_refs(pkgs):
    import hardware
    mods = set()
    for p in pkgs:
        mods.update(hardware.PKG_MODULES.get(p, []))
    if not mods:
        return

    def clean(path):
        try:
            with open(path) as f:
                lines = f.readlines()
        except OSError:
            return
        kept = [l for l in lines if l.strip().lstrip("#").strip() not in mods]
        if len(kept) == len(lines):
            return
        try:
            if not [l for l in kept if l.strip() and not l.strip().startswith("#")] and path != "/etc/modules":
                os.remove(path)
            else:
                with open(path, "w") as f:
                    f.writelines(kept)
        except OSError:
            pass

    clean("/etc/modules")
    d = "/etc/modules-load.d"
    if os.path.isdir(d):
        for fn in os.listdir(d):
            clean(os.path.join(d, fn))


def requesting_home():
    uid = int(os.environ.get("PKEXEC_UID", "0") or 0)
    return util.home_of_uid(uid) or "/root", uid


# ======================================================================= operações
def op_apt_cache_debs(o, ctx):
    names = o.get("names") or []
    ok = True
    for n in names:
        if not isinstance(n, str) or not re.match(r"^(partial/)?[A-Za-z0-9+_.~%:-]+\.deb$", n):
            ok = fail("Invalid package file: %r" % n)
            continue
        p = os.path.join("/var/cache/apt/archives", n)
        if os.path.islink(p) or not os.path.isfile(p):
            continue
        try:
            os.unlink(p)
        except OSError as e:
            ok = fail(str(e))
    return ok


def op_journal_vacuum(o, ctx):
    mode, val = o.get("mode"), o.get("value")
    if not isinstance(val, int) or isinstance(val, bool):
        return fail("Invalid retention")
    if mode == "time" and 1 <= val <= 3650:
        return run(["journalctl", "--vacuum-time=%dd" % val]) == 0
    if mode == "size" and 1 <= val <= 1048576:
        return run(["journalctl", "--vacuum-size=%dM" % val]) == 0
    return fail("Invalid retention")


def op_delete_temp(o, ctx):
    import scans
    ok = True
    for p in o.get("paths") or []:
        if not isinstance(p, str) or not os.path.isabs(p) or "\0" in p:
            ok = fail("Not an absolute path: %r" % p)
            continue
        real = util.real_parent_join(p)
        parent, name = os.path.split(real)
        if parent not in ("/tmp", "/var/tmp") or name in ("", ".", "..") or name in scans.TEMP_SKIP or \
                name.startswith(scans.TEMP_SKIP_PREFIX):
            ok = fail("Refusing to delete outside /tmp or /var/tmp: %s" % p)
            continue
        if os.path.isdir(real) and os.path.ismount(real):
            ok = fail("Refusing to delete a mount point: %s" % p)
            continue
        ok = rm_tree(real) and ok
    return ok


REF_RE = re.compile(r"^(app/|runtime/)?[A-Za-z0-9_.\-]+/[A-Za-z0-9_\-]+/[A-Za-z0-9_.\-]+$")


def op_flatpak_unused(o, ctx):
    refs = [r for r in (o.get("refs") or []) if isinstance(r, str) and REF_RE.match(r)]
    if not refs or len(refs) != len(o.get("refs") or []):
        return fail("Invalid Flatpak ref")
    rc = run(["flatpak", "uninstall", "--system", "-y", "--noninteractive"] + refs)
    if rc != 0:
        return fail("flatpak could not remove every runtime")
    return True


def op_snap_apps(o, ctx):
    import scans
    apps = {s["name"] for s in scans.scan_snap_apps()}
    ok = True
    for n in o.get("names") or []:
        if not isinstance(n, str) or not re.match(r"^[a-z0-9][a-z0-9-]*$", n) or n not in apps:
            ok = fail("Not an installed application snap: %r" % n)
            continue
        ok = run(["snap", "remove", n]) == 0 and ok
    return ok


def _blocked(pkgs, purge):
    import scans
    sim = scans.simulate_removal(pkgs, purge)
    if sim.get("error"):
        return sim["error"]
    if sim.get("blocked"):
        return "The removal would also remove %s, which the system needs" % sim["blocked"]
    return None


def op_apt_remove(o, ctx):
    import scans
    names = util.valid_pkgs(o.get("names"))
    if not names or len(names) != len(o.get("names") or []):
        return fail("Invalid package list")
    for n in names:
        if not util.pkg_installed(n):
            return fail("Not an installed package: " + n)
        if scans.is_critical(n):
            return fail("Refusing to purge a login screen, boot loader or system package: " + n)
    b = _blocked(names, False)
    if b:
        return fail(b)
    ctx["packages"] = True
    return apt("remove", names)


def op_orphan_packages(o, ctx):
    import scans
    names = util.valid_pkgs(o.get("names"))
    allowed = set(scans.autoremove_list())
    if not names or any(n not in allowed for n in names):
        return fail("Invalid package list")
    b = _blocked(names, False)
    if b:
        return fail(b)
    ctx["packages"] = True
    return apt("remove", names)


def op_purge_residual(o, ctx):
    import scans
    rc_pkgs = {r["name"]: r for r in scans.scan_residual_configs()}
    names = util.valid_pkgs(o.get("names"))
    if not names:
        return fail("Invalid package list")
    for n in names:
        if n not in rc_pkgs:
            return fail("Not a residual configuration: " + n)
        if rc_pkgs[n]["systemCritical"]:
            return fail("Refusing to purge a login screen, boot loader or system package: " + n)
    ctx["packages"] = True
    return apt("purge", names)


def op_kernel_purge(o, ctx):
    import scans
    k = scans.scan_kernels()
    allowed = set()
    for kern in k["kernels"]:
        if not kern["running"] and not kern["reserve"]:
            allowed.update(kern["packages"])
    allowed.update(x["name"] for x in k["orphanKbuild"])
    protected = set()
    for kern in k["kernels"]:
        if kern["running"] or kern["reserve"]:
            protected.update(kern["packages"])
    pkgs = util.valid_pkgs(o.get("packages"))
    if not pkgs:
        return fail("No packages given")
    for p in pkgs:
        if p in protected:
            return fail("Refusing to remove the reserve kernel: " + p)
        if p not in allowed:
            return fail("Not a kernel version package: " + p)
    b = _blocked(pkgs, True)
    if b:
        return fail(b)
    ctx["packages"] = True
    ctx["grub"] = True
    return apt("purge", pkgs)


def op_orphan_dirs(o, ctx):
    import scans
    allowed = {os.path.realpath(d["path"]) for d in scans.scan_kernels()["orphanDirs"]}
    ok = True
    for p in o.get("paths") or []:
        if not isinstance(p, str) or os.path.realpath(p) not in allowed:
            ok = fail("Not an orphan kernel directory: %r" % p)
            continue
        ok = rm_tree(os.path.realpath(p)) and ok
    return ok


def op_driver_purge(o, ctx):
    import hardware
    allowed = {p["name"] for p in hardware.scan_drivers()["packages"]}
    pkgs = util.valid_pkgs(o.get("packages"))
    if not pkgs or any(p not in allowed for p in pkgs):
        return fail("Invalid package list")
    b = _blocked(pkgs, True)
    if b:
        return fail(b)
    ctx["packages"] = True
    ctx["initramfs"] = True
    ok = apt("purge", pkgs)
    remove_module_refs(pkgs)
    return ok


def op_dkms_remove(o, ctx):
    import hardware
    orphans = {(d["module"], d["version"]): d for d in hardware.orphan_dkms()}
    items = o.get("items") or []
    if not items:
        return fail("No DKMS modules given")
    ok = True
    for it in items:
        key = (it.get("module"), it.get("version")) if isinstance(it, dict) else None
        if key not in orphans:
            ok = fail("Not an orphaned DKMS module: %r" % (key,))
            continue
        mod, ver = key
        if util.which("dkms"):
            run(["dkms", "remove", "-m", mod, "-v", ver, "--all"])
        ok = rm_tree(os.path.join("/var/lib/dkms", mod, ver)) and ok
        try:
            if not os.listdir(os.path.join("/var/lib/dkms", mod)):
                os.rmdir(os.path.join("/var/lib/dkms", mod))
        except OSError:
            pass
        for kv in orphans[key]["kernels"]:
            for sub in ("updates/dkms", "extra", "kernel/drivers"):
                d = os.path.join("/lib/modules", kv, sub)
                if not os.path.isdir(d):
                    continue
                for fn in os.listdir(d):
                    if re.match(r"^%s\.ko(\.(xz|zst|gz))?$" % re.escape(mod), fn):
                        rm_tree(os.path.join(d, fn))
            if os.path.isdir(os.path.join("/lib/modules", kv)):
                run(["depmod", "-a", kv])
    ctx["initramfs"] = True
    return ok


def op_firmware_remove(o, ctx):
    import hardware
    fams = o.get("families") or []
    if not fams:
        return fail("No firmware families given")
    scan = {f["family"]: f for f in hardware.scan_firmware()}
    root = hardware.firmware_root()
    ok = True
    for fam in fams:
        if not isinstance(fam, str) or not re.match(r"^[A-Za-z0-9_.+\-]+$", fam) or fam not in scan:
            ok = fail("Invalid firmware family: %r" % fam)
            continue
        by = scan[fam]["protectedBy"]
        if by == "driver":
            ok = fail("The driver %s is still installed; remove it first: %s" % (hardware.driver_installed_for(fam), fam))
            continue
        if by:
            ok = fail("Firmware in use by this hardware: " + fam)
            continue
        ok = rm_tree(os.path.join(root, fam)) and ok
    ctx["initramfs"] = True
    return ok


def op_language_remove(o, ctx):
    import scans
    home, _uid = requesting_home()
    keep = set(scans.active_language_codes(home=home))
    keep.update(c for c in (o.get("keep") or []) if isinstance(c, str) and scans.CODE_RE.match(c.split(".")[0]))
    keep_bases = {scans._lang_base(c) for c in keep}
    ok = True
    for base in o.get("codes") or []:
        if not isinstance(base, str) or not re.match(r"^[a-z]{2,3}$", base):
            ok = fail("Invalid language: %r" % base)
            continue
        if base == "en":
            ok = fail("This language is protected: en")
            continue
        removed_any = False
        for _place, root in scans.LANG_PLACES:
            try:
                names = os.listdir(root)
            except OSError:
                continue
            for n in names:
                if not scans.CODE_RE.match(n) or scans._lang_base(n) != base:
                    continue
                if root == "/usr/share/man" and n.startswith("man"):
                    continue
                if base in keep_bases and (n in keep or n.split("@")[0] in keep or n == base):
                    continue
                p = os.path.join(root, n)
                if os.path.isdir(p) and not os.path.islink(p):
                    ok = rm_tree(p) and ok
                    removed_any = True
        if not removed_any and base in keep_bases:
            ok = fail("This language is protected: " + base)
    return ok


def op_docs_remove(o, ctx):
    import scans
    stores = {sid: (path, keeps) for sid, path, keeps in scans.DOC_STORES}
    ok = True
    for i in o.get("ids") or []:
        if not isinstance(i, str):
            ok = fail("Invalid documentation id")
            continue
        if i.startswith("pkg:"):
            name = i[4:]
            if not re.match(r"^[A-Za-z0-9][A-Za-z0-9+.\-:_]*$", name):
                ok = fail("Invalid documentation id: " + i)
                continue
            p = os.path.join("/usr/share/doc", name)
            if os.path.islink(p) or not os.path.isdir(p) or os.path.dirname(os.path.realpath(p)) != "/usr/share/doc":
                ok = fail("Not a documentation source: " + p)
                continue
            ok = empty_dir(p, keep=("copyright",)) and ok
        elif i in stores:
            path, keeps = stores[i]
            if os.path.islink(path) or not os.path.isdir(path):
                ok = fail("Not a documentation source: " + path)
                continue
            ok = empty_dir(path, keep=tuple(keeps)) and ok
        else:
            ok = fail("Invalid documentation id: " + i)
    return ok


# ----------------------------------------------------------------------- snapshots
def _timeshift_list():
    if not util.which("timeshift"):
        return None
    rc, so, se = util.run(["timeshift", "--list", "--scripted"], timeout=180)
    kind = "rsync"
    path = ""
    snaps = []
    for line in so.splitlines():
        if line.startswith("Mode") and ":" in line:
            kind = "btrfs" if "btrfs" in line.lower() else "rsync"
        elif line.startswith("Path") and ":" in line:
            path = line.split(":", 1)[1].strip()
        m = re.match(r"^\s*\d+\s+>\s+(\S+)\s*(\S*)\s*(.*)$", line)
        if m and re.match(r"^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}$", m.group(1)):
            tags = m.group(2) if re.match(r"^[OBHDWMR]+$", m.group(2) or "") else ""
            desc = m.group(3).strip() if tags else (m.group(2) + " " + m.group(3)).strip()
            snaps.append({"id": m.group(1), "tags": tags, "description": desc})
    for s in snaps:
        sub = "timeshift-btrfs/snapshots" if kind == "btrfs" else "timeshift/snapshots"
        size = -1
        for root in ([path] if path else []) + ["/"]:
            d = os.path.join(root, sub, s["id"])
            if os.path.isdir(d):
                if kind == "rsync":
                    rc2, so2, _e = util.run(["du", "-s", "-B1", "--one-file-system", d], timeout=120)
                    if rc2 == 0 and so2.split():
                        size = int(so2.split()[0])
                break
        d, t = s["id"].split("_")
        s.update({"tool": "timeshift", "config": "", "kind": kind, "date": d + " " + t.replace("-", ":"),
                  "sizeBytes": size})
    return snaps


def _snapper_configs():
    if not util.which("snapper"):
        return []
    rc, so, _se = util.run(["snapper", "--jsonout", "list-configs"], timeout=60)
    try:
        return [c["config"] for c in json.loads(so).get("configs", [])]
    except (ValueError, KeyError, TypeError):
        return []


def _snapper_list(cfg):
    rc, so, _se = util.run(["snapper", "--jsonout", "-c", cfg, "list"], timeout=120)
    res = []
    try:
        data = json.loads(so).get(cfg, [])
    except (ValueError, AttributeError):
        return res
    for s in data:
        num = s.get("number")
        if not num:
            continue
        res.append({"tool": "snapper", "config": cfg, "id": str(num), "kind": s.get("type", ""),
                    "tags": s.get("cleanup", "") or "", "description": s.get("description", "") or "",
                    "date": (s.get("date") or "")[:19], "sizeBytes": -1})
    return res


def list_snapshots():
    snaps = []
    tools = []
    ts = _timeshift_list()
    if ts is not None:
        tools.append(("timeshift", ""))
        snaps += ts
    for cfg in _snapper_configs():
        tools.append(("snapper", cfg))
        snaps += _snapper_list(cfg)
    return tools, snaps


def _newest(snaps, tool, cfg):
    ids = [s["id"] for s in snaps if s["tool"] == tool and s["config"] == cfg]
    if not ids:
        return None
    return sorted(ids, key=lambda x: int(x) if tool == "snapper" else x)[-1]


def op_snapshot_list(o, ctx):
    tools, snaps = list_snapshots()
    if not tools:
        return fail("Timeshift or Snapper is not installed")
    for tool, cfg in tools:
        say("@@tool %s%s" % (tool, (" " + cfg) if cfg else ""))
    for s in snaps:
        say("@@snapshot " + json.dumps(s, ensure_ascii=False))
    return True


def op_snapshot_delete(o, ctx):
    _tools, snaps = list_snapshots()
    ok = True
    for it in o.get("items") or []:
        if not isinstance(it, dict):
            ok = fail("Invalid snapshot")
            continue
        tool, cfg, sid = it.get("tool"), it.get("config") or "", str(it.get("id"))
        if not any(s["tool"] == tool and s["config"] == cfg and s["id"] == sid for s in snaps):
            ok = fail("Invalid %s snapshot: %s" % ("Snapper" if tool == "snapper" else "Timeshift", sid))
            continue
        if sid == _newest(snaps, tool, cfg):
            ok = fail("Refusing to delete the newest snapshot: " + sid)
            continue
        if tool == "timeshift":
            ok = run(["timeshift", "--delete", "--snapshot", sid, "--scripted", "--yes"]) == 0 and ok
        else:
            if not re.match(r"^[A-Za-z0-9_.\-]+$", cfg):
                ok = fail("Invalid Snapper snapshot")
                continue
            ok = run(["snapper", "-c", cfg, "delete", sid]) == 0 and ok
    if os.path.exists("/etc/grub.d/41_snapshots-btrfs"):
        ctx["grub"] = True
    return ok


def op_snapshot_create(o, ctx):
    tool, cfg, comment = o.get("tool"), o.get("config") or "", (o.get("comment") or "").strip()
    if not isinstance(comment, str) or len(comment) > 200 or "\n" in comment or "\0" in comment:
        return fail("Invalid snapshot comment")
    comment = comment or "MAINUAN LIMPEZA"
    if tool == "timeshift" and util.which("timeshift"):
        ok = run(["timeshift", "--create", "--comments", comment, "--scripted"]) == 0
    elif tool == "snapper" and cfg in _snapper_configs():
        ok = run(["snapper", "-c", cfg, "create", "--description", comment, "--cleanup-algorithm", "number"]) == 0
    else:
        return fail("Timeshift or Snapper is not installed")
    if ok and os.path.exists("/etc/grub.d/41_snapshots-btrfs"):
        ctx["grub"] = True
    return ok


def op_disk_list(o, ctx):
    import scans
    p = o.get("path")
    if not isinstance(p, str) or not os.path.isabs(p) or "\0" in p or not os.path.isdir(p):
        return fail("Not an absolute path: %r" % p)
    res = scans.parse_du_listing(p, util.run(["du", "-B1", "-d1", "-x", "--", p], timeout=3600))
    say("@@disk " + json.dumps(res, ensure_ascii=False))
    return True


OPS = {
    "apt-cache-debs": op_apt_cache_debs, "journal-vacuum": op_journal_vacuum, "delete-temp": op_delete_temp,
    "flatpak-unused": op_flatpak_unused, "snap-apps": op_snap_apps, "apt-remove": op_apt_remove,
    "orphan-packages": op_orphan_packages, "purge-residual": op_purge_residual, "kernel-purge": op_kernel_purge,
    "orphan-dirs": op_orphan_dirs, "driver-purge": op_driver_purge, "dkms-remove": op_dkms_remove,
    "firmware-remove": op_firmware_remove, "language-remove": op_language_remove, "docs-remove": op_docs_remove,
    "snapshot-list": op_snapshot_list, "snapshot-delete": op_snapshot_delete, "snapshot-create": op_snapshot_create,
    "disk-list": op_disk_list,
}


def read_ops_file(path):
    uid = int(os.environ.get("PKEXEC_UID", "-1") or -1)
    try:
        st = os.lstat(path)
    except OSError as e:
        raise SystemExit("mainuan-limpeza: cannot read the operations file: %s" % e)
    if not stat.S_ISREG(st.st_mode) or st.st_uid != uid or st.st_mode & 0o022 or st.st_size > 4 * 1024 * 1024:
        raise SystemExit("mainuan-limpeza: refusing the operations file")
    real = os.path.realpath(path)
    if not (real.startswith("/run/user/%d/" % uid) or real.startswith("/tmp/")):
        raise SystemExit("mainuan-limpeza: refusing the operations file")
    with open(real, encoding="utf-8") as f:
        data = json.load(f)
    try:
        os.unlink(real)
    except OSError:
        pass
    ops = data.get("ops") if isinstance(data, dict) else None
    if not isinstance(ops, list) or not ops:
        raise SystemExit("No operations given")
    return ops


def main():
    if len(sys.argv) != 3 or sys.argv[1] != "--run-ops":
        sys.stderr.write("mainuan-limpeza helper: internal use only\n")
        return 2
    if os.geteuid() != 0:
        sys.stderr.write("mainuan-limpeza helper: must run as root (pkexec)\n")
        return 1
    os.umask(0o022)
    ops = read_ops_file(sys.argv[2])
    guard = Guard()
    ctx = {}
    for i, o in enumerate(ops):
        name = o.get("op") if isinstance(o, dict) else None
        fn = OPS.get(name)
        say("@@begin %d %s" % (i, name))
        util._INSTALLED = None
        try:
            ok = bool(fn and fn(o, ctx))
            if not fn:
                say("error: Unknown operation: %r" % name)
        except Exception as e:  # noqa: BLE001
            say("error: %s" % e)
            ok = False
        say("@@op %d %s" % (i, "ok" if ok else "fail"))
    if ctx.get("initramfs"):
        if not rebuild_initramfs():
            say("mainuan-limpeza: rebuilding the initramfs failed")
    if ctx.get("grub"):
        update_grub()
    if ctx.get("packages") or ctx.get("initramfs"):
        guard.restore()
    return 0


if __name__ == "__main__":
    sys.exit(main())
