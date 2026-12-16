#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""MAINUAN LIMPEZA - deteção de hardware para as páginas Drivers e Firmware.

Camadas de deteção:
  0. configuração do dracut (/etc/dracut.conf.d: install_items e add_drivers)
  1. dispositivos PCI (lspci)
  2. dispositivos USB (lsusb)
  3. módulos carregados e ligados a um dispositivo (lsmod + modinfo -F firmware)
  4. registo do kernel (journalctl -k / dmesg: firmware realmente carregado)
  5. convidado de máquina virtual (systemd-detect-virt, /sys/hypervisor, DMI)
Só é proposto como sem uso o que nenhuma camada reclama. Sem pciutils, usbutils e kmod nada
é proposto.

Licença: GPL-3+.
"""
import os
import re

import util

PCI_VENDOR_FIRMWARE = {
    "1002": ["amdgpu", "radeon", "amd"],
    "8086": ["i915", "intel", "iwlwifi", "xe"],
    "10de": ["nvidia"],
    "10ec": ["rtlwifi", "rtw88", "rtw89", "rtl_bt", "rtl_nic", "rtl8761b", "rtl8821c", "rtl8822c",
             "rtl8852a", "rtl8852b", "rtl8852c"],
    "168c": ["ath10k", "ath11k", "ath12k", "qca"],
    "17cb": ["ath11k", "ath12k", "qca"],
    "14e4": ["brcm", "bnx2", "bnx2x", "tigon"],
    "14c3": ["mediatek"],
    "11ab": ["libertas", "mwl8k", "mwifiex", "mrvl"],
    "1b4b": ["libertas", "mrvl"],
    "15ad": ["vmwgfx"],
    "80ee": [],
    "1af4": [],
}
USB_VENDOR_FIRMWARE = {
    "8087": ["intel", "iwlwifi"],
    "0bda": ["rtlwifi", "rtw88", "rtw89", "rtl_bt", "rtl_nic", "rtl8761b", "rtl8821c", "rtl8822c",
             "rtl8852a", "rtl8852b", "rtl8852c"],
    "0cf3": ["qca", "ath3k", "ar3k"],
    "0a5c": ["brcm"],
    "0489": ["brcm", "mediatek"],
    "0e8d": ["mediatek"],
    "148f": ["rt2870", "rt73usb", "rt2500usb", "rt2860", "rt3070"],
    "1286": ["mwifiex", "mrvl"],
    "04ca": ["qca", "mediatek"],
    "13d3": ["mediatek", "rtl_bt"],
    "0a12": [],
}
# Famílias sempre protegidas.
PROTECTED_FIRMWARE_ALWAYS = {"regulatory.db", "regulatory.db.p7s", "amd-ucode", "intel-ucode"}

PCI_VENDOR_PACKAGES = {
    "10de": ["nvidia-driver", "nvidia-driver-bin", "nvidia-driver-libs", "nvidia-kernel-dkms",
             "nvidia-kernel-support", "nvidia-alternative", "nvidia-egl-icd", "libglx-nvidia0",
             "libgl1-nvidia-glx", "libnvidia-glcore", "libnvidia-encode1", "libnvidia-cfg1", "libnvidia-ml1",
             "libnvidia-fbc1", "nvidia-vdpau-driver", "xserver-xorg-video-nvidia", "nvidia-smi",
             "nvidia-settings", "nvidia-modprobe", "nvidia-persistenced", "nvidia-vulkan-icd",
             "firmware-nvidia-graphics"],
    "1002": ["xserver-xorg-video-amdgpu", "xserver-xorg-video-ati", "xserver-xorg-video-radeon", "radeontop"],
    "8086": ["xserver-xorg-video-intel", "intel-media-va-driver", "intel-media-va-driver-non-free",
             "intel-gpu-tools", "intel-opencl-icd"],
    "14e4": ["broadcom-sta-dkms", "bcmwl-kernel-source"],
}
USB_VENDOR_PACKAGES = {
    "056a": ["xserver-xorg-input-wacom", "libwacom-bin"],
    "03f0": ["hplip", "hplip-data", "printer-driver-hpijs"],
    "04b8": ["epson-inkjet-printer-escpr", "epson-inkjet-printer-escpr2"],
    "04a9": ["cnijfilter2", "scangearmp2"],
    "04f9": ["printer-driver-brlaser"],
    "04e8": ["printer-driver-splix"],
    "0482": ["printer-driver-c2esp"],
}
VM_GUEST_PACKAGES = {
    "oracle": ["virtualbox-guest-x11", "virtualbox-guest-utils", "virtualbox-guest-dkms"],
    "vmware": ["xserver-xorg-video-vmware", "open-vm-tools", "open-vm-tools-desktop"],
    "kvm": ["spice-vdagent", "spice-webdavd"],
    "qemu": ["spice-vdagent", "spice-webdavd"],
    "microsoft": ["hyperv-daemons"],
    "xen": ["xen-utils-guest", "xe-guest-utilities"],
}
# Só ferramentas de anfitrião: inúteis se esta máquina não for um anfitrião KVM.
# virt-viewer, virt-manager e libvirt-clients ficam de fora: ligam a anfitriões remotos.
KVM_PACKAGES = ["qemu-system-x86", "qemu-system-common", "qemu-utils", "qemu-block-extra", "libvirt-daemon",
                "libvirt-daemon-system", "bridge-utils", "ovmf", "cpu-checker", "libguestfs-tools"]
KVM_FIRMWARE = ["qemu"]
# Pacote -> módulos do kernel que instala (para limpar /etc/modules e modules-load.d).
PKG_MODULES = {
    "virtualbox-guest-dkms": ["vboxguest", "vboxsf", "vboxvideo"],
    "virtualbox-guest-utils": ["vboxguest", "vboxsf"],
    "virtualbox-guest-x11": ["vboxvideo"],
    "open-vm-tools": ["vmw_vmci", "vmwgfx", "vsock", "vmw_balloon", "vmxnet3", "pvscsi"],
    "open-vm-tools-desktop": ["vmwgfx"],
    "xserver-xorg-video-vmware": ["vmwgfx"],
    "nvidia-kernel-dkms": ["nvidia", "nvidia_drm", "nvidia_modeset", "nvidia_uvm"],
    "nvidia-driver": ["nvidia", "nvidia_drm", "nvidia_modeset", "nvidia_uvm"],
    "broadcom-sta-dkms": ["wl"],
    "bcmwl-kernel-source": ["wl"],
    "hyperv-daemons": ["hv_vmbus", "hv_storvsc", "hv_netvsc", "hv_utils", "hv_balloon"],
}
# Família de firmware -> pacotes de driver: enquanto um estiver instalado, a família fica protegida.
FIRMWARE_DRIVERS = {
    "nvidia": ["nvidia-driver", "nvidia-kernel-dkms", "nvidia-driver-bin", "xserver-xorg-video-nvidia"],
    "amdgpu": ["xserver-xorg-video-amdgpu"],
    "radeon": ["xserver-xorg-video-ati", "xserver-xorg-video-radeon"],
    "i915": ["xserver-xorg-video-intel", "intel-media-va-driver", "intel-media-va-driver-non-free"],
    "brcm": ["broadcom-sta-dkms", "bcmwl-kernel-source"],
}
NVIDIA_VERSIONED = re.compile(
    r"^(nvidia-(driver|dkms|kernel-source|kernel-common|utils|compute-utils|headless-no-dkms|headless|firmware)"
    r"-\d+(-server|-open|-server-open)?|libnvidia-[a-z0-9-]+-\d+(-server)?|xserver-xorg-video-nvidia-\d+(-server)?)$")
VENDOR_LABELS = {"10de": "NVIDIA", "1002": "AMD", "8086": "Intel", "15ad": "VMware", "80ee": "VirtualBox",
                 "1af4": "KVM/QEMU", "14e4": "Broadcom", "056a": "Wacom", "03f0": "HP", "04b8": "Epson",
                 "04a9": "Canon", "04f9": "Brother", "04e8": "Samsung", "0482": "Kyocera"}
VM_LABELS = {"oracle": "VirtualBox", "vmware": "VMware", "kvm": "KVM/QEMU", "qemu": "KVM/QEMU",
             "microsoft": "Hyper-V", "xen": "Xen"}
FW_FILE_RE = re.compile(
    r"(?:Direct firmware load for|firmware:|loaded firmware(?: image)?)\s+(?:/(?:usr/)?lib/firmware/)?"
    r"([^\s:,]+\.(?:bin|fw|ucode|cis|dsp|elf|nvm|txt|sbin|zst|xz|pnvm|mbn|b\d\d|tlv))", re.I)


def detection_ok():
    return all(util.which(p) for p in ("lspci", "lsusb", "lsmod")) or (
        util.which("lspci") and util.which("lsusb") and util.which("kmod"))


def _pci(numeric=False):
    so = util.out([util.which("lspci") or "lspci", "-n" if numeric else "-nn"], timeout=15)
    return so.splitlines()


def scan_hardware():
    pci = set()
    for line in _pci():
        m = re.search(r"\[([0-9a-fA-F]{4}):[0-9a-fA-F]{4}\]", line)
        if m:
            pci.add(m.group(1).lower())
    by_class = {"03": set(), "02": set(), "04": set()}
    for line in _pci(True):
        m = re.match(r"\S+ ([0-9a-fA-F]{2})[0-9a-fA-F]{2}: ([0-9a-fA-F]{4}):", line)
        if m and m.group(1) in by_class:
            by_class[m.group(1)].add(m.group(2).lower())
    usb = set()
    for line in util.out([util.which("lsusb") or "lsusb"], timeout=15).splitlines():
        m = re.search(r"ID\s+([0-9a-fA-F]{4}):[0-9a-fA-F]{4}", line)
        if m:
            usb.add(m.group(1).lower())
    return {
        "dracut": _scan_dracut(), "pci": pci, "gpu": by_class["03"], "net": by_class["02"],
        "audio": by_class["04"], "usb": usb, "active_fw": _active_firmware(),
        "kvm": _kvm_host(), "guest": vm_guest(), "ok": bool(detection_ok()),
    }


def _modinfo_fw(mod):
    mi = util.which("modinfo")
    if not mi:
        return []
    return [l.strip() for l in util.out([mi, "-F", "firmware", mod], timeout=6).splitlines() if l.strip()]


def _scan_dracut():
    dirs = set()
    d = "/etc/dracut.conf.d"
    if not os.path.isdir(d):
        return dirs
    items_re = re.compile(r"install_items\+?=\s*[\"']([^\"']+)[\"']")
    drv_re = re.compile(r"add_drivers\+?=\s*[\"']([^\"']+)[\"']")
    mods = []
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".conf"):
            continue
        txt = util.read(os.path.join(d, fn))
        for m in items_re.finditer(txt):
            for tok in m.group(1).split():
                mm = re.match(r"^/(?:usr/)?lib/firmware/([^/]+)", tok.rstrip("/"))
                if mm:
                    dirs.add(mm.group(1))
        for m in drv_re.finditer(txt):
            mods += m.group(1).split()
    for mod in mods:
        for fw in _modinfo_fw(mod):
            top = _fw_top(fw)
            if top:
                dirs.add(top)
    return dirs


def _fw_top(fw):
    parts = [p for p in fw.strip().split("/") if p and p not in ("usr", "lib", "firmware")]
    return parts[0] if parts else None


def _bound(mod):
    dd = "/sys/module/%s/drivers" % mod
    try:
        for drv in os.listdir(dd):
            for e in os.listdir(os.path.join(dd, drv)):
                if ":" in e:
                    return True
    except OSError:
        pass
    return False


def loaded_modules():
    mods = []
    for line in util.read("/proc/modules").splitlines():
        if line.split():
            mods.append(line.split()[0])
    return mods


def _active_firmware():
    files = set()
    for mod in loaded_modules():
        if _bound(mod):
            files.update(_modinfo_fw(mod))
    log = util.out(["journalctl", "-k", "-b", "--no-pager", "-o", "short-monotonic"], timeout=20)
    if not log:
        log = util.out(["dmesg"], timeout=10)
    for line in log.splitlines():
        m = FW_FILE_RE.search(line)
        if m:
            files.add(m.group(1))
    return files


def _kvm_host():
    if os.path.exists("/dev/kvm"):
        return True
    mods = set(loaded_modules())
    return bool(mods & {"kvm_intel", "kvm_amd"})


def vm_guest():
    rc, so, _se = util.run(["systemd-detect-virt", "--vm"], timeout=6)
    v = so.strip().lower()
    if v and v != "none":
        return v
    if rc == 0 and v == "none":
        return "none"
    h = util.read("/sys/hypervisor/type").strip().lower()
    if h:
        return h
    for f in ("/sys/class/dmi/id/product_name", "/sys/class/dmi/id/sys_vendor", "/sys/class/dmi/id/bios_vendor"):
        val = util.read(f).strip().lower()
        for key, name in (("vmware", "vmware"), ("virtualbox", "oracle"), ("innotek", "oracle"), ("qemu", "kvm"),
                          ("kvm", "kvm"), ("microsoft", "microsoft"), ("hyper-v", "microsoft"), ("xen", "xen"),
                          ("parallels", "parallels")):
            if key in val:
                return name
    return "none"


# ------------------------------------------------------------------ firmware
def firmware_protection(hw):
    prot = set(PROTECTED_FIRMWARE_ALWAYS) | set(hw["dracut"])
    intel_class = {"i915": hw["gpu"], "xe": hw["gpu"], "iwlwifi": hw["net"], "intel": hw["net"]}
    for vid in hw["pci"]:
        for fam in PCI_VENDOR_FIRMWARE.get(vid, []):
            if vid == "8086" and fam in intel_class and "8086" not in intel_class[fam]:
                continue
            prot.add(fam)
    if hw["kvm"]:
        prot.update(KVM_FIRMWARE)
    for vid in hw["usb"]:
        prot.update(USB_VENDOR_FIRMWARE.get(vid, []))
    for fw in hw["active_fw"]:
        top = _fw_top(fw)
        if top:
            prot.add(top)
    return prot


def family_protected(family, prot):
    fl = family.lower()
    if family in prot:
        return True
    for p in prot:
        pl = p.lower()
        if not pl:
            continue
        if fl.startswith(pl) or (len(pl) >= 4 and pl in fl):
            return True
    return False


def firmware_root():
    for r in ("/usr/lib/firmware", "/lib/firmware"):
        if os.path.isdir(r):
            return os.path.realpath(r)
    return "/lib/firmware"


def firmware_owners():
    """{família: pacote} lendo as listas de ficheiros do dpkg (rápido, sem dpkg -S por família)."""
    owners = {}
    info = "/var/lib/dpkg/info"
    try:
        names = os.listdir(info)
    except OSError:
        return owners
    pre = ("/lib/firmware/", "/usr/lib/firmware/")
    for fn in names:
        if not fn.endswith(".list"):
            continue
        pkg = fn[:-5].split(":")[0]
        try:
            with open(os.path.join(info, fn), encoding="utf-8", errors="replace") as f:
                for line in f:
                    if line.startswith(pre):
                        rel = line.split("/firmware/", 1)[1].strip()
                        top = rel.split("/", 1)[0]
                        if top and "/" in rel:
                            owners.setdefault(top, pkg)
        except OSError:
            pass
    return owners


def driver_installed_for(family):
    inst = util.installed_packages()
    for pkg in FIRMWARE_DRIVERS.get(family, []):
        if pkg in inst:
            return pkg
    if family == "nvidia":
        for p in inst:
            if NVIDIA_VERSIONED.match(p):
                return p
    return None


def scan_firmware(hw=None):
    hw = hw or scan_hardware()
    root = firmware_root()
    try:
        fams = sorted(e.name for e in os.scandir(root) if e.is_dir(follow_symlinks=False))
    except OSError:
        fams = []
    sizes = util.du_many([os.path.join(root, f) for f in fams])
    owners = firmware_owners()
    prot = firmware_protection(hw) if hw["ok"] else set()
    res = []
    for fam in fams:
        size = sizes.get(os.path.join(root, fam), 0)
        if size <= 0:
            continue
        if not hw["ok"]:
            by = "detection"
        elif family_protected(fam, prot):
            by = "hardware"
        elif driver_installed_for(fam):
            by = "driver"
        else:
            by = None
        owner = owners.get(fam)
        res.append({"family": fam, "owner": owner, "temporary": bool(owner), "sizeBytes": size, "protectedBy": by})
    res.sort(key=lambda r: (r["protectedBy"] is not None, -r["sizeBytes"]))
    return res


# ------------------------------------------------------------------ drivers
def scan_drivers(hw=None):
    hw = hw or scan_hardware()
    inst = util.installed_packages()
    found = []
    if hw["ok"]:
        seen = set()

        def add(pkg, vendor):
            if pkg in inst and pkg not in seen:
                seen.add(pkg)
                sz, summ = inst[pkg][0], inst[pkg][1]
                found.append({"name": pkg, "description": summ, "vendor": vendor, "sizeBytes": sz})

        for vid, pkgs in PCI_VENDOR_PACKAGES.items():
            present = hw["gpu"] if vid == "8086" else hw["pci"]
            if vid in present:
                continue
            for p in pkgs:
                add(p, VENDOR_LABELS.get(vid, vid.upper()))
        if "10de" not in hw["pci"]:
            for p in sorted(inst):
                if NVIDIA_VERSIONED.match(p):
                    add(p, "NVIDIA")
        for vid, pkgs in USB_VENDOR_PACKAGES.items():
            if vid in hw["usb"]:
                continue
            for p in pkgs:
                add(p, VENDOR_LABELS.get(vid, vid.upper()))
        guest = hw["guest"]
        keep = {guest} | ({"qemu"} if guest == "kvm" else {"kvm"} if guest == "qemu" else set())
        for g, pkgs in VM_GUEST_PACKAGES.items():
            if g in keep:
                continue
            for p in pkgs:
                add(p, VM_LABELS.get(g, g))
        if not hw["kvm"]:
            for p in KVM_PACKAGES:
                add(p, "KVM/QEMU")
    return {"packages": found, "detectionOk": hw["ok"], "dkms": orphan_dkms(), "vmGuest": hw["guest"]}


DKMS_MODULE_PACKAGES = {
    "nvidia": ["nvidia-kernel-dkms", "nvidia-dkms", "nvidia-driver"],
    "vboxguest": ["virtualbox-guest-dkms"], "vboxhost": ["virtualbox", "virtualbox-dkms"],
    "broadcom-sta": ["broadcom-sta-dkms"], "wl": ["broadcom-sta-dkms", "bcmwl-kernel-source"],
    "bcmwl": ["bcmwl-kernel-source"], "v4l2loopback": ["v4l2loopback-dkms"], "zfs": ["zfs-dkms"],
    "spl": ["spl-dkms"], "bbswitch": ["bbswitch-dkms"], "tp_smapi": ["tp-smapi-dkms"],
    "tp-smapi": ["tp-smapi-dkms"],
}


def orphan_dkms():
    base = "/var/lib/dkms"
    res = []
    if not os.path.isdir(base):
        return res
    inst = util.installed_packages()
    for mod in sorted(os.listdir(base)):
        mdir = os.path.join(base, mod)
        if not os.path.isdir(mdir) or os.path.islink(mdir):
            continue
        for ver in sorted(os.listdir(mdir)):
            vdir = os.path.join(mdir, ver)
            if not os.path.isdir(vdir) or os.path.islink(vdir) or not re.match(r"^[0-9A-Za-z]", ver):
                continue
            if os.path.isdir("/usr/src/%s-%s" % (mod, ver)):
                continue
            cands = DKMS_MODULE_PACKAGES.get(mod, ["%s-dkms" % mod, mod, "linux-%s" % mod])
            if mod.startswith("nvidia"):
                cands = cands + [p for p in inst if NVIDIA_VERSIONED.match(p)]
            if any(c in inst for c in cands):
                continue
            kernels = []
            try:
                for e in os.scandir(vdir):
                    if e.is_dir() and re.match(r"^\d+\.\d+", e.name):
                        kernels.append(e.name)
            except OSError:
                pass
            if not kernels:
                continue
            res.append({"module": mod, "version": ver, "kernels": sorted(kernels),
                        "sizeBytes": util.tree_size(vdir)})
    return res
