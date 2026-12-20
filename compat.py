# -*- coding: utf-8 -*-
"""Piccoli adattamenti Qt5/Qt6."""
try:  # Qt6
    from qgis.PyQt.QtGui import QAction
except ImportError:  # Qt5
    from qgis.PyQt.QtWidgets import QAction

__all__ = ["QAction"]
