#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""MAINUAN LIMPEZA - análises (sem privilégios).

Cada função devolve dados simples (listas e dicionários) que a interface transforma em linhas
com risco Seguro, Rever ou Protegido. Nada aqui apaga ou altera o sistema.

Licença: GPL-3+.
"""
import os
import re
import gzip
import json
import stat
import time
import struct
import platform

import util
import hardware

HOME = util.user_home()


def data_home():
    return util.xdg("XDG_DATA_HOME", ".local/share")


def cache_home():
    return util.xdg("XDG_CACHE_HOME", ".cache")


def config_home():
    return util.xdg("XDG_CONFIG_HOME", ".config")


def state_home():
    return util.xdg("XDG_STATE_HOME", ".local/state")


# ======================================================================= ficheiros abertos
def open_paths():
    """Caminhos abertos (descritores, cwd e sockets) pelos processos do utilizador atual."""
    uid = os.getuid()
    paths = set()
    try:
        pids = [p for p in os.listdir("/proc") if p.isdigit()]
    except OSError:
        return paths
    for pid in pids:
        base = "/proc/" + pid
        try:
            if os.stat(base).st_uid != uid:
                continue
        except OSError:
            continue
        for link in ("cwd",):
            try:
                paths.add(os.readlink(os.path.join(base, link)))
            except OSError:
                pass
        try:
            fds = os.listdir(base + "/fd")
        except OSError:
            continue
        for fd in fds:
            try:
                t = os.readlink(base + "/fd/" + fd)
            except OSError:
                continue
            if t.startswith("/"):
                paths.add(t.replace(" (deleted)", ""))
        try:
            for line in util.read(base + "/maps").splitlines():
                parts = line.split(None, 5)
                if len(parts) == 6 and parts[5].startswith("/"):
                    paths.add(parts[5].replace(" (deleted)", ""))
        except OSError:
            pass
    return paths


def _in_use(path, opened):
    pre = path.rstrip("/") + "/"
    return any(p == path or p.startswith(pre) for p in opened)


# ======================================================================= lixo
def trash_dir():
    return os.path.join(data_home(), "Trash")


def scan_trash():
    t = trash_dir()
    files = os.path.join(t, "files")
    try:
        items = os.listdir(files)
    except OSError:
        items = []
    size = util.tree_size(files, one_fs=False) if items else 0
    if items:
        size += util.tree_size(os.path.join(t, "info"))
    return {"itemCount": len(items), "sizeBytes": size}


# ======================================================================= cache do utilizador
LIVE_CACHE = {"ibus", "fcitx", "fcitx5", "ibus-table", "sessions"}


def _has_socket_or_lock(path, limit=4000):
    """'socket' se houver um socket lá dentro; 'lock' se houver ficheiros de bloqueio/processo."""
    n = 0
    stack = [path]
    lock = False
    while stack:
        d = stack.pop()
        try:
            it = os.scandir(d)
        except OSError:
            continue
        with it:
            for e in it:
                n += 1
                if n > limit:
                    return "lock" if lock else None
                try:
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                if stat.S_ISSOCK(st.st_mode) or stat.S_ISFIFO(st.st_mode):
                    return "socket"
                nm = e.name.lower()
                if nm in ("lock", ".lock", "lockfile", "singletonlock", "singletonsocket") or nm.endswith(
                        (".lock", ".pid", ".lck")):
                    lock = True
                if stat.S_ISDIR(st.st_mode):
                    stack.append(e.path)
    return "lock" if lock else None


def scan_user_cache(opened=None):
    root = cache_home()
    opened = open_paths() if opened is None else opened
    res = []
    try:
        entries = list(os.scandir(root))
    except OSError:
        return res
    for e in entries:
        try:
            st = e.stat(follow_symlinks=False)
        except OSError:
            continue
        if stat.S_ISLNK(st.st_mode):
            continue
        size = util.tree_size(e.path) if stat.S_ISDIR(st.st_mode) else util._blocks(st)
        if size <= 0:
            continue
        reason = None
        if e.name.lower() in LIVE_CACHE:
            reason = "socket"
        elif stat.S_ISSOCK(st.st_mode) or stat.S_ISFIFO(st.st_mode):
            reason = "socket"
        elif stat.S_ISDIR(st.st_mode):
            reason = _has_socket_or_lock(e.path)
        if reason == "lock" and not _in_use(e.path, opened):
            reason = None
        if not reason and _in_use(e.path, opened):
            reason = "open"
        res.append({"name": e.name, "path": e.path, "sizeBytes": size, "protectedReason": reason})
    res.sort(key=lambda r: -r["sizeBytes"])
    return res


# ======================================================================= Flatpak
FLATPAK_EXT_SEGMENTS = (".GL.", ".GL32.", ".VulkanLayer.", ".ffmpeg", ".VAAPI.", ".openh264", ".Compat32.")


def flatpak_ok():
    return bool(util.which("flatpak"))


def _flatpak_refs(kind):
    so = util.out(["flatpak", "list", "--" + kind, "--columns=ref,name,origin,installation,size"], timeout=40)
    rows = []
    for line in so.splitlines():
        parts = line.split("\t")
        if len(parts) >= 4 and "/" in parts[0]:
            rows.append({"ref": parts[0].strip(), "name": parts[1].strip(), "origin": parts[2].strip(),
                         "installation": parts[3].strip(), "size": parts[4].strip() if len(parts) > 4 else ""})
    return rows


def _flatpak_dir(installation):
    if installation == "user":
        return os.path.join(data_home(), "flatpak")
    return "/var/lib/flatpak"


def _flatpak_ref_size(ref, installation, kind):
    parts = ref.split("/")
    if len(parts) < 3:
        return 0
    rid, arch, branch = parts[0], parts[1], parts[2]
    d = os.path.join(_flatpak_dir(installation), kind, rid, arch, branch, "active")
    real = os.path.realpath(d)
    return util.tree_size(real) if os.path.isdir(real) else 0


def scan_flatpak_unused():
    if not flatpak_ok():
        return []
    rc, so, se = util.run(["flatpak", "uninstall", "--unused"], timeout=60, input_text="n\n")
    text = so + "\n" + se
    runtimes = _flatpak_refs("runtime")
    by_id = {}
    for r in runtimes:
        rid, _a, br = (r["ref"].split("/") + ["", ""])[:3]
        by_id.setdefault((rid, br), r)
        by_id.setdefault((rid, ""), r)
    res = []
    seen = set()
    for line in text.splitlines():
        tok = line.strip().split()
        if len(tok) < 2 or not (tok[0].endswith(".") and tok[0][:-1].isdigit()):
            continue
        rid = tok[1]
        branch = tok[2] if len(tok) > 2 and tok[2] not in ("r", "a", "u", "i") else ""
        if any(seg in rid for seg in FLATPAK_EXT_SEGMENTS):
            continue
        info = by_id.get((rid, branch)) or by_id.get((rid, ""))
        if not info or info["ref"] in seen:
            continue
        seen.add(info["ref"])
        inst = "user" if info["installation"] == "user" else "system"
        res.append({"reference": info["ref"], "name": info["name"] or rid,
                    "sizeBytes": _flatpak_ref_size(info["ref"], inst, "runtime"), "user": inst == "user"})
    res.sort(key=lambda r: -r["sizeBytes"])
    return res


def scan_flatpak_apps():
    if not flatpak_ok():
        return []
    res = []
    for r in _flatpak_refs("app"):
        inst = "user" if r["installation"] == "user" else "system"
        res.append({"reference": r["ref"], "name": r["name"], "origin": r["origin"],
                    "sizeBytes": _flatpak_ref_size(r["ref"], inst, "app"), "user": inst == "user"})
    return res


def flatpak_installed_ids():
    ids = set()
    for base in ("/var/lib/flatpak/app", os.path.join(data_home(), "flatpak/app")):
        try:
            ids.update(os.listdir(base))
        except OSError:
            pass
    return ids


# ======================================================================= Snap
def snap_list():
    if not util.which("snap"):
        return []
    so = util.out(["snap", "list"], timeout=30)
    rows = []
    for line in so.splitlines()[1:]:
        p = line.split()
        if len(p) >= 4:
            rows.append({"name": p[0], "version": p[1], "rev": p[2], "notes": p[-1] if len(p) >= 6 else ""})
    return rows


def _snap_type(name):
    txt = util.read("/snap/%s/current/meta/snap.yaml" % name)
    m = re.search(r"^type:\s*(\S+)", txt, re.M)
    return m.group(1) if m else "app"


def scan_snap_apps():
    res = []
    for s in snap_list():
        notes = s["notes"]
        if any(x in notes for x in ("base", "core", "snapd", "gadget", "kernel")) or s["name"] in (
                "snapd", "bare", "snapd-desktop-integration", "gtk-common-themes"):
            continue
        if _snap_type(s["name"]) != "app":
            continue
        size = 0
        try:
            for fn in os.listdir("/var/lib/snapd/snaps"):
                if fn.startswith(s["name"] + "_") and fn.endswith(".snap"):
                    size += os.path.getsize(os.path.join("/var/lib/snapd/snaps", fn))
        except OSError:
            pass
        res.append({"name": s["name"], "version": s["version"], "classic": "classic" in notes,
                    "sizeBytes": size})
    return res


def snap_installed_names():
    names = set()
    try:
        names.update(os.listdir("/snap"))
    except OSError:
        pass
    names.discard("bin")
    names.discard("README")
    return names


# ======================================================================= AppImages
def appimage_dirs():
    return [os.path.join(HOME, d) for d in ("AppImages", "Applications", "appimages", "Aplicações",
                                             ".local/bin")]


def _elf_section(path, wanted):
    """Lê uma secção de um ELF (ex.: .upd_info) sem dependências externas."""
    try:
        with open(path, "rb") as f:
            hdr = f.read(64)
            if hdr[:4] != b"\x7fELF":
                return None
            is64 = hdr[4] == 2
            end = "<" if hdr[5] == 1 else ">"
            if is64:
                shoff = struct.unpack(end + "Q", hdr[0x28:0x30])[0]
                shentsize, shnum, shstrndx = struct.unpack(end + "HHH", hdr[0x3A:0x40])
            else:
                shoff = struct.unpack(end + "I", hdr[0x20:0x24])[0]
                shentsize, shnum, shstrndx = struct.unpack(end + "HHH", hdr[0x2E:0x34])
            if shnum == 0 or shnum > 200:
                return None
            f.seek(shoff)
            raw = f.read(shentsize * shnum)
            secs = []
            for i in range(shnum):
                ent = raw[i * shentsize:(i + 1) * shentsize]
                if is64:
                    name, _t, _fl, _ad, off, size = struct.unpack(end + "IIQQQQ", ent[:40])
                else:
                    name, _t, _fl, _ad, off, size = struct.unpack(end + "IIIIII", ent[:24])
                secs.append((name, off, size))
            _n, stroff, strsize = secs[shstrndx]
            f.seek(stroff)
            strtab = f.read(strsize)
            for name, off, size in secs:
                nm = strtab[name:strtab.find(b"\0", name)].decode("ascii", "replace")
                if nm == wanted and size < 4096:
                    f.seek(off)
                    return f.read(size).split(b"\0")[0].decode("utf-8", "replace").strip()
    except (OSError, struct.error, IndexError, ValueError):
        return None
    return None


def _update_url(upd):
    if not upd:
        return ""
    p = upd.split("|")
    if p[0] == "gh-releases-zsync" and len(p) >= 3:
        return "https://github.com/%s/%s/releases" % (p[1], p[2])
    if p[0] == "zsync" and len(p) >= 2:
        return p[1]
    if p[0] in ("pling-v1-zsync",) and len(p) >= 2:
        return "https://www.pling.com/p/%s" % p[1]
    return ""


def scan_appimages():
    res = []
    seen = set()
    for d in appimage_dirs():
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for fn in names:
            if not fn.lower().endswith(".appimage"):
                continue
            path = os.path.join(d, fn)
            real = os.path.realpath(path)
            if real in seen or not os.path.isfile(real):
                continue
            seen.add(real)
            stem = fn[:-9]
            m = re.match(r"^(.*?)[-_ ]v?(\d[\w.+~-]*?)(?:[-_](x86_64|amd64|aarch64|arm64|i686|armhf))?$", stem)
            name, ver = (m.group(1), m.group(2)) if m else (re.sub(r"[-_](x86_64|amd64|aarch64)$", "", stem), "")
            res.append({"file": path, "name": name.replace("_", " ").strip() or stem, "version": ver,
                        "sizeBytes": util.tree_size(real), "updateUrl": _update_url(_elf_section(real, ".upd_info"))})
    return res


# ======================================================================= aplicações APT
def _desktop_by_package():
    res = {}
    info = "/var/lib/dpkg/info"
    try:
        names = os.listdir(info)
    except OSError:
        return res
    for fn in names:
        if not fn.endswith(".list"):
            continue
        pkg = fn[:-5].split(":")[0]
        try:
            with open(os.path.join(info, fn), encoding="utf-8", errors="replace") as f:
                for line in f:
                    if line.startswith("/usr/share/applications/") and line.rstrip().endswith(".desktop"):
                        res.setdefault(pkg, []).append(line.strip())
        except OSError:
            pass
    return res


def _visible_desktop(path):
    txt = util.read(path)
    if not txt or "[Desktop Entry]" not in txt:
        return False
    sec = txt.split("[Desktop Entry]", 1)[1].split("\n[", 1)[0]
    vals = {}
    for line in sec.splitlines():
        k, s, v = line.partition("=")
        if s:
            vals[k.strip()] = v.strip()
    if vals.get("Type", "Application") != "Application":
        return False
    if vals.get("NoDisplay", "").lower() == "true" or vals.get("Hidden", "").lower() == "true":
        return False
    return True


def scan_installed_apps():
    manual = set(util.out(["apt-mark", "showmanual"], timeout=40).split())
    inst = util.installed_packages()
    desk = _desktop_by_package()
    base = set()
    try:
        with gzip.open("/var/log/installer/initial-status.gz", "rt", errors="replace") as f:
            for line in f:
                if line.startswith("Package: "):
                    base.add(line[9:].strip())
    except OSError:
        pass
    res = []
    for pkg, files in desk.items():
        if pkg not in inst or pkg not in manual or pkg == util.APP_ID:
            continue
        sz, summ, sect, prio, ess, _ver = inst[pkg]
        if ess or prio in ("required", "important"):
            continue
        if not any(_visible_desktop(f) for f in files):
            continue
        res.append({"name": pkg, "summary": summ, "sizeBytes": sz, "base": pkg in base})
    return res


# ======================================================================= temporários
TEMP_SKIP = {".X11-unix", ".ICE-unix", ".XIM-unix", ".font-unix", ".Test-unix", "systemd-private", "snap-private-tmp",
             ".X0-lock", ".X1-lock", ".X1024-lock", ".X1025-lock"}
TEMP_SKIP_PREFIX = ("systemd-private-", "snap-private-", ".mount_", "mainuan-limpeza-", "pkexec", "ssh-")


def _newest_mtime(path, limit=3000):
    newest = 0
    n = 0
    stack = [path]
    while stack:
        d = stack.pop()
        try:
            it = os.scandir(d)
        except OSError:
            continue
        with it:
            for e in it:
                n += 1
                if n > limit:
                    return newest
                try:
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                newest = max(newest, st.st_mtime)
                if stat.S_ISDIR(st.st_mode):
                    stack.append(e.path)
    return newest


def scan_temp_files():
    now = time.time()
    res = []
    for root in ("/tmp", "/var/tmp"):
        try:
            entries = list(os.scandir(root))
        except OSError:
            continue
        for e in entries:
            if e.name in TEMP_SKIP or e.name.startswith(TEMP_SKIP_PREFIX):
                continue
            try:
                st = e.stat(follow_symlinks=False)
            except OSError:
                continue
            if stat.S_ISLNK(st.st_mode) or stat.S_ISSOCK(st.st_mode) or stat.S_ISFIFO(st.st_mode) or \
                    stat.S_ISCHR(st.st_mode) or stat.S_ISBLK(st.st_mode):
                continue
            is_dir = stat.S_ISDIR(st.st_mode)
            if is_dir and os.path.ismount(e.path):
                continue
            mt = st.st_mtime
            if is_dir:
                mt = max(mt, _newest_mtime(e.path))
            size = util.tree_size(e.path) if is_dir else util._blocks(st)
            res.append({"path": e.path, "isDir": is_dir, "sizeBytes": size, "recent": now - mt < 86400})
    res.sort(key=lambda r: -r["sizeBytes"])
    return res


# ======================================================================= cache APT
APT_ARCHIVES = "/var/cache/apt/archives"


def scan_apt_debs():
    res = []
    for d in (APT_ARCHIVES, os.path.join(APT_ARCHIVES, "partial")):
        try:
            for e in os.scandir(d):
                if e.name.endswith(".deb") and e.is_file(follow_symlinks=False):
                    try:
                        res.append({"name": e.name if d == APT_ARCHIVES else "partial/" + e.name,
                                    "sizeBytes": util._blocks(e.stat(follow_symlinks=False))})
                    except OSError:
                        pass
        except OSError:
            pass
    res.sort(key=lambda r: -r["sizeBytes"])
    return res


# ======================================================================= pacotes órfãos
def _repo_keyrings():
    keys = set()
    srcs = ["/etc/apt/sources.list"]
    d = "/etc/apt/sources.list.d"
    try:
        srcs += [os.path.join(d, f) for f in os.listdir(d)]
    except OSError:
        pass
    for s in srcs:
        for m in re.finditer(r"(?:signed-by|Signed-By)\s*[=:]\s*(/\S+?)[\]\s]", util.read(s) + "\n"):
            keys.add(os.path.realpath(m.group(1)))
    return keys


def _pkg_files(pkg):
    for fn in ("/var/lib/dpkg/info/%s.list" % pkg,):
        if os.path.exists(fn):
            return util.read(fn).splitlines()
    try:
        for fn in os.listdir("/var/lib/dpkg/info"):
            if fn.startswith(pkg + ":") and fn.endswith(".list"):
                return util.read(os.path.join("/var/lib/dpkg/info", fn)).splitlines()
    except OSError:
        pass
    return []


def autoremove_list():
    rc, so, se = util.run(["apt-get", "-s", "autoremove"], timeout=120)
    names = []
    for line in so.splitlines():
        m = re.match(r"^Remv (\S+)", line)
        if m:
            names.append(m.group(1).split(":")[0])
    return names


def scan_orphan_packages():
    keyrings = _repo_keyrings()
    inst = util.installed_packages()
    res = []
    for name in autoremove_list():
        files = _pkg_files(name)
        if keyrings and any(os.path.realpath(f) in keyrings for f in files
                            if f.startswith(("/usr/share/keyrings/", "/etc/apt/keyrings/", "/etc/apt/trusted.gpg.d/"))):
            continue
        sz, summ = inst.get(name, (0, ""))[:2]
        res.append({"name": name, "summary": summ, "sizeBytes": sz})
    res.sort(key=lambda r: -r["sizeBytes"])
    return res


# ======================================================================= configuração residual
CRITICAL_NAMES = {"lightdm", "gdm", "gdm3", "xdm", "kdm", "greetd", "sddm", "plasma-login-manager", "plasmalogin",
                  "efibootmgr", "os-prober", "initramfs-tools", "dracut", "polkit", "policykit", "policykit-1",
                  "polkitd", "pkexec", "network-manager", "apt", "dpkg", "libc6", "systemd", "systemd-sysv", "udev",
                  "dbus", "sudo", "login", "passwd", "base-files", "base-passwd", "plymouth", "shim-signed"}
CRITICAL_PREFIX = ("grub", "shim", "libpam", "linux-image-", "systemd-boot", "secureboot-db")


def is_critical(name):
    return name in CRITICAL_NAMES or name.startswith(CRITICAL_PREFIX)


def scan_residual_configs():
    so = util.out(["dpkg-query", "-W", "-f=${db:Status-Abbrev}\t${Package}\t${Version}\t${binary:Summary}\t"
                   "${Conffiles}\n"], timeout=60)
    res = []
    cur = None
    for line in so.splitlines():
        if line.startswith(" ") and cur is not None:
            path = line.strip().split(" ")[0]
            try:
                cur["sizeBytes"] += util._blocks(os.lstat(path))
            except OSError:
                pass
            continue
        parts = line.split("\t")
        cur = None
        if len(parts) >= 4 and parts[0].strip() == "rc":
            cur = {"name": parts[1], "version": parts[2], "summary": parts[3], "sizeBytes": 0,
                   "systemCritical": is_critical(parts[1])}
            if len(parts) > 4 and parts[4].strip().startswith("/"):
                path = parts[4].strip().split(" ")[0]
                try:
                    cur["sizeBytes"] += util._blocks(os.lstat(path))
                except OSError:
                    pass
            res.append(cur)
    res.sort(key=lambda r: (r["systemCritical"], -r["sizeBytes"], r["name"]))
    return res


# ======================================================================= restos de programas
XDG_USER_DIRS = {"Desktop", "Documents", "Downloads", "Music", "Pictures", "Public", "Templates", "Videos",
                 "Área de Trabalho", "Documentos", "Transferências", "Downloads", "Música", "Imagens", "Público",
                 "Modelos", "Vídeos", "Escritorio", "Descargas", "Plantillas", "Bureau", "Téléchargements",
                 "Musique", "Images", "Vidéos", "Modèles"}


def _removed_packages():
    """{pacote: data_de_remoção} lido do registo do dpkg (e estados rc/não instalados)."""
    removed = {}
    logs = []
    try:
        logs = sorted(f for f in os.listdir("/var/log") if f.startswith("dpkg.log"))
    except OSError:
        pass
    for fn in logs:
        path = os.path.join("/var/log", fn)
        try:
            opener = gzip.open if fn.endswith(".gz") else open
            with opener(path, "rt", encoding="utf-8", errors="replace") as f:
                for line in f:
                    p = line.split()
                    if len(p) >= 4 and p[2] in ("remove", "purge"):
                        removed[p[3].split(":")[0]] = p[0]
                    elif len(p) >= 5 and p[2] == "status" and p[3] == "not-installed":
                        removed.setdefault(p[4].split(":")[0], p[0])
        except OSError:
            pass
    so = util.out(["dpkg-query", "-W", "-f=${db:Status-Abbrev}\t${Package}\n"], timeout=60)
    for line in so.splitlines():
        st, _s, pkg = line.partition("\t")
        if st.strip() == "rc":
            removed.setdefault(pkg, "")
    return removed


def _installed_names():
    names = set(n.lower() for n in util.installed_packages())
    for fid in flatpak_installed_ids():
        names.add(fid.lower())
        names.add(fid.split(".")[-1].lower())
    names.update(n.lower() for n in snap_installed_names())
    for d in os.environ.get("PATH", "/usr/bin:/bin").split(":") + ["/usr/bin", "/usr/sbin", "/usr/games",
                                                                   "/usr/local/bin", "/snap/bin",
                                                                   "/var/lib/flatpak/exports/bin",
                                                                   os.path.join(HOME, ".local/bin")]:
        try:
            names.update(n.lower() for n in os.listdir(d))
        except OSError:
            pass
    for d in ("/usr/share/applications", "/usr/local/share/applications",
              "/var/lib/flatpak/exports/share/applications", "/var/lib/snapd/desktop/applications",
              os.path.join(data_home(), "applications"), os.path.join(data_home(), "flatpak/exports/share/applications")):
        try:
            for n in os.listdir(d):
                if n.endswith(".desktop"):
                    stem = n[:-8].lower()
                    names.add(stem)
                    names.add(stem.split(".")[-1])
        except OSError:
            pass
    for d in ("/usr/share", "/usr/lib", "/usr/libexec", "/etc", "/opt"):
        try:
            names.update(n.lower() for n in os.listdir(d))
        except OSError:
            pass
    for a in scan_appimages():
        names.add(a["name"].lower())
    return names


def scan_leftovers(opened=None):
    opened = open_paths() if opened is None else opened
    res = []
    flat_ids = flatpak_installed_ids()
    var_app = os.path.join(HOME, ".var/app")
    try:
        for n in os.listdir(var_app):
            p = os.path.join(var_app, n)
            if os.path.isdir(p) and not os.path.islink(p) and n not in flat_ids and flatpak_ok():
                res.append({"path": p, "display": "~/.var/app/" + n, "reason": "flatpak"})
    except OSError:
        pass
    snaps = snap_installed_names()
    snap_home = os.path.join(HOME, "snap")
    try:
        if util.which("snap") or snaps:
            for n in os.listdir(snap_home):
                p = os.path.join(snap_home, n)
                if os.path.isdir(p) and not os.path.islink(p) and n not in snaps:
                    res.append({"path": p, "display": "~/snap/" + n, "reason": "snap"})
    except OSError:
        pass
    removed = _removed_packages()
    if removed:
        installed = _installed_names()
        roots = [(config_home(), "~/.config/"), (data_home(), "~/.local/share/"), (state_home(), "~/.local/state/"),
                 (HOME, "~/")]
        for root, disp in roots:
            try:
                entries = list(os.scandir(root))
            except OSError:
                continue
            for e in entries:
                if root == HOME and not e.name.startswith("."):
                    continue
                if e.name in XDG_USER_DIRS or e.name in (".config", ".local", ".cache", ".var", ".mozilla", ".ssh",
                                                         ".gnupg", ".pki", ".icons", ".themes", ".fonts"):
                    continue
                try:
                    if not e.is_dir(follow_symlinks=False):
                        continue
                except OSError:
                    continue
                key = e.name.lstrip(".").lower()
                if key in removed and key not in installed and len(key) >= 3:
                    res.append({"path": e.path, "display": disp + e.name, "reason": "package", "package": key,
                                "removedOn": removed.get(key) or None})
    for r in res:
        r["sizeBytes"] = util.tree_size(r["path"])
        r["protectedReason"] = "open" if _in_use(r["path"], opened) else None
        r.setdefault("package", None)
        r.setdefault("removedOn", None)
    res.sort(key=lambda r: -r["sizeBytes"])
    return res


# ======================================================================= journald
def scan_journald():
    files = []
    total = 0
    readable = False
    for base in ("/var/log/journal", "/run/log/journal"):
        try:
            mids = os.listdir(base)
        except OSError:
            continue
        for mid in mids:
            d = os.path.join(base, mid)
            try:
                entries = list(os.scandir(d))
                readable = True
            except OSError:
                continue
            for e in entries:
                if not (e.name.endswith(".journal") or e.name.endswith(".journal~")):
                    continue
                try:
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                sz = util._blocks(st)
                total += sz
                files.append({"path": e.path, "sizeBytes": sz, "modifiedUnix": int(st.st_mtime),
                              "archived": "@" in e.name or e.name.endswith("~")})
    if not readable or total == 0:
        so = util.out(["journalctl", "--disk-usage"], timeout=20)
        m = re.search(r"take up ([\d.]+)\s*([KMGT]?)i?B?", so)
        if m:
            mult = {"": 1, "K": 1024, "M": 1024 ** 2, "G": 1024 ** 3, "T": 1024 ** 4}[m.group(2)]
            total = int(float(m.group(1)) * mult)
            files = []
    return {"sizeBytes": total, "files": files}


# ======================================================================= kernels
KPKG_RE = re.compile(r"^linux-(image|image-unsigned|modules|modules-extra|headers|tools|cloud-tools|buildinfo|"
                     r"objects|signatures-nvidia|modules-nvidia-[\w-]+?|modules-ipu6|modules-ivsc|modules-iwlwifi)-"
                     r"(\d+\.\d+[\w.+~-]*)$")


def _kver_key(v):
    return [int(x) if x.isdigit() else x for x in re.split(r"[.\-+~_]", v)]


def _flavour_base(v):
    """6.8.0-45-generic -> 6.8.0-45 (cabeçalhos comuns do Ubuntu)."""
    m = re.match(r"^(\d+\.\d+\.\d+-\d+)", v)
    return m.group(1) if m else None


def scan_kernels():
    running = platform.release()
    inst = util.installed_packages()
    images = {}
    for pkg in inst:
        m = KPKG_RE.match(pkg)
        if m and m.group(1) in ("image", "image-unsigned"):
            images.setdefault(m.group(2), [])
    for pkg in inst:
        m = KPKG_RE.match(pkg)
        if not m:
            continue
        ver = m.group(2)
        if ver in images:
            images[ver].append(pkg)
    # cabeçalhos comuns (linux-headers-6.8.0-45) e linux-source: vão com a versão que os usa
    by_base = {}
    for ver in images:
        b = _flavour_base(ver)
        if b:
            by_base.setdefault(b, []).append(ver)
    for pkg in inst:
        m = re.match(r"^linux-(?:[a-z0-9.]+-)*?(headers|tools|cloud-tools)-(\d+\.\d+\.\d+-\d+)$", pkg)
        if m and m.group(2) in by_base and len(by_base[m.group(2)]) == 1 and m.group(2) not in images:
            images[by_base[m.group(2)][0]].append(pkg)
    others = sorted((v for v in images if v != running), key=_kver_key)
    reserve = others[-1] if others else None
    kernels = []
    for ver in sorted(images, key=_kver_key, reverse=True):
        pk = sorted(set(images[ver]))
        kernels.append({"version": ver, "packages": pk, "sizeBytes": sum(inst[p][0] for p in pk if p in inst),
                        "running": ver == running, "reserve": ver == reserve})
    vers_with_pkgs = set(images)
    orphan_dirs = []
    for root in ("/lib/modules", "/usr/lib/modules"):
        try:
            names = os.listdir(root)
        except OSError:
            continue
        for v in names:
            p = os.path.join(root, v)
            if os.path.realpath(p) in [os.path.realpath(o["path"]) for o in orphan_dirs]:
                continue
            if v == running or v in vers_with_pkgs or os.path.exists("/boot/vmlinuz-" + v):
                continue
            if not os.path.isdir(p) or os.path.islink(p):
                continue
            orphan_dirs.append({"path": os.path.realpath(p), "sizeBytes": util.tree_size(p)})
    try:
        for n in os.listdir("/usr/src"):
            m = re.match(r"^linux-headers-(\d+\.\d+[\w.+~-]*)$", n)
            if not m:
                continue
            v = m.group(1)
            if v == running or v in vers_with_pkgs or ("linux-headers-" + v) in inst:
                continue
            if any(_flavour_base(k) == v for k in vers_with_pkgs) or os.path.exists("/boot/vmlinuz-" + v):
                continue
            p = os.path.join("/usr/src", n)
            if os.path.isdir(p) and not os.path.islink(p):
                orphan_dirs.append({"path": p, "sizeBytes": util.tree_size(p)})
    except OSError:
        pass
    orphan_kbuild = []
    kbuilds = [p for p in inst if re.match(r"^linux-kbuild-\d", p)]
    if kbuilds:
        deps = util.out(["dpkg-query", "-W", "-f=${Package}\t${Depends}\n", "linux-headers-*"], timeout=30)
        for kb in kbuilds:
            used = any(kb in line.split("\t", 1)[-1] for line in deps.splitlines()
                       if line.split("\t")[0] in inst)
            if not used:
                orphan_kbuild.append({"name": kb, "sizeBytes": inst[kb][0]})
    return {"running": running, "kernels": kernels, "orphanDirs": orphan_dirs, "orphanKbuild": orphan_kbuild}


# ======================================================================= idiomas
LANG_PLACES = [("locale", "/usr/share/locale"), ("help", "/usr/share/help"), ("kde", "/usr/share/doc/HTML"),
               ("man", "/usr/share/man")]
CODE_RE = re.compile(r"^[a-z]{2,3}([_-][A-Za-z0-9]{2,8})?(@[A-Za-z0-9]+)?$")


def _lang_base(code):
    return re.split(r"[_@.\-]", code)[0].lower()


def active_language_codes(home=None, uid=None):
    """Códigos do idioma ativo e os seus de recurso (ex.: pt_PT -> pt_PT, pt)."""
    home = home or HOME
    raw = []
    if home == HOME:
        for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
            raw += os.environ.get(var, "").split(":")
    for f in ("/etc/default/locale", "/etc/locale.conf", os.path.join(home, ".config/locale.conf"),
              os.path.join(home, ".config/plasma-localerc")):
        for line in util.read(f).splitlines():
            k, s, v = line.strip().partition("=")
            if s and k.strip() in ("LANG", "LANGUAGE", "LC_MESSAGES", "LC_ALL"):
                raw += v.strip().strip("\"'").split(":")
    try:
        user = os.path.basename(home)
        for line in util.read("/var/lib/AccountsService/users/" + user).splitlines():
            if line.startswith(("Language=", "FormatsLocale=")):
                raw += line.split("=", 1)[1].split(":")
    except OSError:
        pass
    codes = set()
    for r in raw:
        r = r.strip().split(".")[0]
        if not r or r in ("C", "POSIX") or r.startswith("C."):
            continue
        codes.add(r)
        if "@" in r:
            codes.add(r.split("@")[0])
        codes.add(_lang_base(r))
    return codes


def scan_languages():
    active = active_language_codes()
    act_bases = {_lang_base(c) for c in active}
    groups = {}
    paths = []
    for place, root in LANG_PLACES:
        try:
            names = os.listdir(root)
        except OSError:
            continue
        for n in names:
            p = os.path.join(root, n)
            if not CODE_RE.match(n) or not os.path.isdir(p) or os.path.islink(p):
                continue
            if place == "man" and n.startswith("man"):
                continue
            g = groups.setdefault(_lang_base(n), {"codes": {}, "places": set()})
            g["codes"].setdefault(n, []).append(p)
            g["places"].add(place)
            paths.append(p)
    sizes = util.du_many(paths)
    res = []
    for base, g in groups.items():
        size_code = {c: sum(sizes.get(p, 0) for p in ps) for c, ps in g["codes"].items()}
        if base == "en":
            by, keep, remove = "english", sorted(g["codes"]), []
        elif base in act_bases:
            keep = sorted(c for c in g["codes"] if c in active or c.split("@")[0] in active
                          or c.replace("-", "_") in active)
            if not keep:
                keep = sorted(c for c in g["codes"] if c == base)
            remove = sorted(c for c in g["codes"] if c not in keep)
            by = "active" if not remove else None
        else:
            by, keep, remove = None, [], sorted(g["codes"])
        size = sum(size_code.values()) if by else sum(size_code[c] for c in remove)
        if size <= 0 and not by:
            continue
        res.append({"base": base, "keepCodes": keep, "removeCodes": remove, "places": sorted(g["places"]),
                    "sizeBytes": size, "protectedBy": by})
    res.sort(key=lambda r: (r["protectedBy"] is None, -r["sizeBytes"]))
    return res


# ======================================================================= documentação
DOC_STORES = [("info", "/usr/share/info", ["dir"]), ("qt5", "/usr/share/qt5/doc", []),
              ("qt6", "/usr/share/qt6/doc", []), ("gtkdoc", "/usr/share/gtk-doc", []),
              ("devhelp", "/usr/share/devhelp", [])]


def scan_docs():
    root = "/usr/share/doc"
    res = []
    try:
        entries = [e for e in os.scandir(root) if e.is_dir(follow_symlinks=False) and e.name != "HTML"]
    except OSError:
        entries = []
    sizes = util.du_many([e.path for e in entries])
    for e in entries:
        sz = sizes.get(e.path, 0)
        cp = os.path.join(e.path, "copyright")
        try:
            sz -= util._blocks(os.lstat(cp))
        except OSError:
            pass
        try:
            only = os.listdir(e.path)
        except OSError:
            continue
        if not [n for n in only if n != "copyright"]:
            continue
        sz -= util._blocks(os.lstat(e.path))
        if sz <= 0:
            continue
        res.append({"id": "pkg:" + e.name, "path": e.path, "sizeBytes": sz, "keeps": ["copyright"]})
    for sid, path, keeps in DOC_STORES:
        if not os.path.isdir(path) or os.path.islink(path):
            continue
        sz = util.tree_size(path)
        for k in keeps:
            try:
                sz -= util._blocks(os.lstat(os.path.join(path, k)))
            except OSError:
                pass
        sz -= util._blocks(os.lstat(path))
        if sz > 0:
            res.append({"id": sid, "path": path, "sizeBytes": sz, "keeps": keeps})
    res.sort(key=lambda r: -r["sizeBytes"])
    return res


# ======================================================================= simulação de remoção
def _session_core():
    core = {util.APP_ID, "apt", "dpkg", "libc6", "systemd", "sudo", "bash", "coreutils", "network-manager",
            "plasma-workspace", "plasma-desktop", "gnome-shell", "gnome-session", "xfce4-session", "xfwm4",
            "cinnamon", "cinnamon-session", "mate-session-manager", "lxqt-session", "budgie-desktop",
            "xserver-xorg-core", "xwayland", "kwin-x11", "kwin-wayland", "mutter", "pkexec", "polkitd",
            "policykit-1", "linux-image-" + platform.release()}
    target = os.path.realpath("/etc/systemd/system/display-manager.service")
    dm = os.path.basename(target).replace(".service", "")
    if dm and dm != "display-manager":
        core.add(dm)
        core.add({"gdm": "gdm3"}.get(dm, dm))
    return core


def simulate_removal(packages, purge):
    pkgs = util.valid_pkgs(packages)
    if not pkgs:
        return {"removes": [], "blocked": None, "error": None}
    rc, so, se = util.run(["apt-get", "-s", "purge" if purge else "remove"] + pkgs, timeout=180)
    if rc != 0:
        return {"removes": [], "blocked": None, "error": (se or so).strip().splitlines()[-1:] and
                (se or so).strip().splitlines()[-1] or "apt-get: %d" % rc}
    removes = []
    for line in so.splitlines():
        m = re.match(r"^(Remv|Purg) (\S+)", line)
        if m:
            removes.append(m.group(2).split(":")[0])
    inst = util.installed_packages()
    core = _session_core()
    blocked = None
    for p in removes:
        info = inst.get(p)
        if p in core or (info and (info[4] or info[3] == "required")):
            blocked = p
            break
    return {"removes": removes, "blocked": blocked, "error": None}


# ======================================================================= armazenamento
REAL_FS = {"ext2", "ext3", "ext4", "btrfs", "xfs", "f2fs", "vfat", "exfat", "ntfs", "ntfs3", "fuseblk", "jfs",
           "reiserfs", "zfs", "bcachefs"}


def scan_storage():
    res = []
    seen_dev = set()
    mounts = []
    for line in util.read("/proc/self/mounts").splitlines():
        p = line.split()
        if len(p) < 3:
            continue
        dev, mnt, fs = p[0], p[1].replace("\\040", " "), p[2]
        if fs not in REAL_FS or not dev.startswith("/dev/") or dev.startswith("/dev/loop"):
            continue
        if mnt.startswith(("/snap", "/var/snap", "/run", "/proc", "/sys", "/var/lib/docker")):
            continue
        mounts.append((dev, mnt))
    order = {"/": 0, "/home": 1, "/boot": 2, "/boot/efi": 3}
    mounts.sort(key=lambda x: (order.get(x[1], 9), x[1]))
    for dev, mnt in mounts:
        try:
            st = os.statvfs(mnt)
        except OSError:
            continue
        key = (dev, st.f_blocks)
        if key in seen_dev:
            continue
        seen_dev.add(key)
        total = st.f_blocks * st.f_frsize
        if total <= 0:
            continue
        used = (st.f_blocks - st.f_bfree) * st.f_frsize
        res.append({"mount": mnt, "usedBytes": used, "totalBytes": total})
    return res


def fs_space(path):
    try:
        st = os.statvfs(path)
        return st.f_blocks * st.f_frsize, st.f_bavail * st.f_frsize
    except OSError:
        return 0, 0


# ======================================================================= espaço em disco (página)
def scan_disk(path):
    """Filhos de uma pasta com o tamanho de cada um (du -d1 -x). Sem privilégios."""
    return parse_du_listing(path, util.run(["du", "-B1", "-d1", "-x", "--", path], timeout=1800))


def parse_du_listing(path, result):
    rc, so, se = result
    path = os.path.normpath(path)
    sizes = {}
    for line in so.splitlines():
        parts = line.split("\t", 1)
        if len(parts) == 2 and parts[0].isdigit():
            sizes[os.path.normpath(parts[1])] = int(parts[0])
    unreadable = set()
    for line in se.splitlines():
        m = re.search(r"cannot (?:read directory|access|open directory) '(.+?)'", line)
        if m:
            unreadable.add(os.path.normpath(m.group(1)))
    try:
        dev = os.lstat(path).st_dev
    except OSError:
        return {"path": path, "entries": [], "totalBytes": 0, "unreadable": True, "failed": True,
                "fsTotalBytes": 0, "fsFreeBytes": 0}
    entries = []
    try:
        children = list(os.scandir(path))
    except OSError:
        children = []
    for e in children:
        try:
            st = e.stat(follow_symlinks=False)
        except OSError:
            continue
        if stat.S_ISLNK(st.st_mode):
            continue
        is_dir = stat.S_ISDIR(st.st_mode)
        other = is_dir and st.st_dev != dev
        size = sizes.get(os.path.normpath(e.path))
        if size is None:
            size = 0 if other else util._blocks(st)
        partial = any(u == e.path or u.startswith(e.path + "/") for u in unreadable)
        entries.append({"name": e.name, "path": e.path, "isDir": is_dir, "sizeBytes": size, "otherFs": other,
                        "partial": partial})
    entries.sort(key=lambda r: -r["sizeBytes"])
    total = sizes.get(path, sum(x["sizeBytes"] for x in entries))
    ft, ff = fs_space(path)
    return {"path": path, "entries": entries, "totalBytes": total, "unreadable": bool(unreadable),
            "failed": not children and rc != 0 and not sizes, "fsTotalBytes": ft, "fsFreeBytes": ff}


# ======================================================================= análise completa
def scan_hardware_all():
    hw = hardware.scan_hardware()
    return {"drivers": hardware.scan_drivers(hw), "firmware": hardware.scan_firmware(hw)}


def to_json(obj):
    return json.dumps(obj, ensure_ascii=False, default=list)
