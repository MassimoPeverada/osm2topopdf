"""
osm2topopdf - Topographic Georeferenced PDF Map Generator

Utility by Massimo Peverada to make a georeferenced PDF from OSM data, given one or more GPX tracks, based on a private FreeBASIC utility to convert OSM to DXF, ported to
Python and developed with the help of Gemini.

Released under GPLv3.
"""

import os
import sys

IMPORT_FAST2BOUND_CLIPPING = "YES"  # "YES" to enable osm_exact_clip (-fast2bound), "NO" to disable

if str(IMPORT_FAST2BOUND_CLIPPING).strip().upper() in ("YES", "TRUE", "1"):
  try:
    from osm_exact_clip import clip_with_pyosmium_fast2bound
  except ImportError:
    clip_with_pyosmium_fast2bound = None
else:
  clip_with_pyosmium_fast2bound = None

def _setup_colored_console():
  if os.environ.get("NO_COLOR"):
    return
  use_color = False
  if os.name == "nt":
    try:
      import ctypes
      kernel32 = ctypes.windll.kernel32
      for handle_id in (-11, -12):  # STD_OUTPUT_HANDLE, STD_ERROR_HANDLE
        h = kernel32.GetStdHandle(handle_id)
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(h, ctypes.byref(mode)):
          kernel32.SetConsoleMode(h, mode.value | 0x0004)
          use_color = True
    except Exception:
      pass
  else:
    use_color = hasattr(sys.stdout, "isatty") and sys.stdout.isatty()

  if not use_color:
    return

  class _ColorStream:
    def __init__(self, stream):
      self._stream = stream

    def write(self, s):
      if "[ERROR]" in s:
        s = s.replace("[ERROR]", "\033[91;1m[ERROR]\033[0m\033[91m") + "\033[0m"
      elif "[WARNING]" in s:
        s = s.replace("[WARNING]", "\033[93;1m[WARNING]\033[0m\033[93m") + "\033[0m"
      return self._stream.write(s)

    def flush(self):
      return self._stream.flush()

    def isatty(self):
      return getattr(self._stream, "isatty", lambda: False)()

    def __getattr__(self, name):
      return getattr(self._stream, name)

  sys.stdout = _ColorStream(sys.stdout)
  sys.stderr = _ColorStream(sys.stderr)


_setup_colored_console()

VERSION = "1.3.6a"
print(f"Starting osm2topopdf v{VERSION} cartographic engine...", flush=True)
import argparse
import configparser
from datetime import datetime
import math
import re
import time

import xml.etree.ElementTree as ET
from dtm_contours import generate_contours_from_dtm
import geopandas as gpd
from i18n import load_language
from legend import (
    compute_legend_layout,
    draw_legend,
    estimate_min_legend_height_mm,
)
import matplotlib
matplotlib.use("Agg")
from matplotlib.patches import Rectangle
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
from osm_loader import load_osm_data
from topo_custom import load_custom_styles
from shapely.geometry import LineString, box
from topo_lines import draw_lines_and_contours
from topo_points_labels import draw_points_and_labels
from topo_polygons import draw_topo_polygons

GARMIN_COLORS = {
    "black": "#1a1a1a",
    "darkred": "#8b0000",
    "darkgreen": "#006600",
    "darkyellow": "#b8860b",
    "darkblue": "#000080",
    "darkmagenta": "#660066",
    "darkcyan": "#006666",
    "lightgray": "#b0b0b0",
    "darkgray": "#4d4d4d",
    "red": "#d90429",
    "green": "#00aa00",
    "yellow": "#e6c200",
    "blue": "#0033cc",
    "magenta": "#cc0099",
    "cyan": "#0099cc",
    "white": "#ffffff",
}

AUTO_COLOR_ORDER = [
    "red",
    "blue",
    "magenta",
    "darkgreen",
    "darkred",
    "darkblue",
    "darkmagenta",
    "black",
    "darkcyan",
    "darkyellow",
    "darkgray",
    "green",
]

INI_TEMPLATE = (
    "# Default configuration for osm2topopdf\n"
    "# Values set here are used automatically and can be overridden via command-line arguments.\n\n"
    "[PATHS]\n"
    "inosm = \n"
    "outosm = section.osm\n"
    "dtm = \n"
    "contours = contour_lines.osm\n"
    "exclude = names.txt\n"
    "filters = osmfilters.txt\n"
    "labels = labels.txt\n"
    "custom = custom.txt\n\n"
    "[MAP]\n"
    "scale = 25000\n"
    "pad = 500\n"
    "dtmmain = 100\n"
    "dtmsec = 25\n"
    "symscale = auto\n"
    "utm = auto\n"
    "grid = off\n"
    "trackcolor = no\n"
    "flag = yes\n"
    "lang = en\n"
    "author = \n\n"
    "[CREDITS]\n"
    "# Optional language-specific credits can be added using text_<lang> (e.g., text_it = ...)\n"
    "# and will be used automatically when running with -lang <lang> (e.g., -lang it).\n"
    "text = Generated with osm2topopdf v{VERSION}\n"
    "\thttps:" + chr(47) + chr(47) + "github.com" + chr(47) + "MassimoPeverada" + chr(47) + "osm2topopdf\n"
    "\tMap data: © OpenStreetMap contributors (ODbL License)\n"
    "\thttps:" + chr(47) + chr(47) + "openstreetmap.org" + chr(47) + "copyright\n"
    "\tContour lines (eq. {dtmsec} m) based on Digital Terrain Model...\n"
    "\tProjection: WGS 84 / {UTM}\n\n"
)


def _program_dir():
  if getattr(sys, "frozen", False):
    return os.path.dirname(os.path.abspath(sys.executable))
  return os.path.dirname(os.path.abspath(__file__))


def _resolve_localized_path(file_path, lang_code):
  if not file_path or not lang_code:
    return file_path
  lang = str(lang_code).strip().lower()
  root, ext = os.path.splitext(file_path)
  if root.endswith(f"_{lang}"):
    return file_path
  localized_path = f"{root}_{lang}{ext}"
  if os.path.isfile(localized_path):
    return localized_path
  return file_path

def load_or_create_ini(ini_path):
  prog_dir = _program_dir()
  prog_ini = os.path.join(prog_dir, "osm2topopdf.ini")

  if not os.path.exists(prog_ini):
    os.makedirs(prog_dir, exist_ok=True)
    with open(prog_ini, "w", encoding="utf-8") as f:
      f.write(INI_TEMPLATE)
    print(f"Created default configuration file: {prog_ini}", flush=True)

  cfg = configparser.ConfigParser()
  try:
    cfg.read(prog_ini, encoding="utf-8")
  except configparser.Error as exc:
    print(
        f"[ERROR] Invalid program configuration file '{prog_ini}': {exc}",
        file=sys.stderr,
        flush=True,
    )
    sys.exit(1)

  ini_sources = {
      section: {opt: prog_ini for opt in cfg.options(section)}
      for section in cfg.sections()
  }

  print(f"Loading default configuration: {prog_ini}", flush=True)

  explicit_config = ini_path != "osm2topopdf.ini"
  local_ini = None

  if explicit_config:
    if not os.path.exists(ini_path):
      parent_dir = os.path.dirname(os.path.abspath(ini_path))
      if parent_dir:
        os.makedirs(parent_dir, exist_ok=True)
      with open(ini_path, "w", encoding="utf-8") as f:
        f.write(INI_TEMPLATE)
      print(f"Created default configuration file: {ini_path}", flush=True)
    local_ini = ini_path
  else:
    cwd_ini = os.path.join(os.getcwd(), "osm2topopdf.ini")
    if os.path.isfile(cwd_ini) and os.path.abspath(cwd_ini) != os.path.abspath(prog_ini):
      local_ini = cwd_ini

  if local_ini:
    override_cfg = configparser.ConfigParser()
    try:
      override_cfg.read(local_ini, encoding="utf-8")
    except configparser.Error as exc:
      print(
          f"[WARNING] Invalid local configuration file '{local_ini}': {exc}. Ignoring local overrides.",
          flush=True,
      )
      override_cfg = None

    if override_cfg is not None:
      overridden_keys = []
      for section in override_cfg.sections():
        for opt, val in override_cfg.items(section):
          base_val = (
              cfg.get(section, opt, fallback="").strip()
              if cfg.has_option(section, opt)
              else ""
          )
          if val.strip() != base_val:
            overridden_keys.append(opt)

      if overridden_keys:
        keys_str = ", ".join(overridden_keys)
        print(f"Using local configuration ({local_ini}) for: {keys_str}", flush=True)
      else:
        print(f"Using local configuration: {local_ini}", flush=True)

      for section in override_cfg.sections():
        if not cfg.has_section(section):
          cfg.add_section(section)
          ini_sources[section] = {}
        for opt, val in override_cfg.items(section):
          cfg.set(section, opt, val)
          ini_sources[section][opt] = local_ini

  return cfg, ini_sources

