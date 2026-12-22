<p align="center">
  <img src="assets/osm2topopdf.jpg" alt="osm2topopdf banner" width="100%">
</p>

# osm2topopdf

**Topographic Georeferenced PDF Map Generator from OpenStreetMap Data and GPX Tracks**

Utility by **Massimo Peverada** to make a georeferenced PDF from OSM data, given one or more GPX tracks. Based on my private FreeBASIC utility to convert OSM to DXF, ported to Python and developed with the help of Gemini.

Released under the **GNU General Public License v3.0 (GPLv3)**.


## Sample Map Output

<p align="center">
  <a href="assets/demo_corners.png">
    <img src="assets/demo_corners.png" alt="osm2topopdf sample map corners" width="680">
  </a>
  <br>
  <em>Click the image to view full resolution (four corners showing UTM axis ticks, GPX track styling, legend, and clickable data credits).</em>
</p>

---

## Features

- **Cartographic TOPO Styling:** Renders landcover polygons, buildings, road hierarchies, rough/forest tracks with parallel edges, marked hiking and MTB/cycle trails, railways, aerialways, waterways, and custom vector symbols.
- **Georeferenced PDF Output:** Embeds ISO 32000 geospatial metadata (`EPSG` / `WKT` / `Viewport`) directly into the output PDF, ready for mobile GPS apps (e.g., Avenza Maps, Locus Map, QField) and GIS software.
- **Contour Lines from DTM or OSM:** Generates smooth index and intermediate contour lines directly from **ESRI ASCII Grid (`.asc`)** or **GeoTIFF (`.tif`, `.tiff`)** Digital Terrain Models (single file, multi-tile folder, or mixed-resolution datasets) or loads pre-existing OSM contour files.
- **Fast & Exact OSM Clipping:** Integrates `pyosmium` (`-fast`, single-pass `-superfast`, and exact boundary `-fast2bound` via `osm_exact_clip.py`) plus clip-only export (`-outosmonly`) to extract clean bounding boxes directly from large `.osm.pbf` extracts.
- **Smart Label & Symbol Placement:** Priority-based classification engine with 400 m deduplication, border clipping, and bounding-box collision avoidance.
- **Multilingual Legend & Axes:** Defaults to English (`-lang en`), with built-in support for Italian (`-lang it`), French (`-lang fr`), German (`-lang de`), and Spanish (`-lang es`), plus easy extensibility to other languages.
- **Automatic UTM Zone Detection:** Automatically selects the appropriate WGS 84 UTM zone from the GPX track centroid (or accepts a manual zone such as `32N` or `19S`).
- **Configurable UTM Coordinate Grid:** Displays 1,000 m UTM axis ticks along the map frame, with optional internal coordinate grid lines toggleable via `grid = on/off` in `osm2topopdf.ini`.
- **Multi-Track GPX & Start Marker (`-trackcolor`, `-flag`):** Draws one or more primary GPX routes and dashed route variants (`-trackvar`) in standard red or distinct Garmin `DisplayColor` / automatic palette colors, with configurable start flags (`no`, `yes`, `all`) and automatic legend entries.
- **Custom Cartographic Rules (`custom.txt`):** Define custom `[NODE]`, `[LINE]`, and `[AREA]` styling rules via tag/area/scale filters, custom colors, external SVG icons, composite markers, geometric or Unicode symbol fills, and automatic legend entries.

---

## Installation

You can run **osm2topopdf** either by downloading the **precompiled portable executables** (Windows and Linux, no Python required) or by running directly from **Python source** (Windows, Linux, and macOS).

### Option 1: Precompiled Portable Executables (Windows & Linux – No Python required)

