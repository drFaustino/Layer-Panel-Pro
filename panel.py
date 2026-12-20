# -*- coding: utf-8 -*-
"""Widget principale: barra comandi fissa + albero dei layer."""
import os
import traceback

from qgis.PyQt.QtCore import Qt, QSize, QTimer, QModelIndex, QUrl, pyqtSignal
from qgis.PyQt.QtGui import QDesktopServices, QGuiApplication
from qgis.PyQt.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QToolButton, QLineEdit, QLabel,
                                 QMenu, QFrame, QInputDialog, QMessageBox, QFileDialog, QSizePolicy,
                                 QAbstractItemView)
from qgis.core import (Qgis, QgsProject, QgsLayerTree, QgsLayerTreeModel, QgsVectorLayer,
                       QgsRasterLayer, QgsMapLayerStyle, QgsMapThemeCollection, QgsRectangle,
                       QgsCoordinateTransform, QgsLayerDefinition, QgsMimeDataUtils, QgsVectorFileWriter,
                        QgsRasterFileWriter, QgsRasterPipe,
                       QgsMessageLog, QgsWkbTypes)
from qgis.gui import (QgsLayerTreeView, QgsLayerTreeViewMenuProvider, QgsQueryBuilder,
                      QgsProjectionSelectionDialog)

from . import config
from .compat import QAction
from .commands import CATALOG_BY_ID, SEP, BREAK
from .flowlayout import FlowLayout, BreakWidget, Separator
from .icons import make_icon, BLUE, GREEN, ORANGE, RED, PURPLE, TEAL, PINK, GRAY, AMBER, INDIGO
from .importer import Importer
from .settings_dialog import ConfigDialog


# ----------------------------------------------------------------------------
class DropTreeView(QgsLayerTreeView):
    """QgsLayerTreeView che accetta anche file / URI esterni."""

    def __init__(self, panel, parent=None):
        super().__init__(parent)
        self.panel = panel

    @staticmethod
    def _is_external(md):
        if md.hasFormat("application/qgis.layertreemodeldata"):
            return False
        try:
            if QgsMimeDataUtils.isUriList(md):
                return True
        except Exception:
            pass
        if md.hasUrls():
            return True
        return md.hasText() and os.path.exists(md.text().strip().strip('"'))

    def dragEnterEvent(self, e):
        if self._is_external(e.mimeData()):
            e.acceptProposedAction()
        else:
            super().dragEnterEvent(e)

    def dragMoveEvent(self, e):
        if self._is_external(e.mimeData()):
            e.acceptProposedAction()
        else:
            super().dragMoveEvent(e)

    def dropEvent(self, e):
        md = e.mimeData()
        if self._is_external(md):
            pt = e.position().toPoint() if hasattr(e, "position") else e.pos()
            e.acceptProposedAction()
            self.panel.handle_external_drop(md, pt)
        else:
            super().dropEvent(e)


class MenuProvider(QgsLayerTreeViewMenuProvider):
    def __init__(self, panel):
        super().__init__()
        self.panel = panel

    def createContextMenu(self):
        try:
            return self.panel.build_context_menu()
        except Exception:
            QgsMessageLog.logMessage(traceback.format_exc(), "Layer Panel Pro")
            return None