def compute_symscale(val_str, scale):
  val = str(val_str).strip().lower()
  if val in ("", "auto"):
    return round((25000.0 / float(scale)) ** 0.45, 3)
  return float(val)


def resolve_utm_zone(utm_str, lon_center, lat_center):
  val = str(utm_str).strip().upper()
  if val in ("", "AUTO"):
    zone = max(1, min(60, int((lon_center + 180.0) / 6.0) + 1))
    hemisphere = "N" if lat_center >= 0.0 else "S"
  else:
    m = re.match(r"^(\d{1,2})\s*([NS])$", val)
    if not m:
      raise ValueError(
          f"Invalid -utm value: '{utm_str}'. Use 'auto' or e.g. '32N', '33N', '19S'."
      )
    zone = int(m.group(1))
    hemisphere = m.group(2)

  base_epsg = 32600 if hemisphere == "N" else 32700
  epsg_code = f"EPSG:{base_epsg + zone}"
  label = f"UTM {zone}{hemisphere}"
  return epsg_code, label


def _wait_if_double_clicked():
  if os.name == "nt":
    try:
      import ctypes
      arr = (ctypes.c_uint * 2)()
      if ctypes.windll.kernel32.GetConsoleProcessList(arr, 2) == 1:
        input("\nPress ENTER to exit...")
    except Exception:
      pass

def parse_args():
  pre = argparse.ArgumentParser(add_help=False)
  pre.add_argument("-config", default="osm2topopdf.ini")
  pre_args, _ = pre.parse_known_args()
  cfg, ini_sources = load_or_create_ini(pre_args.config)

  def _resolve_ini_path(val, src_ini_path):
    if not val:
      return val
    if os.path.isabs(val) or any(ch in val for ch in ("*", "?")):
      return val
    if os.path.exists(val):
      return os.path.normpath(val)
    if src_ini_path:
      base_dir = os.path.dirname(os.path.abspath(src_ini_path))
      candidate = os.path.normpath(os.path.join(base_dir, val))
      if os.path.exists(candidate):
        return candidate
    prog_candidate = os.path.normpath(os.path.join(_program_dir(), val))
    if os.path.exists(prog_candidate):
      return prog_candidate
    return os.path.normpath(val)

  def _cfg_path(option, fallback=""):
    raw = cfg.get("PATHS", option, fallback=fallback)
    src_ini = ini_sources.get("PATHS", {}).get(option)
    return _resolve_ini_path(raw, src_ini)

  def_inosm = _cfg_path("inosm", fallback="")
  def_outosm = cfg.get("PATHS", "outosm", fallback="section.osm")
  def_dtm = _cfg_path("dtm", fallback="")
  def_contours = _cfg_path("contours", fallback="contour_lines.osm")
  def_exclude = _cfg_path("exclude", fallback="names.txt")
  def_filters = _cfg_path("filters", fallback="osmfilters.txt")
  def_labels = _cfg_path("labels", fallback="labels.txt")
  def_custom = _cfg_path("custom", fallback="custom.txt")
  def_scale = cfg.getint("MAP", "scale", fallback=25000)
  def_pad = cfg.getfloat("MAP", "pad", fallback=500.0)
  def_dtmmain = cfg.getfloat("MAP", "dtmmain", fallback=100.0)
  def_dtmsec = cfg.getfloat("MAP", "dtmsec", fallback=25.0)
  def_symscale = cfg.get("MAP", "symscale", fallback="auto")
  def_utm = cfg.get("MAP", "utm", fallback="auto")
  def_trackcolor = cfg.get("MAP", "trackcolor", fallback="no")
  def_flag = cfg.get("MAP", "flag", fallback="yes")
  def_lang = cfg.get("MAP", "lang", fallback="en")
  def_author = cfg.get("MAP", "author", fallback="")
  def_credits = cfg.get("CREDITS", "text", fallback="")

  parser = argparse.ArgumentParser(
      prog="osm2topopdf",
      description=(
          f"osm2topopdf v{VERSION} - Utility by Massimo Peverada to make a "
          "georeferenced PDF from OSM data, given one or more GPX tracks, based "
          "on a FreeBASIC utility to convert OSM to DXF, ported to Python and "
          "integrated with the help of Gemini."
      ),
      epilog="Released under GPLv3.",
      formatter_class=argparse.ArgumentDefaultsHelpFormatter,
  )
  parser.add_argument(
      "-help",
      action="help",
      help="Show this help message and exit.",
  )
  parser.add_argument(
      "-v",
      "-version",
      action="version",
      version=f"osm2topopdf v{VERSION}",
      help="Show program version and exit.",
  )
  parser.add_argument(
      "positional_gpx",
      nargs="?",
      default="",
      help="GPX file dragged onto the executable or passed without -track.",
  )
  parser.add_argument(
      "-config",
      default=pre_args.config,
      help="Configuration INI file (created automatically if missing).",
  )
  parser.add_argument(
      "-track",
      nargs="*",
      default=["track.gpx"],
      help="One or more main GPX track files to map.",
  )
  parser.add_argument(
      "-trackvar",
      nargs="*",
      default=[],
      help="One or more GPX route variant files (drawn as dashed lines).",
  )
  parser.add_argument(
      "-trackcolor",
      default=def_trackcolor,
      help="Colorize tracks using Garmin DisplayColor or distinct palette ('yes' or 'no').",
  )
  parser.add_argument(
      "-flag",
      default=def_flag,
      help="Draw start flag on main tracks: 'no', 'yes' (first main only), or 'all'.",
  )
  parser.add_argument(
      "-inosm",
      default=def_inosm,
      help="Full source OSM file (e.g. north-west-latest.osm.pbf). If set, clips with pyosmium.",
  )
  parser.add_argument(
      "-outosm",
      default=def_outosm,
      help="Clipped OSM file generated by pyosmium (default: section.osm) or custom name.",
  )
  parser.add_argument(
      "-force",
      action="store_true",
      help="Automatically overwrite -outosm with pyosmium without asking for confirmation.",
  )
  parser.add_argument(
      "-fast",
      action="store_true",
      help="Use fast C++ IdFilter mode when clipping -inosm with pyosmium.",
  )
  parser.add_argument(
      "-superfast",
      action="store_true",
      help="Use single-pass C++ BackReferenceWriter mode when clipping -inosm with pyosmium.",
  )
  if clip_with_pyosmium_fast2bound is not None:
    parser.add_argument(
        "-fast2bound",
        action="store_true",
        help="Clip -inosm quickly and cut all features strictly at the map bounds",
    )
  parser.add_argument(
      "-outosmonly",
      action="store_true",
      help="Only clip -inosm to -outosm around the GPX tracks and exit without generating the PDF.",
  )
  parser.add_argument(
      "-debug",
      action="store_true",
      help=argparse.SUPPRESS,
  )
  parser.add_argument(
      "-pad",
      type=float,
      default=def_pad,
      help="Minimum padding in meters around the GPX track (rounded to 1000 m).",
  )
  parser.add_argument(
      "-dtm",
      default=def_dtm,
      help="DTM file (.asc, .tif, .tiff) or folder of DTM tiles to generate contour lines.",
  )
  parser.add_argument(
      "-dtmmain",
      type=float,
      default=def_dtmmain,
      help="Major contour interval in meters (e.g. 100).",
  )
  parser.add_argument(
      "-dtmsec",
      type=float,
      default=def_dtmsec,
      help="Minor contour interval in meters (e.g. 25, 10, 50).",
  )
  parser.add_argument(
      "-contours",
      default=def_contours,
      help="OSM contour lines file (used if -dtm is not specified).",
  )
  parser.add_argument(
      "-exclude",
      default=def_exclude,
      help=(
          "File with name exclusion rules: 'begins: text', 'equals: text', "
          "'contains: text' and OSM tag/area rules "
          "('@exclude: key=val1,val2 [; area<1000]')."
      ),
  )
  parser.add_argument(
      "-filters",
      default=def_filters,
      help=(
          "File with OSM feature filter rules to hide nodes, ways, or polygons "
          "(e.g. 'amenity=hospital; emergency=first_aid; area < 1000; scale > 25000')."
      ),
  )
  parser.add_argument(
      "-labels",
      default=def_labels,
      help="File with custom label offset/priority rules.",
  )
  parser.add_argument(
      "-custom",
      default=def_custom,
      help="File with custom node (max 100), line (max 50), and area (max 25) styling rules.",
  )
  parser.add_argument(
      "-outpdf",
      default="topo_map.pdf",
      help="Output PDF file.",
  )
  parser.add_argument(
      "-scale",
      type=int,
      default=def_scale,
      help="Map cartographic scale, between 5000 and 75000 (e.g. 25000 or 50000).",
  )
  parser.add_argument(
      "-symscale",
      default=def_symscale,
      help="Symbol/label scale factor: 'auto' based on scale or numeric value (e.g. 0.8, 1.2).",
  )
  parser.add_argument(
      "-utm",
      default=def_utm,
      help="UTM zone: 'auto' from GPX centroid or e.g. '32N', '33N', '19S'.",
  )
  parser.add_argument(
      "-lang",
      default=def_lang,
      help="Map legend and axis language code (e.g. 'en', 'it'). Falls back to 'en' if missing.",
  )
  parser.add_argument(
      "-title",
      default="",
      help="Title printed at the top of the legend (default: GPX filename).",
  )
  parser.add_argument(
      "-author",
      default=def_author,
      help="Author printed in the legend (default: omitted if empty in INI).",
  )
  parser.add_argument(
      "-date",
      default=None,
      help='Date printed in the legend (default: auto by -lang, pass "" to omit).',
  )

  if len(sys.argv) == 1:
    parser.print_help()
    _wait_if_double_clicked()
    sys.exit(0)

  args = parser.parse_args()
  if not (5000 <= args.scale <= 75000):
    parser.error("argument -scale: must be between 5000 and 75000")
  if args.positional_gpx:
    args.track = [args.positional_gpx]
  elif isinstance(args.track, str):
    args.track = [args.track]
  if not args.track:
    args.track = ["track.gpx"]

  args.cfg = cfg
  args.credits_text = def_credits
  args.symscale_val = compute_symscale(args.symscale, args.scale)
  def_grid_raw = cfg.get("MAP", "grid", fallback="off").strip().lower()
  args.show_grid = def_grid_raw in ("1", "true", "yes", "on")
  args.trackcolor_on = str(args.trackcolor).strip().lower() in ("1", "true", "yes", "on")
  flag_raw = str(args.flag).strip().lower()
  if flag_raw in ("0", "false", "no", "off"):
    args.flag_mode = "no"
  elif flag_raw == "all":
    args.flag_mode = "all"
  else:
    args.flag_mode = "yes"
  return args
