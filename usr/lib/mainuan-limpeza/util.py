#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""MAINUAN LIMPEZA - funções de apoio partilhadas (comandos, tamanhos, dpkg, caminhos).

Licença: GPL-3+.
"""
import os
import re
import pwd
import stat
import shutil
import subprocess

APP_ID = "mainuan-limpeza"
APP_NAME = "MAINUAN LIMPEZA"
VERSION = "2.0.0"
AUTHOR = "David Caixinha"
LIB_DIR = os.path.dirname(os.path.abspath(__file__))
HELPER = os.path.join(LIB_DIR, "helper.py")

C_ENV = dict(os.environ, LC_ALL="C", LANG="C", LANGUAGE="C")
PKG_RE = re.compile(r"^[a-z0-9][a-z0-9+.\-]*(:[a-z0-9]+)?$")


def run(cmd, timeout=60, env=None, input_text=None):
    """Executa um comando sem shell. Devolve (código, stdout, stderr)."""
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           env=env or C_ENV, input=input_text, errors="replace")
        return p.returncode, p.stdout, p.stderr
    except FileNotFoundError:
        return 127, "", "%s: not found" % cmd[0]
    except subprocess.TimeoutExpired:
        return 124, "", "%s: timeout" % cmd[0]
    except OSError as e:
        return 1, "", str(e)


def out(cmd, timeout=60, env=None):
    rc, so, _se = run(cmd, timeout, env)
    return so if rc == 0 else ""


def have(prog):
    return shutil.which(prog) is not None or any(
        os.path.exists(os.path.join(d, prog)) for d in ("/usr/sbin", "/sbin", "/usr/bin", "/bin"))


def which(prog):
    p = shutil.which(prog)
    if p:
        return p
    for d in ("/usr/sbin", "/sbin", "/usr/bin", "/bin"):
        c = os.path.join(d, prog)
        if os.path.exists(c):
            return c
    return None


def read(path, default=""):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return default


def fmt_size(n):
    """Igual ao formato da interface: B, KB, MB, GB, TB (base 1024)."""
    if n is None or n < 0:
        return "—"
    if n <= 0:
        return "0 B"
    units = ["B", "KB", "MB", "GB", "TB"]
    i = 0
    v = float(n)
    while v >= 1024 and i < len(units) - 1:
        v /= 1024.0
        i += 1
    if i == 0:
        return "%d B" % int(v)
    return ("%.2f %s" if v < 10 else "%.1f %s") % (v, units[i])


# --------------------------------------------------------------------------- tamanhos
def tree_size(path, one_fs=True, follow=False, limit_files=None):
    """Tamanho real (blocos ocupados, como o du) de um ficheiro ou pasta. Erros são ignorados."""
    total = 0
    try:
        st = os.lstat(path)
    except OSError:
        return 0
    if not stat.S_ISDIR(st.st_mode):
        return _blocks(st)
    dev = st.st_dev
    total += _blocks(st)
    seen = set()
    stack = [path]
    count = 0
    while stack:
        d = stack.pop()
        try:
            it = os.scandir(d)
        except OSError:
            continue
        with it:
            for e in it:
                try:
                    s = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                if s.st_nlink > 1 and not stat.S_ISDIR(s.st_mode):
                    key = (s.st_dev, s.st_ino)
                    if key in seen:
                        continue
                    seen.add(key)
                total += _blocks(s)
                count += 1
                if stat.S_ISDIR(s.st_mode) and (not one_fs or s.st_dev == dev):
                    stack.append(e.path)
                if limit_files and count > limit_files:
                    return total
    return total


def _blocks(st):
    b = getattr(st, "st_blocks", None)
    return b * 512 if b is not None else st.st_size


def du_many(paths, timeout=180):
    """Tamanhos com uma única chamada ao du (rápido para muitas pastas). {caminho: bytes}."""
    res = {}
    paths = [p for p in paths if os.path.lexists(p)]
    for i in range(0, len(paths), 400):
        chunk = paths[i:i + 400]
        rc, so, _se = run(["du", "-s", "-B1", "-x", "--"] + chunk, timeout=timeout)
        for line in so.splitlines():
            parts = line.split("\t", 1)
            if len(parts) == 2 and parts[0].isdigit():
                res[parts[1]] = int(parts[0])
    for p in paths:
        res.setdefault(p, 0)
    return res


# --------------------------------------------------------------------------- dpkg
def dpkg_table(fields, status_ok=True):
    """Lê o dpkg com um formato de campos separados por tabulação. Devolve listas de campos."""
    fmt = "${db:Status-Abbrev}\t" + "\t".join("${%s}" % f for f in fields) + "\n"
    so = out(["dpkg-query", "-W", "-f=" + fmt], timeout=60)
    rows = []
    for line in so.splitlines():
        parts = line.split("\t")
        if len(parts) < len(fields) + 1:
            continue
        st = parts[0].strip()
        if status_ok and st != "ii":
            continue
        rows.append([st] + parts[1:len(fields) + 1])
    return rows


_INSTALLED = None


def installed_packages(refresh=False):
    """{nome: (tamanho_bytes, resumo, secção, prioridade, essencial, versão)} dos pacotes instalados."""
    global _INSTALLED
    if _INSTALLED is not None and not refresh:
        return _INSTALLED
    res = {}
    for r in dpkg_table(["Package", "Installed-Size", "binary:Summary", "Section", "Priority", "Essential",
                         "Version"]):
        _st, name, size, summ, sect, prio, ess, ver = r
        try:
            sz = int(size or 0) * 1024
        except ValueError:
            sz = 0
        if name not in res:
            res[name] = (sz, summ, sect, prio, ess == "yes", ver)
    _INSTALLED = res
    return res


def pkg_installed(name):
    return name in installed_packages()


def pkg_size(name):
    return installed_packages().get(name, (0,))[0]


def pkg_summary(name):
    return installed_packages().get(name, (0, ""))[1]


def valid_pkgs(pkgs):
    if not isinstance(pkgs, list):
        return []
    return [p for p in pkgs if isinstance(p, str) and PKG_RE.match(p)]


# --------------------------------------------------------------------------- utilizador
def home_of_uid(uid):
    try:
        return pwd.getpwuid(uid).pw_dir
    except KeyError:
        return None


def user_home():
    return os.path.expanduser("~")


def xdg(var, default_rel, home=None):
    home = home or user_home()
    v = os.environ.get(var) if home == user_home() else None
    if v and os.path.isabs(v):
        return v
    return os.path.join(home, default_rel)


def is_within(path, base):
    """True se path (já resolvido) está dentro de base (resolvido), sem ser a própria base."""
    path = os.path.normpath(path)
    base = os.path.normpath(base)
    return path.startswith(base.rstrip("/") + "/")


def real_parent_join(path):
    """Resolve links na pasta-mãe, sem seguir o último componente."""
    parent, name = os.path.split(os.path.normpath(path))
    return os.path.join(os.path.realpath(parent), name)


def desktop_session():
    de = (os.environ.get("XDG_CURRENT_DESKTOP") or os.environ.get("DESKTOP_SESSION") or "").split(":")[0]
    if not de:
        if os.environ.get("KDE_SESSION_VERSION"):
            de = "KDE"
        elif os.environ.get("GNOME_DESKTOP_SESSION_ID"):
            de = "GNOME"
    proto = os.environ.get("XDG_SESSION_TYPE", "").lower()
    if proto not in ("wayland", "x11"):
        proto = "wayland" if os.environ.get("WAYLAND_DISPLAY") else ("x11" if os.environ.get("DISPLAY") else "")
    names = {"kde": "KDE", "gnome": "GNOME", "xfce": "Xfce", "x-cinnamon": "Cinnamon", "cinnamon": "Cinnamon",
             "mate": "MATE", "lxqt": "LXQt", "unity": "Unity", "budgie": "Budgie", "pantheon": "Pantheon"}
    de_name = names.get(de.lower(), de) if de else "—"
    proto_name = {"wayland": "Wayland", "x11": "X11"}.get(proto, "—")
    return de_name, proto_name
