# -*- coding: utf-8 -*-
"""Gestione dell'importazione di file (drag&drop e comandi).

Logica:
  * .qgz/.qgs            -> apre il progetto
  * .qml/.sld            -> applica lo stile al layer sotto il cursore / selezionato / attivo
  * .qlr                 -> carica la definizione di layer
  * .qpt                 -> importa il modello di stampa nel gestore layout
  * .csv/.txt/.tsv/.dat  -> apre la finestra nativa "Testo delimitato" con il file preimpostato
  * altri formati        -> sottolayer (gpkg, sqlite, xlsx, ods, gdb, dxf, kml...) con la
                            finestra nativa di selezione dei sottolayer; oppure, in modalita'
                            "guidata", la finestra nativa Gestione sorgenti dati (Vettore,
                            Raster, Mesh, Nuvola di punti...) con il file preimpostato.
"""
import os
import traceback
from urllib.parse import quote

from qgis.PyQt.QtCore import QObject, QUrl, QTimer, QByteArray, Qt
from qgis.PyQt.QtGui import QGuiApplication
from qgis.PyQt.QtWidgets import (QDialog, QVBoxLayout, QListWidget, QListWidgetItem,
                                 QDialogButtonBox, QMessageBox, QInputDialog,
                                 QStackedWidget, QLabel)
from qgis.PyQt.QtXml import QDomDocument
from qgis.core import (Qgis, QgsProject, QgsProviderRegistry, QgsProviderSublayerDetails,
                       QgsVectorLayer, QgsRasterLayer, QgsMeshLayer, QgsPointCloudLayer,
                       QgsVectorTileLayer, QgsLayerDefinition, QgsPrintLayout,
                       QgsReadWriteContext, QgsLayerTreeRegistryBridge, QgsMessageLog)
from qgis.gui import QgsFileWidget, QgsProjectionSelectionDialog

try:
    from qgis.gui import QgsProviderSublayersDialog
except ImportError:  # pragma: no cover
    QgsProviderSublayersDialog = None

try:
    from qgis.gui import QgsDataSourceManagerDialog
except ImportError:  # pragma: no cover
    QgsDataSourceManagerDialog = None

from . import config
from .compat import QAction

TEXT_EXT = {".csv", ".tsv", ".txt", ".dat", ".psv"}
EXCEL_EXT = {".xlsx", ".xlsm", ".xls", ".ods"}
STYLE_EXT = {".qml", ".sld"}
PROJECT_EXT = {".qgz", ".qgs"}
QLR_EXT = {".qlr"}
LAYOUT_EXT = {".qpt"}

# Per l'importazione di cartelle: solo i formati "principali" (niente file accessori)
FOLDER_PRIMARY = {".shp", ".gpkg", ".geojson", ".json", ".kml", ".kmz", ".gpx", ".gml",
                  ".tif", ".tiff", ".jp2", ".img", ".vrt", ".asc", ".png", ".jpg", ".jpeg",
                  ".dxf", ".sqlite", ".db", ".csv", ".xlsx", ".ods", ".fgb", ".las", ".laz",
                  ".nc", ".qlr"}
SIDE_EXT = {".dbf", ".shx", ".prj", ".cpg", ".qpj", ".qix", ".sbn", ".sbx", ".tfw", ".tifw",
            ".wld", ".aux", ".ovr", ".idx", ".xml", ".sidx", ".shp.xml"}

X_NAMES = ("x", "lon", "long", "lng", "longitude", "east", "easting", "est", "e")
Y_NAMES = ("y", "lat", "latitude", "north", "northing", "nord", "n")
LL_NAMES = {"lon", "long", "lng", "longitude", "lat", "latitude"}


def ext_of(path):
    return os.path.splitext(path)[1].lower()


def _res(result):
    """Normalizza i risultati (msg, ok) / bool delle API PyQGIS."""
    if isinstance(result, tuple):
        if len(result) >= 2 and isinstance(result[0], bool):
            return result[0], str(result[1])
        if len(result) >= 2:
            return bool(result[1]), str(result[0])
    return bool(result), ""


