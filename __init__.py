# -*- coding: utf-8 -*-
"""Layer Panel Pro - pannello Layer professionale per QGIS 4.x (Qt6)."""


def classFactory(iface):
    from .plugin import LayerPanelProPlugin
    return LayerPanelProPlugin(iface)
