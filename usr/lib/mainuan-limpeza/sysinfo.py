#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""MAINUAN LIMPEZA - informação do sistema (cartão Sistema do Resumo) e tema do ambiente.

Licença: GPL-3+.
"""
import os
import re
import shutil
import platform
import configparser

import util


def system_is_dark():
    """True/False consoante o tema do ambiente (KDE, GNOME, Xfce); None se não se souber."""
    desk = os.environ.get("XDG_CURRENT_DESKTOP", "").upper()
    kde = os.path.join(util.user_home(), ".config/kdeglobals")
    if "KDE" in desk or (not desk and os.path.exists(kde)):
        cp = configparser.ConfigParser(interpolation=None, strict=False, delimiters=("=",))
        cp.optionxform = str
        try:
            cp.read(kde, encoding="utf-8")
            r, g, b = [int(x) for x in cp["Colors:Window"]["BackgroundNormal"].split(",")[:3]]
            return (0.299 * r + 0.587 * g + 0.114 * b) < 128
        except (KeyError, ValueError, configparser.Error, OSError):
            pass
    if "XFCE" in desk and shutil.which("xfconf-query"):
        rc, so, _se = util.run(["xfconf-query", "-c", "xsettings", "-p", "/Net/ThemeName"], timeout=2)
        if rc == 0 and so.strip():
            return "dark" in so.lower()
    if shutil.which("gsettings"):
        rc, so, _se = util.run(["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"], timeout=2)
        if rc == 0 and "prefer-dark" in so:
            return True
        if rc == 0 and "prefer-light" in so:
            return False
        rc, so, _se = util.run(["gsettings", "get", "org.gnome.desktop.interface", "gtk-theme"], timeout=2)
        if rc == 0 and so.strip():
            return "dark" in so.lower()
    return None


def _hwmon_temp(path):
    vals = {}
    try:
        for fn in os.listdir(path):
            if fn.startswith("temp") and fn.endswith("_input"):
                try:
                    vals[fn[4:-6]] = int(util.read(os.path.join(path, fn))) / 1000.0
                except ValueError:
                    pass
    except OSError:
        return None
    if not vals:
        return None
    for idx in sorted(vals):
        lab = util.read(os.path.join(path, "temp%s_label" % idx)).lower()
        if any(k in lab for k in ("tctl", "package", "core 0", "edge", "junction")):
            return vals[idx]
    return vals[sorted(vals)[0]]


def _hwmons():
    names = {}
    base = "/sys/class/hwmon"
    try:
        for e in os.listdir(base):
            names.setdefault(util.read(os.path.join(base, e, "name")).strip(), []).append(os.path.join(base, e))
    except OSError:
        pass
    return names


def cpu_temp():
    names = _hwmons()
    for drv in ("k10temp", "coretemp", "zenpower", "nct6775", "it87", "acpitz"):
        for p in names.get(drv, []):
            t = _hwmon_temp(p)
            if t is not None:
                return t
    tz = "/sys/class/thermal"
    try:
        for e in sorted(os.listdir(tz)):
            if e.startswith("thermal_zone"):
                try:
                    return int(util.read(os.path.join(tz, e, "temp"))) / 1000.0
                except ValueError:
                    continue
    except OSError:
        pass
    return None


def gpu_temp():
    names = _hwmons()
    for drv in ("amdgpu", "radeon", "nouveau", "i915", "xe"):
        for p in names.get(drv, []):
            t = _hwmon_temp(p)
            if t is not None:
                return t
    if shutil.which("nvidia-smi"):
        rc, so, _se = util.run(["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"],
                               timeout=3)
        try:
            return float(so.split()[0]) if rc == 0 else None
        except (ValueError, IndexError):
            return None
    return None


_GPU = None


def gpu_names():
    global _GPU
    if _GPU is None:
        names = []
        for line in util.out([util.which("lspci") or "lspci", "-mm"], timeout=10).splitlines():
            parts = re.findall(r'"([^"]*)"', line)
            if len(parts) >= 3 and any(k in parts[0] for k in ("VGA", "3D controller", "Display controller")):
                vendor = parts[1].replace(" Corporation", "").replace(", Inc.", "").replace(" Inc.", "")
                vendor = {"Advanced Micro Devices, Inc. [AMD/ATI]": "AMD"}.get(parts[1], vendor)
                names.append("%s %s" % (vendor.split(" [")[0], parts[2]))
        _GPU = names
    return _GPU


def _cpu_model():
    for line in util.read("/proc/cpuinfo").splitlines():
        if line.lower().startswith(("model name", "hardware", "cpu model")):
            return re.sub(r"\s+", " ", line.split(":", 1)[1]).strip()
    return platform.processor() or "—"


def _distro():
    for line in util.read("/etc/os-release").splitlines():
        if line.startswith("PRETTY_NAME="):
            return line.split("=", 1)[1].strip().strip('"')
    return platform.system()


class CpuUsage:
    def __init__(self):
        self.prev = self._read()

    @staticmethod
    def _read():
        try:
            v = [int(x) for x in util.read("/proc/stat").splitlines()[0].split()[1:9]]
            return sum(v), v[3] + v[4]
        except (IndexError, ValueError):
            return 0, 0

    def percent(self):
        total, idle = self._read()
        pt, pi = self.prev
        self.prev = (total, idle)
        dt, di = total - pt, idle - pi
        return max(0.0, min(100.0, 100.0 * (dt - di) / dt)) if dt > 0 else 0.0


def system_info(cpu=None):
    mem = {}
    for line in util.read("/proc/meminfo").splitlines():
        k, _s, v = line.partition(":")
        try:
            mem[k] = int(v.split()[0]) * 1024
        except (ValueError, IndexError):
            pass
    try:
        up = float(util.read("/proc/uptime").split()[0])
    except (ValueError, IndexError):
        up = 0
    de, proto = util.desktop_session()
    return {
        "distro": _distro(), "kernel": platform.release(), "session": "%s · %s" % (de, proto),
        "uptimeSecs": int(up), "cpu": _cpu_model(), "cpuThreads": os.cpu_count() or 1,
        "cpuUsagePercent": cpu.percent() if cpu else 0.0, "cpuTemp": cpu_temp(), "gpuTemp": gpu_temp(),
        "memUsedBytes": mem.get("MemTotal", 0) - mem.get("MemAvailable", 0), "memTotalBytes": mem.get("MemTotal", 0),
        "swapUsedBytes": mem.get("SwapTotal", 0) - mem.get("SwapFree", 0), "swapTotalBytes": mem.get("SwapTotal", 0),
        "gpuName": ", ".join(gpu_names()) or "—",
    }


def environment_info():
    de, proto = util.desktop_session()
    return {"desktopEnvironment": de, "displayProtocol": proto, "version": util.VERSION}