# ----------------------------------------------------------------------------
class LayerPanel(QWidget):
    settingsChanged = pyqtSignal()

    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.project = QgsProject.instance()
        self._syncing = False
        self._style_clip = None
        self._group_clipboard = None  # copia temporanea di un gruppo dell'albero layer
        self._buttons = []          # (button, requires)
        self._custom = {}
        self.importer = Importer(iface, self)

        self._build_ui()
        self.rebuild_toolbar()
        self._connect()
        self.update_states()
        self.update_info()

    # ================================================================== UI
    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(3)

        # intestazione: pulsante espandi/comprimi + impostazioni
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(3)
        self.btn_toggle = QToolButton()
        self.btn_toggle.setText("Comandi")
        self.btn_toggle.setCheckable(True)
        self.btn_toggle.setAutoRaise(True)
        self.btn_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.btn_toggle.setToolTip("Espandi / comprimi la barra dei comandi")
        self.btn_toggle.setStyleSheet("QToolButton{font-weight:bold;padding:2px 4px;}")
        expanded = config.get_bool("toolbar_expanded", True)
        self.btn_toggle.setChecked(expanded)
        self.btn_toggle.toggled.connect(self._set_expanded)
        head.addWidget(self.btn_toggle)
        head.addStretch(1)
        self.btn_cfg = QToolButton()
        self.btn_cfg.setIcon(make_icon("gear", GRAY, 48))
        self.btn_cfg.setIconSize(QSize(20, 20))
        self.btn_cfg.setAutoRaise(True)
        self.btn_cfg.setToolTip("Personalizza barra comandi e opzioni")
        self.btn_cfg.clicked.connect(self.cmd_settings)
        head.addWidget(self.btn_cfg)
        lay.addLayout(head)

        # barra comandi (sempre visibile, va a capo)
        self.tb_frame = QFrame()
        self.tb_frame.setObjectName("lppToolbar")
        self.tb_frame.setStyleSheet(
            "QFrame#lppToolbar{background:palette(alternate-base);"
            "border:1px solid palette(mid);border-radius:5px;}"
            "QFrame#lppToolbar QToolButton{padding:2px;border-radius:4px;}"
            "QFrame#lppToolbar QToolButton:hover{background:palette(midlight);"
            "border:1px solid palette(mid);}")
        self.flow = FlowLayout(self.tb_frame, margin=3, hspacing=2, vspacing=2)
        self.tb_frame.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(220)
        lay.addWidget(self.tb_frame)
        self._set_expanded(expanded)

        # filtro + impostazioni
        row = QHBoxLayout()
        row.setSpacing(3)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filtra layer e gruppi...")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.apply_filter)
        row.addWidget(self.search, 1)
        lay.addLayout(row)

        # albero
        root = self.project.layerTreeRoot()
        self.model = QgsLayerTreeModel(root, self)
        for name in ("AllowNodeReorder", "AllowNodeRename", "AllowNodeChangeVisibility",
                     "ShowLegend", "UseEmbeddedWidgets", "UseTextFormatting",
                     "DeferredLegendInvalidation"):
            flag = self._flag(name)
            if flag is not None:
                try:
                    self.model.setFlag(flag, True)
                except Exception:
                    pass
        self.view = DropTreeView(self, self)
        self.view.setModel(self.model)
        self.view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.view.setDragEnabled(True)
        self.view.setAcceptDrops(True)
        self.view.viewport().setAcceptDrops(True)
        self.view.setDropIndicatorShown(True)
        self.view.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self._provider = MenuProvider(self)
        self.view.setMenuProvider(self._provider)
        lay.addWidget(self.view, 1)

        self.info = QLabel()
        self.info.setStyleSheet("color:palette(dark);padding:1px 4px;")
        self.info.setWordWrap(True)
        lay.addWidget(self.info)

    @staticmethod
    def _flag(name):
        enum = getattr(QgsLayerTreeModel, "Flag", None)
        if enum is not None and hasattr(enum, name):
            return getattr(enum, name)
        return getattr(QgsLayerTreeModel, name, None)

    def _connect(self):
        root = self.project.layerTreeRoot()
        self.view.currentLayerChanged.connect(self._on_view_layer)
        self.view.selectionModel().selectionChanged.connect(lambda *_: self._on_selection())
        self.view.doubleClicked.connect(self._on_double_click)
        self.iface.currentLayerChanged.connect(self._on_iface_layer)
        root.addedChildren.connect(self._tree_changed)
        root.removedChildren.connect(self._tree_changed)
        self.project.layersAdded.connect(lambda *_: self._tree_changed())

    def cleanup(self):
        try:
            self.iface.currentLayerChanged.disconnect(self._on_iface_layer)
        except Exception:
            pass

    # ======================================================== messaggi
    def push(self, text, level=None, duration=6):
        try:
            self.iface.messageBar().pushMessage("Layer Panel Pro", text,
                                                level if level is not None else Qgis.MessageLevel.Info,
                                                duration)
        except Exception:
            pass

    def _error(self, text=None):
        QgsMessageLog.logMessage(traceback.format_exc(), "Layer Panel Pro", Qgis.MessageLevel.Critical)
        self.push(text or "Errore nel comando (vedi registro messaggi, scheda Layer Panel Pro).",
                  Qgis.MessageLevel.Critical, 8)

    # ================================================= barra comandi
    def _set_expanded(self, on=True):
        on = bool(on)
        self.btn_toggle.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
        self.tb_frame.setVisible(on)
        config.set_value("toolbar_expanded", on)
        if on:
            QTimer.singleShot(0, self._fit_toolbar)

    def rebuild_toolbar(self):
        while self.flow.count():
            item = self.flow.takeAt(0)
            w = item.widget() if item is not None else None
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self._buttons = []
        self._custom = {c["id"]: c for c in config.load_custom()}
        size = config.get_int("icon_size", 24)
        text = config.get_bool("show_text", False)
        for cid in config.load_layout():
            if cid == SEP:
                self.flow.addWidget(Separator())
            elif cid == BREAK:
                self.flow.addWidget(BreakWidget())
            elif cid in CATALOG_BY_ID:
                c = CATALOG_BY_ID[cid]
                self._add_button(cid, c.label, c.tip, c.glyph, c.color, c.requires, c.menu, size, text)
            elif cid in self._custom:
                c = self._custom[cid]
                self._add_button(cid, c["label"], c.get("tip", ""), c.get("glyph", "bolt"),
                                 c.get("color", BLUE), "custom", False, size, text)
        self.flow.invalidate()
        self.tb_frame.updateGeometry()
        self.update_states()
        QTimer.singleShot(0, self._fit_toolbar)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self._fit_toolbar)

    def _fit_toolbar(self):
        """Imposta l'altezza della barra in base alla larghezza corrente."""
        try:
            fw = self.tb_frame.frameWidth()
            w = max(self.tb_frame.width() - 2 * fw, 50)
            h = self.flow.heightForWidth(w) + 2 * fw
            if self.tb_frame.height() != h or self.tb_frame.minimumHeight() != h:
                self.tb_frame.setFixedHeight(h)
        except Exception:
            pass

    def _add_button(self, cid, label, tip, glyph, color, requires, is_menu, size, show_text):
        b = QToolButton()
        b.setIcon(make_icon(glyph, color, max(48, size * 2)))
        b.setIconSize(QSize(size, size))
        b.setToolTip("<b>%s</b><br>%s" % (label, tip) if tip else label)
        b.setAutoRaise(True)
        if show_text:
            b.setText(label)
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            b.setMinimumWidth(size + 28)
        else:
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        if is_menu:
            m = QMenu(b)
            m.aboutToShow.connect(lambda mm=m, c=cid: self._populate_menu(c, mm))
            b.setMenu(m)
            b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        else:
            b.clicked.connect(lambda _=False, c=cid: self.run_command(c))
        self.flow.addWidget(b)
        self._buttons.append((b, requires))

    def _populate_menu(self, cid, menu):
        menu.clear()
        try:
            getattr(self, "populate_" + cid)(menu)
        except Exception:
            self._error()

    def run_command(self, cid):
        try:
            if cid in self._custom:
                self.run_custom(self._custom[cid])
                return
            fn = getattr(self, "cmd_" + cid, None)
            if fn is None:
                self.push("Comando non implementato: %s" % cid, Qgis.MessageLevel.Warning)
                return
            fn()
        except Exception:
            self._error()
        self.update_states()

    def update_states(self):
        layers = self.target_layers()
        has_node = bool(self.target_nodes())
        has_layer = bool(layers)
        has_vec = any(isinstance(l, QgsVectorLayer) for l in layers)
        for b, req in self._buttons:
            if req == "node":
                b.setEnabled(has_node)
            elif req == "layer":
                b.setEnabled(has_layer)
            elif req == "vector":
                b.setEnabled(has_vec)
            else:
                b.setEnabled(True)

    # ================================================ selezione / helper
    def target_nodes(self):
        try:
            nodes = list(self.view.selectedNodes(True))
        except Exception:
            nodes = []
        if not nodes:
            n = self.view.currentNode()
            if n is not None:
                nodes = [n]
        return nodes

    def target_layers(self):
        out, seen = [], set()
        for n in self.target_nodes():
            if QgsLayerTree.isLayer(n):
                lyrs = [n.layer()]
            else:
                lyrs = [x.layer() for x in n.findLayers()]
            for l in lyrs:
                if l is not None and l.id() not in seen:
                    seen.add(l.id())
                    out.append(l)
        if not out:
            cl = self.view.currentLayer()
            if cl is not None:
                out.append(cl)
        return out

    def _first_layer(self):
        ls = self.target_layers()
        return ls[0] if ls else None

    def _target_parent(self):
        """Gruppo e indice dove inserire un nuovo elemento."""
        root = self.project.layerTreeRoot()
        node = self.view.currentNode()
        if node is None:
            return root, 0
        if QgsLayerTree.isGroup(node):
            return node, 0
        p = node.parent() or root
        return p, self._idx(p, node)

    @staticmethod
    def _idx(parent, node):
        try:
            return parent.children().index(node)
        except ValueError:
            for i, c in enumerate(parent.children()):
                if c is node:
                    return i
        return 0

    def refresh_symbology(self, layer):
        try:
            self.view.refreshLayerSymbology(layer.id())
        except Exception:
            pass
        try:
            self.iface.layerTreeView().refreshLayerSymbology(layer.id())
        except Exception:
            pass

    # ============================================ sincronizzazione
    def _on_view_layer(self, layer):
        if self._syncing:
            return
        self._syncing = True
        try:
            if layer is not None:
                self.iface.setActiveLayer(layer)
            QTimer.singleShot(0, self._sync_insertion_point)
        finally:
            self._syncing = False
        self.update_states()
        self.update_info()

    def _on_iface_layer(self, layer):
        if self._syncing or layer is None:
            return
        self._syncing = True
        try:
            if self.view.currentLayer() is not layer:
                self.view.setCurrentLayer(layer)
        finally:
            self._syncing = False
        self.update_info()

    def _on_selection(self):
        self.update_states()
        self.update_info()

    def _sync_insertion_point(self):
        try:
            self.project.layerTreeRegistryBridge().setLayerInsertionPoint(
                self.view.layerTreeInsertionPoint())
        except Exception:
            pass

    def _on_double_click(self, index):
        node = self.view.index2node(index)
        if node is not None and QgsLayerTree.isLayer(node) and node.layer() is not None:
            self.iface.showLayerProperties(node.layer())

    def update_info(self):
        root = self.project.layerTreeRoot()
        lyr = self.view.currentLayer()
        if lyr is None:
            n_l = len(root.findLayers())
            n_g = len(root.findGroups(True))
            self.info.setText("%d layer \u00b7 %d gruppi" % (n_l, n_g))
            return
        parts = [lyr.name()]
        try:
            if isinstance(lyr, QgsVectorLayer):
                parts.append(QgsWkbTypes.displayString(lyr.wkbType()))
                parts.append("%d elementi" % lyr.featureCount())
            elif isinstance(lyr, QgsRasterLayer):
                parts.append("raster %dx%d, %d bande" % (lyr.width(), lyr.height(), lyr.bandCount()))
            parts.append(lyr.crs().authid() or "CRS ?")
        except Exception:
            pass
        self.info.setText(" \u00b7 ".join(parts))

    def _tree_changed(self, *args):
        QTimer.singleShot(60, self._after_tree_change)

    def _after_tree_change(self):
        if self.search.text().strip():
            self.apply_filter(self.search.text())
        self.update_states()
        self.update_info()

    # ===================================================== filtro
    def apply_filter(self, text):
        self._filter_rec(QModelIndex(), (text or "").strip().lower())

    def _filter_rec(self, parent, text):
        any_visible = False
        for r in range(self.model.rowCount(parent)):
            idx = self.model.index(r, 0, parent)
            node = self.view.index2node(idx)
            if node is None:
                continue
            name = node.name().lower()
            if QgsLayerTree.isGroup(node):
                if text and text in name:
                    self._filter_rec(idx, "")
                    vis = True
                else:
                    child_vis = self._filter_rec(idx, text)
                    vis = (not text) or child_vis
                    if text and child_vis:
                        self.view.setExpanded(idx, True)
            else:
                vis = (not text) or (text in name)
            self.view.setRowHidden(r, parent, not vis)
            any_visible = any_visible or vis
        return any_visible

    # ===================================================== drop esterno
    def handle_external_drop(self, md, pos):
        parent, index, layer = self._drop_target(pos)
        uris, paths = [], []
        try:
            if QgsMimeDataUtils.isUriList(md):
                uris = list(QgsMimeDataUtils.decodeUriList(md))
        except Exception:
            uris = []
        if not uris:
            paths = self._paths_from_mime(md)
        QTimer.singleShot(0, lambda: self._run_drop(paths, uris, parent, index, layer))

    @staticmethod
    def _paths_from_mime(md):
        paths = []
        if md.hasUrls():
            for u in md.urls():
                if u.isLocalFile():
                    paths.append(u.toLocalFile())
                else:
                    s = u.toString()
                    low = s.lower().split("?")[0]
                    if low.startswith(("http://", "https://")):
                        if low.endswith((".zip", ".kmz")):
                            paths.append("/vsizip//vsicurl/" + s)
                        else:
                            paths.append("/vsicurl/" + s)
        elif md.hasText():
            t = md.text().strip().strip('"')
            if os.path.exists(t):
                paths.append(t)
        return paths

    def _drop_target(self, pos):
        root = self.project.layerTreeRoot()
        idx = self.view.indexAt(pos)
        node = None
        while idx.isValid():
            node = self.view.index2node(idx)
            if node is not None:
                break
            idx = idx.parent()
        if node is None:
            return root, 0, None
        if QgsLayerTree.isGroup(node):
            return node, 0, None
        p = node.parent() or root
        return p, self._idx(p, node), node.layer()

    def _run_drop(self, paths, uris, parent, index, layer):
        try:
            if uris:
                self.importer.add_uri_list(uris, parent, index)
            if paths:
                self.importer.handle_paths(paths, parent, index, layer)
        except Exception:
            self._error()
        self._after_tree_change()

    # ============================================================ comandi
    # --- gruppi -----------------------------------------------------------
    def cmd_copy_group(self):
        """Copia in memoria la struttura completa del gruppo selezionato."""
        node = self.view.currentNode()
        if node is None or not QgsLayerTree.isGroup(node):
            self.push("Seleziona un gruppo da copiare.", Qgis.MessageLevel.Warning, 4)
            return
        self._group_clipboard = node.clone()
        self.push("Gruppo '%s' copiato. Usa Incolla gruppo per duplicarlo." % node.name(),
                  Qgis.MessageLevel.Success, 4)

    def cmd_paste_group(self):
        """Incolla una copia del gruppo nel gruppo selezionato o accanto al nodo."""
        if self._group_clipboard is None:
            self.push("Nessun gruppo copiato. Usa prima 'Copia gruppo'.",
                      Qgis.MessageLevel.Warning, 4)
            return
        parent, idx = self._target_parent()
        clone = self._group_clipboard.clone()
        base = "%s (copia)" % self._group_clipboard.name()
        existing = {child.name() for child in parent.children()}
        name = base
        suffix = 2
        while name in existing:
            name = "%s %d" % (base, suffix)
            suffix += 1
        clone.setName(name)
        parent.insertChildNode(idx, clone)
        self.view.setCurrentIndex(self.model.node2index(clone))
        self.project.setDirty(True)
        self.push("Gruppo '%s' incollato." % name, Qgis.MessageLevel.Success, 4)

    def cmd_show_layer(self):
        node = self.view.currentNode()
        if node is not None and QgsLayerTree.isLayer(node):
            node.setItemVisibilityChecked(True)
            self.project.setDirty(True)

    def cmd_hide_layer(self):
        node = self.view.currentNode()
        if node is not None and QgsLayerTree.isLayer(node):
            node.setItemVisibilityChecked(False)
            self.project.setDirty(True)

    def cmd_add_group(self):
        parent, idx = self._target_parent()
        name, ok = QInputDialog.getText(self, "Aggiungi gruppo", "Nome del gruppo:", text="nuovo gruppo")
        if not ok or not name.strip():
            return
        grp = parent.insertGroup(idx, name.strip())
        self.view.setCurrentIndex(self.model.node2index(grp))

    def cmd_group_selected(self):
        nodes = self.view.selectedNodes(True)
        if not nodes:
            self.push("Seleziona almeno un layer o gruppo.", Qgis.MessageLevel.Warning)
            return
        name, ok = QInputDialog.getText(self, "Crea gruppo da selezione", "Nome del gruppo:",
                                        text="nuovo gruppo")
        if not ok or not name.strip():
            return
        first = nodes[0]
        parent = first.parent() or self.project.layerTreeRoot()
        grp = parent.insertGroup(self._idx(parent, first), name.strip())
        for n in nodes:
            grp.addChildNode(n.clone())      # prima si inserisce la copia...
            n.parent().removeChildNode(n)    # ...poi si rimuove l'originale
        self.view.setCurrentIndex(self.model.node2index(grp))

    def cmd_remove(self):
        nodes = self.view.selectedNodes(True)
        if not nodes:
            return
        n_groups = sum(1 for n in nodes if QgsLayerTree.isGroup(n))
        n_layers = len(self.target_layers())
        msg = "Rimuovere dal progetto %d layer" % n_layers
        if n_groups:
            msg += " e %d gruppo/i" % n_groups
        msg += "?"
        if QMessageBox.question(self, "Elimina", msg,
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                                ) != QMessageBox.StandardButton.Yes:
            return
        for n in nodes:
            if QgsLayerTree.isLayer(n):
                self.project.removeMapLayer(n.layerId())
            else:
                ids = n.findLayerIds()
                if ids:
                    self.project.removeMapLayers(ids)
                if n.parent() is not None:
                    n.parent().removeChildNode(n)

    def cmd_duplicate(self):
        root = self.project.layerTreeRoot()
        for lyr in self.target_layers():
            clone = lyr.clone()
            if clone is None:
                continue
            clone.setName(lyr.name() + " copia")
            self.project.addMapLayer(clone, False)
            node = root.findLayer(lyr.id())
            parent = node.parent() if node is not None else root
            idx = self._idx(parent, node) if node is not None else 0
            parent.insertLayer(idx, clone)

    def cmd_rename(self):
        # L'editing inline del QgsLayerTreeView dipende dai flag/versioni Qt.
        # Il dialogo esplicito funziona in modo uniforme per layer e gruppi.
        node = self.view.currentNode()
        if node is None:
            nodes = self.target_nodes()
            node = nodes[0] if nodes else None
        if node is None:
            self.push("Seleziona un layer o un gruppo da rinominare.",
                      Qgis.MessageLevel.Warning, 4)
            return
        name, ok = QInputDialog.getText(
            self, "Rinomina", "Nuovo nome:", text=node.name())
        if not ok:
            return
        name = name.strip()
        if not name:
            self.push("Il nome non può essere vuoto.", Qgis.MessageLevel.Warning, 4)
            return
        if name == node.name():
            return
        node.setName(name)
        self.project.setDirty(True)
        self.push("Elemento rinominato in '%s'." % name, Qgis.MessageLevel.Success, 3)

    # --- importazione ----------------------------------------------------
    def cmd_add_file(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Aggiungi file", "", "Tutti i file (*.*)")
        if paths:
            parent, idx = self._target_parent()
            self.importer.handle_paths(paths, parent, idx)

    def cmd_add_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Aggiungi cartella / geodatabase")
        if d:
            parent, idx = self._target_parent()
            self.importer.handle_paths([d], parent, idx)

    def _open_page(self, page):
        parent, idx = self._target_parent()
        self.importer.open_dsm_page(page, None, parent, idx)

    def populate_import(self, menu):
        def add(text, glyph, color, fn):
            a = menu.addAction(make_icon(glyph, color, 32), text)
            a.triggered.connect(lambda checked=False, f=fn: self._safe(f))
            return a
        add("Aggiungi file (qualsiasi formato)...", "file_plus", GREEN, self.cmd_add_file)
        add("Aggiungi cartella / geodatabase...", "folder", ORANGE, self.cmd_add_folder)
        menu.addSeparator()
        for text, glyph, color, page in (
                ("Vettore...", "vector", BLUE, "ogr"),
                ("Raster...", "raster", GREEN, "gdal"),
                ("Testo delimitato (CSV/TXT)...", "table", TEAL, "delimitedtext"),
                ("GeoPackage...", "db", PURPLE, "GPKG"),
                ("SpatiaLite...", "db", PURPLE, "spatialite"),
                ("PostgreSQL / PostGIS...", "db", INDIGO, "postgres"),
                ("Mesh...", "layers", GRAY, "mdal"),
                ("Nuvola di punti...", "cloud", AMBER, "pointcloud"),
                ("Layer virtuale...", "script", PINK, "virtual"),
                ("WMS / WMTS...", "globe", BLUE, "wms"),
                ("WFS / OGC API Features...", "globe", TEAL, "WFS")):
            add(text, glyph, color, lambda p=page: self._open_page(p))
        menu.addSeparator()
        add("Gestione sorgenti dati (tutte)...", "gear", GRAY, lambda: self._open_page(""))
        menu.addSeparator()
        add("Apri progetto QGIS...", "project", ORANGE, self._open_project_dialog)
        add("Importa file di stile (.qml/.sld)...", "brush", PINK, self.cmd_load_style)
        add("Importa definizione layer (.qlr)...", "file", TEAL, self._import_qlr_dialog)
        add("Importa modello di stampa (.qpt)...", "file", INDIGO, self._import_qpt_dialog)

    def _safe(self, fn):
        try:
            fn()
        except Exception:
            self._error()
        self.update_states()

    def _open_project_dialog(self):
        p, _ = QFileDialog.getOpenFileName(self, "Apri progetto", "", "Progetti QGIS (*.qgz *.qgs)")
        if p:
            self.importer.handle_paths([p])

    def _import_qlr_dialog(self):
        p, _ = QFileDialog.getOpenFileName(self, "Definizione layer", "", "Layer definition (*.qlr)")
        if p:
            parent, idx = self._target_parent()
            self.importer.handle_paths([p], parent, idx)

    def _import_qpt_dialog(self):
        p, _ = QFileDialog.getOpenFileName(self, "Modello di stampa", "", "Modello (*.qpt)")
        if p:
            self.importer.handle_paths([p])

    # --- stili -------------------------------------------------------------
    def cmd_copy_style(self):
        lyr = self._first_layer()
        if lyr is None:
            return
        st = QgsMapLayerStyle()
        st.readFromLayer(lyr)
        geom = lyr.geometryType() if isinstance(lyr, QgsVectorLayer) else None
        self._style_clip = (st, lyr.type(), geom, lyr.name())
        self.push("Stile di '%s' copiato." % lyr.name(), Qgis.MessageLevel.Info, 3)

    def cmd_paste_style(self):
        if not self._style_clip:
            self.push("Nessuno stile copiato.", Qgis.MessageLevel.Warning)
            return
        st, ltype, geom, src = self._style_clip
        n = 0
        for lyr in self.target_layers():
            if lyr.type() != ltype:
                continue
            if isinstance(lyr, QgsVectorLayer) and geom is not None and lyr.geometryType() != geom:
                self.push("'%s': tipo di geometria diverso, stile non incollato." % lyr.name(),
                          Qgis.MessageLevel.Warning)
                continue
            st.writeToLayer(lyr)
            lyr.triggerRepaint()
            self.refresh_symbology(lyr)
            n += 1
        if n:
            self.push("Stile di '%s' incollato su %d layer." % (src, n), Qgis.MessageLevel.Success, 3)

    def cmd_load_style(self):
        lyrs = self.target_layers()
        if not lyrs:
            return
        p, _ = QFileDialog.getOpenFileName(self, "Carica stile", "", "Stili (*.qml *.sld)")
        if p:
            self.importer.apply_style(p, lyrs)

    def cmd_save_style(self):
        lyr = self._first_layer()
        if lyr is None:
            return
        p, flt = QFileDialog.getSaveFileName(self, "Salva stile", lyr.name(),
                                             "QGIS Layer Style (*.qml);;SLD (*.sld)")
        if not p:
            return
        if "sld" in flt.lower() and not p.lower().endswith(".sld"):
            p += ".sld"
        elif not os.path.splitext(p)[1]:
            p += ".qml"
        from .importer import _res
        if p.lower().endswith(".sld"):
            ok, msg = _res(lyr.saveSldStyle(p))
        else:
            ok, msg = _res(lyr.saveNamedStyle(p))
        self.push("Stile salvato." if ok else "Errore: %s" % msg,
                  Qgis.MessageLevel.Success if ok else Qgis.MessageLevel.Warning, 4)

    def populate_style(self, menu):
        lyr = self._first_layer()
        en = lyr is not None

        def add(m, text, glyph, color, fn, enabled=True, checkable=False, checked=False):
            a = m.addAction(make_icon(glyph, color, 32), text)
            a.setEnabled(enabled)
            if checkable:
                a.setCheckable(True)
                a.setChecked(checked)
            a.triggered.connect(lambda c=False, f=fn: self._safe(f))
            return a
        add(menu, "Copia stile", "copy", PINK, self.cmd_copy_style, en)
        add(menu, "Incolla stile", "paste", PINK, self.cmd_paste_style, en and bool(self._style_clip))
        menu.addSeparator()
        add(menu, "Carica stile da file...", "import", TEAL, self.cmd_load_style, en)
        add(menu, "Salva stile su file...", "export", TEAL, self.cmd_save_style, en)
        menu.addSeparator()
        sub = menu.addMenu(make_icon("layers", INDIGO, 32), "Stili multipli")
        sub.setEnabled(en)
        if en:
            sm = lyr.styleManager()
            cur = sm.currentStyle()
            for name in sm.styles():
                add(sub, name, "brush", PINK, lambda n=name: self._set_style(lyr, n),
                    True, True, name == cur)
            sub.addSeparator()
            add(sub, "Aggiungi stile corrente...", "plus", GREEN, lambda: self._add_style(lyr))
            add(sub, "Rinomina stile corrente...", "rename", GRAY, lambda: self._rename_style(lyr))
            add(sub, "Rimuovi stile corrente", "trash", RED, lambda: self._remove_style(lyr),
                len(sm.styles()) > 1)
        menu.addSeparator()
        add(menu, "Salva come predefinito", "save", GREEN, self._save_default_style, en)
        add(menu, "Ripristina stile predefinito", "refresh", AMBER, self._load_default_style, en)
        act = self._main_action("mActionStyleDock")
        if act is not None:
            menu.addSeparator()
            add(menu, "Pannello stile layer", "props", BLUE, act.trigger)

    def _main_action(self, name):
        try:
            return self.iface.mainWindow().findChild(QAction, name)
        except Exception:
            return None

    def _set_style(self, lyr, name):
        lyr.styleManager().setCurrentStyle(name)
        lyr.triggerRepaint()
        self.refresh_symbology(lyr)

    def _add_style(self, lyr):
        name, ok = QInputDialog.getText(self, "Nuovo stile", "Nome dello stile:")
        if ok and name.strip():
            sm = lyr.styleManager()
            sm.addStyleFromLayer(name.strip())
            sm.setCurrentStyle(name.strip())

    def _rename_style(self, lyr):
        sm = lyr.styleManager()
        old = sm.currentStyle()
        name, ok = QInputDialog.getText(self, "Rinomina stile", "Nuovo nome:", text=old)
        if ok and name.strip() and name != old:
            sm.renameStyle(old, name.strip())

    def _remove_style(self, lyr):
        sm = lyr.styleManager()
        cur = sm.currentStyle()
        others = [s for s in sm.styles() if s != cur]
        if others:
            sm.setCurrentStyle(others[0])
            sm.removeStyle(cur)
            lyr.triggerRepaint()
            self.refresh_symbology(lyr)

    def _save_default_style(self):
        from .importer import _res
        for lyr in self.target_layers():
            ok, msg = _res(lyr.saveDefaultStyle())
            self.push(("Stile predefinito salvato per '%s'." % lyr.name()) if ok
                      else "Errore su '%s': %s" % (lyr.name(), msg),
                      Qgis.MessageLevel.Success if ok else Qgis.MessageLevel.Warning, 4)

    def _load_default_style(self):
        from .importer import _res
        for lyr in self.target_layers():
            ok, msg = _res(lyr.loadDefaultStyle())
            lyr.triggerRepaint()
            self.refresh_symbology(lyr)

    # --- viste (temi mappa) -----------------------------------------------------
    def populate_views(self, menu):
        coll = self.project.mapThemeCollection()
        root = self.project.layerTreeRoot()
        a = menu.addAction(make_icon("plus", GREEN, 32), "Nuova vista dalla visibilita' corrente...")
        a.triggered.connect(lambda: self._safe(self._new_view))
        themes = list(coll.mapThemes())
        menu.addSeparator()
        if not themes:
            e = menu.addAction("(nessuna vista salvata)")
            e.setEnabled(False)
        for name in themes:
            act = menu.addAction(make_icon("eye", INDIGO, 32), name)
            act.triggered.connect(lambda c=False, n=name: self._safe(lambda: self._apply_view(n)))
        if themes:
            menu.addSeparator()
            up = menu.addMenu(make_icon("refresh", TEAL, 32), "Aggiorna vista con stato corrente")
            rn = menu.addMenu(make_icon("rename", GRAY, 32), "Rinomina vista")
            rm = menu.addMenu(make_icon("trash", RED, 32), "Rimuovi vista")
            for name in themes:
                up.addAction(name).triggered.connect(
                    lambda c=False, n=name: self._safe(lambda: self._update_view(n)))
                rn.addAction(name).triggered.connect(
                    lambda c=False, n=name: self._safe(lambda: self._rename_view(n)))
                rm.addAction(name).triggered.connect(
                    lambda c=False, n=name: self._safe(lambda: coll.removeMapTheme(n)))

    def _new_view(self):
        name, ok = QInputDialog.getText(self, "Nuova vista", "Nome della vista:")
        if not ok or not name.strip():
            return
        name = name.strip()
        coll = self.project.mapThemeCollection()
        rec = QgsMapThemeCollection.createThemeFromCurrentState(self.project.layerTreeRoot(), self.model)
        if coll.hasMapTheme(name):
            coll.update(name, rec)
        else:
            coll.insert(name, rec)
        self.push("Vista '%s' salvata." % name, Qgis.MessageLevel.Success, 3)

    def _apply_view(self, name):
        self.project.mapThemeCollection().applyTheme(name, self.project.layerTreeRoot(), self.model)

    def _update_view(self, name):
        rec = QgsMapThemeCollection.createThemeFromCurrentState(self.project.layerTreeRoot(), self.model)
        self.project.mapThemeCollection().update(name, rec)
        self.push("Vista '%s' aggiornata." % name, Qgis.MessageLevel.Success, 3)

    def _rename_view(self, old):
        name, ok = QInputDialog.getText(self, "Rinomina vista", "Nuovo nome:", text=old)
        if ok and name.strip() and name != old:
            self.project.mapThemeCollection().renameMapTheme(old, name.strip())

    # --- proprieta' e dati ---------------------------------------------------------
    def cmd_properties(self):
        lyr = self._first_layer()
        if lyr is not None:
            self.iface.showLayerProperties(lyr)

    def cmd_table(self):
        lyr = self._first_layer()
        if isinstance(lyr, QgsVectorLayer):
            self.iface.showAttributeTable(lyr)

    def cmd_filter(self):
        lyr = self._first_layer()
        if not isinstance(lyr, QgsVectorLayer):
            return
        dlg = QgsQueryBuilder(lyr, self.iface.mainWindow())
        dlg.exec()
        self.update_info()

    def cmd_feature_count(self):
        for n in self.target_nodes():
            nodes = [n] if QgsLayerTree.isLayer(n) else list(n.findLayers())
            for ln in nodes:
                if not isinstance(ln.layer(), QgsVectorLayer):
                    continue
                cur = str(ln.customProperty("showFeatureCount", 0)) in ("1", "true", "True")
                ln.setCustomProperty("showFeatureCount", 0 if cur else 1)
                try:
                    self.model.refreshLayerLegend(ln)
                except Exception:
                    pass

    def populate_export(self, menu):
        lyr = self._first_layer()
        if lyr is None:
            return
        def add(label, callback):
            action = menu.addAction(label)
            action.triggered.connect(lambda checked=False: self._safe(callback))
        if isinstance(lyr, QgsVectorLayer):
            menu.addSection("Layer vettoriale")
            add("GeoPackage (*.gpkg)", lambda: self._export_vector("GPKG", ".gpkg"))
            add("Shapefile (*.shp)", lambda: self._export_vector("ESRI Shapefile", ".shp"))
            add("GeoJSON (*.geojson)", lambda: self._export_vector("GeoJSON", ".geojson"))
            add("CSV (*.csv)", lambda: self._export_vector("CSV", ".csv"))
            add("KML (*.kml)", lambda: self._export_vector("KML", ".kml"))
        elif isinstance(lyr, QgsRasterLayer):
            menu.addSection("Layer raster")
            add("GeoTIFF (*.tif)", lambda: self._export_raster("GTiff", ".tif"))
            add("PNG (*.png)", lambda: self._export_raster("PNG", ".png"))
            add("JPEG (*.jpg)", lambda: self._export_raster("JPEG", ".jpg"))
            add("VRT (*.vrt)", lambda: self._export_raster("VRT", ".vrt"))
        else:
            add("Apri finestra nativa 'Salva con nome'...", self._native_save_as)

    def cmd_export(self):
        lyr = self._first_layer()
        if lyr is None:
            self.push("Seleziona un layer da esportare.", Qgis.MessageLevel.Warning, 4)
            return
        menu = QMenu(self)
        self.populate_export(menu)
        menu.exec(self.mapToGlobal(self.rect().center()))

    def _export_path(self, title, file_filter, extension):
        path, selected = QFileDialog.getSaveFileName(self, title, "", file_filter)
        if not path:
            return None
        if not path.lower().endswith(extension):
            path += extension
        return path

    def _export_vector(self, driver, extension):
        lyr = self._first_layer()
        if not isinstance(lyr, QgsVectorLayer):
            self.push("Il layer selezionato non è vettoriale.", Qgis.MessageLevel.Warning, 5)
            return
        path = self._export_path("Esporta %s" % lyr.name(),
                                 "%s (%s)" % (driver, "*" + extension), extension)
        if not path:
            return
        opts = QgsVectorFileWriter.SaveVectorOptions()
        opts.driverName = driver
        opts.fileEncoding = "UTF-8"
        opts.layerName = os.path.splitext(os.path.basename(path))[0]
        result = QgsVectorFileWriter.writeAsVectorFormatV3(
            lyr, path, self.project.transformContext(), opts)
        error = result[0]
        if error == QgsVectorFileWriter.WriterError.NoError:
            self.push("Esportazione completata: %s" % path,
                      Qgis.MessageLevel.Success, 6)
        else:
            detail = result[1] if len(result) > 1 else str(error)
            self.push("Esportazione non riuscita: %s" % detail,
                      Qgis.MessageLevel.Critical, 8)

    def _export_raster(self, output_format, extension):
        lyr = self._first_layer()
        if not isinstance(lyr, QgsRasterLayer):
            self.push("Il layer selezionato non è raster.", Qgis.MessageLevel.Warning, 5)
            return
        path = self._export_path("Esporta raster %s" % lyr.name(),
                                 "%s (%s)" % (output_format, "*" + extension), extension)
        if not path:
            return
        pipe = QgsRasterPipe()
        provider = lyr.dataProvider().clone()
        if not pipe.set(provider):
            self.push("Impossibile inizializzare il writer raster.",
                      Qgis.MessageLevel.Critical, 7)
            return
        writer = QgsRasterFileWriter(path)
        writer.setOutputFormat(output_format)
        extent = lyr.extent()
        result = writer.writeRaster(
            pipe, lyr.width(), lyr.height(), extent, lyr.crs(),
            self.project.transformContext())
        if result == QgsRasterFileWriter.WriterError.NoError:
            self.push("Esportazione completata: %s" % path,
                      Qgis.MessageLevel.Success, 6)
        else:
            self.push("Esportazione raster non riuscita (codice %s)." % result,
                      Qgis.MessageLevel.Critical, 8)

    def _native_save_as(self):
        lyr = self._first_layer()
        if lyr is not None:
            self.iface.setActiveLayer(lyr)
            action = None
            try:
                action = self.iface.actionLayerSaveAs()
            except Exception:
                action = self._main_action("mActionLayerSaveAs")
            if action is not None:
                action.trigger()

    def cmd_refresh(self):
        for lyr in self.target_layers():
            try:
                lyr.reload()
            except Exception:
                pass
            lyr.triggerRepaint()
        self.update_info()

    def cmd_crs(self):
        lyr = self._first_layer()
        if lyr is None:
            return
        dlg = QgsProjectionSelectionDialog(self.iface.mainWindow())
        dlg.setCrs(lyr.crs())
        if dlg.exec():
            for l in self.target_layers():
                l.setCrs(dlg.crs())
            self.update_info()

    def cmd_project_crs(self):
        lyr = self._first_layer()
        if lyr is not None and lyr.crs().isValid():
            self.project.setCrs(lyr.crs())
            self.push("CRS del progetto impostato a %s." % lyr.crs().authid(), Qgis.MessageLevel.Success, 3)

    # --- zoom / modifica -----------------------------------------------------------
    def cmd_zoom_layer(self):
        canvas = self.iface.mapCanvas()
        dest = canvas.mapSettings().destinationCrs()
        ext = QgsRectangle()
        for lyr in self.target_layers():
            try:
                e = lyr.extent()
                if e.isNull() or e.isEmpty():
                    continue
                tr = QgsCoordinateTransform(lyr.crs(), dest, self.project)
                ext.combineExtentWith(tr.transformBoundingBox(e))
            except Exception:
                continue
        if ext.isNull() or ext.isEmpty():
            return
        ext.scale(1.05)
        canvas.setExtent(ext)
        canvas.refresh()

    def cmd_zoom_selection(self):
        lyr = self._first_layer()
        if isinstance(lyr, QgsVectorLayer):
            self.iface.mapCanvas().zoomToSelected(lyr)

    def cmd_toggle_edit(self):
        lyr = self._first_layer()
        if lyr is None:
            return
        self.iface.setActiveLayer(lyr)
        self.iface.actionToggleEditing().trigger()

    def cmd_save_edits(self):
        lyr = self._first_layer()
        if lyr is None:
            return
        self.iface.setActiveLayer(lyr)
        self.iface.actionSaveActiveLayerEdits().trigger()

    # --- visibilita' / albero ---------------------------------------------------------
    def cmd_show_all(self):
        root = self.project.layerTreeRoot()
        for g in root.findGroups(True):
            g.setItemVisibilityChecked(True)
        for n in root.findLayers():
            n.setItemVisibilityChecked(True)

    def cmd_hide_all(self):
        for n in self.project.layerTreeRoot().findLayers():
            n.setItemVisibilityChecked(False)

    def cmd_isolate(self):
        sel = {l.id() for l in self.target_layers()}
        for n in self.project.layerTreeRoot().findLayers():
            vis = n.layerId() in sel
            n.setItemVisibilityChecked(vis)
            if vis:
                try:
                    n.setItemVisibilityCheckedParentRecursive(True)
                except Exception:
                    pass

    def cmd_expand_all(self):
        fn = getattr(self.view, "expandAllNodes", None)
        (fn or self.view.expandAll)()

    def cmd_collapse_all(self):
        fn = getattr(self.view, "collapseAllNodes", None)
        (fn or self.view.collapseAll)()

    def _move(self, mode):
        node = self.view.currentNode()
        if node is None or node.parent() is None:
            return
        parent = node.parent()
        n = len(parent.children())
        i = self._idx(parent, node)
        j = {"up": max(0, i - 1), "down": min(n - 1, i + 1), "top": 0, "bottom": n - 1}[mode]
        if j == i:
            return
        clone = node.clone()
        parent.insertChildNode(j + (1 if j > i else 0), clone)   # prima la copia...
        parent.removeChildNode(node)                              # ...poi l'originale
        self.view.setCurrentIndex(self.model.node2index(clone))

    def cmd_move_up(self):
        self._move("up")

    def cmd_move_down(self):
        self._move("down")

    def cmd_move_top(self):
        self._move("top")

    def cmd_move_bottom(self):
        self._move("bottom")

    # --- impostazioni -------------------------------------------------------------------
    def cmd_settings(self):
        dlg = ConfigDialog(self.iface.mainWindow())
        if dlg.exec():
            dlg.save()
            self.rebuild_toolbar()
            self.settingsChanged.emit()

    # --- comandi personalizzati -----------------------------------------------------------
    def run_custom(self, c):
        kind, target = c.get("kind"), c.get("target", "")
        layers = self.target_layers()
        layer = layers[0] if layers else None
        if kind == "qgis_action":
            act = self._main_action(target.strip())
            if act is None:
                self.push("Azione di QGIS non trovata: %s" % target, Qgis.MessageLevel.Warning)
                return
            if layer is not None:
                self.iface.setActiveLayer(layer)
            act.trigger()
        elif kind == "processing":
            from qgis import processing
            params = {"INPUT": layer} if layer is not None else {}
            processing.execAlgorithmDialog(target.strip(), params)
        elif kind == "python":
            env = {"iface": self.iface, "layer": layer, "layers": layers,
                   "project": self.project, "panel": self, "QgsProject": QgsProject}
            exec(compile(target, "<layer_panel_pro_custom>", "exec"), env)
        elif kind == "open":
            QDesktopServices.openUrl(QUrl.fromUserInput(target.strip()))

    # ================================================ menu contestuale
    def build_context_menu(self):
        menu = QMenu(self)
        node = self.view.currentNode()

        def add(text, glyph, color, fn, enabled=True, m=None):
            a = (m or menu).addAction(make_icon(glyph, color, 32), text)
            a.setEnabled(enabled)
            a.triggered.connect(lambda c=False, f=fn: self._safe(f))
            return a

        if node is None:
            add("Aggiungi gruppo", "folder_plus", ORANGE, self.cmd_add_group)
            add("Incolla gruppo", "paste", TEAL, self.cmd_paste_group,
                self._group_clipboard is not None)
            add("Espandi Tutto", "expand", GRAY, self.cmd_expand_all)
            add("Racchiudi tutto", "collapse", GRAY, self.cmd_collapse_all)
            menu.addSeparator()
            add("Mostra tutti i layer", "eye", GREEN, self.cmd_show_all)
            add("Nascondi tutti i layer", "eye_off", GRAY, self.cmd_hide_all)
            menu.addSeparator()
            add("Aggiungi file...", "file_plus", GREEN, self.cmd_add_file)
            return menu

        if QgsLayerTree.isGroup(node):
            add("Zoom ai layer del gruppo", "zoom", BLUE, self.cmd_zoom_layer)
            add("Rinomina", "rename", GRAY, self.cmd_rename)
            add("Copia gruppo", "copy", TEAL, self.cmd_copy_group)
            add("Incolla gruppo", "paste", TEAL, self.cmd_paste_group,
                self._group_clipboard is not None)
            add("Aggiungi sottogruppo", "folder_plus", ORANGE, self.cmd_add_group)
            add("Crea gruppo da selezione", "folder_down", AMBER, self.cmd_group_selected)
            menu.addSeparator()
            add("Mostra tutto il gruppo", "eye", GREEN,
                lambda: node.setItemVisibilityCheckedRecursive(True))
            add("Nascondi tutto il gruppo", "eye_off", GRAY,
                lambda: node.setItemVisibilityCheckedRecursive(False))
            add("Espandi gruppo", "expand", GRAY, lambda: node.setExpanded(True))
            add("Comprimi gruppo", "collapse", GRAY, lambda: node.setExpanded(False))
            a = menu.addAction("Gruppo mutuamente esclusivo")
            a.setCheckable(True)
            a.setChecked(node.isMutuallyExclusive())
            a.triggered.connect(lambda c=False: node.setIsMutuallyExclusive(c))
            menu.addSeparator()
            mv = menu.addMenu(make_icon("up", AMBER, 32), "Sposta")
            for t, g, f in (("In cima", "top", self.cmd_move_top), ("Su", "up", self.cmd_move_up),
                            ("Giu'", "down", self.cmd_move_down), ("In fondo", "bottom", self.cmd_move_bottom)):
                add(t, g, AMBER, f, True, mv)
            add("Salva gruppo come definizione layer (.qlr)...", "export", TEAL,
                lambda: self._export_qlr(self.view.selectedNodes(True) or [node]))
            menu.addSeparator()
            add("Elimina gruppo", "trash", RED, self.cmd_remove)
            return menu

        # nodo layer
        lyr = node.layer()
        is_vec = isinstance(lyr, QgsVectorLayer)
        add("Zoom al layer", "zoom", BLUE, self.cmd_zoom_layer)
        if is_vec:
            add("Zoom alla selezione", "zoom_sel", BLUE, self.cmd_zoom_selection)
            add("Apri tabella attributi", "table", GREEN, self.cmd_table)
            add("Filtro...", "filter", PURPLE, self.cmd_filter)
            a = menu.addAction(make_icon("count", GRAY, 32), "Mostra conteggio elementi")
            a.setCheckable(True)
            a.setChecked(str(node.customProperty("showFeatureCount", 0)) in ("1", "true", "True"))
            a.triggered.connect(lambda c=False: self._safe(self.cmd_feature_count))
            tg = menu.addAction(make_icon("pencil", ORANGE, 32), "Attiva/disattiva modifica")
            tg.triggered.connect(lambda c=False: self._safe(self.cmd_toggle_edit))
        add("Mostra layer", "eye", GREEN, self.cmd_show_layer,
            not node.itemVisibilityChecked())
        add("Nascondi layer", "eye_off", GRAY, self.cmd_hide_layer,
            node.itemVisibilityChecked())
        add("Proprieta'...", "props", BLUE, self.cmd_properties)
        menu.addSeparator()
        st = menu.addMenu(make_icon("brush", PINK, 32), "Stili")
        self.populate_style(st)
        ex = menu.addMenu(make_icon("export", GREEN, 32), "Esporta")
        self.populate_export(ex)
        add("Salva come definizione layer (.qlr)...", "file", TEAL,
            lambda: self._export_qlr(self.view.selectedNodes(True) or [node]), True, ex)
        add("Salva stile su file...", "brush", PINK, self.cmd_save_style, True, ex)
        crs = menu.addMenu(make_icon("globe", PURPLE, 32), "CRS")
        add("Imposta CRS del layer...", "globe", PURPLE, self.cmd_crs, True, crs)
        add("Imposta CRS del progetto da questo layer", "globe", INDIGO, self.cmd_project_crs, True, crs)
        mv = menu.addMenu(make_icon("up", AMBER, 32), "Sposta")
        for t, g, f in (("In cima", "top", self.cmd_move_top), ("Su", "up", self.cmd_move_up),
                        ("Giu'", "down", self.cmd_move_down), ("In fondo", "bottom", self.cmd_move_bottom)):
            add(t, g, AMBER, f, True, mv)
        menu.addSeparator()
        add("Duplica layer", "copy", TEAL, self.cmd_duplicate)
        add("Rinomina", "rename", GRAY, self.cmd_rename)
        add("Aggiorna", "refresh", TEAL, self.cmd_refresh)
        add("Crea gruppo da selezione", "folder_down", AMBER, self.cmd_group_selected)
        menu.addSeparator()
        add("Rimuovi layer", "trash", RED, self.cmd_remove)
        return menu

    def _export_qlr(self, nodes):
        p, _ = QFileDialog.getSaveFileName(self, "Salva definizione layer", "", "Layer definition (*.qlr)")
        if not p:
            return
        if not p.lower().endswith(".qlr"):
            p += ".qlr"
        from .importer import _res
        ok, msg = _res(QgsLayerDefinition.exportLayerDefinition(p, nodes))
        self.push("Definizione salvata." if ok else "Errore: %s" % msg,
                  Qgis.MessageLevel.Success if ok else Qgis.MessageLevel.Warning, 4)