class SimpleSublayerDialog(QDialog):
    """Fallback se la finestra nativa dei sottolayer non e' disponibile."""

    def __init__(self, path, subs, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Seleziona gli elementi da aggiungere")
        self.subs = subs
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(os.path.basename(path)))
        self.lst = QListWidget()
        for d in subs:
            desc = d.description() or ""
            it = QListWidgetItem("%s %s" % (d.name(), ("- " + desc) if desc else ""))
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Unchecked)
            self.lst.addItem(it)
        lay.addWidget(self.lst)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                              QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.resize(480, 360)

    def selected(self):
        return [self.subs[i] for i in range(self.lst.count())
                if self.lst.item(i).checkState() == Qt.CheckState.Checked]


class Importer(QObject):
    def __init__(self, iface, panel):
        super().__init__(panel)
        self.iface = iface
        self.panel = panel

    # ------------------------------------------------------------------ util
    def notify(self, text, level=None, duration=6):
        self.panel.push(text, level, duration)

    def warn(self, text):
        self.notify(text, Qgis.MessageLevel.Warning, 8)

    def log(self, text):
        QgsMessageLog.logMessage(text, "Layer Panel Pro", Qgis.MessageLevel.Warning)

    def _set_insertion(self, parent, index):
        try:
            bridge = QgsProject.instance().layerTreeRegistryBridge()
            bridge.setLayerInsertionPoint(QgsLayerTreeRegistryBridge.InsertionPoint(parent, index))
        except Exception:
            pass

    # --------------------------------------------------------------- ingresso
    def handle_paths(self, paths, parent=None, index=0, target_layer=None):
        project = QgsProject.instance()
        root = project.layerTreeRoot()
        parent = parent or root
        paths = self._expand(paths)
        if not paths:
            return

        projects = [p for p in paths if ext_of(p) in PROJECT_EXT]
        styles = [p for p in paths if ext_of(p) in STYLE_EXT]
        qlrs = [p for p in paths if ext_of(p) in QLR_EXT]
        layouts = [p for p in paths if ext_of(p) in LAYOUT_EXT]
        data = [p for p in paths if p not in projects + styles + qlrs + layouts]

        if projects:
            if not self._open_project(projects[0]):
                return
            root = QgsProject.instance().layerTreeRoot()
            parent, index, target_layer = root, 0, None
            if len(projects) > 1:
                self.warn("Aperto solo il primo progetto: %s" % os.path.basename(projects[0]))

        single = len(data) == 1
        for p in data:
            try:
                n = self._add_data_file(p, parent, index, single)
                index += n
            except Exception:
                self.log(traceback.format_exc())
                self.warn("Impossibile importare %s (vedi registro messaggi)." % os.path.basename(p))

        for p in qlrs:
            self._load_qlr(p, parent)
        for p in layouts:
            self._import_layout(p)
        for p in styles:
            self._apply_style_file(p, target_layer)

    def _expand(self, paths):
        """Espande le cartelle e scarta i file accessori degli shapefile ecc."""
        out = []
        for p in paths:
            if not p:
                continue
            if os.path.isdir(p) and not p.lower().endswith(".gdb"):
                try:
                    for f in sorted(os.listdir(p)):
                        full = os.path.join(p, f)
                        if os.path.isdir(full) and f.lower().endswith(".gdb"):
                            out.append(full)
                        elif os.path.isfile(full) and ext_of(full) in FOLDER_PRIMARY:
                            out.append(full)
                except OSError:
                    pass
            else:
                out.append(p)
        bases = {os.path.splitext(p)[0].lower() for p in out
                 if ext_of(p) not in SIDE_EXT}
        final = []
        for p in out:
            if ext_of(p) in SIDE_EXT and os.path.splitext(p)[0].lower() in bases:
                continue
            if p not in final:
                final.append(p)
        return final

    # ----------------------------------------------------------- progetto
    def _open_project(self, path):
        project = QgsProject.instance()
        if project.isDirty():
            box = QMessageBox(self.iface.mainWindow())
            box.setIcon(QMessageBox.Icon.Question)
            box.setWindowTitle("Apri progetto")
            box.setText("Il progetto corrente ha modifiche non salvate.\n"
                        "Vuoi salvarle prima di aprire '%s'?" % os.path.basename(path))
            box.setStandardButtons(QMessageBox.StandardButton.Save |
                                   QMessageBox.StandardButton.Discard |
                                   QMessageBox.StandardButton.Cancel)
            r = box.exec()
            if r == QMessageBox.StandardButton.Cancel:
                return False
            if r == QMessageBox.StandardButton.Save:
                try:
                    self.iface.actionSaveProject().trigger()
                except Exception:
                    pass
                if project.isDirty():
                    return False
        ok = False
        try:
            ok = self.iface.addProject(path)
        except Exception:
            ok = QgsProject.instance().read(path)
        if not ok:
            self.warn("Impossibile aprire il progetto %s" % path)
        return bool(ok)

    # ------------------------------------------------------------- stili
    def _style_targets(self, target_layer):
        if target_layer is not None:
            return [target_layer]
        layers = self.panel.target_layers()
        if layers:
            return layers
        al = self.iface.activeLayer()
        return [al] if al is not None else []

    def _apply_style_file(self, path, target_layer=None):
        layers = self._style_targets(target_layer)
        if not layers:
            self.warn("Nessun layer a cui applicare lo stile '%s': selezionane uno." %
                      os.path.basename(path))
            return
        self.apply_style(path, layers)

    def apply_style(self, path, layers):
        ext = ext_of(path)
        done = 0
        for lyr in layers:
            try:
                if ext == ".sld":
                    ok, msg = _res(lyr.loadSldStyle(path))
                else:
                    ok, msg = _res(lyr.loadNamedStyle(path))
                if ok:
                    done += 1
                    lyr.triggerRepaint()
                    self.panel.refresh_symbology(lyr)
                else:
                    self.warn("Stile non applicato a '%s': %s" % (lyr.name(), msg))
            except Exception:
                self.log(traceback.format_exc())
        if done:
            self.notify("Stile '%s' applicato a %d layer." % (os.path.basename(path), done),
                        Qgis.MessageLevel.Success, 4)

    # --------------------------------------------------------------- QLR/QPT
    def _load_qlr(self, path, parent):
        try:
            res = QgsLayerDefinition.loadLayerDefinition(path, QgsProject.instance(), parent)
            ok, msg = _res(res)
            if not ok:
                self.warn("Impossibile caricare %s: %s" % (os.path.basename(path), msg))
        except Exception:
            self.log(traceback.format_exc())
            self.warn("Impossibile caricare %s" % os.path.basename(path))

    def _import_layout(self, path):
        try:
            with open(path, "rb") as fh:
                raw = fh.read()
            doc = QDomDocument()
            doc.setContent(QByteArray(raw))
            if doc.documentElement().isNull():
                self.warn("Modello di stampa non valido: %s" % os.path.basename(path))
                return
            project = QgsProject.instance()
            layout = QgsPrintLayout(project)
            layout.initializeDefaults()
            layout.loadFromTemplate(doc, QgsReadWriteContext())
            base = os.path.splitext(os.path.basename(path))[0]
            name, ok = QInputDialog.getText(self.iface.mainWindow(), "Importa modello di stampa",
                                            "Nome del layout:", text=base)
            if not ok or not name.strip():
                return
            name = name.strip()
            if project.layoutManager().layoutByName(name) is not None:
                name += " (importato)"
            layout.setName(name)
            project.layoutManager().addLayout(layout)
            self.iface.openLayoutDesigner(layout)
        except Exception:
            self.log(traceback.format_exc())
            self.warn("Impossibile importare il modello %s" % os.path.basename(path))

    # ---------------------------------------------------------------- dati
    def _add_data_file(self, path, parent, index, single):
        ext = ext_of(path)
        mode = config.get_str("import_mode", "auto")  # auto | guided | direct
        guided = single and (mode == "guided" or (mode == "auto" and ext in TEXT_EXT))
        if guided and self._open_guided(path, parent, index, ext):
            return 0
        if ext in TEXT_EXT:
            return self._add_text_direct(path, parent, index)
        return self._add_via_sublayers(path, parent, index)

    # --- finestra guidata (Gestione sorgenti dati nativa) ------------------
    def _page_for(self, path, ext):
        if ext in TEXT_EXT:
            return "delimitedtext"
        try:
            subs = QgsProviderRegistry.instance().querySublayers(path)
            if subs:
                lt = Qgis.LayerType
                t = subs[0].type()
                if t == lt.Raster:
                    return "gdal"
                if t == lt.Mesh:
                    return "mdal"
                if t == lt.PointCloud:
                    return "pointcloud"
        except Exception:
            pass
        return "ogr"

    def get_dsm(self, page):
        iface = self.iface
        try:
            d = iface.dataSourceManager(page)
            if d is not None:
                return d
        except Exception:
            pass
        try:
            d = iface.dataSourceManager()
            if d is not None:
                try:
                    d.openPage(page)
                except Exception:
                    pass
                return d
        except Exception:
            pass
        try:
            main = iface.mainWindow()
            act = main.findChild(QAction, "mActionDataSourceManager")
            if act is not None:
                act.trigger()
            if QgsDataSourceManagerDialog is not None:
                d = main.findChild(QgsDataSourceManagerDialog)
                if d is not None:
                    d.openPage(page)
                    return d
        except Exception:
            pass
        return None

    def open_dsm_page(self, page, path=None, parent=None, index=0):
        if parent is not None:
            self._set_insertion(parent, index)
        dlg = self.get_dsm(page)
        if dlg is None:
            self.warn("Impossibile aprire la finestra Gestione sorgenti dati.")
            return False
        try:
            dlg.show()
            dlg.raise_()
            dlg.activateWindow()
        except Exception:
            pass
        if path:
            QTimer.singleShot(200, lambda: self._prefill(dlg, path))
        return True

    def _open_guided(self, path, parent, index, ext):
        page = self._page_for(path, ext)
        return self.open_dsm_page(page, path, parent, index)

    def _prefill(self, dlg, path):
        ok = False
        try:
            stack = dlg.findChild(QStackedWidget, "mOptionsStackedWidget")
            page = stack.currentWidget() if stack is not None else dlg
            fw = page.findChild(QgsFileWidget)
            if fw is not None:
                fw.setFilePath(path)
                ok = True
        except Exception:
            self.log(traceback.format_exc())
        if not ok:
            QGuiApplication.clipboard().setText(path)
            self.notify("Percorso copiato negli appunti: selezionalo nella finestra di importazione.",
                        Qgis.MessageLevel.Info, 6)

    # --- testo delimitato diretto (fallback / modalita' rapida) --------------
    def _sniff(self, path):
        text = ""
        for enc in ("utf-8-sig", "latin-1"):
            try:
                with open(path, "r", encoding=enc) as fh:
                    for line in fh:
                        if line.strip():
                            text = line.rstrip("\r\n")
                            break
                break
            except UnicodeDecodeError:
                continue
            except OSError:
                return ",", []
        counts = {d: text.count(d) for d in (",", ";", "\t", "|")}
        delim = max(counts, key=counts.get) if any(counts.values()) else ","
        if ext_of(path) == ".tsv":
            delim = "\t"
        headers = [h.strip().strip('"').strip("'") for h in text.split(delim)]
        return delim, headers

    def _add_text_direct(self, path, parent, index):
        delim, headers = self._sniff(path)
        low = {h.lower(): h for h in headers}
        xf = next((low[n] for n in X_NAMES if n in low), None)
        yf = next((low[n] for n in Y_NAMES if n in low), None)
        parts = ["type=csv", "detectTypes=yes", "subsetIndex=no", "watchFile=no",
                 "delimiter=" + quote(delim, safe="")]
        if xf and yf:
            is_ll = xf.lower() in LL_NAMES or yf.lower() in LL_NAMES
            crs = "EPSG:4326" if is_ll else (QgsProject.instance().crs().authid() or "EPSG:4326")
            parts += ["xField=" + quote(xf, safe=""), "yField=" + quote(yf, safe=""),
                      "crs=" + quote(crs, safe=":")]
        else:
            parts.append("geomType=none")
        uri = QUrl.fromLocalFile(path).toString() + "?" + "&".join(parts)
        name = os.path.splitext(os.path.basename(path))[0]
        lyr = QgsVectorLayer(uri, name, "delimitedtext")
        if not lyr.isValid():
            self.warn("File di testo non valido: apro la finestra guidata.")
            if self._open_guided(path, parent, index, ext_of(path)):
                return 0
            return 0
        return self._insert_layers([lyr], parent, index, None)

    # --- sottolayer generici ----------------------------------------------
    def _add_via_sublayers(self, path, parent, index):
        try:
            subs = QgsProviderRegistry.instance().querySublayers(path)
        except Exception:
            subs = []
        if not subs:
            if ext_of(path) == ".xls":
                self.warn("Il formato .xls non e' leggibile da questa installazione di GDAL: "
                          "salva il file come .xlsx.")
            else:
                self.warn("Formato non riconosciuto: %s" % os.path.basename(path))
            return 0
        group = None
        if len(subs) == 1:
            chosen = subs
        else:
            chosen, group = self._choose_sublayers(path, subs)
        layers = []
        opts = QgsProviderSublayerDetails.LayerOptions(QgsProject.instance().transformContext())
        for d in chosen:
            try:
                lyr = d.toLayer(opts)
            except Exception:
                lyr = None
            if lyr is not None and lyr.isValid():
                layers.append(lyr)
            else:
                self.warn("Layer non valido: %s" % d.name())
        return self._insert_layers(layers, parent, index, group)

    def _choose_sublayers(self, path, subs):
        main = self.iface.mainWindow()
        if QgsProviderSublayersDialog is not None:
            try:
                dlg = QgsProviderSublayersDialog(path, path, subs, [], main)
                if not dlg.exec():
                    return [], None
                sel = dlg.selectedLayers()
                group = None
                if hasattr(dlg, "groupName"):
                    group = dlg.groupName() or None
                return sel, group
            except Exception:
                self.log(traceback.format_exc())
        dlg = SimpleSublayerDialog(path, subs, main)
        if not dlg.exec():
            return [], None
        return dlg.selected(), None

    # --- elenco URI (trascinamento dal Browser di QGIS) ---------------------
    def add_uri_list(self, uris, parent, index):
        layers = []
        for u in uris:
            try:
                lt = str(u.layerType).lower()
                prov = u.providerKey
                if lt == "vector":
                    lyr = QgsVectorLayer(u.uri, u.name, prov)
                elif lt == "raster":
                    lyr = QgsRasterLayer(u.uri, u.name, prov)
                elif lt == "mesh":
                    lyr = QgsMeshLayer(u.uri, u.name, prov)
                elif lt in ("pointcloud", "point-cloud"):
                    lyr = QgsPointCloudLayer(u.uri, u.name, prov)
                elif lt in ("vector-tile", "vectortile"):
                    lyr = QgsVectorTileLayer(u.uri, u.name)
                else:
                    continue
                if lyr.isValid():
                    layers.append(lyr)
                else:
                    self.warn("Layer non valido: %s" % u.name)
            except Exception:
                self.log(traceback.format_exc())
        return self._insert_layers(layers, parent, index, None)

    # --- inserimento nell'albero ------------------------------------------
    def _fix_crs(self, lyr):
        try:
            if lyr.crs().isValid():
                return
            dlg = QgsProjectionSelectionDialog(self.iface.mainWindow())
            dlg.setCrs(QgsProject.instance().crs())
            dlg.setWindowTitle("CRS mancante per '%s'" % lyr.name())
            if dlg.exec():
                lyr.setCrs(dlg.crs())
        except Exception:
            pass

    def _insert_layers(self, layers, parent, index, group_name):
        """Inserisce i layer nell'albero; restituisce il numero di nodi di primo livello."""
        if not layers:
            return 0
        project = QgsProject.instance()
        for lyr in layers:
            self._fix_crs(lyr)
        target, pos, top = parent, index, len(layers)
        if group_name and len(layers) > 1:
            target = parent.insertGroup(index, group_name)
            pos, top = 0, 1
        for lyr in layers:
            project.addMapLayer(lyr, False)
            target.insertLayer(pos, lyr)
            pos += 1
        try:
            self.panel.view.setCurrentLayer(layers[0])
        except Exception:
            pass
        return top