def load_gpx_track(
    gpx_path,
    utm_pref="auto",
    target_epsg=None,
    fallback_name="Track 1",
    warn_missing_name=False,
):
  if not os.path.exists(gpx_path):
    raise FileNotFoundError(f"GPX file not found: {gpx_path}")
  tree = ET.parse(gpx_path)
  root = tree.getroot()

  track_name = ""
  for el in (
      root.findall(".//{*}trk/{*}name")
      + root.findall(".//{*}rte/{*}name")
      + root.findall("{*}metadata/{*}name")
  ):
    if el.text and el.text.strip():
      track_name = el.text.strip()
      break
  if not track_name:
    track_name = fallback_name
    if warn_missing_name:
      print(
          f"[WARNING] Missing <name> tag in '{gpx_path}': using '{track_name}' in legend.",
          flush=True,
      )

  garmin_color = ""
  for el in root.iter():
    if el.tag.endswith("DisplayColor") and el.text and el.text.strip():
      garmin_color = el.text.strip().lower()
      break

  seg_lines = []
  total_pts = 0
  for seg in root.findall(".//{*}trkseg"):
    coords = [
        (float(p.attrib["lon"]), float(p.attrib["lat"]))
        for p in seg.findall("{*}trkpt")
    ]
    total_pts += len(coords)
    if len(coords) >= 2:
      seg_lines.append(LineString(coords))

  if not seg_lines:
    pts = root.findall(".//{*}trkpt") or root.findall(".//{*}rtept")
    coords = [(float(p.attrib["lon"]), float(p.attrib["lat"])) for p in pts]
    total_pts = max(total_pts, len(coords))
    if len(coords) >= 2:
      seg_lines.append(LineString(coords))

  if not seg_lines:
    raise ValueError(
        f"GPX file '{gpx_path}' contains {total_pts} track point(s) "
        "(at least 2 points are required to draw a track)."
    )

  gdf_wgs = gpd.GeoDataFrame(geometry=seg_lines, crs="EPSG:4326")
  lon_min, lat_min, lon_max, lat_max = gdf_wgs.total_bounds
  lon_c = (lon_min + lon_max) / 2.0
  lat_c = (lat_min + lat_max) / 2.0

  if target_epsg:
    utm_epsg = target_epsg
    utm_label = ""
  else:
    utm_epsg, utm_label = resolve_utm_zone(utm_pref, lon_c, lat_c)
  return gdf_wgs.to_crs(utm_epsg), utm_epsg, utm_label, track_name, garmin_color


def _assign_track_color(gpx_path, garmin_color, used_colors, trackcolor_on, kind="main"):
  if not trackcolor_on:
    return "red", "#d90429"

  if garmin_color:
    if garmin_color not in GARMIN_COLORS:
      print(
          f"[ERROR] Unknown Garmin DisplayColor '{garmin_color}' in {kind} track '{gpx_path}'. Track skipped.",
          file=sys.stderr,
          flush=True,
      )
      return None, None
    if garmin_color in used_colors:
      print(
          f"[ERROR] Duplicate color '{garmin_color}' already assigned to another {kind} track ('{gpx_path}'). Track skipped.",
          file=sys.stderr,
          flush=True,
      )
      return None, None
    used_colors.add(garmin_color)
    return garmin_color, GARMIN_COLORS[garmin_color]

  for cname in AUTO_COLOR_ORDER:
    if cname not in used_colors:
      used_colors.add(cname)
      return cname, GARMIN_COLORS[cname]

  print(
      f"[ERROR] No more distinct colors available (max {len(AUTO_COLOR_ORDER)} automatic colors) for {kind} track '{gpx_path}'. Track skipped.",
      file=sys.stderr,
      flush=True,
  )
  return None, None


def _print_progress_bar(label, fraction):
  fraction = max(0.0, min(1.0, float(fraction)))
  width = 28
  filled = int(round(width * fraction))
  bar = "#" * filled + "-" * (width - filled)
  pct = int(round(fraction * 100.0))
  print(f"\r  {label}: [{bar}] {pct:3d}%", end="", flush=True)


def _abort_if_empty_osm_clip(file_in, file_out, n_nodes, n_ways, n_rels):
  if n_nodes == 0 and n_ways == 0 and n_rels == 0:
    if os.path.exists(file_out):
      try:
        os.remove(file_out)
      except OSError:
        pass
    print(
        f"\n[ERROR] No OSM data found in '{file_in}' within the GPX bounding box.\n"
        "        Check that the source OSM file (-inosm) covers the geographic area of the track.",
        file=sys.stderr,
        flush=True,
    )
    sys.exit(1)


def _inject_osm_bounds_xml(file_out, lon_min, lat_min, lon_max, lat_max):
  """Inserisce il tag <bounds> nell'header XML di un file .osm."""
  if not file_out.lower().endswith(".osm") or not os.path.isfile(file_out):
    return

  bounds_tag = (
      f'  <bounds minlat="{lat_min:.7f}" minlon="{lon_min:.7f}" '
      f'maxlat="{lat_max:.7f}" maxlon="{lon_max:.7f}"/>\n'
  )

  tmp_inject = f"{file_out}.bounds.tmp"
  inserted = False
  with open(file_out, "r", encoding="utf-8") as fin, open(
      tmp_inject, "w", encoding="utf-8"
  ) as fout:
    for i, line in enumerate(fin):
      fout.write(line)
      if not inserted and i < 5 and line.lstrip().startswith("<osm "):
        fout.write(bounds_tag)
        inserted = True

  os.replace(tmp_inject, file_out)



def _is_pid_running(pid):
  """Return True if a process with the given PID is currently active."""
  if pid <= 0:
    return False
  try:
    os.kill(pid, 0)
  except ProcessLookupError:
    return False
  except PermissionError:
    return True
  except OSError:
    return False
  return True


def _acquire_osm_lock(file_out):
  """Create a lock file to prevent concurrent writes to the same -outosm file."""
  lock_path = f"{file_out}.lock"
  if os.path.exists(lock_path):
    try:
      with open(lock_path, "r", encoding="utf-8") as lf:
        old_pid = int(lf.read().strip() or "0")
    except (OSError, ValueError):
      old_pid = 0
    if _is_pid_running(old_pid):
      raise RuntimeError(
          f"Another osm2topopdf instance (PID {old_pid}) is already writing"
          f" '{file_out}'."
      )
    try:
      os.remove(lock_path)
    except OSError:
      pass
  with open(lock_path, "w", encoding="utf-8") as lf:
    lf.write(str(os.getpid()))
  return lock_path
