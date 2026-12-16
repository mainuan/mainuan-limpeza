#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""MAINUAN LIMPEZA - páginas da versão avançada.

Licença: GPL-3+.
"""
import os
import time

import util
import stats
import scans
import alerts
import actions
import i18n
import categories as C
import ui_common as U
from i18n import t
from ui_common import QtCore, QtGui, QtWidgets, Qt, T, label, card, button


def fmt(n):
    return util.fmt_size(n)


def rel_time(ts):
    if not ts:
        return t("dashboard.never")
    d = time.time() - ts
    if d < 45:
        return t("rel.now")
    for key, sec in (("rel.years", 31536000), ("rel.months", 2592000), ("rel.weeks", 604800), ("rel.days", 86400),
                     ("rel.hours", 3600), ("rel.minutes", 60)):
        if d >= sec:
            return t(key, count=int(round(d / sec)) or 1)
    return t("rel.now")


def fmt_dt(ts, with_secs=False):
    loc = QtCore.QLocale(i18n.qt_locale_name())
    dt = QtCore.QDateTime.fromSecsSinceEpoch(int(ts))
    return loc.toString(dt, "dd/MM/yyyy HH:mm" + (":ss" if with_secs else ""))


def fmt_dur(ms):
    if ms < 1000:
        return "%d ms" % ms
    if ms < 60000:
        return ("%.1f s" % (ms / 1000.0)).replace(".", "," if i18n.get_lang() != "en" else ".")
    return "%d min %d s" % (ms // 60000, (ms % 60000) // 1000)


def hero(icon, title_w, desc_w, right_widgets=()):
    """Faixa principal com o gradiente Mainuan: ícone, título, descrição e botões à direita."""
    f = card("hero")
    h = QtWidgets.QHBoxLayout(f)
    h.setContentsMargins(22, 18, 22, 18)
    h.setSpacing(16)
    ic = QtWidgets.QLabel()
    ic.setPixmap(U.badge_pixmap(icon, 52, glass=True))
    h.addWidget(ic, 0, Qt.AlignmentFlag.AlignVCenter)
    v = QtWidgets.QVBoxLayout()
    v.setSpacing(2)
    title_w.setObjectName("h1")
    desc_w.setObjectName("herosub")
    desc_w.setWordWrap(True)
    v.addWidget(title_w)
    v.addWidget(desc_w)
    h.addLayout(v, 1)
    for w in right_widgets:
        h.addWidget(w, 0, Qt.AlignmentFlag.AlignVCenter)
    return f, ic


def section_title(text):
    return label(text.upper(), "caps")


# ======================================================================= página de categoria
class CategoryPage(QtWidgets.QWidget):
    EMPTY = {"cache": "cacheView.empty", "flatpak": "flatpakView.empty", "apps": "appsView.empty",
             "temp": "tempView.empty"}

    def __init__(self, main, cid):
        super().__init__()
        self.main = main
        self.cid = cid
        self.defn = C.cat(cid)
        self.rows = []
        self.loading = True
        self.checked_ids = None
        self.risk_filter = None
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 14)
        lay.setSpacing(12)

        self.h_title, self.h_desc = QtWidgets.QLabel(), QtWidgets.QLabel()
        self.b_notes = button("", "heroghost", "eye")
        self.b_notes.setCheckable(True)
        self.b_notes.toggled.connect(self._toggle_notes)
        self.b_rescan = button("", "herobtn", "refresh")
        self.b_rescan.clicked.connect(lambda _c=False: self.main.rescan_category(self.cid))
        self.hero, self.hero_icon = hero(self.defn["icon"], self.h_title, self.h_desc, [self.b_notes, self.b_rescan])
        lay.addWidget(self.hero)

        # notas: conceito, o que se mantém, comando equivalente e permissões
        self.notes = card()
        nl = QtWidgets.QGridLayout(self.notes)
        nl.setContentsMargins(18, 14, 18, 14)
        nl.setHorizontalSpacing(22)
        nl.setVerticalSpacing(6)
        self.n_t1, self.n_t2, self.n_t3 = section_title(""), section_title(""), section_title("")
        self.n_concept, self.n_keep = label("", None, True), label("", None, True)
        self.n_cmd = label("", "mono", True)
        self.n_cmd.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.n_perm = label("", "muted", True)
        nl.addWidget(self.n_t1, 0, 0)
        nl.addWidget(self.n_t2, 0, 1)
        nl.addWidget(self.n_concept, 1, 0)
        nl.addWidget(self.n_keep, 1, 1)
        nl.addWidget(self.n_t3, 2, 0, 1, 2)
        nl.addWidget(self.n_cmd, 3, 0, 1, 2)
        nl.addWidget(self.n_perm, 4, 0, 1, 2)
        nl.setColumnStretch(0, 1)
        nl.setColumnStretch(1, 1)
        self.notes.hide()
        lay.addWidget(self.notes)

        self.extra = None
        if cid == "logs":
            self.extra = self._journal_card()
        elif cid == "snapshots":
            self.extra = self._snapshot_card()
        if self.extra is not None:
            lay.addWidget(self.extra)

        # barra de ferramentas: filtros, pesquisa e resumo
        tb = card()
        tl = QtWidgets.QHBoxLayout(tb)
        tl.setContentsMargins(12, 8, 12, 8)
        tl.setSpacing(8)
        self.chips = []
        grp = QtWidgets.QButtonGroup(self)
        grp.setExclusive(True)
        for risk in (None, "safe", "review"):
            b = QtWidgets.QPushButton()
            b.setObjectName("chip")
            b.setCheckable(True)
            b.risk = risk
            grp.addButton(b)
            b.clicked.connect(lambda _c=False, r=risk: self._set_filter(r))
            tl.addWidget(b)
            self.chips.append(b)
        self.chips[0].setChecked(True)
        self.search = QtWidgets.QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(280)
        self.search.textChanged.connect(lambda _s: self._apply_filter())
        tl.addWidget(self.search)
        self.b_export = None
        if cid == "apps":
            self.b_export = button("", None, "export")
            self.b_export.clicked.connect(self._export)
            tl.addWidget(self.b_export)
        tl.addStretch(1)
        self.l_summary = label("", "muted")
        tl.addWidget(self.l_summary)
        lay.addWidget(tb)

        self.table = U.RowsTable()
        self.table.setup([t(h) for h in self.defn["headers"]])
        self.table.selection_changed.connect(self._sel_changed)
        lay.addWidget(self.table, 1)
        self.empty = label("", "muted")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setMinimumHeight(120)
        lay.addWidget(self.empty, 1)
        self.empty.hide()

        foot = card("footer")
        fl = QtWidgets.QHBoxLayout(foot)
        fl.setContentsMargins(14, 8, 10, 8)
        fl.setSpacing(8)
        self.l_sel = label("", None)
        fl.addWidget(self.l_sel, 1)
        self.b_safe = button("")
        self.b_safe.clicked.connect(lambda _c=False: self.select_safe())
        self.b_none = button("")
        self.b_none.clicked.connect(lambda _c=False: self.table.set_checked(lambda r: False))
        self.b_clean = button("", "primary")
        self.b_clean.clicked.connect(lambda _c=False: self.clean_selection())
        fl.addWidget(self.b_safe)
        fl.addWidget(self.b_none)
        fl.addWidget(self.b_clean)
        lay.addWidget(foot)
        self.retranslate()

    # --------------------------------------------------------------- cartões extra
    def _journal_card(self):
        f = card()
        h = QtWidgets.QHBoxLayout(f)
        h.setContentsMargins(16, 10, 16, 10)
        h.setSpacing(10)
        self.j_title = label("", "h3")
        h.addWidget(self.j_title)
        self.j_time = QtWidgets.QPushButton()
        self.j_size = QtWidgets.QPushButton()
        for b in (self.j_time, self.j_size):
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setAutoExclusive(True)
            h.addWidget(b)
        self.j_time.setChecked(C.JOURNAL["mode"] == "time")
        self.j_size.setChecked(C.JOURNAL["mode"] == "size")
        self.j_val = QtWidgets.QComboBox()
        h.addWidget(self.j_val)
        self.j_est = label("", "muted")
        h.addWidget(self.j_est, 1)
        self.j_time.clicked.connect(lambda _c=False: self._journal_mode("time"))
        self.j_size.clicked.connect(lambda _c=False: self._journal_mode("size"))
        self.j_val.activated.connect(self._journal_val)
        self.journal = None
        return f

    def _fill_journal_values(self):
        self.j_val.blockSignals(True)
        self.j_val.clear()
        vals = C.JOURNAL_DAYS if C.JOURNAL["mode"] == "time" else C.JOURNAL_SIZES
        for v in vals:
            self.j_val.addItem(t("journal.days", count=v) if C.JOURNAL["mode"] == "time" else fmt(v * C.MIB), v)
        if C.JOURNAL["value"] in vals:
            self.j_val.setCurrentIndex(vals.index(C.JOURNAL["value"]))
        self.j_val.blockSignals(False)

    def _journal_mode(self, mode):
        C.JOURNAL["mode"] = mode
        C.JOURNAL["value"] = 7 if mode == "time" else 500
        self._fill_journal_values()
        self._journal_changed()

    def _journal_val(self, _i):
        C.JOURNAL["value"] = int(self.j_val.currentData())
        self._journal_changed()

    def _journal_changed(self):
        self.update_texts()
        self.main.rescan_category("logs", quiet=True)

    def set_journal_estimate(self, rows):
        if self.cid != "logs":
            return
        if rows and rows[0]["risk"] == "safe":
            self.j_est.setText(t("journal.estimate", size=fmt(rows[0]["sizeBytes"])))
        elif rows:
            self.j_est.setText(t("journal.unknownNote"))
        else:
            self.j_est.setText(t("journal.nothing"))

    def _snapshot_card(self):
        f = card()
        v = QtWidgets.QVBoxLayout(f)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(10)
        r1 = QtWidgets.QHBoxLayout()
        self.s_state = label("", "muted", True)
        r1.addWidget(self.s_state, 1)
        self.s_show = button("", "primary", "lock")
        self.s_show.clicked.connect(lambda _c=False: self.main.load_snapshots())
        r1.addWidget(self.s_show)
        v.addLayout(r1)
        self.s_create_box = U.plain()
        r2 = QtWidgets.QHBoxLayout(self.s_create_box)
        r2.setContentsMargins(0, 0, 0, 0)
        r2.setSpacing(8)
        self.s_where_l = label("", None)
        self.s_where = QtWidgets.QComboBox()
        self.s_comment = QtWidgets.QLineEdit()
        self.s_comment.setMaxLength(120)
        self.s_create = button("", None, "camera")
        self.s_create.clicked.connect(self._create_snapshot)
        r2.addWidget(self.s_where_l)
        r2.addWidget(self.s_where)
        r2.addWidget(self.s_comment, 1)
        r2.addWidget(self.s_create)
        v.addWidget(self.s_create_box)
        self.s_create_box.hide()
        return f

    def update_snapshot_state(self):
        st = C.SNAP_STATE
        if st["loading"]:
            self.s_state.setText(t("snapshots.reading"))
            self.s_show.setEnabled(False)
        else:
            self.s_show.setEnabled(True)
            if st["failed"]:
                self.s_state.setText(t("snapshots.failed"))
            elif st["loaded"]:
                tm = QtCore.QLocale(i18n.qt_locale_name()).toString(
                    QtCore.QDateTime.fromSecsSinceEpoch(int(st["listedAt"])).time(), "HH:mm")
                self.s_state.setText(t("snapshots.listedAt", time=tm) if st["targets"] else t("snapshots.noTool"))
            else:
                self.s_state.setText(t("snapshots.gate"))
        self.s_show.setText(t("snapshots.reload") if st["loaded"] else t("snapshots.show"))
        self.s_create_box.setVisible(bool(st["loaded"] and st["targets"]))
        cur = self.s_where.currentData()
        self.s_where.clear()
        for tg in st["targets"]:
            name = t("snapshots.source.snapper", config=tg["config"]) if tg["tool"] == "snapper" else "Timeshift"
            self.s_where.addItem(name, tg)
        if cur in st["targets"]:
            self.s_where.setCurrentIndex(st["targets"].index(cur))

    def _create_snapshot(self):
        tg = self.s_where.currentData()
        if not tg:
            return
        self.s_create.setEnabled(False)
        self.s_create.setText(t("snapshots.creating"))
        self.main.create_snapshot(tg, self.s_comment.text().strip(), self._snapshot_created)

    def _snapshot_created(self, ok):
        self.s_create.setEnabled(True)
        self.s_create.setText(t("snapshots.create"))
        if ok:
            self.s_comment.clear()
        self.main.toast(t("snapshots.created") if ok else t("snapshots.createFailed"))

    # --------------------------------------------------------------- textos
    def retranslate(self):
        d = self.defn
        self.h_title.setText(t(d["titleKey"]))
        self.h_desc.setText(t(d["descriptionKey"]))
        self.b_notes.setText(t("shell.notes"))
        self.b_rescan.setText(t("shell.rescan"))
        self.n_t1.setText(t("page.conceptTitle").upper())
        self.n_t2.setText(t("page.keepsTitle").upper())
        self.n_t3.setText(t("page.equivalentTitle").upper())
        self.n_concept.setText(t(d["conceptKey"]))
        self.n_keep.setText(t(d["keepKey"]))
        self.n_perm.setText(t("page.permAdmin") if d["admin"] else t("page.permUser"))
        for b, k in zip(self.chips, ("page.filterAll", "page.risk.safe", "page.risk.review")):
            b.setText(t(k))
        self.search.setPlaceholderText(t("page.search"))
        if self.b_export:
            self.b_export.setText(t("page.exportList"))
            self.b_export.setToolTip(t("page.exportListHint"))
        self.b_safe.setText(t("page.onlySafe"))
        self.b_none.setText(t("page.selectNone"))
        self.b_clean.setText(t("page.cleanSelection"))
        self.table.setHorizontalHeaderLabels([""] + [t(h) for h in d["headers"]] + [t("cols.size"), t("cols.risk")])
        if self.cid == "logs":
            self.j_title.setText(t("journal.title"))
            self.j_time.setText(t("journal.byTime"))
            self.j_size.setText(t("journal.bySize"))
            self._fill_journal_values()
        if self.cid == "snapshots":
            self.s_where_l.setText(t("snapshots.where"))
            self.s_comment.setPlaceholderText(t("snapshots.comment"))
            self.s_create.setText(t("snapshots.create"))
            self.update_snapshot_state()
        self.update_texts()
        self.populate(self.rows, self.loading, keep=True)

    def update_texts(self):
        self.n_cmd.setText(C.command_for(self.cid))

    def on_theme(self):
        self.hero_icon.setPixmap(U.badge_pixmap(self.defn["icon"], 52, glass=True))
        for b, ic in ((self.b_notes, "eye"), (self.b_rescan, "refresh")):
            b.setIcon(QtGui.QIcon(U.draw_pixmap(ic, "#FFFFFF" if b is self.b_notes else "#016E77", 18)))
        self.table.viewport().update()

    def _toggle_notes(self, on):
        self.notes.setVisible(on)

    def toggle_notes(self):
        self.b_notes.setChecked(not self.b_notes.isChecked())

    # --------------------------------------------------------------- linhas
    def _texts(self, row):
        name = C.resolve(row.get("name"))
        note = t(row["noteKey"]) if row.get("noteKey") else ""
        cols = []
        n_extra = len(self.defn["headers"]) - 1
        if n_extra >= 1:
            cols.append(C.resolve(row.get("detail")))
        if n_extra >= 2:
            cols.append(C.resolve(row.get("extra")))
        size = fmt(row["sizeBytes"]) if row["sizeBytes"] >= 0 else "—"
        return name, note, cols, size, t("page.risk." + row["risk"])

    def populate(self, rows, loading=False, keep=False):
        prev = {r["id"] for r in self.table.checked()} if keep else None
        self.rows = rows
        self.loading = loading
        if prev is None:
            prev = {r["id"] for r in rows if r["risk"] == "safe"}
        self.table.fill(rows, self._texts, prev)
        self._apply_filter()
        has = bool(rows)
        self.table.setVisible(has)
        self.empty.setVisible(not has)
        if loading:
            self.empty.setText(t("page.scanning"))
        elif self.cid == "snapshots" and not C.SNAP_STATE["loaded"]:
            self.empty.setText(t("snapshots.gate"))
        else:
            self.empty.setText(t(self.EMPTY.get(self.cid, "page.nothingHere")))
        safe = sum(1 for r in rows if r["risk"] == "safe")
        review = sum(1 for r in rows if r["risk"] == "review")
        self.l_summary.setText(t("page.summary", count=len(rows), safe=safe, review=review))
        if self.cid == "logs":
            self.set_journal_estimate(rows)
        if self.cid == "snapshots":
            self.update_snapshot_state()
        self._sel_changed()

    def _set_filter(self, risk):
        self.risk_filter = risk
        self._apply_filter()

    def _apply_filter(self):
        self.table.apply_filter(self.risk_filter, self.search.text())

    def _sel_changed(self):
        sel = self.table.checked()
        selectable = sum(1 for r in self.rows if r["risk"] != "protected")
        self.l_sel.setText("%s · <b>%s</b>" % (t("page.selectedOf", count=len(sel), total=selectable),
                                                fmt(C.total(sel))))
        self.b_clean.setEnabled(bool(sel) and not self.main.busy)

    def select_all_toggle(self):
        sel = self.table.checked()
        selectable = [r for r in self.rows if r["risk"] != "protected"]
        on = len(sel) < len(selectable)
        self.table.set_checked(lambda r: on)

    def select_safe(self):
        self.table.set_checked(lambda r: r["risk"] == "safe")

    def clean_selection(self):
        sel = self.table.checked()
        if sel and not self.main.busy:
            self.main.confirm_clean([(self.cid, sel)], "manual",
                                    t("page.confirmTitle", name=t(self.defn["titleKey"])))

    def _export(self):
        rows = self.table.checked() or self.rows
        script, n = actions.reinstall_script(rows)
        default = os.path.join(util.user_home(), "mainuan-limpeza-reinstalar.sh")
        path, _f = QtWidgets.QFileDialog.getSaveFileName(self, t("page.exportList"), default, "Shell (*.sh)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(script)
            os.chmod(path, 0o755)
            self.main.toast(t("page.exportListDone", count=n))
        except OSError:
            self.main.toast(t("page.exportListFailed"))


# ======================================================================= Resumo
class OverviewPage(QtWidgets.QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        self.storage = []
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(14)
        self.h_title, self.h_desc = QtWidgets.QLabel(), QtWidgets.QLabel()
        self.b_rescan = button("", "herobtn", "refresh")
        self.b_rescan.clicked.connect(lambda _c=False: self.main.start_scan())
        self.hero, self.hero_icon = hero("dash", self.h_title, self.h_desc, [self.b_rescan])
        lay.addWidget(self.hero)

        row1 = QtWidgets.QHBoxLayout()
        row1.setSpacing(14)
        # saúde
        self.c_health = card()
        hv = QtWidgets.QVBoxLayout(self.c_health)
        hv.setContentsMargins(18, 14, 18, 14)
        self.t_health = section_title("")
        hv.addWidget(self.t_health)
        hh = QtWidgets.QHBoxLayout()
        self.ring = U.HealthRing(120, 11)
        hh.addWidget(self.ring)
        grid = QtWidgets.QGridLayout()
        grid.setVerticalSpacing(6)
        self.k_safe_l, self.k_safe = label("", "muted", True), label("", "kpiok")
        self.k_rev_l, self.k_rev = label("", "muted", True), label("", "kpiwarn")
        self.k_items_l, self.k_items = label("", "muted"), label("", "kpiok")
        self.k_prot_l, self.k_prot = label("", "muted"), label("", "kpiok")
        for i, (a, b) in enumerate(((self.k_safe_l, self.k_safe), (self.k_rev_l, self.k_rev),
                                    (self.k_items_l, self.k_items), (self.k_prot_l, self.k_prot))):
            grid.addWidget(a, i, 0)
            grid.addWidget(b, i, 1, Qt.AlignmentFlag.AlignRight)
        hh.addLayout(grid, 1)
        hv.addLayout(hh)
        self.l_hint = label("", "small", True)
        hv.addWidget(self.l_hint)
        row1.addWidget(self.c_health, 1)
        # espaço recuperado
        self.c_rec = card()
        rv = QtWidgets.QVBoxLayout(self.c_rec)
        rv.setContentsMargins(18, 14, 18, 14)
        self.t_rec = section_title("")
        rv.addWidget(self.t_rec)
        rh = QtWidgets.QHBoxLayout()
        self.l_rec = label("", "kpi")
        rh.addWidget(self.l_rec)
        self.l_rec2 = label("", "small", True)
        rh.addWidget(self.l_rec2, 1)
        rv.addLayout(rh)
        self.chart = U.WeekChart()
        rv.addWidget(self.chart, 1)
        row1.addWidget(self.c_rec, 1)
        # ações
        self.c_act = card()
        av = QtWidgets.QVBoxLayout(self.c_act)
        av.setContentsMargins(18, 14, 18, 14)
        av.setSpacing(10)
        self.t_act = section_title("")
        av.addWidget(self.t_act)
        self.quick = self._action_box("bolt", "quick")
        self.full = self._action_box("shield", "full")
        av.addWidget(self.quick[0])
        av.addWidget(self.full[0])
        av.addStretch(1)
        row1.addWidget(self.c_act, 1)
        lay.addLayout(row1)

        row2 = QtWidgets.QHBoxLayout()
        row2.setSpacing(14)
        self.c_where = card()
        wv = QtWidgets.QVBoxLayout(self.c_where)
        wv.setContentsMargins(18, 14, 18, 14)
        self.t_where = section_title("")
        wv.addWidget(self.t_where)
        self.where = QtWidgets.QTableWidget(0, 5)
        self.where.verticalHeader().setVisible(False)
        self.where.setShowGrid(False)
        self.where.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.where.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self.where.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.where.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.where.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.where.cellClicked.connect(self._where_click)
        self.where.setCursor(Qt.CursorShape.PointingHandCursor)
        hh2 = self.where.horizontalHeader()
        RM = QtWidgets.QHeaderView.ResizeMode
        hh2.setSectionResizeMode(0, RM.Stretch)
        hh2.setSectionResizeMode(1, RM.Fixed)
        self.where.setColumnWidth(1, 120)
        for i in (2, 3, 4):
            hh2.setSectionResizeMode(i, RM.ResizeToContents)
        wv.addWidget(self.where)
        row2.addWidget(self.c_where, 3)
        right = QtWidgets.QVBoxLayout()
        right.setSpacing(14)
        self.c_sto = card()
        sv = QtWidgets.QVBoxLayout(self.c_sto)
        sv.setContentsMargins(18, 14, 18, 14)
        sv.setSpacing(6)
        self.t_sto = section_title("")
        sv.addWidget(self.t_sto)
        self.sto_box = QtWidgets.QVBoxLayout()
        self.sto_box.setSpacing(6)
        sv.addLayout(self.sto_box)
        self.l_sto_hint = label("", "small", True)
        self.l_home_warn = label("", "small", True)
        sv.addWidget(self.l_sto_hint)
        sv.addWidget(self.l_home_warn)
        right.addWidget(self.c_sto)
        self.c_sys = card()
        yv = QtWidgets.QVBoxLayout(self.c_sys)
        yv.setContentsMargins(18, 14, 18, 14)
        self.t_sys = section_title("")
        yv.addWidget(self.t_sys)
        self.sys_grid = QtWidgets.QGridLayout()
        self.sys_grid.setVerticalSpacing(4)
        self.sys_grid.setHorizontalSpacing(12)
        self.sys_labels = {}
        for i, k in enumerate(("distro", "kernel", "session", "uptime", "cpu", "usage", "cpuTemperature", "memory",
                               "swap", "gpu", "gpuTemperature")):
            a, b = label("", "muted"), label("", None, True)
            b.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.sys_grid.addWidget(a, i, 0, Qt.AlignmentFlag.AlignTop)
            self.sys_grid.addWidget(b, i, 1)
            self.sys_labels[k] = (a, b)
        self.sys_grid.setColumnStretch(1, 1)
        yv.addLayout(self.sys_grid)
        right.addWidget(self.c_sys)
        # atividade recente
        self.c_recent = card()
        cv = QtWidgets.QVBoxLayout(self.c_recent)
        cv.setContentsMargins(18, 14, 18, 14)
        rr = QtWidgets.QHBoxLayout()
        self.t_recent = section_title("")
        rr.addWidget(self.t_recent, 1)
        self.b_all = button("", "flat")
        self.b_all.clicked.connect(lambda _c=False: self.main.goto_id("history"))
        rr.addWidget(self.b_all)
        cv.addLayout(rr)
        self.recent_box = QtWidgets.QVBoxLayout()
        cv.addLayout(self.recent_box)
        right.addWidget(self.c_recent)
        right.addStretch(1)
        row2.addLayout(right, 2)
        lay.addLayout(row2)
        lay.addStretch(1)
        self.retranslate()

    def _action_box(self, icon, kind):
        f = card("subcard")
        h = QtWidgets.QHBoxLayout(f)
        h.setContentsMargins(12, 10, 12, 10)
        h.setSpacing(10)
        ic = QtWidgets.QLabel()
        ic.setPixmap(U.draw_pixmap(icon, T["ACCENT"], 22))
        h.addWidget(ic, 0, Qt.AlignmentFlag.AlignTop)
        v = QtWidgets.QVBoxLayout()
        v.setSpacing(2)
        tt = label("", "h3")
        dd = label("", "small", True)
        v.addWidget(tt)
        v.addWidget(dd)
        h.addLayout(v, 1)
        b = button("", "primary")
        b.clicked.connect(lambda _c=False, k=kind: self.main.run_action(k))
        h.addWidget(b, 0, Qt.AlignmentFlag.AlignVCenter)
        return f, ic, tt, dd, b, icon

    def retranslate(self):
        self.h_title.setText(t("app.tabs.overview.title"))
        self.h_desc.setText(t("app.tabs.overview.description"))
        self.b_rescan.setText(t("shell.rescan"))
        self.t_health.setText(t("dashboard.health").upper())
        self.k_safe_l.setText(t("dashboard.safeToClean"))
        self.k_rev_l.setText(t("dashboard.toReview"))
        self.k_items_l.setText(t("dashboard.safeItems"))
        self.k_prot_l.setText(t("dashboard.protectedItems"))
        self.t_rec.setText(t("dashboard.recovered7d").upper())
        self.t_act.setText(t("dashboard.actions").upper())
        self.quick[2].setText(t("dashboard.quickClean.title"))
        self.full[2].setText(t("dashboard.fullClean.title"))
        self.quick[4].setText(t("common.run"))
        self.full[4].setText(t("common.run"))
        self.quick[0].setToolTip(t("dashboard.quickClean.description"))
        self.full[0].setToolTip(t("dashboard.fullClean.description"))
        self.t_where.setText(t("dashboard.spaceByCategory").upper())
        self.where.setHorizontalHeaderLabels([t("dashboard.colCategory"), t("dashboard.colSafeReview"),
                                              t("dashboard.colSafe"), t("dashboard.colReview"),
                                              t("dashboard.colPermissions")])
        self.t_sto.setText(t("dashboard.storageAfter").upper())
        self.l_sto_hint.setText(t("dashboard.storageHint"))
        self.t_sys.setText(t("sysinfo.title").upper())
        for k, (a, _b) in self.sys_labels.items():
            a.setText(t("sysinfo." + k))
        self.t_recent.setText(t("dashboard.recentActivity").upper())
        self.b_all.setText(t("dashboard.viewAllActivity"))
        self.refresh()

    def on_theme(self):
        self.hero_icon.setPixmap(U.badge_pixmap("dash", 52, glass=True))
        self.b_rescan.setIcon(QtGui.QIcon(U.draw_pixmap("refresh", "#016E77", 18)))
        for box in (self.quick, self.full):
            box[1].setPixmap(U.draw_pixmap(box[5], T["ACCENT"], 22))
        self.refresh()

    # --------------------------------------------------------------- dados
    def refresh(self):
        m = self.main
        rows = m.rows
        loading = m.scanning
        groups = [(cid, rows.get(cid, [])) for cid in C.IDS]
        safe = sum(C.total(r, "safe") for _c, r in groups)
        review = sum(C.total(r, "review") for _c, r in groups)
        safe_items = sum(1 for _c, r in groups for x in r if x["risk"] == "safe")
        prot = sum(1 for _c, r in groups for x in r if x["risk"] == "protected")
        self.ring.set_score(C.health_score(safe), loading)
        self.k_safe.setText(fmt(safe))
        self.k_rev.setText(fmt(review))
        self.k_items.setText(str(safe_items))
        self.k_prot.setText(str(prot))
        st = m.stats
        self.l_hint.setText(t("dashboard.healthHint", when=rel_time(st.get("lastScanUnix"))))
        week = [a for a in st["activity"] if a.get("ok") and a.get("atUnix", 0) >= time.time() - 7 * 86400]
        wb = sum(a.get("bytes", 0) for a in week)
        self.l_rec.setText(fmt(wb))
        okc = [a for a in st["activity"] if a.get("ok")]
        avg = (sum(a.get("bytes", 0) for a in okc) // len(okc)) if okc else 0
        self.l_rec2.setText(t("dashboard.cleanupsAverage", count=len(okc), size=fmt(avg)))
        loc = QtCore.QLocale(i18n.qt_locale_name())
        bars = [(loc.dayName(d.isoweekday(), QtCore.QLocale.FormatType.ShortFormat).rstrip(".")[:3], v)
                for d, v in stats.week_bars(st["activity"])]
        self.chart.set_data(bars, fmt)
        q_rows = [x for cid in ("trash", "cache") for x in rows.get(cid, []) if x["risk"] == "safe"]
        f_groups = [(cid, [x for x in r if x["risk"] == "safe"]) for cid, r in groups]
        f_groups = [g for g in f_groups if g[1]]
        f_rows = [x for _c, r in f_groups for x in r]
        self.quick[3].setText(t("dashboard.quickDetail", count=C.count_items(q_rows), size=fmt(C.total(q_rows))))
        self.full[3].setText(t("dashboard.fullDetail", categories=len(f_groups), count=C.count_items(f_rows),
                               size=fmt(C.total(f_rows))))
        self.quick[4].setEnabled(bool(q_rows) and not loading and not m.busy)
        self.full[4].setEnabled(bool(f_rows) and not loading and not m.busy)
        # onde está o espaço
        mx = max([1] + [C.total(r, "safe") + C.total(r, "review") for _c, r in groups])
        self.where.setRowCount(len(groups))
        for i, (cid, r) in enumerate(groups):
            d = C.cat(cid)
            s, rv = C.total(r, "safe"), C.total(r, "review")
            it = QtWidgets.QTableWidgetItem(QtGui.QIcon(U.draw_pixmap(d["icon"], T["MUTED"], 16)), t(d["labelKey"]))
            it.setData(Qt.ItemDataRole.UserRole, cid)
            self.where.setItem(i, 0, it)
            bar = U.plain()
            bl = QtWidgets.QHBoxLayout(bar)
            bl.setContentsMargins(6, 0, 6, 0)
            ub = U.UsageBar(7)
            ub.set_values((s + rv) / float(mx), 0, T["WARN"] if rv > s else T["ACCENT"])
            bl.addWidget(ub)
            self.where.setCellWidget(i, 1, bar)
            for j, txt in ((2, fmt(s)), (3, fmt(rv) if rv else "—"),
                           (4, t("dashboard.needsAdmin") if d["admin"] else t("dashboard.noAdmin"))):
                ci = QtWidgets.QTableWidgetItem(txt)
                if j in (2, 3):
                    ci.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if j == 4:
                    ci.setForeground(QtGui.QBrush(QtGui.QColor(T["MUTED"])))
                self.where.setItem(i, j, ci)
            self.where.setRowHeight(i, 30)
        self.where.setFixedHeight(self.where.horizontalHeader().height() + 30 * len(groups) + 4)
        self._refresh_storage(safe, rows)
        self._refresh_recent()

    def _where_click(self, r, _c):
        it = self.where.item(r, 0)
        if it is not None:
            self.main.goto_id(it.data(Qt.ItemDataRole.UserRole))

    def set_storage(self, storage):
        self.storage = storage or []
        self.refresh()

    def _refresh_storage(self, safe, rows):
        while self.sto_box.count():
            it = self.sto_box.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        home_mount = "/home" if any(s["mount"] == "/home" for s in self.storage) else "/"
        user_part = C.total(rows.get("trash", []), "safe") + C.total(rows.get("cache", []), "safe")
        warn = ""
        if not self.storage:
            self.sto_box.addWidget(label(t("storage.none"), "muted"))
        for s in self.storage:
            if s["mount"] == home_mount:
                free = user_part + (safe - user_part if s["mount"] == "/" else 0)
            elif s["mount"] == "/":
                free = safe - user_part
            else:
                free = 0
            free = max(0, min(free, s["usedBytes"]))
            pct = int(round(100.0 * s["usedBytes"] / s["totalBytes"])) if s["totalBytes"] else 0
            w = U.plain()
            v = QtWidgets.QVBoxLayout(w)
            v.setContentsMargins(0, 2, 0, 2)
            v.setSpacing(3)
            h = QtWidgets.QHBoxLayout()
            h.addWidget(label("<b>%s</b>" % U.esc(s["mount"])))
            h.addStretch(1)
            txt = "%s / %s · %d%%" % (fmt(s["usedBytes"]), fmt(s["totalBytes"]), pct)
            if free:
                txt += " · −" + fmt(free)
            h.addWidget(label(txt, "small"))
            v.addLayout(h)
            bar = U.UsageBar(8)
            col = T["DANGER"] if pct >= 90 else (T["WARN"] if pct >= 75 else None)
            bar.set_values(s["usedBytes"] / float(s["totalBytes"] or 1), free / float(s["totalBytes"] or 1), col)
            v.addWidget(bar)
            self.sto_box.addWidget(w)
            if s["mount"] == home_mount and pct >= 85:
                warn = t("dashboard.homeWarning", mount=s["mount"], percent=pct, size=fmt(user_part))
        self.l_home_warn.setText(warn)
        self.l_home_warn.setVisible(bool(warn))

    def set_sysinfo(self, si):
        L = self.sys_labels

        def temp(v):
            return "—" if v is None else ("%.0f °C" % v)

        up = si["uptimeSecs"]
        L["distro"][1].setText(si["distro"])
        L["kernel"][1].setText(si["kernel"])
        L["session"][1].setText(si["session"])
        L["uptime"][1].setText(t("sysinfo.uptimeFormat", days=up // 86400, hours=(up % 86400) // 3600,
                                 minutes=(up % 3600) // 60))
        L["cpu"][1].setText("%s · %s" % (si["cpu"], t("sysinfo.threads", count=si["cpuThreads"])))
        L["usage"][1].setText("%.0f %%" % si["cpuUsagePercent"])
        L["cpuTemperature"][1].setText(temp(si["cpuTemp"]))
        L["memory"][1].setText("%s / %s" % (fmt(si["memUsedBytes"]), fmt(si["memTotalBytes"])))
        L["swap"][1].setText("%s / %s" % (fmt(si["swapUsedBytes"]), fmt(si["swapTotalBytes"]))
                             if si["swapTotalBytes"] else "—")
        L["gpu"][1].setText(si["gpuName"])
        L["gpuTemperature"][1].setText(temp(si["gpuTemp"]))
        L["gpuTemperature"][0].setVisible(si["gpuTemp"] is not None)
        L["gpuTemperature"][1].setVisible(si["gpuTemp"] is not None)

    def _refresh_recent(self):
        while self.recent_box.count():
            it = self.recent_box.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        act = self.main.stats["activity"][:5]
        if not act:
            self.recent_box.addWidget(label(t("dashboard.noActivity"), "muted"))
        for a in act:
            w = U.plain()
            h = QtWidgets.QHBoxLayout(w)
            h.setContentsMargins(0, 1, 0, 1)
            ic = QtWidgets.QLabel()
            ic.setPixmap(U.draw_pixmap("check" if a.get("ok") else "info", T["OK"] if a.get("ok") else T["DANGER"], 14))
            h.addWidget(ic)
            h.addWidget(label(t(a.get("label", "")) if a.get("label") else "—"), 1)
            h.addWidget(label(rel_time(a.get("atUnix")), "small"))
            h.addWidget(label("<b>%s</b>" % fmt(a.get("bytes", 0))))
            self.recent_box.addWidget(w)


# ======================================================================= Histórico
class HistoryPage(QtWidgets.QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        self.kind = None
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 14)
        lay.setSpacing(12)
        self.h_title, self.h_desc = QtWidgets.QLabel(), QtWidgets.QLabel()
        self.b_notes = button("", "heroghost", "eye")
        self.b_notes.setCheckable(True)
        self.b_notes.toggled.connect(lambda on: self.notes.setVisible(on))
        self.hero, self.hero_icon = hero("history", self.h_title, self.h_desc, [self.b_notes])
        lay.addWidget(self.hero)
        self.notes = card()
        nv = QtWidgets.QVBoxLayout(self.notes)
        nv.setContentsMargins(18, 12, 18, 12)
        self.n_t = section_title("")
        self.n_b = label("", None, True)
        nv.addWidget(self.n_t)
        nv.addWidget(self.n_b)
        self.notes.hide()
        lay.addWidget(self.notes)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(12)
        self.kpis = []
        for _i in range(4):
            c = card()
            v = QtWidgets.QVBoxLayout(c)
            v.setContentsMargins(16, 12, 16, 12)
            a, b = section_title(""), label("", "kpi")
            v.addWidget(a)
            v.addWidget(b)
            row.addWidget(c, 1)
            self.kpis.append((a, b))
        lay.addLayout(row)
        tb = card()
        tl = QtWidgets.QHBoxLayout(tb)
        tl.setContentsMargins(12, 8, 12, 8)
        self.chips = []
        grp = QtWidgets.QButtonGroup(self)
        for k in (None, "quick", "full", "manual"):
            b = QtWidgets.QPushButton()
            b.setObjectName("chip")
            b.setCheckable(True)
            grp.addButton(b)
            b.clicked.connect(lambda _c=False, kk=k: self._filter(kk))
            tl.addWidget(b)
            self.chips.append((b, k))
        self.chips[0][0].setChecked(True)
        tl.addStretch(1)
        self.b_export = button("", None, "export")
        self.b_export.clicked.connect(self.export_csv)
        tl.addWidget(self.b_export)
        lay.addWidget(tb)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setColumnCount(6)
        self.tree.setRootIsDecorated(True)
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(False)
        self.tree.setWordWrap(True)
        hh = self.tree.header()
        RM = QtWidgets.QHeaderView.ResizeMode
        hh.setSectionResizeMode(0, RM.ResizeToContents)
        hh.setSectionResizeMode(1, RM.ResizeToContents)
        hh.setSectionResizeMode(2, RM.Stretch)
        for i in (3, 4, 5):
            hh.setSectionResizeMode(i, RM.ResizeToContents)
        hh.setStretchLastSection(False)
        lay.addWidget(self.tree, 1)
        self.empty = label("", "muted")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.empty, 1)
        self.retranslate()

    def retranslate(self):
        self.h_title.setText(t("app.tabs.history.title"))
        self.h_desc.setText(t("app.tabs.history.description"))
        self.b_notes.setText(t("shell.notes"))
        self.n_t.setText(t("history.conceptTitle").upper())
        self.n_b.setText(t("history.conceptBody"))
        for (a, _b), k in zip(self.kpis, ("history.totalFreed", "history.cleanups", "history.average",
                                          "history.largest")):
            a.setText(t(k).upper())
        for b, k in self.chips:
            b.setText(t("page.filterAll") if k is None else t("history.kind." + k))
        self.b_export.setText(t("history.export"))
        self.tree.setHeaderLabels([t("cols.date"), t("history.colType"), t("cols.category"), t("cols.items"),
                                   t("history.colDuration"), t("cols.freed")])
        self.empty.setText(t("dashboard.noActivity"))
        self.refresh()

    def on_theme(self):
        self.hero_icon.setPixmap(U.badge_pixmap("history", 52, glass=True))
        self.refresh()

    def _filter(self, k):
        self.kind = k
        self.refresh()

    def refresh(self):
        st = self.main.stats
        act = st["activity"]
        ok = [a for a in act if a.get("ok")]
        total = sum(a.get("bytes", 0) for a in ok)
        vals = [fmt(total), str(len(ok)), fmt(total // len(ok) if ok else 0),
                fmt(max([a.get("bytes", 0) for a in ok] or [0]))]
        for (_a, b), v in zip(self.kpis, vals):
            b.setText(v)
        self.tree.clear()
        rows = [a for a in act if self.kind is None or a.get("kind") == self.kind]
        for a in rows[:1000]:
            okk = a.get("ok")
            it = QtWidgets.QTreeWidgetItem([fmt_dt(a.get("atUnix", 0)), t("history.kind." + a.get("kind", "manual")),
                                            t(a.get("label", "")) if a.get("label") else "—", str(a.get("items", 0)),
                                            fmt_dur(a.get("durationMs", 0)), fmt(a.get("bytes", 0)) if okk else "—"])
            for c in (3, 4, 5):
                it.setTextAlignment(c, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if not okk:
                for c in range(6):
                    it.setForeground(c, QtGui.QBrush(QtGui.QColor(T["DANGER"])))
            res = QtWidgets.QTreeWidgetItem(["", t("history.result"),
                                             t("history.ok") if okk else t("history.failedDetail")])
            it.addChild(res)
            if a.get("command"):
                it.addChild(QtWidgets.QTreeWidgetItem(["", t("history.command"), a["command"]]))
            det = a.get("details")
            if det:
                txt = ", ".join(det[:60]) + (" …" if len(det) > 60 else "")
                ch = QtWidgets.QTreeWidgetItem(["", t("history.itemsList"), txt])
                ch.setToolTip(2, "\n".join(det[:200]))
                it.addChild(ch)
            elif a.get("command") is None:
                it.addChild(QtWidgets.QTreeWidgetItem(["", "", t("history.noDetail")]))
            for i in range(it.childCount()):
                for c in (1, 2):
                    it.child(i).setForeground(c, QtGui.QBrush(QtGui.QColor(T["MUTED"])))
            self.tree.addTopLevelItem(it)
        self.tree.setVisible(bool(rows))
        self.empty.setVisible(not rows)

    def export_csv(self):
        default = os.path.join(util.user_home(), "mainuan-limpeza-historico.csv")
        path, _f = QtWidgets.QFileDialog.getSaveFileName(self, t("history.export"), default, "CSV (*.csv)")
        if not path:
            return
        head = [t("history.csv." + k) for k in ("date", "time", "kind", "category", "result", "items", "bytes",
                                                 "durationMs", "command")]
        try:
            stats.export_csv(path, self.main.stats["activity"], head, lambda l: t(l) if l else "",
                             lambda k: t("history.kind." + (k or "manual")),
                             lambda ok: t("history.ok") if ok else t("history.failed"))
            self.main.toast(t("history.exported"))
        except OSError:
            self.main.toast(t("history.exportFailed"))


# ======================================================================= Avisos
class AlertsPage(QtWidgets.QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(14)
        self.h_title, self.h_desc = QtWidgets.QLabel(), QtWidgets.QLabel()
        self.hero, self.hero_icon = hero("bell", self.h_title, self.h_desc)
        lay.addWidget(self.hero)
        # serviço
        self.c_srv = card()
        sv = QtWidgets.QVBoxLayout(self.c_srv)
        sv.setContentsMargins(18, 14, 18, 14)
        sv.setSpacing(8)
        self.t_srv = section_title("")
        sv.addWidget(self.t_srv)
        self.l_state = label("", None, True)
        sv.addWidget(self.l_state)
        bh = QtWidgets.QHBoxLayout()
        self.b_apply = button("", "primary", "check")
        self.b_off = button("", "danger")
        self.b_test = button("", None, "bell")
        self.b_apply.clicked.connect(self.apply)
        self.b_off.clicked.connect(self.turn_off)
        self.b_test.clicked.connect(self.test)
        bh.addWidget(self.b_apply)
        bh.addWidget(self.b_off)
        bh.addStretch(1)
        bh.addWidget(self.b_test)
        sv.addLayout(bh)
        lay.addWidget(self.c_srv)
        # regras
        self.c_rules = card()
        rv = QtWidgets.QGridLayout(self.c_rules)
        rv.setContentsMargins(18, 14, 18, 14)
        rv.setHorizontalSpacing(10)
        rv.setVerticalSpacing(6)
        self.t_rules = section_title("")
        rv.addWidget(self.t_rules, 0, 0, 1, 4)
        self.cb_time = QtWidgets.QCheckBox()
        self.l_time_hint = label("", "small", True)
        self.l_after = label("", None)
        self.sp_time = QtWidgets.QSpinBox()
        self.sp_time.setRange(1, 365)
        self.cmb_time = QtWidgets.QComboBox()
        rv.addWidget(self.cb_time, 1, 0, 1, 4)
        rv.addWidget(self.l_time_hint, 2, 0, 1, 4)
        rv.addWidget(self.l_after, 3, 0)
        rv.addWidget(self.sp_time, 3, 1)
        rv.addWidget(self.cmb_time, 3, 2)
        self.cb_size = QtWidgets.QCheckBox()
        self.l_size_hint = label("", "small", True)
        self.l_above = label("", None)
        self.sp_size = QtWidgets.QSpinBox()
        self.sp_size.setRange(1, 100000)
        self.cmb_size = QtWidgets.QComboBox()
        rv.addWidget(self.cb_size, 4, 0, 1, 4)
        rv.addWidget(self.l_size_hint, 5, 0, 1, 4)
        rv.addWidget(self.l_above, 6, 0)
        rv.addWidget(self.sp_size, 6, 1)
        rv.addWidget(self.cmb_size, 6, 2)
        rv.setColumnStretch(3, 1)
        lay.addWidget(self.c_rules)
        self.c_check = card()
        cv = QtWidgets.QGridLayout(self.c_check)
        cv.setContentsMargins(18, 14, 18, 14)
        self.t_check = section_title("")
        self.l_check_hint = label("", "small", True)
        self.sp_check = QtWidgets.QSpinBox()
        self.sp_check.setRange(1, 2160)
        self.cmb_check = QtWidgets.QComboBox()
        cv.addWidget(self.t_check, 0, 0, 1, 3)
        cv.addWidget(self.l_check_hint, 1, 0, 1, 3)
        cv.addWidget(self.sp_check, 2, 0)
        cv.addWidget(self.cmb_check, 2, 1)
        cv.setColumnStretch(2, 1)
        lay.addWidget(self.c_check)
        self.l_note = label("", "muted", True)
        lay.addWidget(self.l_note)
        lay.addStretch(1)
        s, _texts, _present = alerts.load()
        self.load_settings(s)
        self.retranslate()

    def load_settings(self, s):
        self.cb_time.setChecked(bool(s.get("byTime")))
        self.sp_time.setValue(int(s.get("timeValue") or 1))
        self._time_unit = s.get("timeUnit", "weeks")
        self.cb_size.setChecked(bool(s.get("byWeight")))
        self.sp_size.setValue(int(s.get("weightValue") or 1))
        self._size_unit = s.get("weightUnit", "GB")
        self.sp_check.setValue(int(s.get("checkValue") or 1))
        self._check_unit = s.get("checkUnit", "days")

    def _fill_combo(self, cmb, items, cur):
        cmb.clear()
        for key, data in items:
            cmb.addItem(t(key), data)
        idx = [d for _k, d in items].index(cur) if cur in [d for _k, d in items] else 0
        cmb.setCurrentIndex(idx)

    def retranslate(self):
        if self.cmb_time.count():
            self._time_unit = self.cmb_time.currentData()
            self._size_unit = self.cmb_size.currentData()
            self._check_unit = self.cmb_check.currentData()
        self.h_title.setText(t("alerts.title"))
        self.h_desc.setText(t("alerts.description"))
        self.t_srv.setText(t("alerts.serviceTitle").upper())
        self.b_apply.setText(t("alerts.apply"))
        self.b_off.setText(t("alerts.turnOff"))
        self.b_test.setText(t("alerts.test"))
        self.t_rules.setText(t("alerts.rulesTitle").upper())
        self.cb_time.setText(t("alerts.byTime"))
        self.l_time_hint.setText(t("alerts.byTimeHint"))
        self.l_after.setText(t("alerts.afterLabel"))
        self.cb_size.setText(t("alerts.byWeight"))
        self.l_size_hint.setText(t("alerts.byWeightHint"))
        self.l_above.setText(t("alerts.aboveLabel"))
        self.t_check.setText(t("alerts.checkTitle").upper())
        self.l_check_hint.setText(t("alerts.checkHint"))
        self.l_note.setText(t("alerts.desktopNote"))
        self._fill_combo(self.cmb_time, [("alerts.unitDays", "days"), ("alerts.unitWeeks", "weeks")], self._time_unit)
        self._fill_combo(self.cmb_size, [("alerts.unitMB", "MB"), ("alerts.unitGB", "GB")], self._size_unit)
        self._fill_combo(self.cmb_check, [("alerts.unitHours", "hours"), ("alerts.unitDays", "days")],
                         self._check_unit)
        self.update_state()

    def on_theme(self):
        self.hero_icon.setPixmap(U.badge_pixmap("bell", 52, glass=True))

    def update_state(self):
        _s, _tx, present = alerts.load()
        on = present
        self.l_state.setText(t("alerts.stateOn") if on else t("alerts.stateOff"))
        self.b_off.setEnabled(on)

    def settings(self):
        return {"byTime": self.cb_time.isChecked(), "timeValue": self.sp_time.value(),
                "timeUnit": self.cmb_time.currentData(), "byWeight": self.cb_size.isChecked(),
                "weightValue": self.sp_size.value(), "weightUnit": self.cmb_size.currentData(),
                "checkValue": self.sp_check.value(), "checkUnit": self.cmb_check.currentData()}

    def apply(self):
        s = self.settings()
        if alerts.validate(s):
            self.main.toast(t("alerts.invalid"))
            return
        texts = {"title": t("alerts.notifyTitle"), "time": t("alerts.notifyTime", days="{days}"),
                 "weight": t("alerts.notifyWeight", size="{size}")}
        try:
            alerts.enable(s, texts)
            self.main.toast(t("alerts.applied"))
        except Exception as e:  # noqa: BLE001
            self.main.toast(t("alerts.error", error=str(e)))
        self.update_state()

    def turn_off(self):
        try:
            alerts.disable()
            self.main.toast(t("alerts.turnedOff"))
        except Exception as e:  # noqa: BLE001
            self.main.toast(t("alerts.error", error=str(e)))
        self.update_state()

    def test(self):
        err = alerts.notify(t("alerts.notifyTitle"), t("alerts.notifyTest"))
        self.main.toast(t("alerts.testSent") if not err else t("alerts.testFailed", error=err))


# ======================================================================= Espaço em disco
class DiskPage(QtWidgets.QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        self.scope = "user"
        self.path = util.user_home()
        self.data = None
        self.reading = False
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 14)
        lay.setSpacing(12)
        self.h_title, self.h_desc = QtWidgets.QLabel(), QtWidgets.QLabel()
        self.b_reload = button("", "herobtn", "refresh")
        self.b_reload.clicked.connect(lambda _c=False: self.load())
        self.hero, self.hero_icon = hero("hdd", self.h_title, self.h_desc, [self.b_reload])
        lay.addWidget(self.hero)
        cc = card()
        cl = QtWidgets.QHBoxLayout(cc)
        cl.setContentsMargins(16, 10, 16, 10)
        cl.setSpacing(10)
        self.l_scope = label("", "h3")
        cl.addWidget(self.l_scope)
        self.r_user = QtWidgets.QPushButton()
        self.r_sys = QtWidgets.QPushButton()
        for b, sc in ((self.r_user, "user"), (self.r_sys, "system")):
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.clicked.connect(lambda _c=False, s=sc: self.set_scope(s))
            cl.addWidget(b)
        self.r_user.setChecked(True)
        cl.addSpacing(12)
        self.cb_admin = QtWidgets.QCheckBox()
        self.cb_admin.toggled.connect(lambda _on: self.load())
        cl.addWidget(self.cb_admin)
        cl.addStretch(1)
        lay.addWidget(cc)
        self.l_ro = label("", "muted", True)
        lay.addWidget(self.l_ro)
        pb = card()
        pl = QtWidgets.QHBoxLayout(pb)
        pl.setContentsMargins(12, 8, 12, 8)
        self.b_up = button("", None, "up")
        self.b_up.clicked.connect(self.go_up)
        pl.addWidget(self.b_up)
        self.l_path = label("", "h3")
        self.l_path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        pl.addWidget(self.l_path, 1)
        self.b_copy = button("", None, "copy")
        self.b_copy.clicked.connect(self.copy_path)
        pl.addWidget(self.b_copy)
        lay.addWidget(pb)
        info = QtWidgets.QHBoxLayout()
        self.l_total = label("", None)
        self.l_free = label("", "muted")
        info.addWidget(self.l_total)
        info.addStretch(1)
        info.addWidget(self.l_free)
        lay.addLayout(info)
        self.table = QtWidgets.QTableWidget(0, 3)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        hh = self.table.horizontalHeader()
        RM = QtWidgets.QHeaderView.ResizeMode
        hh.setSectionResizeMode(0, RM.Stretch)
        hh.setSectionResizeMode(1, RM.Fixed)
        self.table.setColumnWidth(1, 220)
        hh.setSectionResizeMode(2, RM.ResizeToContents)
        self.table.cellDoubleClicked.connect(self._open_row)
        lay.addWidget(self.table, 1)
        self.l_state = label("", "muted", True)
        self.l_state.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.l_state)
        self.loaded_once = False
        self.retranslate()

    def retranslate(self):
        self.h_title.setText(t("disk.title"))
        self.h_desc.setText(t("disk.description"))
        self.b_reload.setText(t("disk.reload"))
        self.l_scope.setText(t("disk.scope"))
        self.r_user.setText(t("disk.scopeUser"))
        self.r_sys.setText(t("disk.scopeSystem"))
        self.cb_admin.setText(t("disk.admin"))
        self.cb_admin.setToolTip(t("disk.adminHint"))
        self.l_ro.setText(t("disk.readOnly"))
        self.b_up.setText(t("disk.up"))
        self.b_copy.setText(t("disk.copyPath"))
        self.table.setHorizontalHeaderLabels([t("disk.colName"), t("disk.colShare"), t("disk.colSize")])
        self.show_data()

    def on_theme(self):
        self.hero_icon.setPixmap(U.badge_pixmap("hdd", 52, glass=True))
        self.show_data()

    def showEvent(self, e):
        super().showEvent(e)
        if not self.loaded_once:
            self.loaded_once = True
            QtCore.QTimer.singleShot(50, self.load)

    def root(self):
        return util.user_home() if self.scope == "user" else "/"

    def set_scope(self, scope):
        self.scope = scope
        self.path = self.root()
        self.load()

    def go_up(self):
        if os.path.normpath(self.path) == os.path.normpath(self.root()):
            return
        self.path = os.path.dirname(self.path.rstrip("/")) or "/"
        self.load()

    def copy_path(self):
        QtWidgets.QApplication.clipboard().setText(self.path)
        self.main.toast(t("disk.copied"))

    def _open_row(self, r, _c):
        it = self.table.item(r, 0)
        if it is None:
            return
        e = it.data(Qt.ItemDataRole.UserRole)
        if e and e["isDir"] and not e["otherFs"]:
            self.path = e["path"]
            self.load()

    def load(self):
        if self.reading:
            return
        self.reading = True
        self.l_state.setText(t("disk.reading"))
        self.l_state.show()
        self.table.setRowCount(0)
        self.l_path.setText(self.path)
        self.b_up.setEnabled(os.path.normpath(self.path) != os.path.normpath(self.root()))
        admin = self.cb_admin.isChecked()
        self.main.set_status(t("disk.adminOn") if admin else t("disk.reading"), busy=True)

        def work():
            if admin:
                d, cancelled = actions.disk_list_admin(self.path)
                return {"data": d, "cancelled": cancelled}
            return {"data": scans.scan_disk(self.path)}

        self.main.run_task(work, (), self._loaded)

    def _loaded(self, res):
        self.reading = False
        self.main.set_status("", hide_ms=1)
        self.data = res.get("data") if isinstance(res, dict) else None
        if res.get("cancelled"):
            self.cb_admin.blockSignals(True)
            self.cb_admin.setChecked(False)
            self.cb_admin.blockSignals(False)
            self.main.toast(t("auth.cancelled"))
        self.show_data()

    def show_data(self):
        d = self.data
        if self.reading:
            return
        if not d or d.get("failed"):
            self.table.setRowCount(0)
            self.l_state.setText(t("disk.failed") if d is not None or self.loaded_once else "")
            self.l_state.setVisible(bool(d is not None or self.loaded_once))
            self.l_total.setText("")
            self.l_free.setText("")
            return
        ents = d["entries"]
        self.l_path.setText(d["path"])
        self.l_total.setText(t("disk.folderTotal", size=fmt(d["totalBytes"])))
        self.l_free.setText(t("disk.free", free=fmt(d["fsFreeBytes"]), total=fmt(d["fsTotalBytes"])))
        self.table.setRowCount(len(ents))
        mx = max([1] + [e["sizeBytes"] for e in ents])
        tot = float(d["totalBytes"] or 1)
        for i, e in enumerate(ents):
            name = e["name"]
            tags = []
            if e["otherFs"]:
                tags.append(t("disk.otherFs"))
            if e["partial"]:
                tags.append(t("disk.partial"))
            it = QtWidgets.QTableWidgetItem(QtGui.QIcon(U.draw_pixmap("folder" if e["isDir"] else "doc",
                                                                      T["ACCENT"] if e["isDir"] else T["MUTED"], 16)),
                                            name + ("  ·  " + ", ".join(tags) if tags else ""))
            it.setData(Qt.ItemDataRole.UserRole, e)
            it.setToolTip(e["path"])
            self.table.setItem(i, 0, it)
            w = U.plain()
            hl = QtWidgets.QHBoxLayout(w)
            hl.setContentsMargins(6, 0, 6, 0)
            hl.setSpacing(6)
            bar = U.UsageBar(7)
            bar.set_values(e["sizeBytes"] / float(mx), 0)
            hl.addWidget(bar, 1)
            hl.addWidget(label("%d%%" % int(round(100 * e["sizeBytes"] / tot)), "small"))
            self.table.setCellWidget(i, 1, w)
            si = QtWidgets.QTableWidgetItem(fmt(e["sizeBytes"]))
            si.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(i, 2, si)
            self.table.setRowHeight(i, 30)
        msg = t("disk.empty") if not ents else (t("disk.unreadable") if d.get("unreadable") else "")
        self.l_state.setText(msg)
        self.l_state.setVisible(bool(msg))


# ======================================================================= Acerca (da MAINUAN LIMPEZA)
class AboutPage(QtWidgets.QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(20, 30, 20, 20)
        lay.setSpacing(6)
        lay.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.logo = QtWidgets.QLabel()
        self.logo.setPixmap(U.logo_pixmap(128))
        self.logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.logo)
        tl = label(util.APP_NAME, "h1")
        tl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(tl)
        self.lines = []
        for _i in range(5):
            l = label("", "muted")
            l.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(l)
            self.lines.append(l)
        lay.addSpacing(18)
        self.sc = card()
        self.sc.setMaximumWidth(560)
        g = QtWidgets.QGridLayout(self.sc)
        g.setContentsMargins(18, 14, 18, 14)
        g.setHorizontalSpacing(18)
        g.setVerticalSpacing(5)
        self.sc_title = section_title("")
        g.addWidget(self.sc_title, 0, 0, 1, 2)
        self.sc_rows = []
        keys = [("F1", "shortcuts.about"), ("Ctrl+Q", "shortcuts.quit"), ("Ctrl+Tab · Ctrl+Shift+Tab", "shortcuts.sections"),
                ("F5 · Ctrl+R", "shortcuts.rescan"), ("Ctrl+A", "shortcuts.selectAll"),
                ("Ctrl+Shift+A", "shortcuts.onlySafe"), ("Ctrl+Enter", "shortcuts.clean"),
                ("Ctrl+I", "shortcuts.notes"), ("Ctrl+E", "shortcuts.export")]
        for i, (k, key) in enumerate(keys):
            a = label("<b>%s</b>" % k)
            b = label("", "muted")
            g.addWidget(a, i + 1, 0)
            g.addWidget(b, i + 1, 1)
            self.sc_rows.append((b, key))
        lay.addWidget(self.sc, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addStretch(1)
        self.retranslate()

    def retranslate(self):
        txt = [t("about.version", v=util.VERSION), t("about.author", a=util.AUTHOR), t("about.line1"),
               t("about.line2"), t("about.license")]
        for l, s in zip(self.lines, txt):
            l.setText(s)
        self.sc_title.setText(t("shortcuts.title").upper())
        for b, k in self.sc_rows:
            b.setText(t(k))

    def on_theme(self):
        pass
