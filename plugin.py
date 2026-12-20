# -*- coding: utf-8 -*-
"""Registrazione del plugin: dock, menu, gestione del pannello Layer originale."""
from qgis.PyQt.QtCore import Qt, QTimer
from qgis.PyQt.QtWidgets import QDockWidget

from . import config
from .compat import QAction
from .icons import make_icon, BLUE, GRAY
from .panel import LayerPanel


class LayerPanelProPlugin:
    MENU = "&Layer Panel Pro"

    def __init__(self, iface):
        self.iface = iface
        self.dock = None
        self.panel = None
        self.act_cfg = None
        self.act_toggle = None
        self._orig_dock = None
        self._we_hid_original = False
        self._orig_wanted = False     # il pannello originale deve essere visibile?
        self._user_toggle = False     # l'utente l'ha appena (dis)attivato da Visualizza > Pannelli

    # ------------------------------------------------------------------
    def _find_original_dock(self):
        for d in self.iface.mainWindow().findChildren(QDockWidget):
            if d.objectName() == "Layers":
                return d
        return None

    def initGui(self):
        main = self.iface.mainWindow()
        self._orig_dock = self._find_original_dock()
        if self._orig_dock is not None:
            hide = config.get_bool("hide_original", True)
            self._orig_wanted = (not hide) and (not self._orig_dock.isHidden())

        self.dock = QDockWidget("Layer Pro", main)
        self.dock.setObjectName("LayerPanelProDock")
        self.panel = LayerPanel(self.iface, self.dock)
        self.dock.setWidget(self.panel)
        self.iface.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.dock)

        self._connect_original()
        self.apply_original_visibility()
        self.dock.show()
        self.dock.raise_()

        self.act_toggle = self.dock.toggleViewAction()
        self.act_toggle.setIcon(make_icon("layers", BLUE, 32))
        self.act_toggle.setText("Mostra pannello Layer Pro")
        self.iface.addPluginToMenu(self.MENU, self.act_toggle)
        self.act_cfg = QAction(make_icon("gear", GRAY, 32), "Personalizza Layer Pro...", main)
        self.act_cfg.triggered.connect(self.panel.cmd_settings)
        self.iface.addPluginToMenu(self.MENU, self.act_cfg)
        self.panel.settingsChanged.connect(self.apply_original_visibility)

    # ------------------------------------------------ pannello originale
    def _connect_original(self):
        o = self._orig_dock
        if o is None:
            return
        o.visibilityChanged.connect(self._orig_visibility_changed)
        o.toggleViewAction().triggered.connect(self._orig_user_toggled)

    def _disconnect_original(self):
        o = self._orig_dock
        if o is None:
            return
        for sig, slot in ((o.visibilityChanged, self._orig_visibility_changed),
                          (o.toggleViewAction().triggered, self._orig_user_toggled)):
            try:
                sig.disconnect(slot)
            except Exception:
                pass

    def _orig_user_toggled(self, checked=False):
        """Azione esplicita dell'utente (Visualizza > Pannelli > Layer)."""
        self._user_toggle = True
        self._orig_wanted = bool(checked)
        QTimer.singleShot(0, self._clear_user_toggle)

    def _clear_user_toggle(self):
        self._user_toggle = False

    def _orig_visibility_changed(self, visible):
        QTimer.singleShot(0, self._enforce_original)

    def _enforce_original(self):
        """Se il pannello originale non e' voluto, QGIS non deve riaprirlo
        (es. dopo aggiunta di layer, trascinamenti, apertura di progetti)."""
        o = self._orig_dock
        if o is None or self._user_toggle:
            return
        if not o.isHidden() and not self._orig_wanted:
            o.hide()
        elif o.isHidden():
            self._orig_wanted = False

    def apply_original_visibility(self):
        orig = self._orig_dock or self._find_original_dock()
        if orig is None:
            return
        if self._orig_dock is None:
            self._orig_dock = orig
            self._connect_original()
        if config.get_bool("hide_original", True):
            self._orig_wanted = False
            if not orig.isHidden():
                orig.hide()
                self._we_hid_original = True
        elif self._we_hid_original:
            self._orig_wanted = True
            orig.show()
            self._we_hid_original = False

    def unload(self):
        self._disconnect_original()
        try:
            if self._orig_dock is not None and self._we_hid_original:
                self._orig_dock.show()
        except Exception:
            pass
        for act in (self.act_toggle, self.act_cfg):
            if act is not None:
                try:
                    self.iface.removePluginMenu(self.MENU, act)
                except Exception:
                    pass
        if self.panel is not None:
            self.panel.cleanup()
        if self.dock is not None:
            self.iface.removeDockWidget(self.dock)
            self.dock.deleteLater()
        self.dock = None
        self.panel = None