Download the latest archive for your platform from the [**Releases**](https://github.com/MassimoPeverada/osm2topopdf/releases/latest) page and extract it to a local folder (e.g., `C:\osm2topopdf` on Windows or `~/osm2topopdf` on Linux):

* **Windows (x64):**
  * Download `osm2topopdf-windows-x64-portable-onedir.zip` and extract it (keep `osm2topopdf-onedir.exe` together with its `_internal` folder and configuration `.txt` files).
  * Open Command Prompt inside the extracted folder and run:
    ```cmd
    osm2topopdf-onedir.exe -track your_track.gpx -outpdf map.pdf
    ```

* **Linux (x86_64) & ARM64 / Raspberry Pi 5 (Bookworm 64-bit):**
  * **Linux PC (x86_64):** `osm2topopdf-linux-x86_64-portable-onedir.zip`
  * **Linux ARM64 (Ubuntu 24.04+ / generic aarch64):** `osm2topopdf-linux-arm64-portable-onedir.zip`
  * **Raspberry Pi 5 / Raspberry Pi OS Bookworm (64-bit):** `osm2topopdf-rpi5-bookworm-arm64-portable.zip`
  * Extract the archive, open a terminal inside the extracted folder, and grant execute permission if needed:
    ```bash
    chmod +x osm2topopdf-onedir
    ```
  * Run the executable using `./` before its name:
    ```bash
    ./osm2topopdf-onedir -track your_track.gpx -outpdf map.pdf
    ```

### Option 2: Running from Python Source (Windows, Linux & macOS)

Requires **Python 3.10 or higher** (tested on Python 3.12 / 3.13).

1. **Download the repository:**
   * **ZIP download (no Git required):** Click the green **Code** button at the top of the GitHub page -> **Download ZIP**, extract it to a local folder (e.g., `C:\osm2topopdf` or `~/osm2topopdf`), and open a terminal inside that folder.
   * **Using Git:**
     ```bash
     git clone https://github.com/MassimoPeverada/osm2topopdf.git
     cd osm2topopdf
     ```
     *(If Git is not installed: on Windows run `winget install --id Git.Git -e --source winget` and reopen your terminal; on Debian/Ubuntu/Mint Linux run `sudo apt update && sudo apt install git`; on macOS run `xcode-select --install`.)*

2. *(Recommended)* **Create and activate a virtual environment** to avoid system permission errors (`PermissionError: [Errno 13]` / `externally-managed-environment`):
   * **Windows (Command Prompt):**
     ```cmd
     python -m venv venv
     venv\Scripts\activate
     ```
   * **Linux / macOS:**
     ```bash
     python3 -m venv venv
     source venv/bin/activate
     ```
     *(Note for Debian/Ubuntu/Mint Linux: if `venv` or `pip` is missing, run `sudo apt update && sudo apt install python3-venv python3-pip`—or `python3.12-venv` on Ubuntu 24.04 / Linux Mint 22—before creating the virtual environment.)*

3. *(Optional)* **Ensure `pip` is installed** (if missing inside your virtual environment):
   * **Windows:**
     ```cmd
     python -m ensurepip --upgrade
     ```
   * **Linux / macOS:**
     ```bash
     python3 -m ensurepip --upgrade
     ```

4. **Install the required Python libraries:**
   ```bash
   pip install -r requirements.txt
   ```
> [!TIP]
> **Running directly without activating `venv`:** You can also invoke the virtual environment's Python interpreter directly without running `activate`—ideal for `.bat` scripts, shell aliases, or desktop shortcuts:
> * **Windows:** `<venv_dir>\Scripts\python osm2topopdf.py ...` (e.g., `venv\Scripts\python osm2topopdf.py ...`)
> * **Linux / macOS:** `<venv_dir>/bin/python osm2topopdf.py ...` (e.g., `venv/bin/python osm2topopdf.py ...`)

---

## Quick Start

*(Note: On Linux/macOS, replace `python` with `python3` if you are not running inside an activated virtual environment.)*

### 1. Basic map from an already clipped `.osm` file
```bash
python osm2topopdf.py -track my_hike.gpx -outosm area.osm -outpdf my_hike.pdf
```

### 2. Clip directly from a large `.osm.pbf` extract + generate DTM contours
```bash
python osm2topopdf.py -track my_hike.gpx -inosm region-latest.osm.pbf -outosm area.osm -dtm ./dtm_folder -fast -outpdf my_hike.pdf
```

### 3. Generate a map with Italian legend and axis labels (`-lang it`)
```bash
python osm2topopdf.py -track my_hike.gpx -outosm area.osm -lang it -title "MONTE ROSA TOUR" -author "Massimo Peverada" -outpdf my_hike_it.pdf
```

### 4. Include route variants and custom scale
```bash
python osm2topopdf.py -track main_route.gpx -trackvar variant1.gpx variant2.gpx -scale 15000 -outpdf detailed_map.pdf
```

> [!TIP]
> **Clean & Snap GPX Tracks to OpenStreetMap Roads and Trails:**
> You can use [**gpxeditor**](https://github.com/MassimoPeverada/gpxeditor) (a companion offline GPX auto-router and editor) to automatically snap and route your GPX tracks onto local `.osm` / `.osm.pbf` data so they align seamlessly with OpenStreetMap roads, tracks, and trails on the generated PDF map.


---

---
## Command-Line Options

Running `python osm2topopdf.py` with no arguments prints the full help message and creates a default `osm2topopdf.ini` configuration file if one does not exist.

### Input & Output Files

| Option | Default | Description |
| :--- | :--- | :--- |
| `-track <files...>` | `track.gpx` | One or more main GPX track files to display on the map (single file also accepted as a positional argument). |
| `-trackvar <files...>` | *(none)* | One or more optional GPX route variant files, drawn as dashed lines. |
| `-trackcolor <yes\|no>` | `no` | Colorizes tracks using Garmin `<gpxx:DisplayColor>` or a distinct automatic palette (`yes` or `no`), adding per-track entries to the legend. |
| `-flag <no\|yes\|all>` | `yes` | Draws the checkered start flag on main tracks: `no` (none), `yes` (first main track only), or `all` (every main track). |
| `-inosm <file>` | *(from INI)* | Full source OSM file (`.osm.pbf` or `.osm`). If specified, clips the map area using `pyosmium`. |
| `-outosm <file>` | `section.osm` | Clipped OSM file written by `pyosmium` (or read directly if `-inosm` is omitted). |
| `-outpdf <file>` | `topo_map.pdf` | Output georeferenced PDF filename. |
| `-config <file>` | `osm2topopdf.ini` | Path to the INI configuration file. |

### OSM Clipping Performance (`pyosmium`)

| Option | Default | Description |
| :--- | :--- | :--- |
| `-fast` | `False` | Uses native C++ `pyosmium` filters (`FileProcessor` + `IdFilter`) for faster clipping. |
| `-superfast` | `False` | Single-pass clipping using `pyosmium` C++ `BackReferenceWriter` (fastest on large `.pbf` files). |
| `-fast2bound` | `False` | Pre-clips with `pyosmium` and geometrically trims all nodes, ways, closed polygons, and multipolygons strictly along the exact map bounding box (`osm_exact_clip.py`), writing canonical ordered OSM output with `<bounds>` metadata. |
| `-outosmonly` | `False` | Clips `-inosm` into `-outosm` around the input GPX bounding box and exits immediately without loading map features or generating the PDF. |
| `-force` | `False` | Overwrites an existing `-outosm` file without asking for confirmation. |

### Elevation & Contour Lines

| Option | Default | Description |
| :--- | :--- | :--- |
| `-dtm <path>` | *(from INI)* | **Recommended.** DTM file (`.asc`, `.tif`, `.tiff`), folder of DTM tiles, or wildcard pattern to generate smooth contour lines. |
| `-dtmmain <meters>` | `100` | Elevation interval in meters for index (major) contour lines. |
| `-dtmsec <meters>` | `25` | Elevation interval in meters for intermediate (minor) contour lines. |
| `-contours <file>` | `contour_lines.osm` | *Optional / legacy.* Pre-generated OSM XML file containing contour ways tagged with `contour=elevation` and `ele=<meters>` (e.g., created with `phyghtmap`). Ignored if `-dtm` is provided, and safely skipped if the file does not exist. |

#### Supported DTM & Contour Format Specifications
- **DTM File Formats (`-dtm`):** Supports **ESRI ASCII Grid** (`.asc` / `.ASC`, standard 6-line header with dot or comma decimal separators) and **GeoTIFF** (`.tif` / `.tiff` / `.TIF` / `.TIFF`, including compressed LZW, Deflate, and ZSTD rasters via `tifffile` + `imagecodecs`).
- **DTM Input Modes & Best-Resolution Priority:** Accepts a single DTM file, a folder containing multiple tiles (even mixing `.asc` and GeoTIFF formats or different resolutions), or a wildcard pattern (e.g., `./dtm/*.tif`). Automatically selects only the tiles intersecting the map bounding box, adopts the finest spatial resolution available (e.g., 5 m over 10 m), and prioritizes higher-resolution data in overlapping areas.
- **Automatic CRS Detection & Reprojection:** Reads projection metadata directly from GeoTIFF internal tags (`GeoKeyDirectoryTag` / EPSG codes) or companion `.prj` files and reprojects contour lines on the fly to match the map's UTM zone if needed (with empirical coordinate warnings when projection metadata is omitted).
- **Partial Coverage Warning:** Checks elevation data completeness across the map extent and prints a non-blocking warning if coverage falls below 98% (indicating potentially missing boundary sectors).
- **Pre-generated OSM XML Contours (`-contours`):** Standard OSM XML (`.osm`) in WGS 84 (`EPSG:4326`) containing ways tagged with `contour=elevation`, `ele=<meters>`, and optional `contour_ext=elevation_major` / `elevation_minor` (e.g., generated with `phyghtmap` / `pyhgtmap`).

### Map Layout, Scale & Language

| Option | Default | Description |
| :--- | :--- | :--- |
| `-scale <int>` | `25000` | Cartographic scale denominator, between `5000` and `75000` (e.g., `25000` for 1:25,000, `50000` for 1:50,000). |
| `-pad <meters>` | `500` | Minimum buffer around the GPX track in meters (automatically rounded outward to 1,000 m grid lines). |
| `-symscale <val>` | `auto` | Scale factor for symbols, labels, and road/line widths (`auto` adjusts automatically with `-scale`, or pass a number like `0.8` or `1.2`). |
| `-utm <zone>` | `auto` | WGS 84 UTM zone (`auto` detects from GPX centroid, or specify e.g. `32N`, `33N`, `19S`). |
| `-lang <code>` | `en` | Language code for legend, axes, and PDF metadata (`en` built-in; `it`, `fr`, `de`, `es` included via `lang_<code>.json`). Falls back to `en` if the file is missing. |
| `-title <text>` | *(GPX filename)* | Title printed at the top of the legend. |
| `-author <text>` | *(from INI)* | Author name printed below the scale. |
| `-date <text>` | *(today)* | Date printed in the legend (pass `""` to omit). |

### Filtering & Custom Overrides

> [!WARNING]
> **Browser Auto-Translation Notice:** If you have automatic page translation enabled in your browser, **do not copy and paste** the contents of `.txt` configuration files (`names.txt`, `osmfilters.txt`, `labels.txt`, `custom.txt`) directly from the rendered GitHub page, as keywords and OSM tags may get translated and break rule parsing. Always download the files directly or use the **Raw** button on GitHub.

| Option | Default | Description |
| :--- | :--- | :--- |
| `-exclude <file>` | `names.txt` | Optional text file to hide unwanted labels via text rules (`begins: text`, `equals: text`, `contains: text`) or OSM tag/area rules (`@exclude: key=val1,val2` with optional area/scale filter), both supporting per-rule `; except: ...` text or tag exceptions. |
| `-labels <file>` | `labels.txt` | Optional file for custom label coordinates, offsets, or priority overrides. |
| `-filters <file>` | `osmfilters.txt` | Optional file to completely hide OSM features (node icons, ways, or polygons) matching tag, area, and scale rules (`key1=val1,val2; key2=val3; area < 1000; scale > 25000`), while keeping structural nodes intact. |
| `-custom <file>` | `custom.txt` | Optional file with custom `[NODE]` (max 100), `[LINE]` (max 50), and `[AREA]` (max 25) cartographic styling rules and automatic legend entries. |

---

#### Geometric & Scale Feature Filters (`osmfilters.txt`)

You can hide entire OSM elements (node icons, ways, or polygons) in `osmfilters.txt` (or any file passed via `-filters`) using semicolon-separated `AND` rules and comma-separated `OR` values. Filtered nodes remain in memory so connected ways and polygons stay intact, while `area` conditions are automatically ignored on non-polygon elements:

    ' Hide aerialways / ski lifts
    aerialway=*

    ' Hide small first-aid hospital buildings or POIs
    amenity=hospital; emergency=first_aid; area < 1000

    ' Simplify urban clutter at overview scales (> 1:25,000)
    building=*; area < 40; scale > 25000
    highway=service; scale > 35000

---

#### Custom Label Rules (`labels.txt`)

You can customize label text, coordinates, offsets, and rendering priority in `labels.txt` (or any file passed via `-labels`). Lines starting with `'` are treated as comments, and multiple tags can be combined inside the same `ifname` block.

- **Abbreviate or rename a label** (optionally restricted to a specific feature category via `ificon` such as `cycle_route`, `hiking_route`, `road`, `peak`, `hut`, `saddle`, `spring`, `viewpoint`, `castle`, or `church`):
  ```xml
  ' Shorten a long cycle route label
  <tag k="ifname" v="Via della Pietra"/>
  <tag k="ificon" v="cycle_route"/>
  <tag k="replacename" v="VP"/>
  ```

- **Shift label coordinates by a relative offset** (in projected UTM meters):
  ```xml
  ' Shift a peak label 120 m East and 80 m North to avoid overlapping a ridge
  <tag k="ifname" v="Monte Rocciamelone"/>
  <tag k="offsetlon" v="120"/>
  <tag k="offsetlat" v="80"/>
  ```

- **Pin a label to exact projected UTM coordinates:**
  ```xml
  <tag k="ifname" v="Colle del Lys"/>
  <tag k="setlon" v="376450"/>
  <tag k="setlat" v="5004200"/>
  ```

- **Override rendering priority** (higher values win collision checks; e.g., `200` forces a label to always be drawn above cities `180`, peaks `87`, and routes `8–10`):
  ```xml
  ' Ensure a key shelter or trail marker is never hidden by nearby labels
  <tag k="ifname" v="Rifugio Rocciamelone"/>
  <tag k="priority" v="200"/>
  ```
---

#### Custom Cartographic Styling (`custom.txt`)

You can override default OpenStreetMap styling or add thematic layers in `custom.txt` (or any file passed via `-custom`) using `[NODE]`, `[LINE]`, and `[AREA]` blocks. Lines starting with `#` or `'` are comments, and `match` supports semicolon-separated `AND` conditions (`key=val1,val2`, `scale<=25000`, `area>2000`):

```ini
# Orchards & Olive Groves (Dotted / degree symbol fill on light warm green)
[AREA]
match = landuse=orchard
color = #e6f4d7
alpha = 0.85
border_color = #7ca345
border_width = 0.35
border_dash = solid
zorder = 13
font = Text4G
priority = 92
label = yes
hatch = °
hatch_color = #5b8229
hatch_spacing = 0.90
hatch_size = 3.6
hatch_alpha = 0.85
legend = Orchard / Olive grove

# Bicycle Rental & Repair Stations (Composite sign: yellow square + black SVG bicycle)
[NODE]
match = amenity=bicycle_rental,bicycle_repair_station
bg_marker = square
bg_color = #ffd600
color = #000000
loadsvg = bicycle.txt
size = 44
font = Text4
priority = 94
label = yes
legend = Bike rental / Repair
```

<table>
  <tr>
    <td align="center" width="50%">
      <a href="assets/custom_bike_map.png">
        <img src="assets/custom_bike_map.png" alt="Custom composite bike rental icon on map" width="100%">
      </a>
      <br>
      <em>Composite <code>[NODE]</code> sign (<code>bg_marker = square</code> + <code>loadsvg = bicycle.txt</code>) rendered on the map.</em>
    </td>
    <td align="center" width="50%">
      <a href="assets/custom_orchard_legend.png">
        <img src="assets/custom_orchard_legend.png" alt="Custom orchard hatch pattern and automatic legend entry" width="100%">
      </a>
      <br>
      <em>Custom <code>[AREA]</code> symbol hatch (<code>hatch = °</code>) alongside the automatic custom legend entry.</em>
    </td>
  </tr>
</table>

<details>
<summary><strong>View sample <code>bicycle.txt</code> SVG snippet used in the example above</strong></summary>

```xml
<!-- Sample bicycle SVG vector icon (bicycle.txt) -->
<svg viewBox="0 0 24 24">
  <circle cx="5.5" cy="17.5" r="3.5" fill="none" stroke="black" stroke-width="1.8"/>
  <circle cx="18.5" cy="17.5" r="3.5" fill="none" stroke="black" stroke-width="1.8"/>
  <path d="M5.5 17.5 L10 10.5 L15 10.5 L18.5 17.5 M10 10.5 L13.5 17.5 L18.5 17.5 M9 8 L11.5 8 M14.5 7.5 L16.5 7.5 L15 10.5" fill="none" stroke="black" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
```
</details>

- **`[NODE]` properties:** `match`, `marker` (built-in icon name from `topo_symbols.py`, geometric shape `circle`/`square`/`triangle`/`diamond`/`star`, or `$<glyph>$`), `loadsvg` (path to external SVG file/snippet, max 64 KB), `bg_marker`, `bg_color` (optional background shape behind the icon, e.g., yellow square), `color`, `edgecolor`, `size`, `font`, `priority`, `label` (`yes`/`no`), `labelsize`, `labelcolor`, `labelweight`, `labelbackground`, `labelbordercolor`, `labelborderwidth`, `legend`.
- **`[LINE]` properties:** `match`, `color`, `width`, `border_color`, `border_width`, `dash` (`solid`, `dashed`, `dotted`, `dashdot`, or comma-separated dash pattern), `alpha`, `zorder`, `font`, `priority`, `label`, `label_field` (`name` or `ref`, default `name`), `labelsize`, `labelcolor`, `labelweight`, `labelbackground`, `labelbordercolor`, `labelborderwidth`, `legend`.
- **`[AREA]` properties:** `match`, `color`, `alpha`, `border_color`, `border_width`, `border_dash`, `zorder`, `font`, `priority`, `label`, `labelsize`, `labelcolor`, `labelweight`, `labelbackground`, `labelbordercolor`, `labelborderwidth`, `hatch` (`/`, `\`, `x`, `lines:90`, `svg:icon.txt`, or any single Unicode symbol such as `|`, `°`, `●`, `♠`), `hatch_svg`, `hatch_color`, `hatch_spacing` (mm), `hatch_width`, `hatch_size`, `hatch_alpha`, `legend`.

---

## Configuration File (`osm2topopdf.ini`)

On first run, `osm2topopdf` generates `osm2topopdf.ini` in the working directory. You can store your recurring paths (such as your regional `.osm.pbf` extract, local DTM folder, default language, author name, and map credits) there so you don't have to type them every time. Command-line flags always override INI values.
* **Multilingual Credits (`text_<lang>`):** Define language-specific credit blocks (e.g., `text_it`, `text_fr`) in `[CREDITS]`, selected via `-lang <code>` or INI settings with a fallback to `text`.
* **Clickable Hyperlinks:** URLs or Markdown links (`[Label](https://...)`) in `[CREDITS]` render as clickable hyperlinks in the PDF.

---

## Adding a New Language

English strings are built into `i18n.py`. To add another language (for example, Portuguese `pt`):
1. Copy `lang_it.json` to `lang_pt.json` in the same directory as `osm2topopdf.py`.
2. Translate the values while keeping the JSON keys unchanged.
3. Run the tool with `-lang pt` (or set `lang = pt` in `osm2topopdf.ini`).

---

## Project Structure

- `osm2topopdf.py` – Main CLI entry point, GPX loader, `pyosmium` clipper, and georeferenced PDF builder
- `i18n.py` / `lang_*.json` – Internationalization loader and translations (`it`, `fr`, `de`, `es`)
- `osm_loader.py` – OSM XML/PBF parser, multipolygon assembler, and spatial clipper
- `osm_exact_clip.py` – Optional exact-boundary geometric OSM clipper (`-fast2bound`) powered by `pyosmium` and Shapely
- `dtm_contours.py` – Multi-tile `.asc` and GeoTIFF (`.tif`/`.tiff`) DTM reader with automatic CRS reprojection, best-resolution mosaicking, and contour line generator
- `topo_polygons.py` – Landcover, water, protected areas, and building renderer
- `topo_lines.py` – Roads, tracks, trails, railways, aerialways, waterways, and labeled contours renderer
- `topo_points_labels.py` – Symbol placement and collision-free label engine
- `topo_classifier.py` – OSM feature classification rules
- `topo_labels_config.py` – Font styles and priority definitions
- `topo_symbols.py` – Custom vector markers
- `legend.py` – Adaptive single/two-column topographic map legend
- `names.txt` – Sample universal OSM tag/area and text label exclusion rules
- `osmfilters.txt` – Sample geometric and scale-based OSM feature filter rules
- `topo_custom.py` – Custom `[NODE]` / `[LINE]` / `[AREA]` rule parser, vector hatch renderer, and custom legend builder
- `custom.txt` – Sample custom cartographic styling rules
- `bicycle.txt` – Sample external SVG vector icon referenced by `custom.txt`

---

## License & Data Attribution

- **Software:** Licensed under the GNU General Public License v3.0 (GPLv3).
- **OpenStreetMap Data:** Map features rendered by this tool come from OpenStreetMap (`© OpenStreetMap contributors`, licensed under the ODbL). Proper attribution to OpenStreetMap is mandatory when publishing or distributing generated maps.
- **Elevation Data (DTM):** Digital Terrain Models are not included in this repository. If you use external DTM files (`-dtm`) to generate contour lines, **you are responsible for complying with the provider's license terms and adding the required copyright notice** in the credits section of `osm2topopdf.ini` before distributing the resulting PDF maps.

---

## Disclaimer

**Use this utility at your own risk.**  
This software is provided "as is", without warranty of any kind, express or implied, in accordance with the GNU General Public License v3.0 (GPLv3).

The maps generated by `osm2topopdf` rely on crowd-sourced OpenStreetMap data and third-party elevation models, which may contain inaccuracies, omissions, or outdated information. **Do not rely solely on these maps for navigation, mountaineering, or outdoor safety.** Always verify routes on the ground, carry official cartography and proper navigation equipment, and check local trail and weather conditions before heading outdoors. The author assumes no responsibility or liability for any accidents, injuries, damages, or losses resulting from the use of this software or the maps it produces.

**No Affiliation:** `osm2topopdf` is an independent open-source project and is not affiliated with, endorsed by, or sponsored by the OpenStreetMap Foundation (OSMF), the Free Software Foundation (FSF), or any other third-party organization or data provider mentioned in this documentation. All trademarks and data copyrights belong to their respective owners.

## Getting OpenStreetMap Data (`.osm.pbf`)

To generate maps for your area, download a regional OpenStreetMap extract in `.osm.pbf` format from one of the free public mirrors:

- **Geofabrik Download Server:** `download.geofabrik.de` (organized by continent, country, and region — e.g., `italy-nord-ovest-latest.osm.pbf`)

Save the downloaded `.osm.pbf` file locally and pass it via `-inosm <file.osm.pbf>` (or set `inosm = ...` once in `osm2topopdf.ini`).

## Roadmap

Planned features and improvements for upcoming releases (v1.4.0+):

- **Additional Language Packs:** Community translations (e.g., Portuguese, Dutch, Polish) via `lang_<code>.json` files.

## Changelog

### v1.3.7 (2026-12-21)

- **Custom Label & Badge Styling (`topo_custom.py`, `topo_points_labels.py`):**
  - Added `labelsize` (pt), `labelcolor` (hex), `labelweight` (`bold`/`normal`), `labelbackground` (hex/`no`), `labelbordercolor` (`yes`/`no`/hex), and `labelborderwidth` (pt) options across `[NODE]`, `[LINE]`, and `[AREA]` rules in `custom.txt` / `custom_it.txt`, enabling compact rounded route badges without modifying Python source files.
  - Added active default rules in `custom.txt` and `custom_it.txt` rendering `route=hiking` and `route=mtb` / `route=bicycle` as crisp opaque center-aligned dashed overlays (`zorder = 68`, passing cleanly over bridges) with compact 4.0 pt white/bordered `ref` badges.
- **Road Shield Color Matching (`topo_points_labels.py`):**
  - Matched `TextRoad` shield fill colors to the underlying road class: yellow (`#fff65c`) on primary and secondary roads (`primary`, `trunk`, `secondary` and links) and white (`#ffffff`) on tertiary and minor roads.
- **Rock vs. Scree Differentiation & Split Legend Swatch (`topo_polygons.py`, `legend.py`):**
  - Separated solid bedrock (`bare_rock`, `rock`, `quarry` in `#e6dedb`) from scree/talus slopes (`scree`, `shingle` in `#d1cdc9`) for clearer high-altitude terrain readability.
  - Added a diagonal/vertical split two-tone legend swatch (`_SplitAreaSymbol`) for the Rock / Scree entry without altering translation keys.

### v1.3.6a (2026-12-20)
- **Fixed duplicate railway station icons:** Removed `building=train_station` from `classify_feature()` in `topo_classifier.py` so that station buildings are rendered strictly as building polygons without generating a second railway station icon alongside `railway=station` / `railway=halt` nodes.
- **Added Monument / Attraction symbol to legend (`legend.py`, `i18n.py`, `lang_*.json`):** Added the black star marker (`historic` / `tourism_attraction`) with full multilingual translations (`en`, `it`, `fr`, `de`, `es`) and updated `BASE_LEGEND_ITEM_COUNT`.
- **Localized map scale thousands separator (`thousands_sep` in `i18n.py`, `lang_*.json`, `legend.py`):** Added configurable per-language thousands formatting for the legend scale (e.g., `Scala 1:15.000` for `it`, `fr`, `de`, `es` vs. `Scale 1:15,000` for `en`), supporting `.`, `,`, space (`" "`), or empty (`""`) separators.

### v1.3.6 (2026-12-17)
- **Added `-fast2bound` exact boundary clipping (`osm_exact_clip.py`)**:
  - Introduced an optional modular clipping engine (`IMPORT_FAST2BOUND_CLIPPING = "YES" / "NO"`) that pre-clips the source OSM file and geometrically cuts all nodes, ways, closed polygons, and multipolygons strictly along the exact map bounding box using `pyosmium` and Shapely.
  - Eliminates protruding ways, rivers, forests, and scattered out-of-bounds POIs/labels while preserving internal relations (`route`, `restriction`, `route_master`) and writing canonical ordered OSM output (`Node -> Way -> Relation`) with `<bounds>` metadata and clean sequential positive IDs.
- **Added the `-outosmonly` command-line flag**:
  - Clips `-inosm` into `-outosm` (via `pyosmium` standard, `-fast`, `-superfast`, or `-fast2bound`) around the input GPX bounding box and exits immediately without loading map features or generating the PDF.
- **Small Refinements**:
  - **Localized Style & Legend (`osm2topopdf.py`)**:
    - Added `_resolve_localized_path()` to load `<name>_<lang>.txt` (e.g., `custom_it.txt`) with fallback to `custom.txt`, logging resolved absolute paths (`os.path.abspath()`).
    - Added automatic legend date formatting by active language (`DD/MM/YYYY` for `it`, `fr`, `es`; `DD.MM.YYYY` for `de`; `YYYY-MM-DD` otherwise) when `-date` is omitted.
  - **Startup Logging & Config Cleanup (`osm2topopdf.py`, `osm2topopdf.ini`)**:
    - Moved the scale, `-symscale`, and active language summary line right after `load_language()` and removed the duplicate print later in the run.
  - **Track Bridges & Road Junction Clipping (`topo_lines.py`)**:
    - Updated `_draw_topo_tracks()` to separate bridged tracks (`bridge=yes`) from surface tracks, rendering track bridges (`grade1`–`grade5`) at `zorder=54.0 / 54.1` so they cleanly pass over underlying roads and waterways.
    - Added `_clip_track_bridges_at_junctions()` to geometrically trim track bridge endpoints against buffered surface road polygons when connecting at road junctions, preventing white/casing overlaps at T-junctions, angled intersections, and multi-way splits while preserving full width on overpasses.

### v1.3.5a (2026-12-08)
- **Tighter & Rounded GPX Variant Dashes (`osm2topopdf.py`, `legend.py`)**: Adjusted `-trackvar` dash spacing (`(0, (0.45, 1.45))` with `capstyle="round"` / `joinstyle="round"` on the map and `(0, (1.6, 1.3))` in the legend) for cleaner rendering on sharp turns and dense urban routes.
- **Default Name Exclusions (`names.txt`)**: Updated `@exclude: building=yes; area<300` with `; except: railway=station,halt` and `@exclude: shop=*` with `; except: shop=bicycle` so small station buildings and bicycle shops retain their labels.
- **Added** native portable build for Raspberry Pi 5 / Debian Bookworm ARM64 (`osm2topopdf-rpi5-bookworm-arm64-portable.zip`).
- **Removed** `onefile` portable packages to simplify releases and ensure faster startup times (`onedir` builds only).

### v1.3.5 (2026-12-07)
- **Label Priority Rebalancing (`topo_classifier.py`, `topo_labels_config.py`)**:
  - Lowered generic named building label priority (`building_stadium`) from `167` to `80` so routine building names no longer override peaks, alpine huts, stations, hospitals, or custom area labels.
  - Raised stadium priority (`leisure_stadium`) to `110` and added explicit `building=stadium` classification under `leisure_stadium`.
- **Exclusion Rules (`osm_loader.py`)**:
  - Extended per-rule `; except:` modifier support to `@exclude:` tag rules in `names.txt`, allowing tag or substring exceptions on broad tag exclusions (e.g., `@exclude: shop=*; except: shop=bicycle`).
- **Utility (`utility/slim_osm.py`)**:
  - Added a real byte-offset progress bar (`osmium.FileProcessor.offset()`), formatted elapsed time, and clean `Ctrl+C` partial output cleanup.
- **Underground & Covered Railways (`topo_lines.py`, `osm_loader.py`)**:
  - Extended `SHOW_TUNNEL_RAILWAY = False` filtering to cover all non-`no` `tunnel=*` values as well as `covered=*` railway tracks (e.g., cut-and-cover urban rail tunnels) while keeping underground station/halt icons and labels visible.
- **Road Intersections, Tracks, Bridges & Trunk Unification (`topo_lines.py`)**:
  - Reordered road casing and fill `zorder` by color precedence (black casings at `40.0`, white/yellow/pink fills at `46.0–49.0`) so side roads, service driveways, and tracks merge cleanly into intersections without black casing cuts.
  - Added dedicated elevated rendering (`zorder = 54.x`) for bridges (`bridge != no`) with geometry-aware approach extension (`_extend_bridge_along_roads`, `BRIDGE_EXTEND_MM = 0.3`), ensuring crisp overpass casings above underlying roads while following curved approaches cleanly.
  - Elevated `route=hiking` (`zorder = 55.0`) and `route=bicycle` / `mtb` (`zorder = 55.1`) overlays so marked routes remain visible across elevated bridges.
  - Unified `highway=trunk` and `highway=trunk_link` into the primary yellow road style (`primary_roads`) for cleaner topographic hierarchy.
- **Italian Custom Rules Translation (`custom_it.txt`)**:
  - Added the official Italian translation of custom cartographic rules (`custom_it.txt`) loaded automatically when running with `-lang it`.

### v1.3.4 (2026-12-06)

- Added automatic ANSI terminal color highlighting for `[WARNING]` (bright yellow) and `[ERROR]` (bright red) messages across Windows, Linux, and macOS consoles (respecting `NO_COLOR` and non-TTY log redirection).
- Eroded partial DTM coverage boundaries by 2 pixels (`binary_erosion`) and tightened Gaussian smoothing validity thresholds (`w_blur > 0.5`) to eliminate extrapolated contour artifacts along missing-tile or national-border edges.
- Added a dense diagonal teal hatch pattern (`//////////////`, `#3399bb`) to wetland polygons (`natural=wetland`) on the map and synchronized the corresponding legend swatch.
- Fixed national border extraction (`admin_level=2`) recursively descending into `subarea` child relations (which previously caused municipal/regional borders to render as international boundaries).
- Added a solid fill-matched under-stroke beneath dashed military zone borders (`topo_polygons.py`) so adjacent urban or landuse outlines no longer bleed through the dash gaps.
- Added a commented `[AREA]` preset for prisons and penitentiary complexes (`amenity=prison`, fine 45° diagonal hatch on a light neutral fill) to `custom.txt`.
- Added per-rule `; except:` modifier support to `names.txt` (`begins:`, `equals:`, `contains:`) accepting both text substrings and tag expressions (e.g. `begins: "house " ; except: amenity=prison` or `contains: "house" ; except: "guest house"`).
- Added a `SHOW_TUNNEL_RAILWAY = False` configuration flag in `topo_lines.py` to hide underground railway tunnel tracks by default while keeping surface railway stations visible.
- Fixed closed polygons tagged with `barrier=*` alongside explicit area tags (such as `amenity=prison` or `landuse=military`) from being downgraded to line-only barriers (`osm_loader.py`), and added inner border clipping padding to hatched custom area swatches in the legend (`topo_custom.py`).

### v1.3.3 (2026-12-06)

- Added international / national borders (`boundary=administrative`, `admin_level=2`) rendered with a wide semi-transparent light-grey halo and centered dark-grey dash-cross line (`zorder = 57`), with automatic multilingual legend support (`en`, `it`, `fr`, `de`, `es`).
- Masked internal buildings, roads, and water inside military areas (`landuse=military`, `military=*`) by default (standard topographic style, configurable via `SHOW_MILITARY_DETAILS = False` in `topo_polygons.py`).
- Added support for railway stops (`railway=halt`, excluding subway, tram, and light rail) with train icon and label on both nodes and buildings.
- Balanced `Text4G` and `Text4B` base font sizes (4.0 pt) to match `Text4` cartographic proportions, and refined default `names.txt` exclusions for small urban parks and gardens (< 10,000 m²).
- Added optional double-quote support in `names.txt` text rules (`begins:`, `equals:`, `contains:`) to preserve intentional leading/trailing spaces.
- Updated `custom.txt` example for bike shops (`shop=bicycle`) with an orange composite square sign (`#ff7b00`) matching bike rental/repair styling.
- Restricted hospital icons to `amenity=hospital` features, preventing duplicate icons on individual hospital wings tagged only as `building=hospital`.

### v1.3.2 (2026-12-05)

- Minor bug fixes (immediate exit when a main GPX file is missing and updated Linux installation notes).

### v1.3.1 (2026-12-03)

- Added a dedicated native kneeling-worshipper icon (`worship_other`) for `amenity=place_of_worship` features where `religion` is specified and differs from `christian` (e.g., mosques, synagogues, temples), keeping the traditional cross-on-square icon for Christian churches.
- Added the new "Place of worship (other)" legend entry right below "Place of worship (church)" across all supported languages (`en`, `it`, `de`, `es`, `fr`).
- Allowed `[NODE]` custom rules in `custom.txt` to match closed building polygons in addition to point nodes.
- Replaced standard text bounding-box padding on boxed labels (`TextHiking3`, `TextBike3`, `TextRoad`) with exact glyph-extent measurement (`TextPath` + `FancyBboxPatch`), eliminating excess bottom whitespace on labels without descenders (`g, y, j, p, q`) and centering text optically at any map scale.

### v1.3.0 (2026-12-02)

- Added native **GeoTIFF (`.tif` / `.tiff`)** Digital Terrain Model support (`dtm_contours.py`) alongside ESRI ASCII Grid (`.asc`), including compressed rasters (`tifffile` + `imagecodecs`), direct `GeoKeyDirectoryTag` / `ModelPixelScaleTag` / `ModelTiepointTag` / `ModelTransformationTag` parsing, and `GDAL_NODATA` handling.
- Added best-resolution mosaicking across multi-tile and mixed-resolution DTM datasets (automatically adopting the finest grid resolution and prioritizing higher-resolution tiles in overlapping regions).
- Added partial DTM coverage detection (`< 98%` of map area), issuing a non-blocking warning in console when boundary sectors/tiles are missing.
- Added multi-track GPX support (`-track` accepting multiple files), Garmin `<gpxx:DisplayColor>` and automatic distinct color palette mode (`-trackcolor yes/no`), dynamic per-track legend entries, and configurable start flag placement (`-flag no/yes/all`).

### v1.2.0 (2026-11-30)

- Added custom cartographic styling engine (`topo_custom.py` / `custom.txt` / `-custom`) supporting up to 100 `[NODE]`, 50 `[LINE]`, and 25 `[AREA]` rules with tag (`key=val1,val2`), wildcard (`*`), scale (`scale<` / `scale>`), and polygon area (`area<` / `area>`) conditions.
- Added custom vector SVG icon loading (`loadsvg` / `hatch_svg`) and composite two-layer markers (`bg_marker` + `bg_color` background shapes) for `[NODE]` rules.
- Added geometric line hatches (`/`, `\`, `x`, `lines:angle`), SVG symbol patterns, and Unicode character fills (`hatch = |`, `°`, `●`, `♠`, etc.) for custom `[AREA]` rules, with per-polygon spatial grid sampling, vector `PathPatch` clipping, and inner safety padding so patterns remain crisp and dense across large map extents.
- Integrated custom rules into the map legend (`legend.py` / `topo_custom.py`) with automatic dynamic symbol sizing, composite marker rendering, and vector clipping inside legend boxes.
- Added automatic vertical map bounds expansion prompt when map height is smaller than the minimum 2-column legend height, plus improved horizontal clearance for right-edge UTM axis labels.
- Added GPX and OSM input compatibility/empty-clip checks, atomic PID-tagged temporary files, exclusive `.lock` protection against concurrent `-outosm` writes, and minor bug fixes.
- Added `custom = custom.txt` default path configuration to `osm2topopdf.ini` and sample `bicycle.txt` vector icon.

### v1.1.12 (2026-11-28)

- Prioritized primary POI roles (`historic=castle`, `tourism=alpine_hut`, `amenity=place_of_worship`, `railway=station`, etc.) over secondary `place=*` context tags during node classification (`topo_classifier.py`), preventing POI icons and compact labels from being overridden by large settlement/locality fonts.
- Updated `historic_castle` label styling to `Text4` (`topo_labels_config.py`) and added polygon classification support for `building=castle`, `amenity=castle`, and `building=alpine_hut` (`topo_classifier.py`).
- Added `"historic"` to closed-way polygon area tags and skipped `boundary=administrative` relations during OSM parsing (`osm_loader.py`) so standalone historic polygons render with their proper symbol and label without administrative boundary overhead.

### v1.1.11 (2026-11-27)

- Added geometric and scale-based OSM feature filtering (`osmfilters.txt` / `-filters`) to hide unwanted node icons, ways, or polygons using multi-tag `AND`/`OR` rules, polygon area thresholds, and map scale conditions (`scale > N` / `scale < N`) while keeping structural nodes intact.
- Extended `names.txt` (`@exclude:`) to support multiple semicolon-separated `AND` tag conditions and `scale` thresholds alongside polygon `area` filters.
- Added an early PDF maximum page dimension check (`5080 x 5080 mm` / `200 in` ISO 32000 limit) before OSM clipping, advising users to increase `-scale` or split oversized GPX tracks into smaller stages.
- Added automatic `.prj` projection detection and on-the-fly reprojection for `.asc` DTM files (`pyproj`), empirical coordinate congruence warnings when `.prj` is missing (WGS84 degrees, Gauss-Boaga, feet), and graceful warnings if `-dtm` paths or `.asc` tiles are missing.
- Improved vector rendering performance on large-format maps (e.g., 1:10,000) by disabling intermediate Matplotlib Agg canvas redraws during layer construction (`osm2topopdf.py`), preventing freezes and speeding up PDF generation up to 10x–30x.
- Documented the GPX start checkered flag marker and added a browser auto-translation warning for `.txt` configuration files in `README.md`.

### v1.1.10 (2026-11-26)

- Added clickable PDF hyperlinks and Markdown link support in legend credits (`legend.py`).
- Added multilingual credit block support (`text_<lang>`) in `osm2topopdf.ini` with `-lang` selection.
- Improved vertical spacing of legend header and credits across tall map formats (`legend.py`).
- Added configurable internal UTM grid lines (`grid = off` / `on` in `osm2topopdf.ini`, disabled by default for cleaner map readability; border UTM ticks preserved).
- Added sample four-corner map preview (`assets/demo_corners.png`) to `README.md`.

### v1.1.9 (2026-11-25)
- Added universal OSM tag and polygon area label filtering (`@exclude: key=val1,val2` with optional area filter) in `names.txt` (`-exclude`), hiding unwanted shop, restaurant, and small company labels while preserving building footprints and map symbols, plus an updated `names.txt` sample file in the repository root.
- Added line-numbered syntax validation warnings when loading `names.txt`.
- Added automatic case-insensitive file matching for CLI path arguments (`-track`, `-trackvar`, `-inosm`, `-dtm`, `-contours`, `-exclude`, `-labels`, `-config`) across both Windows and Linux.
- Enforced `-scale` range between `5000` and `75000` and extended `-symscale` proportional scaling to road, track, railway, and waterway widths (with slimmer `highway=service` styling to prevent parking-aisle clutter at 1:50,000).
- Increased label deduplication radius to `400 m` for cleaner maps at overview scales and added an early file-lock check when the output PDF is already open.
- Fixed localized date formatting when -date is omitted.

### v1.1.8 (2026-11-24)
- Added automatic topological closing of clipped multipolygons along the map bounding box (enabling full rendering of large rivers, forests, and parks even with `-fast` and `-superfast`).
- Updated hydrographic layer `zorder` so riverbank polygons cleanly cover river centerlines (`waterway=river`).
- Eliminated visible seam lines at joints between adjacent riverbank/water polygons while keeping crisp shoreline outlines.
- Filtered out urban `barrier=gate` nodes to reduce map clutter, keeping gates only along rural tracks, paths, and cycleways while preserving `lift_gate` and `swing_gate` barriers everywhere.
- Smoothed hiking and cycling route highlights using `linemerge` and butt capstyles to prevent opacity overlaps at segment joints.
- Added hidden `-debug` diagnostic flag for multipolygon inspection.

### v1.1.7 (2026-11-24)
- Initial public release.
