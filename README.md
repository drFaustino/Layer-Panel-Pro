# Layer Panel Pro (QGIS 4.x / Qt6)

**Installation**: Copy the layer_panel_pro folder into:

<QGIS profile>/python/plugins/ (Settings > User Profiles > Profile Folders)

Alternatively, go to **Plugins > Manage and Install Plugins > Install from ZIP**, then enable **Layer Panel Pro**.

The **Layer Pro** panel is added alongside the original QGIS Layer Panel and, by default, replaces it. Options and commands can be customized using the gear icon next to the filter box.

## Version 1.0.0
- Rename layers and groups using a dedicated dialog, without relying on inline editing in the layer tree view.
- The Export command automatically suggests formats appropriate to the layer type:
  - Vector layers: GeoPackage, Shapefile, GeoJSON, CSV, and KML.
  - Raster layers: GeoTIFF, PNG, JPEG, and VRT.
- The layer context menu includes the same export formats.
- Export results and status messages are displayed in the panel's message bar.
- Group context menu: Copy Group and Paste Group.
- Copying a group preserves its structure, contained layers, and visibility settings. Pasting creates an independent copy with an automatically generated unique name.
- Layer context menu: explicit Show Layer and Hide Layer commands, available according to the current visibility state.
- The Paste Group command is also available by right-clicking an empty area of the layer tree.

Note: Static code analysis does not replace testing in the actual QGIS installation. Available GDAL/OGR drivers and the QGIS version may affect which formats are supported.
