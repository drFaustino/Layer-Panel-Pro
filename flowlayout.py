# -*- coding: utf-8 -*-
"""Layout "a flusso": i pulsanti vanno a capo su piu' righe e non vengono mai
nascosti in un menu ">>" come accade con QToolBar."""
from qgis.PyQt.QtCore import Qt, QRect, QSize, QPoint
from qgis.PyQt.QtWidgets import QLayout, QWidget, QFrame


class BreakWidget(QWidget):
    """Segnaposto invisibile: forza un 'a capo' nel FlowLayout."""
    is_break = True

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(0, 0)


class Separator(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.VLine)
        self.setFrameShadow(QFrame.Shadow.Sunken)
        self.setFixedSize(6, 24)


class FlowLayout(QLayout):
    def __init__(self, parent=None, margin=3, hspacing=3, vspacing=3):
        super().__init__(parent)
        self._items = []
        self._h = hspacing
        self._v = vspacing
        self.setContentsMargins(margin, margin, margin, margin)

    # --- API QLayout -------------------------------------------------
    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index):
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        # False di proposito: l'altezza e' gestita dal pannello (vedi LayerPanel._fit_toolbar),
        # altrimenti con larghezze ridotte il layout chiede altezze enormi e spinge
        # fuori schermo la barra di stato di QGIS.
        return False

    def heightForWidth(self, width):
        return self._do_layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do_layout(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        w = h = 0
        for it in self._items:
            s = it.minimumSize()
            w = max(w, s.width())
            h = max(h, s.height())
        m = self.contentsMargins()
        return QSize(w + m.left() + m.right(), h + m.top() + m.bottom())

    # --- calcolo -----------------------------------------------------
    def _do_layout(self, rect, test_only):
        m = self.contentsMargins()
        eff = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x = eff.x()
        y = eff.y()
        line_h = 0
        for item in self._items:
            w = item.widget()
            if w is not None and getattr(w, "is_break", False):
                if line_h > 0:
                    x = eff.x()
                    y += line_h + self._v
                    line_h = 0
                continue
            hint = item.sizeHint()
            next_x = x + hint.width() + self._h
            if next_x - self._h > eff.right() + 1 and line_h > 0:
                x = eff.x()
                y += line_h + self._v
                next_x = x + hint.width() + self._h
                line_h = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_h = max(line_h, hint.height())
        return y + line_h - rect.y() + m.bottom()
