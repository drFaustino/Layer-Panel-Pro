# -*- coding: utf-8 -*-
"""Impostazioni persistenti (QgsSettings)."""
import json
from qgis.core import QgsSettings
from .commands import DEFAULT_LAYOUT

_P = "LayerPanelPro/"


def _s():
    return QgsSettings()


def get_str(key, default=""):
    return str(_s().value(_P + key, default))


def set_value(key, value):
    _s().setValue(_P + key, value)


def get_int(key, default):
    try:
        return int(_s().value(_P + key, default))
    except (TypeError, ValueError):
        return default


def get_bool(key, default):
    v = _s().value(_P + key, default)
    if isinstance(v, bool):
        return v
    return str(v).lower() in ("true", "1", "yes")


def load_layout():
    try:
        data = json.loads(get_str("layout", ""))
        if isinstance(data, list) and data:
            return [str(x) for x in data]
    except (ValueError, TypeError):
        pass
    return list(DEFAULT_LAYOUT)


def save_layout(layout):
    set_value("layout", json.dumps(layout))


def load_custom():
    try:
        data = json.loads(get_str("custom", ""))
        if isinstance(data, list):
            return [d for d in data if isinstance(d, dict) and "id" in d]
    except (ValueError, TypeError):
        pass
    return []


def save_custom(custom):
    set_value("custom", json.dumps(custom))