def clip_with_pyosmium(file_in, file_out, xmin, ymin, xmax, ymax, utm_epsg):
  try:
    import osmium
  except ImportError as exc:
    raise ImportError(
        "Library 'osmium' (pyosmium) is not installed. Install it with: pip install osmium"
    ) from exc

  safety_pad = 250.0
  box_utm = gpd.GeoDataFrame(
      geometry=[
          box(
              xmin - safety_pad,
              ymin - safety_pad,
              xmax + safety_pad,
              ymax + safety_pad,
          )
      ],
      crs=utm_epsg,
  )
  lon_min, lat_min, lon_max, lat_max = box_utm.to_crs("EPSG:4326").total_bounds

  margin_deg = 0.25
  ext_lon_min = lon_min - margin_deg
  ext_lon_max = lon_max + margin_deg
  ext_lat_min = lat_min - margin_deg
  ext_lat_max = lat_max + margin_deg

  total_size = max(1, os.path.getsize(file_in))
  bytes_per_obj = 9.0 if file_in.lower().endswith(".pbf") else 110.0
  est_objects = max(1.0, total_size / bytes_per_obj)

  print(
      f"Starting pyosmium clip on '{file_in}' -> '{file_out}' "
      f"(lat: {lat_min:.5f}..{lat_max:.5f}, lon: {lon_min:.5f}..{lon_max:.5f})...",
      flush=True,
  )

  class _SelectionPass(osmium.SimpleHandler):

    def __init__(self):
      super().__init__()
      self.nodes_in_box = set()
      self.nearby_nodes = set()
      self.way_nodes = {}
      self.rel_members = {}
      self.count = 0
      self.last_print = time.monotonic()

    def _update(self):
      self.count += 1
      if (self.count & 131071) == 0:
        now = time.monotonic()
        if now - self.last_print >= 30.0:
          self.last_print = now
          ratio = self.count / est_objects
          frac = min(0.99, ratio / (1.0 + 0.12 * ratio))
          _print_progress_bar("Pass 1/2 (scanning)", frac)

    def node(self, n):
      self._update()
      if n.location.valid():
        lon = n.location.lon
        lat = n.location.lat
        if (
            ext_lon_min <= lon <= ext_lon_max
            and ext_lat_min <= lat <= ext_lat_max
        ):
          nid = n.id
          self.nearby_nodes.add(nid)
          if lon_min <= lon <= lon_max and lat_min <= lat <= lat_max:
            self.nodes_in_box.add(nid)

    def way(self, w):
      self._update()
      nids = tuple(nd.ref for nd in w.nodes)
      if any(nid in self.nearby_nodes for nid in nids):
        self.way_nodes[w.id] = nids

    def relation(self, r):
      self._update()
      members = tuple((m.type, m.ref) for m in r.members)
      if any(
          (mtype == "w" and mref in self.way_nodes)
          or (mtype == "n" and mref in self.nearby_nodes)
          or (mtype == "r" and mref in self.rel_members)
          for mtype, mref in members
      ):
        self.rel_members[r.id] = members

  _print_progress_bar("Pass 1/2 (scanning)", 0.0)
  sel = _SelectionPass()
  sel.apply_file(file_in, locations=False)
  tot_objects = max(1, sel.count)
  sel.nearby_nodes.clear()
  _print_progress_bar("Pass 1/2 (scanning)", 1.0)
  print("", flush=True)

  final_nodes = set(sel.nodes_in_box)
  final_ways = set()
  for wid, nids in sel.way_nodes.items():
    if any(nid in final_nodes for nid in nids):
      final_ways.add(wid)

  reverse_index = {}
  for rid, members in sel.rel_members.items():
    for mtype, mref in members:
      key = (mtype, mref)
      lst = reverse_index.get(key)
      if lst is None:
        reverse_index[key] = [rid]
      else:
        lst.append(rid)

  final_rels = set()
  queue = []
  for nid in final_nodes:
    for rid in reverse_index.get(("n", nid), ()):
      if rid not in final_rels:
        final_rels.add(rid)
        queue.append(rid)
  for wid in final_ways:
    for rid in reverse_index.get(("w", wid), ()):
      if rid not in final_rels:
        final_rels.add(rid)
        queue.append(rid)

  while queue:
    curr_rid = queue.pop()
    for parent_rid in reverse_index.get(("r", curr_rid), ()):
      if parent_rid not in final_rels:
        final_rels.add(parent_rid)
        queue.append(parent_rid)

  reverse_index.clear()

  for rid in final_rels:
    for mtype, mref in sel.rel_members.get(rid, ()):
      if mtype == "w" and mref in sel.way_nodes:
        final_ways.add(mref)
      elif mtype == "n":
        final_nodes.add(mref)

  for wid in final_ways:
    final_nodes.update(sel.way_nodes.get(wid, ()))

  sel.way_nodes.clear()
  sel.rel_members.clear()
  sel.nodes_in_box.clear()

  _abort_if_empty_osm_clip(
      file_in, file_out, len(final_nodes), len(final_ways), len(final_rels)
  )

  base_out, ext_out = os.path.splitext(file_out)
  tmp_out = f"{base_out}_temp_{os.getpid()}{ext_out}"
  if os.path.exists(tmp_out):
    os.remove(tmp_out)

  writer = osmium.SimpleWriter(tmp_out)


  class _WritePass(osmium.SimpleHandler):

    def __init__(self):
      super().__init__()
      self.count = 0
      self.last_print = time.monotonic()

    def _update(self):
      self.count += 1
      if (self.count & 131071) == 0:
        now = time.monotonic()
        if now - self.last_print >= 30.0:
          self.last_print = now
          _print_progress_bar(
              "Pass 2/2 (writing)", min(0.99, self.count / tot_objects)
          )

    def node(self, n):
      self._update()
      if n.id in final_nodes:
        writer.add_node(n)

    def way(self, w):
      self._update()
      if w.id in final_ways:
        writer.add_way(w)

    def relation(self, r):
      self._update()
      if r.id in final_rels:
        writer.add_relation(r)

  _print_progress_bar("Pass 2/2 (writing)", 0.0)
  try:
    writer_handler = _WritePass()
    writer_handler.apply_file(file_in, locations=False)
    writer.close()
    os.replace(tmp_out, file_out)
    _inject_osm_bounds_xml(file_out, lon_min, lat_min, lon_max, lat_max)
  except BaseException:
    try:
      writer.close()
    except Exception:
      pass
    if os.path.exists(tmp_out):
      os.remove(tmp_out)
    raise
  _print_progress_bar("Pass 2/2 (writing)", 1.0)

  print("", flush=True)

  print(
      f"pyosmium clip completed: {len(final_nodes)} nodes, "
      f"{len(final_ways)} ways, {len(final_rels)} relations saved to '{file_out}'.",
      flush=True,
  )



