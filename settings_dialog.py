# -*- coding: utf-8 -*-
"""Dialoghi di personalizzazione della barra comandi."""
import time

from qgis.PyQt.QtCore import Qt, QSize
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem,
                                 QPushButton, QLabel, QLineEdit, QComboBox, QPlainTextEdit,
                                 QDialogButtonBox, QFormLayout, QSpinBox, QCheckBox, QColorDialog,
                                 QGroupBox, QMessageBox)

from . import config
from .commands import CATALOG, CATALOG_BY_ID, DEFAULT_LAYOUT, SEP, BREAK, CUSTOM_KINDS
from .icons import make_icon, glyph_names


class CustomCommandDialog(QDialog):
    def __init__(self, parent=None, data=None):
        super().__init__(parent)
        self.setWindowTitle("Comando personalizzato")
        data = data or {}
        self._id = data.get("id") or "custom_%d" % int(time.time() * 1000)
        self._color = data.get("color", "#2D7FF9")

        form = QFormLayout()
        self.name = QLineEdit(data.get("label", ""))
        self.tip = QLineEdit(data.get("tip", ""))
        self.glyph = QComboBox()
        for g in glyph_names():
            self.glyph.addItem(make_icon(g, self._color, 32), g, g)
        idx = self.glyph.findData(data.get("glyph", "bolt"))
        self.glyph.setCurrentIndex(max(idx, 0))
        self.color_btn = QPushButton("Colore...")
        self.color_btn.clicked.connect(self._pick_color)
        self._paint_color()
        self.kind = QComboBox()
        for k, label in CUSTOM_KINDS:
            self.kind.addItem(label, k)
        self.kind.setCurrentIndex(max(self.kind.findData(data.get("kind", "qgis_action")), 0))
        self.target = QPlainTextEdit(data.get("target", ""))
        self.target.setMinimumHeight(110)
        form.addRow("Nome:", self.name)
        form.addRow("Suggerimento:", self.tip)
        form.addRow("Icona:", self.glyph)
        form.addRow("Colore:", self.color_btn)
        form.addRow("Tipo:", self.kind)
        form.addRow("Comando:", self.target)

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                              QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(bb)
        self.resize(520, 420)

    def _paint_color(self):
        self.color_btn.setStyleSheet("background:%s;color:white;padding:4px 10px;" % self._color)

    def _pick_color(self):
        c = QColorDialog.getColor(QColor(self._color), self)
        if c.isValid():
            self._color = c.name()
            self._paint_color()

    def _accept(self):
        if not self.name.text().strip() or not self.target.toPlainText().strip():
            QMessageBox.warning(self, "Comando personalizzato", "Nome e comando sono obbligatori.")
            return
        self.accept()

    def data(self):
        return {"id": self._id, "label": self.name.text().strip(),
                "tip": self.tip.text().strip(), "glyph": self.glyph.currentData(),
                "color": self._color, "kind": self.kind.currentData(),
                "target": self.target.toPlainText().strip()}


class ConfigDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Personalizza Layer Panel Pro")
        self.custom = config.load_custom()
        self.layout_ids = config.load_layout()

        self.avail = QListWidget()
        self.active = QListWidget()
        for w in (self.avail, self.active):
            w.setIconSize(QSize(24, 24))
        self.avail.itemDoubleClicked.connect(lambda *_: self._add())
        self.active.itemDoubleClicked.connect(lambda *_: self._remove())

        mid = QVBoxLayout()
        for text, fn in (("Aggiungi  \u2192", self._add), ("\u2190  Rimuovi", self._remove),
                         ("\u2191 Su", lambda: self._move(-1)), ("\u2193 Giu'", lambda: self._move(1)),
                         ("Separatore |", lambda: self._add_special(SEP)),
                         ("A capo \u21b5", lambda: self._add_special(BREAK))):
            b = QPushButton(text)
            b.clicked.connect(fn)
            mid.addWidget(b)
        mid.addStretch(1)

        cols = QHBoxLayout()
        left = QVBoxLayout()
        left.addWidget(QLabel("<b>Comandi disponibili</b>"))
        left.addWidget(self.avail)
        cust = QHBoxLayout()
        for text, fn in (("Nuovo...", self._new_custom), ("Modifica...", self._edit_custom),
                         ("Elimina", self._del_custom)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            cust.addWidget(b)
        left.addLayout(cust)
        right = QVBoxLayout()
        right.addWidget(QLabel("<b>Barra attuale</b> (ordine e righe)"))
        right.addWidget(self.active)
        cols.addLayout(left, 1)
        cols.addLayout(mid)
        cols.addLayout(right, 1)

        opt = QGroupBox("Opzioni")
        f = QFormLayout(opt)
        self.icon_size = QSpinBox()
        self.icon_size.setRange(16, 48)
        self.icon_size.setValue(config.get_int("icon_size", 24))
        self.show_text = QCheckBox("Mostra il testo sotto le icone")
        self.show_text.setChecked(config.get_bool("show_text", False))
        self.mode = QComboBox()
        self.mode.addItem("Automatica: csv/txt con finestra guidata, altri formati diretti", "auto")
        self.mode.addItem("Sempre guidata (finestra Gestione sorgenti dati)", "guided")
        self.mode.addItem("Sempre diretta (senza finestre, tranne i sottolayer)", "direct")
        self.mode.setCurrentIndex(max(self.mode.findData(config.get_str("import_mode", "auto")), 0))
        self.hide_orig = QCheckBox("Nascondi il pannello Layer originale di QGIS")
        self.hide_orig.setChecked(config.get_bool("hide_original", True))
        f.addRow("Dimensione icone:", self.icon_size)
        f.addRow("", self.show_text)
        f.addRow("Importazione file trascinati:", self.mode)
        f.addRow("", self.hide_orig)

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                              QDialogButtonBox.StandardButton.Cancel)
        reset = bb.addButton("Ripristina predefiniti", QDialogButtonBox.ButtonRole.ResetRole)
        reset.clicked.connect(self._reset)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)

        lay = QVBoxLayout(self)
        lay.addLayout(cols, 1)
        lay.addWidget(opt)
        lay.addWidget(bb)
        self.resize(820, 560)
        self._fill()

    # ------------------------------------------------------------------
    def _def(self, cid):
        if cid == SEP:
            return "\u2014 Separatore \u2014", None
        if cid == BREAK:
            return "\u21b5 A capo (nuova riga)", None
        if cid in CATALOG_BY_ID:
            c = CATALOG_BY_ID[cid]
            return c.label, make_icon(c.glyph, c.color, 32)
        for c in self.custom:
            if c["id"] == cid:
                return c["label"] + "  (personalizzato)", make_icon(c.get("glyph", "bolt"),
                                                                    c.get("color", "#2D7FF9"), 32)
        return None, None

    def _mk(self, cid):
        label, icon = self._def(cid)
        if label is None:
            return None
        it = QListWidgetItem(label)
        if icon is not None:
            it.setIcon(icon)
        it.setData(Qt.ItemDataRole.UserRole, cid)
        return it

    def _fill(self):
        self.avail.clear()
        self.active.clear()
        for c in CATALOG:
            self.avail.addItem(self._mk(c.id))
        for c in self.custom:
            self.avail.addItem(self._mk(c["id"]))
        self.layout_ids = [i for i in self.layout_ids if self._def(i)[0] is not None]
        for cid in self.layout_ids:
            it = self._mk(cid)
            if it:
                self.active.addItem(it)

    def _active_ids(self):
        return [self.active.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.active.count())]

    def _add(self):
        it = self.avail.currentItem()
        if it is None:
            return
        cid = it.data(Qt.ItemDataRole.UserRole)
        if cid in self._active_ids():
            return
        row = self.active.currentRow()
        new = self._mk(cid)
        self.active.insertItem(row + 1 if row >= 0 else self.active.count(), new)
        self.active.setCurrentItem(new)

    def _add_special(self, cid):
        row = self.active.currentRow()
        new = self._mk(cid)
        self.active.insertItem(row + 1 if row >= 0 else self.active.count(), new)
        self.active.setCurrentItem(new)

    def _remove(self):
        row = self.active.currentRow()
        if row >= 0:
            self.active.takeItem(row)

    def _move(self, d):
        row = self.active.currentRow()
        new = row + d
        if row < 0 or not (0 <= new < self.active.count()):
            return
        it = self.active.takeItem(row)
        self.active.insertItem(new, it)
        self.active.setCurrentRow(new)

    def _reset(self):
        self.layout_ids = list(DEFAULT_LAYOUT)
        self._fill()

    # personalizzati -----------------------------------------------------
    def _new_custom(self):
        dlg = CustomCommandDialog(self)
        if dlg.exec():
            self.custom.append(dlg.data())
            self._refresh_keep()

    def _selected_custom(self):
        it = self.avail.currentItem()
        if it is None:
            return None
        cid = it.data(Qt.ItemDataRole.UserRole)
        for i, c in enumerate(self.custom):
            if c["id"] == cid:
                return i
        return None

    def _edit_custom(self):
        i = self._selected_custom()
        if i is None:
            QMessageBox.information(self, "Personalizza", "Seleziona un comando personalizzato.")
            return
        dlg = CustomCommandDialog(self, self.custom[i])
        if dlg.exec():
            self.custom[i] = dlg.data()
            self._refresh_keep()

    def _del_custom(self):
        i = self._selected_custom()
        if i is None:
            return
        cid = self.custom[i]["id"]
        del self.custom[i]
        self.layout_ids = [x for x in self._active_ids() if x != cid]
        self._fill()

    def _refresh_keep(self):
        self.layout_ids = self._active_ids()
        self._fill()

    # risultato ------------------------------------------------------------
    def save(self):
        config.save_custom(self.custom)
        config.save_layout(self._active_ids())
        config.set_value("icon_size", self.icon_size.value())
        config.set_value("show_text", self.show_text.isChecked())
        config.set_value("import_mode", self.mode.currentData())
        config.set_value("hide_original", self.hide_orig.isChecked())
