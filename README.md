# Layer Panel Pro (QGIS 4.x / Qt6)

Installazione: copia la cartella `layer_panel_pro` in
`<profilo QGIS>/python/plugins/` (Impostazioni > Cartelle profili utente) oppure
Plugin > Gestisci e installa > Installa da ZIP, poi attiva "Layer Panel Pro".

Il pannello "Layer Pro" viene affiancato (e per default sostituisce) al pannello Layer originale.
Opzioni e comandi si personalizzano con l'ingranaggio accanto al filtro.


## Correzioni e nuove funzioni (1.0.4)

- Rinomina layer e gruppi tramite finestra dedicata, senza dipendere dall'editing inline della vista ad albero.
- Il comando **Esporta** propone formati coerenti con il tipo di layer:
  - vettoriali: GeoPackage, Shapefile, GeoJSON, CSV e KML;
  - raster: GeoTIFF, PNG, JPEG e VRT.
- Il menu contestuale del layer include gli stessi formati di esportazione.
- Gli esiti delle esportazioni vengono riportati nella barra messaggi del pannello.

Nota: la verifica statica del codice non sostituisce una prova nell'installazione QGIS effettivamente utilizzata; driver GDAL/OGR disponibili e versione QGIS possono influire sui formati supportati.


## Correzioni e nuove funzioni (1.0.5)

- Menu contestuale dei gruppi: **Copia gruppo** e **Incolla gruppo**.
- La copia conserva struttura, layer contenuti e impostazioni di visibilità; l'incolla crea una copia indipendente con nome automatico non duplicato.
- Menu contestuale del layer: comandi espliciti **Mostra layer** e **Nascondi layer**, disponibili in base allo stato corrente.
- Il comando **Incolla gruppo** è disponibile anche facendo clic nello spazio vuoto dell'albero.