def clip_with_pyosmium_fast(
    file_in, file_out, xmin, ymin, xmax, ymax, utm_epsg
):
  try:
    import osmium
  except ImportError as exc:
    raise ImportError(
        "Library 'osmium' (pyosmium) is not installed. Install it with: pip install osmium"
    ) from exc

  safety_pad = 250.0
  box_utm = gpd.GeoDataFrame(
      geometry=[
          box(
              xmin - safety_pad,
              ymin - safety_pad,
              xmax + safety_pad,
              ymax + safety_pad,
          )
      ],
      crs=utm_epsg,
  )
  lon_min, lat_min, lon_max, lat_max = box_utm.to_crs("EPSG:4326").total_bounds

  margin_deg = 0.25
  ext_lon_min = float(lon_min - margin_deg)
  ext_lon_max = float(lon_max + margin_deg)
  ext_lat_min = float(lat_min - margin_deg)
  ext_lat_max = float(lat_max + margin_deg)
  lon_min = float(lon_min)
  lon_max = float(lon_max)
  lat_min = float(lat_min)
  lat_max = float(lat_max)

  print(
      f"Starting pyosmium -fast clip (FileProcessor + IdFilter) on '{file_in}' -> '{file_out}'...",
      flush=True,
  )

  total_size = max(1, os.path.getsize(file_in))
  bytes_per_obj = 9.0 if file_in.lower().endswith(".pbf") else 110.0
  est_objects = max(1.0, total_size / bytes_per_obj)

  _print_progress_bar("Pass 1/2 (fast scan)", 0.0)
  nodes_in_box = set()
  nearby_nodes = set()
  way_nodes = {}
  rel_members = {}
  count = 0
  last_print = time.monotonic()

  for obj in osmium.FileProcessor(file_in):
    count += 1
    if (count & 131071) == 0:
      now = time.monotonic()
      if now - last_print >= 30.0:
        last_print = now
        ratio = count / est_objects
        frac = min(0.99, ratio / (1.0 + 0.12 * ratio))
        _print_progress_bar("Pass 1/2 (fast scan)", frac)
    if obj.is_node():
      loc = obj.location
      if loc.valid():
        lon = loc.lon
        lat = loc.lat
        if (
            ext_lon_min <= lon <= ext_lon_max
            and ext_lat_min <= lat <= ext_lat_max
        ):
          nid = obj.id
          nearby_nodes.add(nid)
          if lon_min <= lon <= lon_max and lat_min <= lat <= lat_max:
            nodes_in_box.add(nid)
    elif obj.is_way():
      nids = tuple(nd.ref for nd in obj.nodes)
      if any(nid in nearby_nodes for nid in nids):
        way_nodes[obj.id] = nids
    elif obj.is_relation():
      members = tuple((m.type, m.ref) for m in obj.members)
      if any(
          (mtype == "w" and mref in way_nodes)
          or (mtype == "n" and mref in nearby_nodes)
          or (mtype == "r" and mref in rel_members)
          for mtype, mref in members
      ):
        rel_members[obj.id] = members

  nearby_nodes.clear()
  _print_progress_bar("Pass 1/2 (fast scan)", 1.0)
  print("", flush=True)

  final_nodes = set(nodes_in_box)
  final_ways = set()
  for wid, nids in way_nodes.items():
    if any(nid in final_nodes for nid in nids):
      final_ways.add(wid)

  reverse_index = {}
  for rid, members in rel_members.items():
    for mtype, mref in members:
      key = (mtype, mref)
      lst = reverse_index.get(key)
      if lst is None:
        reverse_index[key] = [rid]
      else:
        lst.append(rid)

  final_rels = set()
  queue = []
  for nid in final_nodes:
    for rid in reverse_index.get(("n", nid), ()):
      if rid not in final_rels:
        final_rels.add(rid)
        queue.append(rid)
  for wid in final_ways:
    for rid in reverse_index.get(("w", wid), ()):
      if rid not in final_rels:
        final_rels.add(rid)
        queue.append(rid)

  while queue:
    curr_rid = queue.pop()
    for parent_rid in reverse_index.get(("r", curr_rid), ()):
      if parent_rid not in final_rels:
        final_rels.add(parent_rid)
        queue.append(parent_rid)

  reverse_index.clear()

  for rid in final_rels:
    for mtype, mref in rel_members.get(rid, ()):
      if mtype == "w" and mref in way_nodes:
        final_ways.add(mref)
      elif mtype == "n":
        final_nodes.add(mref)

  for wid in final_ways:
    final_nodes.update(way_nodes.get(wid, ()))

  way_nodes.clear()
  rel_members.clear()
  nodes_in_box.clear()

  _abort_if_empty_osm_clip(
      file_in, file_out, len(final_nodes), len(final_ways), len(final_rels)
  )

  base_out, ext_out = os.path.splitext(file_out)
  tmp_out = f"{base_out}_temp_{os.getpid()}{ext_out}"
  if os.path.exists(tmp_out):
    os.remove(tmp_out)

  _print_progress_bar("Pass 2/2 (C++ write)", 0.0)
  writer = osmium.SimpleWriter(tmp_out)
  all_ids = final_nodes | final_ways | final_rels
  tot_write = max(1, len(all_ids))
  w_count = 0
  last_print_w = time.monotonic()

  try:
    for obj in osmium.FileProcessor(file_in).with_filter(
        osmium.filter.IdFilter(all_ids)
    ):
      w_count += 1
      if (w_count & 4095) == 0:
        now = time.monotonic()
        if now - last_print_w >= 30.0:
          last_print_w = now
          _print_progress_bar(
              "Pass 2/2 (C++ write)", min(0.99, w_count / tot_write)
          )
      if obj.is_node() and obj.id in final_nodes:
        writer.add_node(obj)
      elif obj.is_way() and obj.id in final_ways:
        writer.add_way(obj)
      elif obj.is_relation() and obj.id in final_rels:
        writer.add_relation(obj)
    writer.close()
    os.replace(tmp_out, file_out)
    _inject_osm_bounds_xml(file_out, lon_min, lat_min, lon_max, lat_max)
  except BaseException:
    try:
      writer.close()
    except Exception:
      pass
    if os.path.exists(tmp_out):
      os.remove(tmp_out)
    raise
  _print_progress_bar("Pass 2/2 (C++ write)", 1.0)

  print("", flush=True)

  print(
      f"pyosmium -fast clip completed: {len(final_nodes)} nodes, "
      f"{len(final_ways)} ways, {len(final_rels)} relations saved to '{file_out}'.",
      flush=True,
  )
def georeference_pdf(
    pdf_path,
    xmin,
    ymin,
    xmax,
    ymax,
    utm_epsg,
    margin_mm,
    map_w_mm,
    map_h_mm,
    body_h_mm,
    tot_w_mm,
    tot_h_mm,
):
  try:
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import (
        ArrayObject,
        DictionaryObject,
        FloatObject,
        NameObject,
        NumberObject,
        TextStringObject,
    )
  except ImportError:
    print(
        "[WARNING] Library 'pypdf' is not installed: PDF saved without georeferencing (pip install pypdf).",
        flush=True,
    )
    return

  from pyproj import Transformer

  tr = Transformer.from_crs(utm_epsg, "EPSG:4326", always_xy=True)
  lon_bl, lat_bl = tr.transform(xmin, ymin)
  lon_tl, lat_tl = tr.transform(xmin, ymax)
  lon_tr, lat_tr = tr.transform(xmax, ymax)
  lon_br, lat_br = tr.transform(xmax, ymin)

  _, epsg_str = utm_epsg.split(":")
  epsg_num = int(epsg_str)
  zone = epsg_num % 100
  hemisphere = "North" if epsg_num < 32700 else "South"
  wkt_utm = (
      f'PROJCS["WGS 84 ' + chr(47) + f' UTM zone {zone}{"N" if hemisphere == "North" else "S"}",'
      'GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563]],'
      'PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433]],'
      'PROJECTION["Transverse_Mercator"],'
      'PARAMETER["latitude_of_origin",0],'
      f'PARAMETER["central_meridian",{-183 + zone * 6}],'
      'PARAMETER["scale_factor",0.9996],'
      'PARAMETER["false_easting",500000],'
      f'PARAMETER["false_northing",{0 if hemisphere == "North" else 10000000}],'
      'UNIT["metre",1]]'
  )

  reader = PdfReader(pdf_path)
  writer = PdfWriter()
  page = next(iter(reader.pages))

  mm_to_pt = 72.0 / 25.4
  x0_pt = margin_mm * mm_to_pt
  y0_pt = (margin_mm + body_h_mm - map_h_mm) * mm_to_pt
  x1_pt = (margin_mm + map_w_mm) * mm_to_pt
  y1_pt = (margin_mm + body_h_mm) * mm_to_pt

  gcs = DictionaryObject({
      NameObject(chr(47) + "Type"): NameObject(chr(47) + "PROJCS"),
      NameObject(chr(47) + "EPSG"): NumberObject(epsg_num),
      NameObject(chr(47) + "WKT"): TextStringObject(wkt_utm),
  })

  measure = DictionaryObject({
      NameObject(chr(47) + "Type"): NameObject(chr(47) + "Measure"),
      NameObject(chr(47) + "Subtype"): NameObject(chr(47) + "GEO"),
      NameObject(chr(47) + "GCS"): gcs,
      NameObject(chr(47) + "Bounds"): ArrayObject([
          FloatObject(0.0), FloatObject(0.0),
          FloatObject(0.0), FloatObject(1.0),
          FloatObject(1.0), FloatObject(1.0),
          FloatObject(1.0), FloatObject(0.0),
      ]),
      NameObject(chr(47) + "GPTS"): ArrayObject([
          FloatObject(lat_bl), FloatObject(lon_bl),
          FloatObject(lat_tl), FloatObject(lon_tl),
          FloatObject(lat_tr), FloatObject(lon_tr),
          FloatObject(lat_br), FloatObject(lon_br),
      ]),
      NameObject(chr(47) + "LPTS"): ArrayObject([
          FloatObject(0.0), FloatObject(0.0),
          FloatObject(0.0), FloatObject(1.0),
          FloatObject(1.0), FloatObject(1.0),
          FloatObject(1.0), FloatObject(0.0),
      ]),
  })

  vp = DictionaryObject({
      NameObject(chr(47) + "Type"): NameObject(chr(47) + "Viewport"),
      NameObject(chr(47) + "Name"): TextStringObject("Map"),
      NameObject(chr(47) + "BBox"): ArrayObject([
          FloatObject(x0_pt),
          FloatObject(y0_pt),
          FloatObject(x1_pt),
          FloatObject(y1_pt),
      ]),
      NameObject(chr(47) + "Measure"): measure,
  })

  page[NameObject(chr(47) + "VP")] = ArrayObject([vp])
  writer.add_page(page)
  if reader.metadata:
    writer.add_metadata(reader.metadata)

  tmp_pdf = pdf_path + ".tmp"
  with open(tmp_pdf, "wb") as f_out:
    writer.write(f_out)
  os.replace(tmp_pdf, pdf_path)


