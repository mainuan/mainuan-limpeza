#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""MAINUAN LIMPEZA - limpeza completa do sistema.

  mainuan-limpeza            versão avançada (todas as páginas)
  mainuan-limpeza --basico   versão básica: anel de saúde e uma limpeza padrão
  mainuan-limpeza --check    verificação dos avisos (sem janela; só notifica)
  mainuan-limpeza --notify TÍTULO TEXTO

Licença: GPL-3+.
"""
import os
import sys
import time
import signal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import util  # noqa: E402
import i18n  # noqa: E402

i18n.set_lang(i18n.chosen_lang() or i18n.detect_lang())
from i18n import t  # noqa: E402

HELP = """Usage: mainuan-limpeza [OPTIONS]

  --basico, --basic   open the basic version (one standard cleanup)
  --check             check whether a cleanup is due and notify (used by the alerts timer)
  --notify TITLE BODY send one desktop notification and exit
  --version           show the version
  -h, --help          show this help
"""

if "-h" in sys.argv or "--help" in sys.argv:
    print(HELP)
    sys.exit(0)
if "--version" in sys.argv:
    print("%s %s" % (util.APP_NAME, util.VERSION))
    sys.exit(0)
if "--check" in sys.argv:
    import alerts
    sys.exit(alerts.check())
if "--notify" in sys.argv:
    import alerts
    i = sys.argv.index("--notify")
    args = sys.argv[i + 1:i + 3]
    if len(args) != 2:
        print(HELP)
        sys.exit(2)
    err = alerts.notify(args[0], args[1])
    if err:
        sys.stderr.write("mainuan-limpeza: could not send the notification: %s\n" % err)
    sys.exit(1 if err else 0)

try:
    import ui_common as U  # noqa: E402
except ImportError:
    sys.stderr.write("MAINUAN LIMPEZA: PySide6 (python3-pyside6.qtwidgets) or PyQt5 is required.\n")
    sys.exit(1)
from ui_common import QtCore, QtGui, QtWidgets, Qt, T, Signal, label, button, make_icon, logo_pixmap  # noqa: E402
try:
    if U.QtCore.__name__.startswith("PySide6"):
        from PySide6 import QtNetwork  # noqa: E402
    else:
        from PyQt5 import QtNetwork  # noqa: E402
except ImportError:
    QtNetwork = None
QShortcut = getattr(QtGui, "QShortcut", None) or QtWidgets.QShortcut
import stats  # noqa: E402
import scans  # noqa: E402
import actions  # noqa: E402
import sysinfo  # noqa: E402
import categories as C  # noqa: E402
import pages as P  # noqa: E402
from dialogs import CleanDialog  # noqa: E402


def effective_dark():
    choice = i18n.load_settings().get("theme")
    if choice in ("dark", "light"):
        return choice == "dark"
    d = sysinfo.system_is_dark()
    return U.qt_is_dark() if d is None else d


# ======================================================================= base comum
class AppWindow(QtWidgets.QMainWindow):
    sig_line = Signal(str)
    sig_progress = Signal(float)

    def __init__(self):
        super().__init__()
        self.tasks = set()
        self.busy = False
        self.scanning = False
        self.rows = {c: [] for c in C.IDS}
        self.stats = stats.load()
        self.dark = U.DARK[0]

    # --------------------------------------------------------------- tarefas
    def run_task(self, fn, args, cb):
        task = U.Task(fn, args, cb, self)
        self.tasks.add(task)
        task.done.connect(self._task_done)
        task.finished.connect(lambda tt=task: self.tasks.discard(tt))
        task.start()

    def _task_done(self, task, res):
        try:
            task.cb(res)
        except Exception:  # noqa: BLE001
            import traceback
            traceback.print_exc()

    def set_busy(self, on):
        self.busy = on
        self.on_busy()

    def on_busy(self):
        pass

    # --------------------------------------------------------------- tema e idioma
    def toggle_theme(self):
        cur = U.DARK[0]
        want = not cur
        sysd = sysinfo.system_is_dark()
        sysd = U.qt_is_dark() if sysd is None else sysd
        i18n.save_settings(theme=None if want == sysd else ("dark" if want else "light"))
        self.apply_theme(want)

    def apply_theme(self, dark):
        U.set_theme(dark)
        self.dark = dark
        QtWidgets.QApplication.instance().setStyleSheet(U.build_qss())
        self.restyle()

    def check_theme(self):
        d = effective_dark()
        if d != U.DARK[0]:
            self.apply_theme(d)

    def set_language(self, lang):
        i18n.save_settings(language=lang)
        i18n.set_lang(lang)
        QtCore.QLocale.setDefault(QtCore.QLocale(i18n.qt_locale_name()))
        self.retranslate()

    def lang_combo(self):
        cmb = QtWidgets.QComboBox()
        for code in i18n.SUPPORTED:
            cmb.addItem(i18n.NAMES[code], code)
        cmb.setCurrentIndex(list(i18n.SUPPORTED).index(i18n.get_lang()))
        cmb.activated.connect(lambda _i, c=cmb: self.set_language(c.currentData()))
        return cmb

    # --------------------------------------------------------------- limpeza
    def confirm_clean(self, groups, kind, title, simple=False, body=None, after=None):
        if self.busy:
            return
        dlg = CleanDialog(self, groups, kind, title, simple, body)
        if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted or not dlg.result:
            return
        res = dlg.result
        out = res.get("results") or []
        ids = [g[0] for g in groups]
        freed = sum(r["freedBytes"] for r in out if r["ok"])
        items = sum(C.count_items(rows) for cid, rows in groups if any(r["id"] == cid and r["ok"] for r in out))
        if res.get("cancelled"):
            self.toast(t("auth.cancelled"))
        elif out and all(r["ok"] for r in out):
            self.toast(t("page.cleaned", size=util.fmt_size(freed), count=items))
        else:
            bad = [t(C.cat(r["id"])["titleKey"]) for r in out if not r["ok"]]
            self.toast(t("page.failed", name=", ".join(bad) or "—"), 7000)
        self.stats = stats.load()
        self.after_clean(ids)
        if after:
            after()

    def after_clean(self, ids):
        pass

    def toast(self, msg, ms=4500):
        self.set_status(msg, hide_ms=ms)

    def set_status(self, msg, frac=None, busy=False, hide_ms=0):
        pass


# ======================================================================= versão avançada
class NavButton(QtWidgets.QPushButton):
    def __init__(self, text, kind):
        super().__init__("  " + text)
        self.setObjectName("nav")
        self.kind = kind
        self.text_label = text
        self.badge = ""
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setIconSize(QtCore.QSize(20, 20))
        self.collapsed = False

    def set_badge(self, txt):
        self.badge = txt
        self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.badge and not self.collapsed:
            p = QtGui.QPainter(self)
            f = QtGui.QFont(self.font())
            f.setPointSizeF(max(7.0, f.pointSizeF() * 0.85))
            p.setFont(f)
            p.setPen(QtGui.QColor(T["ACCENT"] if self.isChecked() else T["MUTED"]))
            p.drawText(self.rect().adjusted(0, 0, -12, 0), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                       self.badge)
            p.end()


class MainWindow(AppWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(util.APP_NAME)
        self.storage = []
        self.cpu = sysinfo.CpuUsage()
        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        h = QtWidgets.QHBoxLayout(central)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        # ---- barra lateral recolhível (visual Mainuan)
        self.collapsed = False
        self.side = QtWidgets.QFrame()
        self.side.setObjectName("sidebar")
        sl = QtWidgets.QVBoxLayout(self.side)
        sl.setContentsMargins(0, 10, 0, 10)
        sl.setSpacing(2)
        self.b_toggle = QtWidgets.QPushButton()
        self.b_toggle.setObjectName("nav")
        self.b_toggle.setIconSize(QtCore.QSize(20, 20))
        self.b_toggle.clicked.connect(lambda _c=False: self.set_sidebar(not self.collapsed))
        sl.addWidget(self.b_toggle)
        head = QtWidgets.QHBoxLayout()
        head.setContentsMargins(12, 6, 8, 8)
        lg = QtWidgets.QLabel()
        lg.setPixmap(logo_pixmap(40))
        head.addWidget(lg)
        self.brand = label("")
        head.addWidget(self.brand)
        head.addStretch(1)
        sl.addLayout(head)

        self.stack = QtWidgets.QStackedWidget()
        self.p_over = P.OverviewPage(self)
        self.cat_pages = {cid: P.CategoryPage(self, cid) for cid in C.IDS}
        self.p_disk = P.DiskPage(self)
        self.p_hist = P.HistoryPage(self)
        self.p_alerts = P.AlertsPage(self)
        self.p_about = P.AboutPage(self)
        entries = [("overview", None, "app.tabs.overview.label", "dash", self.p_over, True)]
        for c in C.CATEGORIES:
            entries.append((c["id"], "app.groups.cleaning", c["labelKey"], c["icon"], self.cat_pages[c["id"]], False))
        entries += [("disk", "app.groups.analysis", "disk.title", "hdd", self.p_disk, True),
                    ("history", "app.groups.activity", "app.tabs.history.label", "history", self.p_hist, True),
                    ("alerts", "app.groups.activity", "alerts.title", "bell", self.p_alerts, True),
                    ("about", None, "nav.about", "info", self.p_about, True)]
        self.entries = entries
        navbox = QtWidgets.QWidget()
        nl = QtWidgets.QVBoxLayout(navbox)
        nl.setContentsMargins(0, 0, 0, 0)
        nl.setSpacing(1)
        self.nav = []
        self.group_labels = []
        self.ids = []
        last_group = None
        for i, (pid, grp, key, icon, page, wrap) in enumerate(entries):
            if grp and grp != last_group:
                gl = label("", "navgroup")
                gl.key = grp
                nl.addWidget(gl)
                self.group_labels.append(gl)
            if pid == "about":
                nl.addSpacing(8)
            last_group = grp
            b = NavButton(t(key), icon)
            b.key = key
            b.clicked.connect(lambda _c=False, n=i: self.goto(n))
            nl.addWidget(b)
            self.nav.append(b)
            self.ids.append(pid)
            self.stack.addWidget(U.scroll_wrap(page) if wrap else page)
        nl.addStretch(1)
        self.nav_scroll = QtWidgets.QScrollArea()
        self.nav_scroll.setWidgetResizable(True)
        self.nav_scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }"
                                      " QScrollArea > QWidget > QWidget { background: transparent; }")
        self.nav_scroll.setWidget(navbox)
        sl.addWidget(self.nav_scroll, 1)
        # idioma, tema e ambiente
        self.bottom = QtWidgets.QWidget()
        bl = QtWidgets.QVBoxLayout(self.bottom)
        bl.setContentsMargins(12, 6, 12, 0)
        bl.setSpacing(6)
        lr = QtWidgets.QHBoxLayout()
        self.lang_icon = QtWidgets.QLabel()
        lr.addWidget(self.lang_icon)
        self.cmb_lang = self.lang_combo()
        lr.addWidget(self.cmb_lang, 1)
        bl.addLayout(lr)
        er = QtWidgets.QHBoxLayout()
        self.b_theme = QtWidgets.QPushButton()
        self.b_theme.setObjectName("flat")
        self.b_theme.setIconSize(QtCore.QSize(18, 18))
        self.b_theme.clicked.connect(lambda _c=False: self.toggle_theme())
        er.addWidget(self.b_theme)
        env = sysinfo.environment_info()
        self.l_env = label("%s · %s · %s" % (env["desktopEnvironment"], env["displayProtocol"], util.VERSION), "small")
        er.addWidget(self.l_env, 1)
        bl.addLayout(er)
        sl.addWidget(self.bottom)
        self.b_theme_small = QtWidgets.QPushButton()
        self.b_theme_small.setObjectName("flat")
        self.b_theme_small.setIconSize(QtCore.QSize(18, 18))
        self.b_theme_small.clicked.connect(lambda _c=False: self.toggle_theme())
        sl.addWidget(self.b_theme_small, 0, Qt.AlignmentFlag.AlignHCenter)
        h.addWidget(self.side)

        right = QtWidgets.QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        right.addWidget(self.stack, 1)
        self.status = QtWidgets.QFrame()
        self.status.setObjectName("statusbar")
        stl = QtWidgets.QHBoxLayout(self.status)
        stl.setContentsMargins(20, 8, 20, 8)
        stl.setSpacing(14)
        self.st_label = label("", None)
        stl.addWidget(self.st_label, 1)
        self.st_bar = QtWidgets.QProgressBar()
        self.st_bar.setRange(0, 100)
        self.st_bar.setTextVisible(False)
        self.st_bar.setFixedWidth(240)
        stl.addWidget(self.st_bar)
        self.status.hide()
        right.addWidget(self.status)
        h.addLayout(right, 1)
        self.hide_timer = QtCore.QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self.status.hide)
        self.sig_progress.connect(self._on_progress)

        self._shortcuts()
        self.set_sidebar(False)
        self.restyle()
        self.retranslate()
        self.goto(0)
        self.initial_size()
        self.tick_n = 0
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(3000)
        QtCore.QTimer.singleShot(200, self.start_scan)
        QtCore.QTimer.singleShot(300, self.tick)

    # --------------------------------------------------------------- atalhos
    def _shortcuts(self):
        def sc(seq, fn):
            s = QShortcut(QtGui.QKeySequence(seq), self)
            s.setContext(Qt.ShortcutContext.WindowShortcut)
            s.activated.connect(fn)

        sc("F1", lambda: self.goto_id("about"))
        sc("Ctrl+Q", self.close)
        sc("F5", self.rescan_current)
        sc("Ctrl+R", self.rescan_current)
        sc("Ctrl+Tab", lambda: self.goto((self.stack.currentIndex() + 1) % len(self.nav)))
        sc("Ctrl+Shift+Tab", lambda: self.goto((self.stack.currentIndex() - 1) % len(self.nav)))
        sc("Ctrl+Backtab", lambda: self.goto((self.stack.currentIndex() - 1) % len(self.nav)))
        sc("Ctrl+A", lambda: self._cur_cat() and self._cur_cat().select_all_toggle())
        sc("Ctrl+Shift+A", lambda: self._cur_cat() and self._cur_cat().select_safe())
        sc("Ctrl+Return", lambda: self._cur_cat() and self._cur_cat().clean_selection())
        sc("Ctrl+Enter", lambda: self._cur_cat() and self._cur_cat().clean_selection())
        sc("Ctrl+I", self._toggle_notes)
        sc("Ctrl+E", self.p_hist.export_csv)

    def _cur_cat(self):
        pid = self.ids[self.stack.currentIndex()]
        return self.cat_pages.get(pid)

    def _toggle_notes(self):
        pid = self.ids[self.stack.currentIndex()]
        if pid in self.cat_pages:
            self.cat_pages[pid].toggle_notes()
        elif pid == "history":
            self.p_hist.b_notes.toggle()

    def rescan_current(self):
        pid = self.ids[self.stack.currentIndex()]
        if pid in self.cat_pages:
            self.rescan_category(pid)
        elif pid == "disk":
            self.p_disk.load()
        else:
            self.start_scan()

    # --------------------------------------------------------------- barra lateral
    def set_sidebar(self, collapsed):
        self.collapsed = collapsed
        self.side.setFixedWidth(64 if collapsed else 268)
        self.brand.setVisible(not collapsed)
        self.bottom.setVisible(not collapsed)
        self.b_theme_small.setVisible(collapsed)
        for gl in self.group_labels:
            gl.setVisible(not collapsed)
        for b in self.nav + [self.b_toggle]:
            b.setProperty("collapsed", collapsed)
            b.style().unpolish(b)
            b.style().polish(b)
        for b in self.nav:
            b.collapsed = collapsed
            b.setText("" if collapsed else "  " + b.text_label)
            b.setToolTip(b.text_label)
        self.b_toggle.setText("" if collapsed else "  " + t("nav.collapse"))
        self.b_toggle.setToolTip(t("nav.expand") if collapsed else t("nav.collapse"))

    def _avail(self):
        scr = self.screen() or QtWidgets.QApplication.primaryScreen()
        return scr.availableGeometry()

    def initial_size(self):
        a = self._avail()
        wayland = os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland"
        mw, mh = 60, (140 if wayland else 100)
        self.setMinimumSize(min(900, a.width() - mw), min(560, a.height() - mh))
        self.resize(min(1320, a.width() - mw), min(880, a.height() - mh))
        self.move(a.left() + (a.width() - self.width()) // 2, a.top() + (a.height() - self.height()) // 2)

    def fit_to_screen(self):
        a = self._avail()
        fg = self.frameGeometry()
        w = min(self.width(), a.width() - 20 - (fg.width() - self.width()))
        hh = min(self.height(), a.height() - 20 - (fg.height() - self.height()))
        if (w, hh) != (self.width(), self.height()):
            self.resize(w, hh)
            fg = self.frameGeometry()
        x = max(a.left() + 10, min(fg.x(), a.right() - fg.width() - 9))
        y = max(a.top() + 10, min(fg.y(), a.bottom() - fg.height() - 9))
        if (x, y) != (fg.x(), fg.y()):
            self.move(x, y)

    # --------------------------------------------------------------- tema / idioma
    def restyle(self):
        self.brand.setText("<b>MAINUAN</b><br><span style='color:%s'>LIMPEZA</span>" % T["ACCENT"])
        for b in self.nav:
            b.setIcon(make_icon(b.kind))
        self.b_toggle.setIcon(make_icon("menu"))
        ic = QtGui.QIcon(U.draw_pixmap("sun" if U.DARK[0] else "moon", T["TEXT"], 18))
        self.b_theme.setIcon(ic)
        self.b_theme_small.setIcon(ic)
        self.lang_icon.setPixmap(U.draw_pixmap("globe", T["MUTED"], 16))
        for p in [self.p_over, self.p_disk, self.p_hist, self.p_alerts, self.p_about] + list(self.cat_pages.values()):
            p.on_theme()
        self.update_badges()

    def retranslate(self):
        self.setWindowTitle(util.APP_NAME)
        for b in self.nav:
            b.text_label = t(b.key)
        for gl in self.group_labels:
            gl.setText(t(gl.key).upper())
        self.set_sidebar(self.collapsed)
        tip = t("sidebar.switchToLight") if U.DARK[0] else t("sidebar.switchToDark")
        self.b_theme.setToolTip(tip)
        self.b_theme_small.setToolTip(tip)
        self.cmb_lang.setToolTip(t("sidebar.language"))
        self.cmb_lang.blockSignals(True)
        self.cmb_lang.setCurrentIndex(list(i18n.SUPPORTED).index(i18n.get_lang()))
        self.cmb_lang.blockSignals(False)
        for p in [self.p_over, self.p_disk, self.p_hist, self.p_alerts, self.p_about] + list(self.cat_pages.values()):
            p.retranslate()
        self.update_badges()

    # --------------------------------------------------------------- navegação
    def goto(self, n):
        self.nav[n].setChecked(True)
        self.stack.setCurrentIndex(n)
        w = self.stack.currentWidget()
        if isinstance(w, QtWidgets.QScrollArea):
            w.verticalScrollBar().setValue(0)

    def goto_id(self, pid):
        if pid in self.ids:
            self.goto(self.ids.index(pid))

    def update_badges(self):
        for b, pid in zip(self.nav, self.ids):
            if pid in self.cat_pages:
                s = C.total(self.rows.get(pid, []), "safe")
                b.set_badge("" if self.scanning else (util.fmt_size(s) if s > 0 else "—"))
            elif pid == "history":
                b.set_badge(str(len(self.stats["activity"])))

    # --------------------------------------------------------------- estado
    def set_status(self, msg, frac=None, busy=False, hide_ms=0):
        self.hide_timer.stop()
        if not msg:
            self.status.hide()
            return
        self.st_label.setText(msg)
        self.status.show()
        if busy:
            self.st_bar.setRange(0, 0)
            self.st_bar.show()
        elif frac is not None:
            self.st_bar.setRange(0, 100)
            self.st_bar.setValue(int(frac))
            self.st_bar.show()
        else:
            self.st_bar.hide()
        if hide_ms:
            self.hide_timer.start(hide_ms)

    def _on_progress(self, frac):
        if self.scanning:
            self.set_status(t("shell.scanning"), frac * 100)

    def on_busy(self):
        for p in self.cat_pages.values():
            p._sel_changed()
        self.p_over.refresh()

    # --------------------------------------------------------------- análises
    def start_scan(self):
        if self.scanning:
            return
        self.scanning = True
        for cid, p in self.cat_pages.items():
            p.populate(self.rows.get(cid, []), loading=not self.rows.get(cid))
        self.update_badges()
        self.p_over.refresh()
        self.set_status(t("shell.scanning"), 0)
        self.run_task(C.scan_all, (self.sig_progress.emit,), self._scan_done)
        self.run_task(scans.scan_storage, (), lambda s: self.p_over.set_storage(s if isinstance(s, list) else []))

    def _scan_done(self, res):
        self.scanning = False
        if isinstance(res, dict) and not res.get("__exc__"):
            self.rows.update(res)
        stats.record_scan()
        self.stats = stats.load()
        for cid, p in self.cat_pages.items():
            p.populate(self.rows.get(cid, []), keep=False)
        self.update_badges()
        self.p_over.refresh()
        self.p_hist.refresh()
        self.toast(t("shell.scanDone"), 2500)

    def rescan_category(self, cid, quiet=False):
        if cid == "snapshots" and not quiet:
            self.load_snapshots()
            return
        page = self.cat_pages[cid]
        if not quiet:
            page.populate([], loading=True)
            self.set_status(t("page.scanning"), busy=True)

        def done(rows):
            self.rows[cid] = rows if isinstance(rows, list) else []
            page.populate(self.rows[cid])
            self.update_badges()
            self.p_over.refresh()
            if not quiet:
                self.toast(t("shell.scanDone"), 2000)

        self.run_task(C.scan_one, (cid,), done)

    def load_snapshots(self):
        st = C.SNAP_STATE
        if st["loading"]:
            return
        st["loading"] = True
        st["failed"] = False
        self.cat_pages["snapshots"].update_snapshot_state()

        def done(res):
            st["loading"] = False
            if isinstance(res, tuple):
                ok, snaps, targets, cancelled = res
            else:
                ok, snaps, targets, cancelled = False, [], [], False
            if ok:
                st.update(loaded=True, failed=False, listedAt=time.time(), rows=C.snapshot_rows(snaps), targets=targets)
            else:
                st["failed"] = True
                if cancelled:
                    self.toast(t("auth.cancelled"))
            self.rows["snapshots"] = list(st["rows"])
            self.cat_pages["snapshots"].populate(self.rows["snapshots"])
            self.update_badges()
            self.p_over.refresh()

        self.run_task(actions.snapshot_list, (), done)

    def create_snapshot(self, target, comment, cb):
        def done(res):
            ok = isinstance(res, tuple) and res[0]
            cb(ok)
            if ok:
                C.SNAP_STATE["loaded"] = False
                self.load_snapshots()

        self.run_task(actions.snapshot_create, (target["tool"], target["config"], comment), done)

    def after_clean(self, ids):
        for cid in ids:
            if cid == "snapshots":
                C.SNAP_STATE["loaded"] = False
                self.load_snapshots()
            else:
                self.rescan_category(cid, quiet=True)
        self.update_badges()
        self.p_over.refresh()
        self.p_hist.refresh()

    def run_action(self, kind):
        if kind == "quick":
            groups = [(cid, [x for x in self.rows.get(cid, []) if x["risk"] == "safe"]) for cid in ("trash", "cache")]
            title, body = t("dashboard.quickClean.confirmTitle"), t("dashboard.quickClean.confirmBody")
        else:
            groups = [(cid, [x for x in self.rows.get(cid, []) if x["risk"] == "safe"]) for cid in C.IDS]
            title, body = t("dashboard.fullClean.confirmTitle"), t("dashboard.fullClean.confirmBody")
        groups = [g for g in groups if g[1]]
        if groups:
            self.confirm_clean(groups, kind, title, simple=True, body=body)

    # --------------------------------------------------------------- ciclo
    def tick(self):
        self.tick_n += 1
        self.check_theme()
        if self.ids[self.stack.currentIndex()] == "overview":
            self.run_task(sysinfo.system_info, (self.cpu,),
                          lambda si: isinstance(si, dict) and "distro" in si and self.p_over.set_sysinfo(si))

    def closeEvent(self, e):
        if self.busy:
            e.ignore()
            return
        super().closeEvent(e)


# ======================================================================= versão básica
class BasicWindow(AppWindow):
    def __init__(self, open_advanced):
        super().__init__()
        self.open_advanced = open_advanced
        self.setWindowTitle(util.APP_NAME)
        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        lay = QtWidgets.QVBoxLayout(central)
        lay.setContentsMargins(18, 16, 18, 12)
        lay.setSpacing(12)
        self.h_title, self.h_desc = QtWidgets.QLabel(util.APP_NAME), QtWidgets.QLabel()
        self.b_rescan = button("", "herobtn", "refresh")
        self.b_rescan.clicked.connect(lambda _c=False: self.start_scan())
        self.hero, self.hero_icon = P.hero("sparkle", self.h_title, self.h_desc, [self.b_rescan])
        lay.addWidget(self.hero)
        mid = QtWidgets.QFrame()
        mid.setObjectName("card")
        mh = QtWidgets.QHBoxLayout(mid)
        mh.setContentsMargins(26, 18, 26, 18)
        mh.setSpacing(30)
        mh.addStretch(1)
        self.ring = U.HealthRing(190, 14, t("dashboard.health"))
        mh.addWidget(self.ring)
        mv = QtWidgets.QVBoxLayout()
        mv.setSpacing(8)
        mv.addStretch(1)
        self.l_ready = label("", "h2")
        self.l_items = label("", "muted")
        self.b_clean = button("", "primary")
        self.b_clean.setMinimumWidth(200)
        self.b_clean.setMinimumHeight(40)
        self.b_clean.clicked.connect(self.clean)
        self.l_last = label("", "small")
        mv.addWidget(self.l_ready)
        mv.addWidget(self.l_items)
        mv.addSpacing(6)
        mv.addWidget(self.b_clean, 0, Qt.AlignmentFlag.AlignLeft)
        mv.addWidget(self.l_last)
        mv.addStretch(1)
        mh.addLayout(mv)
        mh.addStretch(1)
        lay.addWidget(mid, 1)
        foot = QtWidgets.QHBoxLayout()
        self.b_theme = QtWidgets.QPushButton()
        self.b_theme.setObjectName("flat")
        self.b_theme.setIconSize(QtCore.QSize(18, 18))
        self.b_theme.clicked.connect(lambda _c=False: self.toggle_theme())
        foot.addWidget(self.b_theme)
        self.cmb_lang = self.lang_combo()
        foot.addWidget(self.cmb_lang)
        env = sysinfo.environment_info()
        foot.addWidget(label("%s · %s · %s" % (env["desktopEnvironment"], env["displayProtocol"], util.VERSION),
                             "small"))
        foot.addStretch(1)
        self.b_adv = button("", None, "external")
        self.b_adv.clicked.connect(lambda _c=False: self.open_advanced(self))
        foot.addWidget(self.b_adv)
        lay.addLayout(foot)
        self.st = label("", "small")
        lay.addWidget(self.st)
        self.st_timer = QtCore.QTimer(self)
        self.st_timer.setSingleShot(True)
        self.st_timer.timeout.connect(lambda: self.st.setText(""))
        self.restyle()
        self.retranslate()
        a = (self.screen() or QtWidgets.QApplication.primaryScreen()).availableGeometry()
        self.resize(min(820, a.width() - 40), min(500, a.height() - 80))
        self.move(a.left() + (a.width() - self.width()) // 2, a.top() + (a.height() - self.height()) // 2)
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.check_theme)
        self.timer.start(3000)
        QtCore.QTimer.singleShot(200, self.start_scan)

    def safe_groups(self):
        groups = [(cid, [x for x in self.rows.get(cid, []) if x["risk"] == "safe"]) for cid in C.IDS]
        return [g for g in groups if g[1]]

    def restyle(self):
        self.hero_icon.setPixmap(U.badge_pixmap("sparkle", 52, glass=True))
        self.b_rescan.setIcon(QtGui.QIcon(U.draw_pixmap("refresh", "#016E77", 18)))
        self.b_theme.setIcon(QtGui.QIcon(U.draw_pixmap("sun" if U.DARK[0] else "moon", T["TEXT"], 18)))
        self.b_adv.setIcon(QtGui.QIcon(U.draw_pixmap("external", T["TEXT"], 18)))
        self.ring.update()

    def retranslate(self):
        self.h_desc.setText(t("basic.subtitle"))
        self.b_rescan.setText(t("shell.rescan"))
        self.b_clean.setText(t("basic.clean"))
        self.b_adv.setText(t("basic.openAdvanced"))
        self.ring.caption = t("dashboard.health")
        self.b_theme.setToolTip(t("sidebar.switchToLight") if U.DARK[0] else t("sidebar.switchToDark"))
        self.refresh()

    def set_status(self, msg, frac=None, busy=False, hide_ms=0):
        self.st.setText(msg or "")
        if hide_ms:
            self.st_timer.start(hide_ms)

    def on_busy(self):
        self.refresh()

    def refresh(self):
        groups = self.safe_groups()
        rows = [x for _c, r in groups for x in r]
        safe = C.total(rows)
        self.ring.set_score(C.health_score(safe), self.scanning)
        if self.scanning:
            self.l_ready.setText(t("page.scanning"))
            self.l_items.setText("")
        else:
            self.l_ready.setText(t("basic.ready", size=util.fmt_size(safe)) if safe > 0 else t("basic.nothing"))
            self.l_items.setText(t("basic.items", count=C.count_items(rows), categories=len(groups)))
        self.b_clean.setEnabled(bool(rows) and not self.scanning and not self.busy)
        last = next((a for a in self.stats["activity"] if a.get("ok")), None)
        self.l_last.setText(t("basic.lastClean", when=P.rel_time(last["atUnix"]), size=util.fmt_size(last["bytes"]))
                            if last else t("basic.neverCleaned"))

    def start_scan(self):
        if self.scanning:
            return
        self.scanning = True
        self.refresh()
        self.run_task(C.scan_all, (), self._done)

    def _done(self, res):
        self.scanning = False
        if isinstance(res, dict) and not res.get("__exc__"):
            self.rows.update(res)
        stats.record_scan()
        self.stats = stats.load()
        self.refresh()

    def clean(self):
        groups = self.safe_groups()
        if not groups:
            return
        rows = [x for _c, r in groups for x in r]
        self.confirm_clean(groups, "full", t("basic.confirmTitle"), simple=True,
                           body=t("basic.confirmBody", size=util.fmt_size(C.total(rows))))

    def after_clean(self, ids):
        self.start_scan()


# ======================================================================= instância única
SERVER = "mainuan-limpeza-%d" % os.getuid()


def notify_running(mode):
    if QtNetwork is None:
        return False
    sock = QtNetwork.QLocalSocket()
    sock.connectToServer(SERVER)
    if not sock.waitForConnected(400):
        return False
    sock.write(mode.encode())
    sock.flush()
    sock.waitForBytesWritten(400)
    sock.disconnectFromServer()
    return True


class Controller(QtCore.QObject):
    def __init__(self, mode):
        super().__init__()
        self.win = None
        self.mode = mode
        self.server = None
        if QtNetwork is not None:
            QtNetwork.QLocalServer.removeServer(SERVER)
            self.server = QtNetwork.QLocalServer(self)
            self.server.newConnection.connect(self._incoming)
            self.server.listen(SERVER)
        self.open(mode)

    def _incoming(self):
        c = self.server.nextPendingConnection()
        if c is None:
            return
        c.waitForReadyRead(300)
        want = bytes(c.readAll()).decode(errors="ignore").strip() or "advanced"
        c.disconnectFromServer()
        if self.win is None:
            self.open(want)
            return
        if want != self.mode:
            self.win.toast(t("basic.otherVersion"), 6000)
        self.win.showNormal()
        self.win.raise_()
        self.win.activateWindow()

    def open(self, mode):
        self.mode = mode
        if mode == "basic":
            self.win = BasicWindow(self.switch_to_advanced)
        else:
            self.win = MainWindow()
        self.win.show()
        if isinstance(self.win, MainWindow):
            QtCore.QTimer.singleShot(80, self.win.fit_to_screen)
            QtCore.QTimer.singleShot(400, self.win.fit_to_screen)

    def switch_to_advanced(self, basic):
        if basic.busy:
            return
        basic.hide()
        self.mode = "advanced"
        self.win = MainWindow()
        self.win.show()
        QtCore.QTimer.singleShot(80, self.win.fit_to_screen)
        basic.deleteLater()


def main():
    mode = "basic" if ("--basico" in sys.argv or "--basic" in sys.argv) else "advanced"
    QtWidgets.QApplication.setApplicationName(util.APP_ID)
    app = QtWidgets.QApplication([a for a in sys.argv if a not in ("--basico", "--basic")])
    app.setApplicationDisplayName(util.APP_NAME)
    app.setDesktopFileName(util.APP_ID)
    if notify_running(mode):
        return 0
    QtCore.QLocale.setDefault(QtCore.QLocale(i18n.qt_locale_name()))
    U.set_font(U.pick_font())
    U.set_theme(effective_dark())
    app.setStyleSheet(U.build_qss())
    app.setWindowIcon(QtGui.QIcon(logo_pixmap(256)))
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    ctl = Controller(mode)
    rc = app.exec()
    del ctl
    return rc


if __name__ == "__main__":
    sys.exit(main())
