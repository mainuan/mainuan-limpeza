#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""MAINUAN LIMPEZA - janela de confirmação e execução de uma limpeza (com simulação APT).

Licença: GPL-3+.
"""
import util
import scans
import actions
import categories as C
import ui_common as U
from i18n import t
from ui_common import QtWidgets, Qt, T, label, button


class CleanDialog(QtWidgets.QDialog):
    def __init__(self, parent, groups, kind, title, simple=False, body=None):
        super().__init__(parent)
        self.main = parent
        self.groups = [(cid, rows) for cid, rows in groups if rows]
        self.kind = kind
        self.result = None
        self.running = False
        self.sim = None
        self.setWindowTitle(title)
        U.fit_dialog(self, 600, 520)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 18)
        lay.setSpacing(10)
        h = label(title, "h2", True)
        lay.addWidget(h)
        rows = [r for _c, rs in self.groups for r in rs]
        size = C.total(rows)
        if body:
            lay.addWidget(label(body, None, True))
        summ = t("dashboard.actionPreview", count=C.count_items(rows), size=util.fmt_size(size))
        if len(self.groups) > 1:
            summ += " · " + t("page.categoriesCount", count=len(self.groups))
        lay.addWidget(label("<b>%s</b>" % U.esc(summ)))
        self.b_details = button(t("basic.showDetails"), "flat")
        self.b_details.setStyleSheet("text-align: left; color: %s;" % T["ACCENT"])
        self.b_details.clicked.connect(self._toggle_details)
        lay.addWidget(self.b_details, 0, Qt.AlignmentFlag.AlignLeft)
        self.details = QtWidgets.QTreeWidget()
        self.details.setHeaderHidden(True)
        self.details.setColumnCount(2)
        self.details.header().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.details.header().setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        self.details.header().setStretchLastSection(False)
        for cid, rs in self.groups:
            top = QtWidgets.QTreeWidgetItem([t(C.cat(cid)["titleKey"]) + "  ·  " +
                                             t("dashboard.itemsCount", count=C.count_items(rs)),
                                             util.fmt_size(C.total(rs))])
            f = top.font(0)
            f.setBold(True)
            top.setFont(0, f)
            for r in rs[:400]:
                top.addChild(QtWidgets.QTreeWidgetItem([C.resolve(r["name"]), util.fmt_size(r["sizeBytes"])]))
            self.details.addTopLevelItem(top)
            if len(self.groups) == 1:
                top.setExpanded(True)
        lay.addWidget(self.details, 1)
        self.details.setVisible(not simple)
        self.b_details.setText(t("basic.hideDetails") if not simple else t("basic.showDetails"))
        # simulação APT
        self.l_sim = label("", None, True)
        self.sim_list = QtWidgets.QPlainTextEdit()
        self.sim_list.setReadOnly(True)
        self.sim_list.setMaximumHeight(90)
        self.sim_list.hide()
        lay.addWidget(self.l_sim)
        lay.addWidget(self.sim_list)
        admin = any(C.cat(cid)["admin"] for cid, _r in self.groups)
        notes = [t("page.rootNote") if admin else t("page.userNote")]
        if any(cid == "leftovers" for cid, _r in self.groups):
            notes.append(t("leftovers.recoverable"))
        if any(cid != "leftovers" for cid, _r in self.groups):
            notes.append(t("page.irreversible"))
        self.l_notes = label(" ".join(notes), "muted", True)
        lay.addWidget(self.l_notes)
        self.progress = QtWidgets.QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        self.l_live = label("", "small")
        self.l_live.hide()
        lay.addWidget(self.progress)
        lay.addWidget(self.l_live)
        bh = QtWidgets.QHBoxLayout()
        bh.addStretch(1)
        self.b_cancel = button(t("common.cancel"))
        self.b_cancel.clicked.connect(self.reject)
        self.b_ok = button(t("page.cleanNow"), "primary")
        self.b_ok.clicked.connect(self.run)
        bh.addWidget(self.b_cancel)
        bh.addWidget(self.b_ok)
        lay.addLayout(bh)
        self.b_cancel.setFocus()
        self._simulate()

    def _toggle_details(self):
        vis = not self.details.isVisible()
        self.details.setVisible(vis)
        self.b_details.setText(t("basic.hideDetails") if vis else t("basic.showDetails"))

    def _simulate(self):
        purge = [p for cid, rs in self.groups if cid in ("kernels", "drivers") for r in rs for p in (r.get("packages") or [])]
        rem = [p for cid, rs in self.groups if cid in ("apps", "orphans") for r in rs for p in (r.get("packages") or [])]
        if not purge and not rem:
            self.l_sim.hide()
            return
        self.sim = {"loading": True}
        self.l_sim.setText(t("simulation.simulating"))
        self.b_ok.setEnabled(False)

        def work():
            res = []
            if purge:
                res.append(scans.simulate_removal(purge, True))
            if rem:
                res.append(scans.simulate_removal(rem, False))
            return res

        self.main.run_task(work, (), self._simulated)

    def _simulated(self, res):
        if not self.isVisible() and self.result is not None:
            return
        if isinstance(res, dict):
            res = [{"removes": [], "blocked": None, "error": res.get("error")}]
        removes = []
        for r in res:
            for p in r.get("removes", []):
                if p not in removes:
                    removes.append(p)
        blocked = next((r["blocked"] for r in res if r.get("blocked")), None)
        error = next((r["error"] for r in res if r.get("error")), None)
        self.sim = {"loading": False, "removes": removes, "blocked": blocked, "error": error}
        if error:
            self.l_sim.setText("<span style='color:%s'>%s</span>" % (T["DANGER"], U.esc(t("simulation.error",
                                                                                       error=error))))
        elif blocked:
            self.l_sim.setText("<span style='color:%s'><b>%s</b></span>" % (
                T["DANGER"], U.esc(t("simulation.blocked", name=blocked))))
        else:
            self.l_sim.setText("<b>%s</b>" % U.esc(t("simulation.packages", count=len(removes))))
        if removes:
            self.sim_list.setPlainText(", ".join(removes))
            self.sim_list.show()
        self.b_ok.setEnabled(not error and not blocked and not self.running)

    def run(self):
        if self.running:
            return
        self.running = True
        self.b_ok.setEnabled(False)
        self.b_cancel.setEnabled(False)
        self.b_ok.setText(t("page.cleaning"))
        self.progress.show()
        self.l_live.show()
        self.main.set_busy(True)
        sig = self.main.sig_line

        def work():
            res, cancelled = actions.clean(self.groups, self.kind, on_line=lambda l: sig.emit(l))
            return {"results": res, "cancelled": cancelled}

        sig.connect(self._line)
        self.main.run_task(work, (), self._done)

    def _line(self, line):
        s = line.strip()
        if s and not s.startswith("@@"):
            self.l_live.setText(s[:110])

    def _done(self, res):
        try:
            self.main.sig_line.disconnect(self._line)
        except (RuntimeError, TypeError):
            pass
        self.main.set_busy(False)
        self.result = res
        self.accept()

    def reject(self):
        if self.running:
            return
        super().reject()

    def closeEvent(self, e):
        if self.running:
            e.ignore()
            return
        super().closeEvent(e)