def _resolve_final_credits(args, strings, active_lang, utm_label):
  lang_credits = ""
  if hasattr(args, "cfg") and args.cfg.has_section("CREDITS"):
    lang_credits = args.cfg.get(
        "CREDITS", f"text_{active_lang}", fallback=""
    ).strip()

  raw_credits = lang_credits or args.credits_text.strip()

  if not raw_credits:
    return strings["default_credits"].format(
        version=VERSION,
        dtmsec=int(round(args.dtmsec)),
        utm=utm_label,
    )
  return (
      raw_credits.replace("{VERSION}", VERSION)
      .replace("{UTM}", utm_label)
      .replace("UTM Zone 32N", utm_label)
      .replace("UTM 32N", utm_label)
      .replace("{dtmsec}", str(int(round(args.dtmsec))))
      .replace("eq. 25 m", f"eq. {int(round(args.dtmsec))} m")
  )

def main():
  t_start = time.perf_counter()
  args = parse_args()
  strings, active_lang = load_language(args.lang)
  print(
      f"Scale 1:{args.scale} | Symbol"
      + chr(47)
      + f"label scale factor (-symscale): {args.symscale_val} | Language: {active_lang}",
      flush=True,
  )
  resolved_custom = _resolve_localized_path(args.custom, active_lang)
  if resolved_custom != args.custom:
    print(
        f"Loading custom styles ({active_lang}): {os.path.abspath(resolved_custom)}",
        flush=True,
    )
  elif resolved_custom and os.path.isfile(resolved_custom):
    print(
        f"Loading custom styles: {os.path.abspath(resolved_custom)}",
        flush=True,
    )
  elif resolved_custom:
    print(
        f"Custom styles file not found (skipping): {os.path.abspath(resolved_custom)}",
        flush=True,
    )
  args.custom = resolved_custom

  if args.date is None:
    now = datetime.now()
    if active_lang in ("it", "fr", "es"):
      args.date = now.strftime("%d" + chr(47) + "%m" + chr(47) + "%Y")
    elif active_lang == "de":
      args.date = now.strftime("%d.%m.%Y")
    else:
      args.date = now.strftime("%Y-%m-%d")

  if not args.outpdf.lower().endswith(".pdf"):
    args.outpdf += ".pdf"

  if os.path.exists(args.outpdf):
    tmp_check = args.outpdf + ".lockcheck"
    try:
      os.replace(args.outpdf, tmp_check)
      os.replace(tmp_check, args.outpdf)
    except PermissionError:
      print(
          f"[ERROR] Output PDF file '{args.outpdf}' is currently locked or open in another program. "
          "Close it and try again.",
          file=sys.stderr,
          flush=True,
      )
      sys.exit(1)

  if not args.outosm.lower().endswith((".osm", ".pbf")):
    print(
        f"[WARNING] Invalid -outosm extension ('{args.outosm}'): appending '.osm' -> '{args.outosm}.osm'",
        flush=True,
    )
    args.outosm += ".osm"

  if args.inosm:
    if not os.path.isfile(args.inosm):
      print(
          f"[ERROR] Source OSM file (-inosm) not found: '{os.path.abspath(args.inosm)}'",
          file=sys.stderr,
          flush=True,
      )
      sys.exit(1)
  elif not os.path.isfile(args.outosm):
    print(
        f"[ERROR] Clipped OSM file (-outosm) not found: '{os.path.abspath(args.outosm)}'. "
        "Specify -inosm to generate it.",
        file=sys.stderr,
        flush=True,
    )
    sys.exit(1)



  main_tracks = []
  used_main_colors = set()
  utm_epsg = None
  utm_label = ""
  gxmin = gymin = float("inf")
  gxmax = gymax = float("-inf")

  for idx_t, path_main in enumerate(args.track, start=1):
    if not os.path.isfile(path_main):
      print(
          f"[ERROR] GPX track file not found: '{os.path.abspath(path_main)}'",
          file=sys.stderr,
          flush=True,
      )
      sys.exit(1)

    print(f"Loading GPX track: {path_main}", flush=True)
    try:
      gdf_m, ep, lbl, t_name, g_col = load_gpx_track(
          path_main,
          args.utm,
          target_epsg=utm_epsg,
          fallback_name=f"Track {idx_t}",
          warn_missing_name=args.trackcolor_on,
      )
    except ValueError as exc:
      print(f"[ERROR] {exc} Main track skipped.", file=sys.stderr, flush=True)
      continue

    c_name, c_hex = _assign_track_color(
        path_main, g_col, used_main_colors, args.trackcolor_on, kind="main"
    )
    if c_hex is None:
      continue

    if utm_epsg is None:
      utm_epsg, utm_label = ep, lbl

    main_tracks.append({
        "path": path_main,
        "gdf": gdf_m,
        "name": t_name,
        "color_name": c_name,
        "hex": c_hex,
    })
    mxmin, mymin, mxmax, mymax = gdf_m.total_bounds
    gxmin = min(gxmin, mxmin)
    gymin = min(gymin, mymin)
    gxmax = max(gxmax, mxmax)
    gymax = max(gymax, mymax)

  if not main_tracks:
    print(
        "[ERROR] No valid main GPX track remaining (must have at least 2 points and a valid unique color).",
        file=sys.stderr,
        flush=True,
    )
    sys.exit(1)

  var_tracks = []
  used_var_colors = set()
  for idx_v, path_var in enumerate(args.trackvar, start=1):
    if not os.path.isfile(path_var):
      print(
          f"[ERROR] GPX variant file not found: '{os.path.abspath(path_var)}'",
          file=sys.stderr,
          flush=True,
      )
      sys.exit(1)
    print(f"Loading GPX variant: {path_var}", flush=True)
    try:
      gdf_v, _, _, v_name, vg_col = load_gpx_track(
          path_var,
          args.utm,
          target_epsg=utm_epsg,
          fallback_name=f"Track Var {idx_v}",
          warn_missing_name=args.trackcolor_on,
      )
    except ValueError as exc:
      print(f"[WARNING] {exc} Variant skipped.", flush=True)
      continue

    vc_name, vc_hex = _assign_track_color(
        path_var, vg_col, used_var_colors, args.trackcolor_on, kind="variant"
    )
    if vc_hex is None:
      continue

    var_tracks.append({
        "path": path_var,
        "gdf": gdf_v,
        "name": v_name,
        "color_name": vc_name,
        "hex": vc_hex,
    })
    vxmin, vymin, vxmax, vymax = gdf_v.total_bounds
    gxmin = min(gxmin, vxmin)
    gymin = min(gymin, vymin)
    gxmax = max(gxmax, vxmax)
    gymax = max(gymax, vymax)

  xmin = math.floor((gxmin - args.pad) / 1000.0) * 1000.0
  ymin = math.floor((gymin - args.pad) / 1000.0) * 1000.0
  xmax = math.ceil((gxmax + args.pad) / 1000.0) * 1000.0
  ymax = math.ceil((gymax + args.pad) / 1000.0) * 1000.0

  custom_styles = load_custom_styles(args.custom)
  final_credits = _resolve_final_credits(args, strings, active_lang, utm_label)
  credit_lines = [ln for ln in final_credits.splitlines() if ln.strip()]
  has_meta = bool(args.author or args.date)

  extra_track_items = 0
  if args.trackcolor_on:
    extra_track_items = max(0, (len(main_tracks) + len(var_tracks)) - 2)
  if args.flag_mode == "no":
    extra_track_items -= 1

  min_legend_h_mm = estimate_min_legend_height_mm(
      scale=args.scale,
      custom_styles=custom_styles,
      has_meta=has_meta,
      credit_line_count=len(credit_lines),
      extra_track_items=extra_track_items,
  )
  map_w_mm = ((xmax - xmin) * 1000.0) / args.scale
  map_h_mm = ((ymax - ymin) * 1000.0) / args.scale

  if map_h_mm < min_legend_h_mm:
    min_span_m = (min_legend_h_mm * args.scale) / 1000.0
    target_km = math.ceil(min_span_m / 1000.0)
    curr_km = int(round((ymax - ymin) / 1000.0))
    add_km = max(1, target_km - curr_km)
    add_south_km = add_km // 2
    add_north_km = add_km - add_south_km
    new_ymin = ymin - add_south_km * 1000.0
    new_ymax = ymax + add_north_km * 1000.0
    new_map_h_mm = ((new_ymax - new_ymin) * 1000.0) / args.scale

    print(
        f"[WARNING] Map height ({map_h_mm:.1f} mm) is smaller than the minimum 2-column "
        f"legend height ({min_legend_h_mm:.1f} mm).",
        flush=True,
    )
    ans_fit = (
        input(
            f"Automatically expand vertical map bounds from {curr_km} km to {curr_km + add_km} km "
            f"({new_map_h_mm:.1f} mm) to fit the legend cleanly? [y" + chr(47) + "N]: "
        )
        .strip()
        .lower()
    )
    if ans_fit in ("y", "yes", "s", "si", "sì"):
      ymin = new_ymin
      ymax = new_ymax
      map_h_mm = new_map_h_mm
      print(
          f"Adjusted vertical bounds to Y={int(ymin)} .. {int(ymax)} ({map_h_mm:.1f} mm).",
          flush=True,
      )

  print(
      f"Bounding box {utm_label} ({utm_epsg}): X={int(xmin)} .. {int(xmax)}, Y={int(ymin)} .. {int(ymax)}",
      flush=True,
  )

  layout = compute_legend_layout(map_h_mm, min_2col_h_mm=min_legend_h_mm)
  margin_mm = 12.0
  gap_mm = 7.5
  legend_w_mm = layout["w_mm"]
  legend_h_mm = layout["h_mm"]

  body_h_mm = max(map_h_mm, legend_h_mm)
  tot_w_mm = margin_mm + map_w_mm + gap_mm + legend_w_mm + margin_mm
  tot_h_mm = margin_mm + body_h_mm + margin_mm

  MAX_PDF_MM = 5080.0
  if tot_w_mm > MAX_PDF_MM or tot_h_mm > MAX_PDF_MM:
    avail_w = max(50.0, MAX_PDF_MM - (2.0 * margin_mm + gap_mm + legend_w_mm))
    avail_h = max(50.0, MAX_PDF_MM - (2.0 * margin_mm))
    min_scale = math.ceil(
        max(((xmax - xmin) * 1000.0) / avail_w, ((ymax - ymin) * 1000.0) / avail_h)
    )
    print(
        f"[ERROR] Resulting PDF page size ({tot_w_mm:.0f} x {tot_h_mm:.0f} mm) exceeds "
        f"the maximum allowed PDF limit ({int(MAX_PDF_MM)} x {int(MAX_PDF_MM)} mm " + chr(47) + " 200 in).\n"
        f"        Increase -scale (minimum ~1:{min_scale}) or split the GPX track into smaller stages.",
        file=sys.stderr,
        flush=True,
    )
    sys.exit(1)

  if args.inosm:
    do_clip = True
    if os.path.exists(args.outosm) and not args.force:
      ans = (
          input(
              f"File '{args.outosm}' already exists. Overwrite it with pyosmium? [y" + chr(47) + "N]: "
          )
          .strip()
          .lower()
      )
      if ans not in ("y", "yes", "s", "si", "sì"):
        do_clip = False
        print(f"Using existing file: {args.outosm}", flush=True)

    if do_clip:
      try:
        lock_path = _acquire_osm_lock(args.outosm)
      except RuntimeError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr, flush=True)
        sys.exit(1)

      if getattr(args, "fast2bound", False) and clip_with_pyosmium_fast2bound is not None:
        clip_fn = lambda fi, fo, x0, y0, x1, y1, ep: clip_with_pyosmium_fast2bound(
            fi, fo, x0, y0, x1, y1, ep, preclip_fn=clip_with_pyosmium_fast
        )
      elif args.superfast:
        clip_fn = clip_with_pyosmium_superfast
      elif args.fast:
        clip_fn = clip_with_pyosmium_fast
      else:
        clip_fn = clip_with_pyosmium

      try:
        clip_fn(
            args.inosm,
            args.outosm,
            xmin,
            ymin,
            xmax,
            ymax,
            utm_epsg,
        )
      finally:
        if os.path.exists(lock_path):
          try:
            os.remove(lock_path)
          except OSError:
            pass
  if args.outosmonly:
    if not args.inosm:
      print(
          "[ERROR] -outosmonly requires -inosm to be specified (on CLI or in INI).",
          file=sys.stderr,
          flush=True,
      )
      sys.exit(1)
    dt_tot = time.perf_counter() - t_start
    print(
        f"Clipped OSM saved to '{args.outosm}' in {dt_tot:.2f}s (exiting as requested by -outosmonly).",
        flush=True,
    )
    return

  if not os.path.exists(args.outosm):
    raise FileNotFoundError(
        f"Clipped OSM file not found: {args.outosm}. Specify -inosm to generate it."
    )

  bbox_poly = box(xmin, ymin, xmax, ymax)

  print(f"Loading OSM data: {args.outosm}", flush=True)

  points, lines, polygons = load_osm_data(
      args.outosm,
      bbox_poly,
      names_path=args.exclude,
      filters_path=args.filters,
      map_scale=args.scale,
      utm_epsg=utm_epsg,
      debug=args.debug,
  )

  print(
      f"  OSM features in bounding box: {len(points)} points, {len(lines)} lines, {len(polygons)} polygons",
      flush=True,
  )

  if points.empty and lines.empty and polygons.empty:
    print(
        f"[ERROR] No OSM features found in '{args.outosm}' within the map bounding box.\n"
        "        Check that your OSM file covers the geographic area of the GPX track (or re-run with -inosm and -force).",
        file=sys.stderr,
        flush=True,
    )
    sys.exit(1)
  fig = plt.figure(figsize=(tot_w_mm / 25.4, tot_h_mm / 25.4))
  fig.canvas.draw_idle = lambda *args, **kwargs: None
  fig.canvas.draw = lambda *args, **kwargs: None
  ax_m = fig.add_axes((
      margin_mm / tot_w_mm,
      (margin_mm + body_h_mm - map_h_mm) / tot_h_mm,
      map_w_mm / tot_w_mm,
      map_h_mm / tot_h_mm,
  ))
  ax_l = fig.add_axes((
      (margin_mm + map_w_mm + gap_mm) / tot_w_mm,
      (margin_mm + body_h_mm - legend_h_mm) / tot_h_mm,
      legend_w_mm / tot_w_mm,
      legend_h_mm / tot_h_mm,
  ))
  ax_l.set_axis_off()
  ax_m.set_xlim(xmin, xmax)
  ax_m.set_ylim(ymin, ymax)
  ax_m.set_aspect("equal")

  fmt_int = FuncFormatter(lambda val, pos: f"{int(round(val))}")
  ax_m.xaxis.set_major_formatter(fmt_int)
  ax_m.yaxis.set_major_formatter(fmt_int)
  ax_m.tick_params(axis="x", labelsize=6.0, pad=2)
  ax_m.tick_params(axis="y", labelsize=6.0, pad=2)
  ax_m.set_xlabel(strings["east_label"], fontsize=6.5, labelpad=3)
  ax_m.set_ylabel(strings["north_label"], fontsize=6.5, labelpad=3)
  yticks_lbl = ax_m.get_yticklabels()
  for idx, lbl in enumerate(yticks_lbl):
    lbl.set_rotation(90)
    if idx == 0:
      lbl.set_verticalalignment("bottom")
    elif idx == len(yticks_lbl) - 1:
      lbl.set_verticalalignment("top")
    else:
      lbl.set_verticalalignment("center")

  ax_m.text(
      0.0,
      1.008,
      utm_label,
      transform=ax_m.transAxes,
      fontsize=6.2,
      fontweight="bold",
      color="#222222",
      ha="left",
      va="bottom",
  )

  xticks = list(range(int(xmin), int(xmax) + 1000, 1000))
  yticks = list(range(int(ymin), int(ymax) + 1000, 1000))
  ax_m.set_xticks(xticks)
  ax_m.set_yticks(yticks)
  if args.show_grid:
    ax_m.vlines(
        xticks, ymin, ymax, color="#1d63b8", linestyle="-", linewidth=0.45, alpha=0.72, zorder=98
    )
    ax_m.hlines(
        yticks, xmin, xmax, color="#1d63b8", linestyle="-", linewidth=0.45, alpha=0.72, zorder=98
    )

  gdf_contours = None
  if args.dtm:
    if os.path.exists(args.dtm) or any(ch in args.dtm for ch in ("*", "?")):
      print(
          f"Generating contour lines from DTM ({int(args.dtmsec)} m / {int(args.dtmmain)} m): {args.dtm}",
          flush=True,
      )
      gdf_contours = generate_contours_from_dtm(
          args.dtm,
          bbox_poly,
          step_m=args.dtmsec,
          major_step_m=args.dtmmain,
          utm_epsg=utm_epsg,
      )
    else:
      print(
          f"[WARNING] DTM path not found: '{args.dtm}'. Skipping contour line generation.",
          flush=True,
      )
  elif args.contours and os.path.exists(args.contours):
    print(f"Loading contour lines: {args.contours}", flush=True)
    _, gdf_contours, _ = load_osm_data(
        args.contours, bbox_poly, utm_epsg=utm_epsg
    )

  print("Rendering TOPO cartographic layers...", flush=True)
  draw_topo_polygons(
      ax_m, polygons, xmin, ymin, xmax, ymax, args.scale, custom_styles=custom_styles
  )
  draw_lines_and_contours(
      ax_m,
      lines,
      gdf_contours,
      bbox_poly,
      scale=args.scale,
      major_step_m=args.dtmmain,
      symscale=args.symscale_val,
      custom_styles=custom_styles,
  )

  for trk_v in var_tracks:
    trk_v["gdf"].plot(
        ax=ax_m,
        color=trk_v["hex"],
        linewidth=2.1,
        linestyle=(0, (0.45, 1.45)),
        alpha=0.92,
        zorder=99.2,
        capstyle="round",
        joinstyle="round",
    )

  for idx_m, trk_m in enumerate(main_tracks):
    trk_m["gdf"].plot(
        ax=ax_m,
        color=trk_m["hex"],
        linewidth=2.3,
        alpha=0.92,
        zorder=100.5 if idx_m == 0 else 100.0,
        capstyle="round",
        joinstyle="round",
    )

  flag_pts = []
  if args.flag_mode != "no":
    tracks_to_flag = main_tracks if args.flag_mode == "all" else main_tracks[:1]
    u = (1.1 * args.symscale_val * args.scale) / 1000.0
    use_track_flag_col = (
        args.trackcolor_on
        and args.flag_mode == "all"
        and len(main_tracks) > 1
    )
    for idx_f, trk_f in enumerate(tracks_to_flag):
      geom0 = next(iter(trk_f["gdf"].geometry))
      track_coords = list(geom0.coords)
      if not track_coords:
        continue
      sx, sy = next(iter(track_coords))
      flag_pts.append((sx, sy))
      f_col = trk_f["hex"] if use_track_flag_col else "#ffffff"
      z_base = 107.5 if idx_f == 0 else 106.0
      ax_m.plot(
          (sx, sx),
          (sy, sy + 4.2 * u),
          color="#ffffff",
          linewidth=2.0 * args.symscale_val,
          zorder=z_base - 0.1,
      )
      ax_m.plot(
          (sx, sx),
          (sy, sy + 4.2 * u),
          color="#000000",
          linewidth=1.1 * args.symscale_val,
          zorder=z_base,
      )
      for col_i in range(3):
        for row_i in range(2):
          sq_col = "#000000" if (col_i + row_i) % 2 == 1 else f_col
          rect = Rectangle(
              (sx + col_i * u, sy + (2.2 + row_i) * u),
              u,
              u,
              facecolor=sq_col,
              edgecolor="#000000",
              linewidth=0.35 * args.symscale_val,
              zorder=z_base + 0.5,
          )
          ax_m.add_patch(rect)


  draw_points_and_labels(
      ax_m,
      points,
      lines,
      polygons,
      args.scale,
      map_bbox=bbox_poly,
      overrides_path=args.labels,
      symscale=args.symscale_val,
      flag_pts=flag_pts,
      custom_styles=custom_styles,
  )

  first_main_path = next(iter(main_tracks))["path"]
  base_name = next(iter(os.path.splitext(os.path.basename(first_main_path))))
  title = args.title or base_name.replace("_", " ").upper()

  draw_legend(
      ax_l,
      title,
      args.scale,
      layout,
      strings=strings,
      author=args.author,
      date_str=args.date,
      credits_text=final_credits,
      utm_label=utm_label,
      version=VERSION,
      dtmmain=int(round(args.dtmmain)),
      dtmsec=int(round(args.dtmsec)),
      custom_styles=custom_styles,
      track_color=args.trackcolor_on,
      flag_mode=args.flag_mode,
      main_tracks=main_tracks,
      var_tracks=var_tracks,
  )

  pdf_metadata = {
      "Title": title,
      "Author": args.author,
      "Creator": f"osm2topopdf v{VERSION}",
      "Subject": strings["pdf_subject"].format(
          scale=args.scale, utm=utm_label
      ),
  }

