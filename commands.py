# -*- coding: utf-8 -*-
"""Catalogo dei comandi disponibili nella barra del pannello."""
from collections import namedtuple
from .icons import BLUE, GREEN, ORANGE, RED, PURPLE, TEAL, PINK, GRAY, AMBER, INDIGO

SEP = "__sep__"
BREAK = "__break__"

Cmd = namedtuple("Cmd", "id label tip glyph color requires menu")


def _c(cid, label, tip, glyph, color, requires=None, menu=False):
    return Cmd(cid, label, tip, glyph, color, requires, menu)


# requires: None | 'node' | 'layer' | 'vector'
CATALOG = [
    _c("import", "Importa", "Aggiungi dati: file, database, servizi web, cartelle...",
       "import", BLUE, None, True),
    _c("add_file", "Aggiungi file", "Aggiungi uno o piu' file di qualsiasi formato supportato",
       "file_plus", GREEN),
    _c("add_group", "Aggiungi gruppo", "Crea un nuovo gruppo (nel gruppo/posizione corrente)",
       "folder_plus", ORANGE),
    _c("group_selected", "Crea gruppo da selezione",
       "Raggruppa gli elementi selezionati in un nuovo gruppo", "folder_down", AMBER, "node"),
    _c("remove", "Elimina", "Rimuove dal progetto i layer/gruppi selezionati",
       "trash", RED, "node"),
    _c("duplicate", "Duplica", "Duplica i layer selezionati (stile incluso)", "copy", TEAL, "layer"),
    _c("rename", "Rinomina", "Rinomina l'elemento corrente", "rename", GRAY, "node"),
    _c("style", "Stili", "Copia/incolla, carica/salva stili, stili multipli...",
       "brush", PINK, "layer", True),
    _c("views", "Viste", "Viste (temi mappa): salva, applica, aggiorna, rimuovi",
       "layers", INDIGO, None, True),
    _c("copy_style", "Copia stile", "Copia lo stile del layer corrente", "copy", PINK, "layer"),
    _c("paste_style", "Incolla stile", "Incolla lo stile copiato sui layer selezionati",
       "paste", PINK, "layer"),
    _c("load_style", "Carica stile", "Carica uno stile da file (.qml / .sld)", "import", PINK, "layer"),
    _c("save_style", "Salva stile", "Salva lo stile su file (.qml / .sld)", "export", PINK, "layer"),
    _c("properties", "Proprieta'", "Proprieta' del layer", "props", BLUE, "layer"),
    _c("table", "Tabella attributi", "Apri la tabella degli attributi", "table", GREEN, "vector"),
    _c("filter", "Filtro", "Imposta un filtro (query builder) sul layer", "filter", PURPLE, "vector"),
    _c("feature_count", "Conteggio", "Mostra/nascondi il numero di elementi", "count", GRAY, "vector"),
    _c("export", "Esporta", "Esporta il layer nei formati compatibili con la sua tipologia", "save", GREEN, "layer", True),
    _c("zoom_layer", "Zoom al layer", "Zoom sull'estensione dei layer selezionati", "zoom", BLUE, "node"),
    _c("zoom_selection", "Zoom alla selezione", "Zoom sugli elementi selezionati", "zoom_sel", BLUE, "vector"),
    _c("toggle_edit", "Modifica", "Attiva/disattiva la modifica del layer", "pencil", ORANGE, "vector"),
    _c("save_edits", "Salva modifiche", "Salva le modifiche del layer", "save", GREEN, "vector"),
    _c("show_all", "Mostra tutti", "Rende visibili tutti i layer", "eye", GREEN),
    _c("hide_all", "Nascondi tutti", "Nasconde tutti i layer", "eye_off", GRAY),
    _c("isolate", "Isola", "Mostra solo i layer selezionati", "eye", TEAL, "node"),
    _c("expand_all", "Espandi tutto", "Espande tutti i gruppi", "expand", GRAY),
    _c("collapse_all", "Racchiudi tutto", "Comprime tutti i gruppi", "collapse", GRAY),
    _c("move_up", "Su", "Sposta su di una posizione", "up", AMBER, "node"),
    _c("move_down", "Giu'", "Sposta giu' di una posizione", "down", AMBER, "node"),
    _c("move_top", "In cima", "Sposta in cima al gruppo", "top", AMBER, "node"),
    _c("move_bottom", "In fondo", "Sposta in fondo al gruppo", "bottom", AMBER, "node"),
    _c("refresh", "Aggiorna", "Ricarica i layer selezionati", "refresh", TEAL, "layer"),
    _c("crs", "CRS layer", "Imposta il sistema di riferimento del layer", "globe", PURPLE, "layer"),
    _c("project_crs", "CRS progetto", "Imposta il CRS del progetto da quello del layer",
       "globe", INDIGO, "layer"),
]

CATALOG_BY_ID = {c.id: c for c in CATALOG}

DEFAULT_LAYOUT = [
    "import", "add_file", "add_group", "group_selected", "remove", "duplicate", "rename",
    BREAK,
    "style", "views", "copy_style", "paste_style", SEP,
    "properties", "table", "filter", "feature_count",
    BREAK,
    "zoom_layer", "zoom_selection", "toggle_edit", "save_edits", SEP,
    "show_all", "hide_all", "isolate", "expand_all", "collapse_all", SEP,
    "move_up", "move_down", "refresh",
]

CUSTOM_KINDS = [
    ("qgis_action", "Azione di QGIS (objectName, es. mActionToggleEditing)"),
    ("processing", "Algoritmo Processing (id, es. native:buffer)"),
    ("python", "Script Python (variabili: iface, layer, layers, project, panel)"),
    ("open", "Apri file / URL / programma"),
]