#  print(f"Saving PDF: {args.outpdf}", flush=True)
#  fig.savefig(args.outpdf, format="pdf", metadata=pdf_metadata)
#  plt.close(fig)
#  replaced with:

  print(f"Saving PDF: {args.outpdf}", flush=True)
  import io
  pdf_buf = io.BytesIO()
  fig.savefig(pdf_buf, format="pdf", metadata=pdf_metadata)
  plt.close(fig)
  pdf_bytes = pdf_buf.getvalue()
  pdf_buf.close()

  tmp_build_pdf = args.outpdf + ".build.pdf"
  for attempt in range(5):
    try:
      with open(tmp_build_pdf, "wb") as f_out:
        f_out.write(pdf_bytes)
      os.replace(tmp_build_pdf, args.outpdf)
      break
    except PermissionError:
      if attempt < 4:
        time.sleep(0.4)
      else:
        if os.path.exists(tmp_build_pdf):
          try:
            os.remove(tmp_build_pdf)
          except OSError:
            pass
        print(
            f"[ERROR] Output PDF file '{args.outpdf}' is currently locked or open in another program. "
            "Close it (or disable Windows Explorer preview pane) and try again.",
            file=sys.stderr,
            flush=True,
        )
        sys.exit(1)



  georeference_pdf(
      args.outpdf,
      xmin,
      ymin,
      xmax,
      ymax,
      utm_epsg,
      margin_mm,
      map_w_mm,
      map_h_mm,
      body_h_mm,
      tot_w_mm,
      tot_h_mm,
  )

  dt_tot = time.perf_counter() - t_start
  minutes, seconds = divmod(dt_tot, 60.0)
  print(
      f"Map osm2topopdf v{VERSION} generated successfully in "
      f"{int(minutes)}m {seconds:05.2f}s ({dt_tot:.2f}s)!",
      flush=True,
  )


def clip_with_pyosmium_superfast(
    file_in, file_out, xmin, ymin, xmax, ymax, utm_epsg
):
  try:
    import osmium
  except ImportError as exc:
    raise ImportError(
        "Library 'osmium' (pyosmium) is not installed. Install it with: pip install osmium"
    ) from exc

  safety_pad = 250.0
  box_utm = gpd.GeoDataFrame(
      geometry=[
          box(
              xmin - safety_pad,
              ymin - safety_pad,
              xmax + safety_pad,
              ymax + safety_pad,
          )
      ],
      crs=utm_epsg,
  )
  lon_min, lat_min, lon_max, lat_max = box_utm.to_crs("EPSG:4326").total_bounds
  lon_min = float(lon_min)
  lon_max = float(lon_max)
  lat_min = float(lat_min)
  lat_max = float(lat_max)

  total_size = max(1, os.path.getsize(file_in))
  bytes_per_obj = 9.0 if file_in.lower().endswith(".pbf") else 110.0
  est_objects = max(1.0, total_size / bytes_per_obj)

  base_out, ext_out = os.path.splitext(file_out)
  tmp_out = f"{base_out}_temp_{os.getpid()}{ext_out}"
  if os.path.exists(tmp_out):
    os.remove(tmp_out)

  print(
      f"Starting pyosmium -superfast clip (BackReferenceWriter C++) on '{file_in}' -> '{file_out}'...",
      flush=True,
  )

  _print_progress_bar("Single pass (BackReferenceWriter)", 0.0)
  nodes_in_box = set()
  ways_in_box = set()
  rels_written = 0
  count = 0
  last_print = time.monotonic()

  try:
    with osmium.BackReferenceWriter(
        tmp_out, ref_src=file_in, overwrite=True
    ) as writer:
      for obj in osmium.FileProcessor(file_in):
        count += 1
        if (count & 131071) == 0:
          now = time.monotonic()
          if now - last_print >= 30.0:
            last_print = now
            ratio = count / est_objects
            frac = min(0.99, ratio / (1.0 + 0.12 * ratio))
            _print_progress_bar("Single pass (BackReferenceWriter)", frac)

        if obj.is_node():
          loc = obj.location
          if loc.valid():
            if lon_min <= loc.lon <= lon_max and lat_min <= loc.lat <= lat_max:
              nodes_in_box.add(obj.id)
              writer.add(obj)
        elif obj.is_way():
          if any(nd.ref in nodes_in_box for nd in obj.nodes):
            ways_in_box.add(obj.id)
            writer.add(obj)
        elif obj.is_relation():
          if any(
              (m.type == "w" and m.ref in ways_in_box)
              or (m.type == "n" and m.ref in nodes_in_box)
              for m in obj.members
          ):
            rels_written += 1
            writer.add(obj)

    if not nodes_in_box and not ways_in_box and rels_written == 0:
      if os.path.exists(tmp_out):
        os.remove(tmp_out)
      _abort_if_empty_osm_clip(file_in, file_out, 0, 0, 0)

    os.replace(tmp_out, file_out)
    _inject_osm_bounds_xml(file_out, lon_min, lat_min, lon_max, lat_max)
  except BaseException:
    if os.path.exists(tmp_out):
      os.remove(tmp_out)
    raise

  _print_progress_bar("Single pass (BackReferenceWriter)", 1.0)
  print("", flush=True)
  print(
      f"pyosmium -superfast clip completed: {len(nodes_in_box)} nodes, "
      f"{len(ways_in_box)} ways, {rels_written} relations saved to '{file_out}'.",
      flush=True,
  )


if __name__ == "__main__":
  try:
    main()
  except SystemExit:
    raise
  except Exception:
    import traceback
    traceback.print_exc()
  finally:
    _wait_if_double_clicked()
