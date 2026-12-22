import sys
import math
import os
import re
import xml.etree.ElementTree as ET
from matplotlib.colors import is_color_like
from matplotlib.font_manager import FontProperties, findfont
from matplotlib.ft2font import FT2Font
from matplotlib.lines import Line2D
from matplotlib.markers import MarkerStyle
from matplotlib.patches import Patch, PathPatch, Rectangle
from matplotlib.path import Path
import matplotlib.patheffects as PathEffects
from matplotlib.text import Text as MplText
from matplotlib.textpath import TextPath
from matplotlib.transforms import Affine2D
import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.affinity import rotate
from shapely.geometry import LineString, Point, box as shp_box
from shapely.prepared import prep
from topo_labels_config import TOPO_FONT_STYLES
from topo_symbols import TOPO_MARKERS

MAX_CUSTOM_NODES = 100
MAX_CUSTOM_LINES = 50
MAX_CUSTOM_AREAS = 25

MAX_SVG_BYTES = 65536
MAX_SVG_PATHS = 25
MAX_SVG_VERTS = 1500

_DEJAVU_CMAP = None

_DASH_ALIASES = {
    "solid": "-",
    "-": "-",
    "dashed": (0, (3.2, 2.2)),
    "--": (0, (3.2, 2.2)),
    "dotted": (0, (1.0, 2.0)),
    ":": (0, (1.0, 2.0)),
    "dashdot": (0, (4.0, 2.0, 1.0, 2.0)),
    "-.": (0, (4.0, 2.0, 1.0, 2.0)),
}


def _is_glyph_supported(ch):
  global _DEJAVU_CMAP
  if not ch or len(ch) != 1:
    return False
  cp = ord(ch)
  if cp > 0xFFFF:
    return False
  if _DEJAVU_CMAP is None:
    try:
      ft = FT2Font(findfont(FontProperties(family="DejaVu Sans")))
      _DEJAVU_CMAP = set(ft.get_charmap().keys())
    except Exception:
      _DEJAVU_CMAP = set(range(32, 0xFFFF + 1))
  return cp in _DEJAVU_CMAP


def _parse_linestyle(raw_val):
  s = str(raw_val or "solid").strip().lower()
  if not s or s == "none":
    return "-"
  if s in _DASH_ALIASES:
    return _DASH_ALIASES.get(s, "-")
  parts = [p.strip() for p in s.split(",") if p.strip()]
  if len(parts) >= 2:
    try:
      return (0, tuple(float(p) for p in parts))
    except ValueError:
      pass
  return "-"


def _parse_numeric_cond(cond_str, prefix):
  rest = cond_str[len(prefix) :].strip()
  if rest.startswith("<="):
    return "<=", float(rest[2:].strip())
  if rest.startswith(">="):
    return ">=", float(rest[2:].strip())
  if rest.startswith("<"):
    return "<", float(rest[1:].strip())
  if rest.startswith(">"):
    return ">", float(rest[1:].strip())
  raise ValueError("missing < or > operator")


def _check_numeric_cond(val, op, threshold):
  if op == "<":
    return val < threshold
  if op == "<=":
    return val <= threshold
  if op == ">":
    return val > threshold
  if op == ">=":
    return val >= threshold
  return False


def _parse_match_expr(expr):
  parts = [p.strip() for p in expr.split(";") if p.strip()]
  tag_conds = []
  area_conds = []
  scale_conds = []

  for part in parts:
    p_low = part.lower()
    if p_low == "area" or p_low.startswith(("area<", "area>", "area=", "area ")):
      op, val = _parse_numeric_cond(p_low, "area")
      area_conds.append((op, val))
    elif p_low == "scale" or p_low.startswith(
        ("scale<", "scale>", "scale=", "scale ")
    ):
      op, val = _parse_numeric_cond(p_low, "scale")
      scale_conds.append((op, val))
    elif "=" in part:
      k, v_str = part.split("=", 1)
      k = k.strip().lower()
      vals = {v.strip().lower() for v in v_str.split(",") if v.strip()}
      if not k or not vals:
        raise ValueError(f"missing key or value in '{part}'")
      tag_conds.append((k, vals))
    else:
      raise ValueError(f"unrecognized match condition '{part}'")

  if not tag_conds:
    raise ValueError("match rule must specify at least one key=value tag")

  return {"tags": tag_conds, "area": area_conds, "scale": scale_conds}
def _arc_to_cubic(x1, y1, rx, ry, phi_deg, fa, fs, x2, y2):
  if rx == 0 or ry == 0 or (x1 == x2 and y1 == y2):
    return [(x2, y2)]
  rx, ry = abs(rx), abs(ry)
  phi = math.radians(phi_deg % 360.0)
  c_phi, s_phi = math.cos(phi), math.sin(phi)
  dx, dy = (x1 - x2) * 0.5, (y1 - y2) * 0.5
  x1p = c_phi * dx + s_phi * dy
  y1p = -s_phi * dx + c_phi * dy
  lam = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry)
  if lam > 1.0:
    s_lam = math.sqrt(lam)
    rx *= s_lam
    ry *= s_lam
  sign = -1.0 if int(fa) == int(fs) else 1.0
  num = max(0.0, rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p)
  den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
  coef = sign * math.sqrt(num / den) if den > 0 else 0.0
  cxp = coef * (rx * y1p / ry)
  cyp = coef * -(ry * x1p / rx)
  cx = c_phi * cxp - s_phi * cyp + (x1 + x2) * 0.5
  cy = s_phi * cxp + c_phi * cyp + (y1 + y2) * 0.5

  def _ang(ux, uy, vx, vy):
    dot = ux * vx + uy * vy
    n = math.hypot(ux, uy) * math.hypot(vx, vy)
    val = max(-1.0, min(1.0, dot / n)) if n > 0 else 1.0
    a = math.acos(val)
    return -a if (ux * vy - uy * vx) < 0 else a

  t1 = _ang(1.0, 0.0, (x1p - cxp) / rx, (y1p - cyp) / ry)
  dt = _ang((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
  if int(fs) == 0 and dt > 0:
    dt -= 2.0 * math.pi
  elif int(fs) == 1 and dt < 0:
    dt += 2.0 * math.pi

  n_segs = max(1, int(math.ceil(abs(dt) / (math.pi * 0.5))))
  d_theta = dt / n_segs
  alpha = math.sin(d_theta) * (math.sqrt(4.0 + 3.0 * math.tan(d_theta * 0.5) ** 2) - 1.0) / 3.0
  pts = []
  th = t1
  for _ in range(n_segs):
    th2 = th + d_theta
    ct1, st1 = math.cos(th), math.sin(th)
    ct2, st2 = math.cos(th2), math.sin(th2)
    ep1x, ep1y = rx * ct1, ry * st1
    ep2x, ep2y = rx * ct2, ry * st2
    dp1x, dp1y = -rx * st1, ry * ct1
    dp2x, dp2y = -rx * st2, ry * ct2
    c1x, c1y = ep1x + alpha * dp1x, ep1y + alpha * dp1y
    c2x, c2y = ep2x - alpha * dp2x, ep2y - alpha * dp2y
    for px, py in ((c1x, c1y), (c2x, c2y), (ep2x, ep2y)):
      pts.append((c_phi * px - s_phi * py + cx, s_phi * px + c_phi * py + cy))
    th = th2
  return pts


def _load_svg_marker(svg_ref, custom_path=None, line_num=None):
  loc = f"{custom_path} (line {line_num}): " if custom_path and line_num else ""
  search_paths = [svg_ref]
  if custom_path:
    search_paths.append(os.path.join(os.path.dirname(os.path.abspath(custom_path)), svg_ref))
  if getattr(sys, "frozen", False):
    search_paths.append(os.path.join(os.path.dirname(os.path.abspath(sys.executable)), svg_ref))
  search_paths.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), svg_ref))

  svg_file = next((p for p in search_paths if os.path.isfile(p)), None)
  if not svg_file:
    print(f"[WARNING] {loc}SVG file '{svg_ref}' not found; icon discarded.", flush=True)
    return None

  if os.path.getsize(svg_file) > MAX_SVG_BYTES:
    print(
        f"[WARNING] {loc}SVG file '{svg_ref}' exceeds {MAX_SVG_BYTES // 1024} KB icon limit; icon discarded.",
        flush=True,
    )
    return None

  with open(svg_file, "r", encoding="utf-8", errors="ignore") as f:
    raw_txt = f.read().strip()
  if not raw_txt:
    return None

  d_strings = []
  try:
    root = ET.fromstring(raw_txt)
    d_strings = [
        el.attrib.get("d", "")
        for el in root.iter()
        if el.tag.endswith("path") and el.attrib.get("d")
    ]
  except ET.ParseError:
    d_strings = re.findall(r'\bd\s*=\s*["\']([^"\']+)["\']', raw_txt)
    if not d_strings and re.match(r"^[Mm]\s*[-+0-9.]", raw_txt):
      d_strings = [raw_txt]

  if not d_strings:
    print(f"[WARNING] {loc}SVG file '{svg_ref}' contains no valid <path>; icon discarded.", flush=True)
    return None

  if len(d_strings) > MAX_SVG_PATHS:
    print(
        f"[WARNING] {loc}SVG file '{svg_ref}' has {len(d_strings)} paths (max {MAX_SVG_PATHS}); icon discarded.",
        flush=True,
    )
    return None

  token_re = re.compile(r"([MmLlHhVvCcSsQqTtAaZz])|([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)")
  verts = []
  codes = []

  try:
    for d_str in d_strings:
      tokens = [m.group(1) or float(m.group(2)) for m in token_re.finditer(d_str)]
      idx = 0
      cmd = None
      cx = cy = sx = sy = 0.0
      prev_ctrl = None
      while idx < len(tokens):
        if len(verts) > MAX_SVG_VERTS:
          print(
              f"[WARNING] {loc}SVG file '{svg_ref}' exceeds {MAX_SVG_VERTS} vertices limit; icon discarded.",
              flush=True,
          )
          return None
        if isinstance(tokens[idx], str):
          cmd = tokens[idx]
          idx += 1
        if cmd in ("Z", "z"):
          verts.append((sx, sy))
          codes.append(Path.CLOSEPOLY)
          cx, cy = sx, sy
          prev_ctrl = None
          continue
        rel = cmd.islower()
        c_up = cmd.upper()
        if c_up == "M":
          x, y = tokens[idx], tokens[idx + 1]
          idx += 2
          if rel:
            x += cx
            y += cy
          verts.append((x, y))
          codes.append(Path.MOVETO)
          cx = sx = x
          cy = sy = y
          cmd = "l" if rel else "L"
          prev_ctrl = None
        elif c_up == "L":
          x, y = tokens[idx], tokens[idx + 1]
          idx += 2
          if rel:
            x += cx
            y += cy
          verts.append((x, y))
          codes.append(Path.LINETO)
          cx, cy = x, y
          prev_ctrl = None
        elif c_up == "H":
          x = tokens[idx] + (cx if rel else 0.0)
          idx += 1
          verts.append((x, cy))
          codes.append(Path.LINETO)
          cx = x
          prev_ctrl = None
        elif c_up == "V":
          y = tokens[idx] + (cy if rel else 0.0)
          idx += 1
          verts.append((cx, y))
          codes.append(Path.LINETO)
          cy = y
          prev_ctrl = None
        elif c_up == "C":
          x1, y1, x2, y2, x, y = tokens[idx : idx + 6]
          idx += 6
          if rel:
            x1 += cx
            y1 += cy
            x2 += cx
            y2 += cy
            x += cx
            y += cy
          verts.extend([(x1, y1), (x2, y2), (x, y)])
          codes.extend([Path.CURVE4, Path.CURVE4, Path.CURVE4])
          cx, cy = x, y
          prev_ctrl = (x2, y2)
        elif c_up == "S":
          x2, y2, x, y = tokens[idx : idx + 4]
          idx += 4
          if rel:
            x2 += cx
            y2 += cy
            x += cx
            y += cy
          if prev_ctrl is not None:
            px_c, py_c = prev_ctrl
            x1, y1 = 2 * cx - px_c, 2 * cy - py_c
          else:
            x1, y1 = cx, cy
          verts.extend([(x1, y1), (x2, y2), (x, y)])
          codes.extend([Path.CURVE4, Path.CURVE4, Path.CURVE4])
          cx, cy = x, y
          prev_ctrl = (x2, y2)
        elif c_up == "Q":
          x1, y1, x, y = tokens[idx : idx + 4]
          idx += 4
          if rel:
            x1 += cx
            y1 += cy
            x += cx
            y += cy
          verts.extend([(x1, y1), (x, y)])
          codes.extend([Path.CURVE3, Path.CURVE3])
          cx, cy = x, y
          prev_ctrl = (x1, y1)
        elif c_up == "T":
          x, y = tokens[idx], tokens[idx + 1]
          idx += 2
          if rel:
            x += cx
            y += cy
          if prev_ctrl is not None:
            px_c, py_c = prev_ctrl
            x1, y1 = 2 * cx - px_c, 2 * cy - py_c
          else:
            x1, y1 = cx, cy
          verts.extend([(x1, y1), (x, y)])
          codes.extend([Path.CURVE3, Path.CURVE3])
          cx, cy = x, y
          prev_ctrl = (x1, y1)
        elif c_up == "A":
          rx, ry, rot, fa, fs, x, y = tokens[idx : idx + 7]
          idx += 7
          if rel:
            x += cx
            y += cy
          seg_pts = _arc_to_cubic(cx, cy, rx, ry, rot, fa, fs, x, y)
          if len(seg_pts) == 1:
            verts.extend(seg_pts)
            codes.append(Path.LINETO)
          else:
            verts.extend(seg_pts)
            codes.extend([Path.CURVE4] * len(seg_pts))
          cx, cy = x, y
          prev_ctrl = None
  except Exception as exc:
    print(f"[WARNING] {loc}invalid SVG path data in '{svg_ref}' ({exc}); icon discarded.", flush=True)
    return None

  if not verts:
    return None

  arr = np.asarray(verts, dtype=float)
  arr[:, 1] *= -1.0
  min_xy = arr.min(axis=0)
  max_xy = arr.max(axis=0)
  span = float(np.max(max_xy - min_xy))
  if span > 0:
    arr = (arr - 0.5 * (min_xy + max_xy)) / span
  return Path(arr, codes)


def _resolve_marker(marker_raw, custom_path=None, line_num=None):
  m = str(marker_raw or "o").strip()
  if not m or m.lower() == "none":
    return None

  if m.lower().startswith("svg:") or m.lower().endswith(".svg"):
    svg_file_ref = m[4:].strip() if m.lower().startswith("svg:") else m
    return _load_svg_marker(svg_file_ref, custom_path=custom_path, line_num=line_num)

  raw_ch = m.strip("$") if (len(m) >= 3 and m.startswith("$") and m.endswith("$")) else m
  if len(raw_ch) == 1 and ord(raw_ch) > 127:
    if not _is_glyph_supported(raw_ch):
      loc = f"{custom_path} (line {line_num}): " if custom_path and line_num else ""
      print(
          f"[WARNING] {loc}Invalid char '{raw_ch}' (U+{ord(raw_ch):04X}) not in font; icon discarded.",
          flush=True,
      )
      return None
    return MarkerStyle(raw_ch)

  m_low = m.lower()
  if m_low in TOPO_MARKERS:
    return TOPO_MARKERS.get(m_low)
  shape_map = {
      "circle": "o",
      "dot": "o",
      "square": "s",
      "box": "s",
      "triangle": "^",
      "triangle_up": "^",
      "triangle_down": "v",
      "diamond": "D",
      "star": "*",
      "plus": "P",
      "cross": "X",
  }
  if m_low in shape_map:
    return shape_map.get(m_low)
  return m


def _parse_area_hatch(raw_hatch, custom_path=None, line_num=None):
  h = str(raw_hatch or "").strip()
  if not h or h.lower() == "none":
    return None
  h_low = h.lower()
  if h_low.startswith("svg:") or h_low.endswith(".svg"):
    svg_file_ref = h[4:].strip() if h_low.startswith("svg:") else h
    svg_path = _load_svg_marker(svg_file_ref, custom_path=custom_path, line_num=line_num)
    return {"mode": "svg", "path": svg_path} if svg_path is not None else None
  if h_low in ("/", "slash"):
    return {"mode": "lines", "angles": (45.0,)}
  if h_low in ("\\", "backslash"):
    return {"mode": "lines", "angles": (-45.0,)}
  if h_low in ("x", "diagcross"):
    return {"mode": "lines", "angles": (45.0, -45.0)}
  if h_low.startswith("lines:"):
    _, ang_str = h_low.split(":", 1)
    angles = tuple(float(a.strip()) for a in ang_str.split(",") if a.strip())
    if angles:
      return {"mode": "lines", "angles": angles}
  if h_low.startswith("char:"):
    ch = h[5:].strip()
    if ch:
      if len(ch) == 1 and not _is_glyph_supported(ch):
        raise ValueError(f"Invalid char '{ch}' (U+{ord(ch):04X}) not in font; icon discarded")
      return {"mode": "char", "char": ch}
  if len(h) == 1:
    if not _is_glyph_supported(h):
      raise ValueError(f"Invalid char '{h}' (U+{ord(h):04X}) not in font; icon discarded")
    return {"mode": "char", "char": h}
  raise ValueError(
      f"unsupported hatch '{raw_hatch}' (use /, \\, x, lines:45, svg:file.txt, or a font character like *, °, |, ♠)"
  )








def _draw_polygon_hatch_lines(ax, subset, rule, map_scale):
  hatch_cfg = rule.get("hatch_cfg")
  if not hatch_cfg:
    return
  spacing_mm = max(0.2, rule.get("hatch_spacing", 0.9))
  step_m = (spacing_mm * float(map_scale)) / 1000.0
  if step_m <= 0:
    return

  union_geom = (
      subset.geometry.union_all()
      if hasattr(subset.geometry, "union_all")
      else subset.geometry.unary_union
  )
  if union_geom is None or union_geom.is_empty:
    return

  minx, miny, maxx, maxy = union_geom.bounds
  cx = (minx + maxx) * 0.5
  cy = (miny + maxy) * 0.5
  half_diag = math.hypot(maxx - minx, maxy - miny) * 0.55 + step_m

  clipped_geoms = []
  for ang in hatch_cfg.get("angles", ()):
    n_steps = int(math.ceil((2.0 * half_diag) / step_m)) + 1
    if n_steps > 12000:
      step_m_eff = (2.0 * half_diag) / 2500.0
      n_steps = 2500
    else:
      step_m_eff = step_m

    y0 = cy - half_diag
    raw_lines = [
        LineString(((cx - half_diag, y0 + i * step_m_eff), (cx + half_diag, y0 + i * step_m_eff)))
        for i in range(n_steps)
    ]
    if not raw_lines:
      continue
    gs_lines = gpd.GeoSeries(raw_lines)
    if abs(ang) > 1e-6:
      gs_lines = gs_lines.apply(lambda g: rotate(g, ang, origin=(cx, cy)))

    inter = gs_lines.intersection(union_geom)
    valid = inter[~inter.is_empty]
    if not valid.empty:
      clipped_geoms.extend(valid.tolist())

  if clipped_geoms:
    gpd.GeoSeries(clipped_geoms).plot(
        ax=ax,
        color=rule.get("hatch_color", "#444444"),
        linewidth=rule.get("hatch_width", 0.4),
        alpha=rule.get("hatch_alpha", rule.get("alpha", 0.85)),
        zorder=rule.get("zorder") + 0.05,
        capstyle="butt",
    )


def _draw_polygon_hatch_symbols(ax, subset, rule, map_scale):
  hatch_cfg = rule.get("hatch_cfg")
  if not hatch_cfg or hatch_cfg.get("mode") not in ("char", "svg"):
    return
  spacing_mm = max(0.2, rule.get("hatch_spacing", 1.2))
  step_m = (spacing_mm * float(map_scale)) / 1000.0
  if step_m <= 0:
    return

  union_geom = (
      subset.geometry.union_all()
      if hasattr(subset.geometry, "union_all")
      else subset.geometry.unary_union
  )
  if union_geom is None or union_geom.is_empty:
    return

  h_size = max(0.8, rule.get("hatch_size", 2.2))
  char_h_m = ((h_size * 25.4 / 72.0) * float(map_scale)) / 1000.0
  pad_m = char_h_m * 0.22

  clip_geom = union_geom.buffer(-pad_m)
  if clip_geom is None or clip_geom.is_empty:
    clip_geom = union_geom

  raw_geoms = union_geom.geoms if hasattr(union_geom, "geoms") else (union_geom,)
  polys = [g for g in raw_geoms if g.geom_type == "Polygon" and not g.is_empty]
  if not polys:
    return

  # Estimate actual points inside the polygon area (rather than the empty bounding box)
  tot_area = sum(p.area for p in polys)
  est_pts = tot_area / (step_m * step_m)
  if est_pts > 45000.0:
    step_m *= math.sqrt(est_pts / 45000.0)

  pts_x = []
  pts_y = []
  for poly in polys:
    p_minx, p_miny, p_maxx, p_maxy = poly.bounds
    if (p_maxx - p_minx) < step_m * 0.4 or (p_maxy - p_miny) < step_m * 0.4:
      continue
    prep_poly = prep(poly)
    row_start = int(math.floor(p_miny / step_m))
    row_end = int(math.ceil(p_maxy / step_m))
    col_start = int(math.floor(p_minx / step_m))
    col_end = int(math.ceil(p_maxx / step_m))
    for row_i in range(row_start, row_end + 1):
      yy = (row_i + 0.5) * step_m
      if yy < p_miny or yy > p_maxy:
        continue
      x_offset = (0.5 * step_m) if (row_i % 2 == 1) else 0.0
      for col_i in range(col_start, col_end + 1):
        xx = (col_i + 0.5) * step_m + x_offset
        if p_minx <= xx <= p_maxx and prep_poly.contains(Point(xx, yy)):
          pts_x.append(xx)
          pts_y.append(yy)

  if not pts_x:
    return

  verts, codes = [], []
  geoms = clip_geom.geoms if hasattr(clip_geom, "geoms") else (clip_geom,)
  for poly in geoms:
    if poly.geom_type != "Polygon":
      continue
    for ring in (poly.exterior, *poly.interiors):
      coords = list(ring.coords)
      if len(coords) >= 4:
        verts.extend(coords)
        codes.extend(
            [Path.MOVETO] + [Path.LINETO] * (len(coords) - 2) + [Path.CLOSEPOLY]
        )

  clip_patch = None
  if verts:
    clip_patch = PathPatch(
        Path(verts, codes),
        transform=ax.transData,
        facecolor="none",
        edgecolor="none",
    )
    ax.add_patch(clip_patch)

  if hatch_cfg.get("mode") == "svg":
    centered_marker = hatch_cfg.get("path")
  else:
    ch = hatch_cfg.get("char", "*")
    tp = TextPath((0, 0), ch, size=1.0)
    bb = tp.get_extents()
    cx_tp = 0.5 * (bb.xmin + bb.xmax)
    cy_tp = 0.5 * (bb.ymin + bb.ymax)
    verts_tp = tp.vertices.copy()
    verts_tp[:, 0] -= cx_tp
    verts_tp[:, 1] -= cy_tp
    centered_marker = Path(verts_tp, tp.codes)

  if centered_marker is None:
    return

  h_col = rule.get("hatch_color", "#444444")
  h_alpha = rule.get("hatch_alpha", rule.get("alpha", 0.85))
  z_ord = rule.get("zorder") + 0.05
  sc = ax.scatter(
      pts_x,
      pts_y,
      marker=centered_marker,
      s=h_size ** 2,
      c=h_col,
      linewidths=0,
      alpha=h_alpha,
      zorder=z_ord,
      clip_on=True,
  )
  if clip_patch is not None:
    sc.set_clip_path(clip_patch)

def _parse_float_opt(props, key, default_val, custom_path=None, line_num=None):
  raw = props.get(key, "").strip()
  if not raw:
    return default_val
  try:
    return float(raw)
  except ValueError:
    loc = f"{custom_path} (line {line_num}): " if custom_path and line_num else ""
    print(
        f"[WARNING] {loc}invalid numeric value '{raw}' for '{key}', using default ({default_val}).",
        flush=True,
    )
    return default_val


def _parse_color_opt(
    props, key, default_val, allow_none=True, custom_path=None, line_num=None
):
  raw = props.get(key, "").strip()
  if not raw:
    return default_val
  if allow_none and raw.lower() == "none":
    return "none"
  if is_color_like(raw):
    return raw
  loc = f"{custom_path} (line {line_num}): " if custom_path and line_num else ""
  print(
      f"[WARNING] {loc}invalid color '{raw}' for '{key}', using default ({default_val}).",
      flush=True,
  )
  return default_val


def _parse_custom_label_style(props, custom_path=None, line_num=None):
  loc = f"{custom_path} (line {line_num}): " if custom_path and line_num else ""
  lbl_size = _parse_float_opt(
      props, "labelsize", None, custom_path=custom_path, line_num=line_num
  )
  lbl_col = _parse_color_opt(
      props,
      "labelcolor",
      None,
      allow_none=False,
      custom_path=custom_path,
      line_num=line_num,
  )

  raw_w = props.get("labelweight", "").strip().lower()
  if raw_w and raw_w not in ("normal", "bold"):
    print(
        f"[WARNING] {loc}invalid labelweight '{raw_w}' (expected 'normal' or 'bold'), ignored.",
        flush=True,
    )
    lbl_weight = None
  else:
    lbl_weight = raw_w or None

  raw_bg = props.get("labelbackground", "").strip()
  if not raw_bg or raw_bg.lower() in ("no", "none", "false", "0"):
    lbl_bg = None
  elif is_color_like(raw_bg):
    lbl_bg = raw_bg
  else:
    print(
        f"[WARNING] {loc}invalid color '{raw_bg}' for 'labelbackground', ignored.",
        flush=True,
    )
    lbl_bg = None

  raw_bc = props.get("labelbordercolor", "").strip()
  if not raw_bc:
    lbl_bc = None
  elif raw_bc.lower() in ("yes", "no", "none", "auto", "true", "false", "0", "1") or is_color_like(raw_bc):
    lbl_bc = raw_bc
  else:
    print(
        f"[WARNING] {loc}invalid labelbordercolor '{raw_bc}' (expected 'yes', 'no', or #hex), using 'yes'.",
        flush=True,
    )
    lbl_bc = "yes"

  lbl_bw = _parse_float_opt(
      props, "labelborderwidth", None, custom_path=custom_path, line_num=line_num
  )

  return {
      "label_size": lbl_size,
      "label_color": lbl_col,
      "label_weight": lbl_weight,
      "label_bg": lbl_bg,
      "label_border_color": lbl_bc,
      "label_border_width": lbl_bw,
  }

_COMMON_LABEL_KEYS = {
    "match",
    "font",
    "priority",
    "label",
    "labelsize",
    "labelcolor",
    "labelweight",
    "labelbackground",
    "labelbordercolor",
    "labelborderwidth",
    "legend",
}

_VALID_SECTION_KEYS = {
    "NODE": _COMMON_LABEL_KEYS | {
        "marker",
        "loadsvg",
        "bg_marker",
        "bg_color",
        "color",
        "edgecolor",
        "size",
    },
    "LINE": _COMMON_LABEL_KEYS | {
        "color",
        "width",
        "border_color",
        "border_width",
        "dash",
        "alpha",
        "zorder",
        "label_field",
    },
    "AREA": _COMMON_LABEL_KEYS | {
        "color",
        "alpha",
        "border_color",
        "border_width",
        "border_dash",
        "zorder",
        "hatch",
        "hatch_svg",
        "hatch_color",
        "hatch_spacing",
        "hatch_width",
        "hatch_size",
        "hatch_alpha",
    },
}


def load_custom_styles(custom_path="custom.txt"):
  styles = {"nodes": [], "lines": [], "areas": []}
  if not custom_path or not os.path.exists(custom_path):
    return styles

  from osm_loader import KEY_TAGS, _NODE_POI_TAGS

  raw_blocks = []
  curr_type = None
  curr_props = {}
  curr_line = 0

  def _flush_block():
    nonlocal curr_type, curr_props, curr_line
    if curr_type is None:
      return
    match_str = curr_props.get("match", "").strip()
    if not match_str:
      print(
          f"[WARNING] {custom_path} (line {curr_line}): [{curr_type}] block missing 'match = ...', skipped.",
          flush=True,
      )
    else:
      try:
        parsed_match = _parse_match_expr(match_str)
        for k, _ in parsed_match.get("tags", ()):
          KEY_TAGS.add(k)
          _NODE_POI_TAGS.add(k)
        raw_blocks.append((curr_type, curr_line, parsed_match, dict(curr_props)))
      except ValueError as exc:
        print(
            f"[WARNING] {custom_path} (line {curr_line}): invalid match '{match_str}' ({exc}), skipped.",
            flush=True,
        )
    curr_type = None
    curr_props = {}

  with open(custom_path, "r", encoding="utf-8", errors="ignore") as f:
    for line_num, line in enumerate(f, start=1):
      s = line.strip()
      if not s or s.startswith("'") or s.startswith("#"):
        continue

      if s.startswith("[") and s.endswith("]"):
        _flush_block()
        sec = s[1:-1].strip().upper()
        if sec in ("NODE", "NODES"):
          curr_type = "NODE"
          curr_line = line_num
        elif sec in ("LINE", "LINES"):
          curr_type = "LINE"
          curr_line = line_num
        elif sec in ("AREA", "AREAS"):
          curr_type = "AREA"
          curr_line = line_num
        else:
          print(
              f"[WARNING] {custom_path} (line {line_num}): unknown section '{s}'.",
              flush=True,
          )
        continue

      if curr_type is None:
        print(
            f"[WARNING] {custom_path} (line {line_num}): property outside [NODE]/[LINE]/[AREA] section.",
            flush=True,
        )
        continue

      if "=" not in s:
        print(
            f"[WARNING] {custom_path} (line {line_num}): invalid syntax '{s}' (expected key = value).",
            flush=True,
        )
        continue

      k, v = s.split("=", 1)
      key_clean = k.strip().lower()
      val_clean = v.strip()
      valid_keys = _VALID_SECTION_KEYS.get(curr_type, set())
      if key_clean not in valid_keys:
        print(
            f"[WARNING] {custom_path} (line {line_num}): unknown property '{key_clean}' in [{curr_type}].",
            flush=True,
        )
        continue
      curr_props[key_clean] = val_clean

  _flush_block()

  nodes_list = styles.get("nodes")
  lines_list = styles.get("lines")
  areas_list = styles.get("areas")

  for sec_type, line_num, match_obj, props in raw_blocks:
    if sec_type == "NODE":
      if len(nodes_list) >= MAX_CUSTOM_NODES:
        print(
            f"[WARNING] {custom_path} (line {line_num}): maximum {MAX_CUSTOM_NODES} [NODE] rules reached, ignoring extra rules.",
            flush=True,
        )
        continue
      font_name = props.get("font", "Text4").strip()
      if font_name not in TOPO_FONT_STYLES:
        print(
            f"[WARNING] {custom_path} (line {line_num}): unknown font '{font_name}', using 'Text4'.",
            flush=True,
        )
        font_name = "Text4"
      size_val = _parse_float_opt(
          props, "size", 22.0, custom_path=custom_path, line_num=line_num
      )
      try:
        prio_val = int(float(props.get("priority", "95")))
      except ValueError:
        prio_val = 95
      show_label = props.get("label", "yes").strip().lower() not in (
          "no",
          "false",
          "0",
          "off",
      )

      svg_ref = props.get("loadsvg", "").strip()
      marker_input = f"svg:{svg_ref}" if svg_ref else props.get("marker", "o")
      resolved_m = _resolve_marker(
          marker_input,
          custom_path=custom_path,
          line_num=line_num,
      )
      if marker_input.strip().lower() != "none" and resolved_m is None:
        continue


      raw_bg_m = props.get("bg_marker", "").strip()
      resolved_bg_m = (
          _resolve_marker(raw_bg_m, custom_path=custom_path, line_num=line_num)
          if raw_bg_m and raw_bg_m.lower() != "none"
          else None
      )

      nodes_list.append({
          "id": f"custom_node_{len(nodes_list) + 1}",
          "match": match_obj,
          "marker_raw": marker_input.strip(),
          "marker": resolved_m,
          "bg_marker": resolved_bg_m,
        "bg_color": _parse_color_opt(
            props, "bg_color", "none", custom_path=custom_path, line_num=line_num
        ),
        "color": _parse_color_opt(
            props, "color", "#000000", allow_none=False, custom_path=custom_path, line_num=line_num
        ),
        "edgecolor": _parse_color_opt(
            props, "edgecolor", "none", custom_path=custom_path, line_num=line_num
        ),
        "size": size_val,
        "font": font_name,
        "priority": prio_val,
        "show_label": show_label,
        "legend": props.get("legend", "").strip(),
        **_parse_custom_label_style(props, custom_path=custom_path, line_num=line_num),

      })

    elif sec_type == "LINE":
      if len(lines_list) >= MAX_CUSTOM_LINES:
        print(
            f"[WARNING] {custom_path} (line {line_num}): maximum {MAX_CUSTOM_LINES} [LINE] rules reached, ignoring extra rules.",
            flush=True,
        )
        continue
      width_val = _parse_float_opt(
          props, "width", 1.2, custom_path=custom_path, line_num=line_num
      )
      b_width = _parse_float_opt(
          props, "border_width", 0.0, custom_path=custom_path, line_num=line_num
      )
      alpha_val = _parse_float_opt(
          props, "alpha", 1.0, custom_path=custom_path, line_num=line_num
      )
      zord_val = _parse_float_opt(
          props, "zorder", 49.5, custom_path=custom_path, line_num=line_num
      )
      prio_val = int(
          _parse_float_opt(
              props, "priority", 20.0, custom_path=custom_path, line_num=line_num
          )
      )
      font_name = props.get("font", "Text4").strip()
      if font_name not in TOPO_FONT_STYLES:
        print(
            f"[WARNING] {custom_path} (line {line_num}): unknown font '{font_name}', using 'Text4'.",
            flush=True,
        )
        font_name = "Text4"
      show_label = props.get("label", "yes").strip().lower() not in (
          "no",
          "false",
          "0",
          "off",
      )
      label_field = props.get("label_field", "name").strip().lower()
      lines_list.append({
          "id": f"custom_line_{len(lines_list) + 1}",
          "match": match_obj,
          "color": _parse_color_opt(
              props, "color", "#d90429", allow_none=False, custom_path=custom_path, line_num=line_num
          ),
          "width": width_val,
          "border_color": _parse_color_opt(
              props, "border_color", "none", custom_path=custom_path, line_num=line_num
          ),
          "border_width": b_width,
          "linestyle": _parse_linestyle(props.get("dash", "solid")),
          "alpha": max(0.0, min(1.0, alpha_val)),
          "zorder": zord_val,
          "font": font_name,
          "priority": prio_val,
          "show_label": show_label,
          "label_field": label_field,
          "legend": props.get("legend", "").strip(),
          **_parse_custom_label_style(props, custom_path=custom_path, line_num=line_num),
      })

    elif sec_type == "AREA":
      if len(areas_list) >= MAX_CUSTOM_AREAS:
        print(
            f"[WARNING] {custom_path} (line {line_num}): maximum {MAX_CUSTOM_AREAS} [AREA] rules reached, ignoring extra rules.",
            flush=True,
        )
        continue
      alpha_val = _parse_float_opt(
          props, "alpha", 0.75, custom_path=custom_path, line_num=line_num
      )
      b_width = _parse_float_opt(
          props, "border_width", 0.4, custom_path=custom_path, line_num=line_num
      )
      zord_val = _parse_float_opt(
          props, "zorder", 13.0, custom_path=custom_path, line_num=line_num
      )
      prio_val = int(
          _parse_float_opt(
              props, "priority", 92.0, custom_path=custom_path, line_num=line_num
          )
      )
      font_name = props.get("font", "Text4").strip()
      if font_name not in TOPO_FONT_STYLES:
        print(
            f"[WARNING] {custom_path} (line {line_num}): unknown font '{font_name}', using 'Text4'.",
            flush=True,
        )
        font_name = "Text4"
      show_label = props.get("label", "yes").strip().lower() not in (
          "no",
          "false",
          "0",
          "off",
      )

      raw_hatch_svg = props.get("hatch_svg", "").strip()
      raw_hatch = f"svg:{raw_hatch_svg}" if raw_hatch_svg else props.get("hatch", "").strip()
      hatch_cfg = None
      if raw_hatch and raw_hatch.lower() != "none":
        try:
          hatch_cfg = _parse_area_hatch(
              raw_hatch, custom_path=custom_path, line_num=line_num
          )
        except ValueError as exc:
          print(
              f"[WARNING] {custom_path} (line {line_num}): {exc}, ignoring hatch.",
              flush=True,
          )
      h_spacing = _parse_float_opt(
          props, "hatch_spacing", 1.8, custom_path=custom_path, line_num=line_num
      )
      h_width = _parse_float_opt(
          props, "hatch_width", 0.4, custom_path=custom_path, line_num=line_num
      )
      h_alpha = _parse_float_opt(
          props, "hatch_alpha", alpha_val, custom_path=custom_path, line_num=line_num
      )
      h_size = _parse_float_opt(
          props, "hatch_size", 5.5, custom_path=custom_path, line_num=line_num
      )

      areas_list.append({
          "id": f"custom_area_{len(areas_list) + 1}",
          "match": match_obj,
          "color": _parse_color_opt(
              props, "color", "#cdebc5", custom_path=custom_path, line_num=line_num
          ),
          "alpha": max(0.0, min(1.0, alpha_val)),
          "border_color": _parse_color_opt(
              props, "border_color", "none", custom_path=custom_path, line_num=line_num
          ),
          "border_width": b_width,
          "linestyle": _parse_linestyle(props.get("border_dash", "solid")),
          "zorder": zord_val,
          "font": font_name,
          "priority": prio_val,
          "show_label": show_label,
          "legend": props.get("legend", "").strip(),
          **_parse_custom_label_style(props, custom_path=custom_path, line_num=line_num),
          "hatch_cfg": hatch_cfg,
          "hatch_color": _parse_color_opt(
              props, "hatch_color", "#444444", allow_none=False, custom_path=custom_path, line_num=line_num
          ),
          "hatch_spacing": h_spacing,
          "hatch_width": h_width,
          "hatch_alpha": max(0.0, min(1.0, h_alpha)),
          "hatch_size": h_size,
      })

  n_tot = len(nodes_list) + len(lines_list) + len(areas_list)

  if n_tot > 0:
    print(
        f"Loaded custom styles from '{custom_path}': "
        f"{len(nodes_list)}/{MAX_CUSTOM_NODES} nodes, "
        f"{len(lines_list)}/{MAX_CUSTOM_LINES} lines, "
        f"{len(areas_list)}/{MAX_CUSTOM_AREAS} areas.",
        flush=True,
    )
  else:
    print(
        f"Loaded custom styles from '{custom_path}' (0 active rules).",
        flush=True,
    )
  return styles

def _row_matches_rule(row, rule_match, geom=None, map_scale=25000):
  scale_conds = rule_match.get("scale", ())
  if scale_conds:
    if not all(
        _check_numeric_cond(map_scale, op, thr) for op, thr in scale_conds
    ):
      return False

  for k, allowed_vals in rule_match.get("tags", ()):
    raw_v = row.get(k) if k in row.index else None
    tv = "" if pd.isna(raw_v) else str(raw_v).strip().lower()
    if not tv or ("*" not in allowed_vals and tv not in allowed_vals):
      return False

  area_conds = rule_match.get("area", ())
  if area_conds and geom is not None and geom.geom_type in (
      "Polygon",
      "MultiPolygon",
  ):
    poly_area = geom.area
    if not all(
        _check_numeric_cond(poly_area, op, thr) for op, thr in area_conds
    ):
      return False

  return True


def _df_mask_for_rule(df, rule_match, map_scale=25000, is_polygon=False):
  scale_conds = rule_match.get("scale", ())
  if scale_conds:
    if not all(
        _check_numeric_cond(map_scale, op, thr) for op, thr in scale_conds
    ):
      return pd.Series(False, index=df.index)

  mask = pd.Series(True, index=df.index)
  for k, allowed_vals in rule_match.get("tags", ()):
    if k not in df.columns:
      return pd.Series(False, index=df.index)
    col_s = df.get(k).fillna("").astype(str).str.strip().str.lower()
    if "*" in allowed_vals:
      mask = mask & (col_s != "")
    else:
      mask = mask & col_s.isin(allowed_vals)
    if not mask.any():
      return mask

  area_conds = rule_match.get("area", ())
  if is_polygon and area_conds:
    areas = df.geometry.area
    for op, thr in area_conds:
      if op == "<":
        mask = mask & (areas < thr)
      elif op == "<=":
        mask = mask & (areas <= thr)
      elif op == ">":
        mask = mask & (areas > thr)
      elif op == ">=":
        mask = mask & (areas >= thr)

  return mask


def match_custom_node(row, custom_styles, map_scale=25000):
  if not custom_styles or not custom_styles.get("nodes"):
    return None
  for rule in custom_styles.get("nodes"):
    if _row_matches_rule(
        row, rule.get("match"), geom=row.geometry, map_scale=map_scale
    ):
      return rule
  return None


def match_custom_line(row, custom_styles, map_scale=25000):
  if not custom_styles or not custom_styles.get("lines"):
    return None
  for rule in custom_styles.get("lines"):
    if _row_matches_rule(
        row, rule.get("match"), geom=row.geometry, map_scale=map_scale
    ):
      return rule
  return None


def match_custom_area(row, custom_styles, map_scale=25000):
  if not custom_styles or not custom_styles.get("areas"):
    return None
  for rule in custom_styles.get("areas"):
    if _row_matches_rule(
        row, rule.get("match"), geom=row.geometry, map_scale=map_scale
    ):
      return rule
  return None


def draw_custom_areas(ax, polygons, custom_styles, map_scale=25000):
  if (
      polygons is None
      or polygons.empty
      or not custom_styles
      or not custom_styles.get("areas")
  ):
    return pd.Series(False, index=polygons.index) if polygons is not None else None

  matched_any = pd.Series(False, index=polygons.index)
  for rule in custom_styles.get("areas"):
    m = _df_mask_for_rule(
        polygons, rule.get("match"), map_scale=map_scale, is_polygon=True
    )
    m = m & (~matched_any)
    if not m.any():
      continue
    matched_any = matched_any | m
    subset = polygons.loc[m]
    fcol = rule.get("color")
    ecol = rule.get("border_color")
    lw = rule.get("border_width") if ecol.lower() != "none" else 0.0
    subset.plot(
        ax=ax,
        facecolor=fcol,
        edgecolor="none",
        alpha=rule.get("alpha"),
        zorder=rule.get("zorder"),
    )
    h_cfg = rule.get("hatch_cfg")
    if h_cfg:
      if h_cfg.get("mode") in ("char", "svg"):
        _draw_polygon_hatch_symbols(ax, subset, rule, map_scale)
      else:
        _draw_polygon_hatch_lines(ax, subset, rule, map_scale)
    if ecol.lower() != "none" and lw > 0:
      subset.boundary.plot(
          ax=ax,
          color=ecol,
          linewidth=lw,
          linestyle=rule.get("linestyle"),
          alpha=rule.get("alpha"),
          zorder=rule.get("zorder") + 0.06,
      )
  return matched_any
def draw_custom_lines(ax, lines, custom_styles, map_scale=25000, symscale=1.0):
  if (
      lines is None
      or lines.empty
      or not custom_styles
      or not custom_styles.get("lines")
  ):
    return pd.Series(False, index=lines.index) if lines is not None else None

  matched_any = pd.Series(False, index=lines.index)
  for rule in custom_styles.get("lines"):
    m = _df_mask_for_rule(
        lines, rule.get("match"), map_scale=map_scale, is_polygon=False
    )
    m = m & (~matched_any)
    if not m.any():
      continue
    matched_any = matched_any | m
    subset = lines.loc[m]
    bcol = rule.get("border_color")
    bwidth = rule.get("border_width")
    w = rule.get("width")
    if bcol.lower() != "none" and bwidth > w:
      subset.plot(
          ax=ax,
          color=bcol,
          linewidth=bwidth * symscale,
          capstyle="round",
          joinstyle="round",
          zorder=rule.get("zorder"),
      )
      subset.plot(
          ax=ax,
          color=rule.get("color"),
          linewidth=w * symscale,
          linestyle=rule.get("linestyle"),
          alpha=rule.get("alpha"),
          capstyle="round",
          joinstyle="round",
          zorder=rule.get("zorder") + 0.05,
      )
    else:
      subset.plot(
          ax=ax,
          color=rule.get("color"),
          linewidth=w * symscale,
          linestyle=rule.get("linestyle"),
          alpha=rule.get("alpha"),
          zorder=rule.get("zorder"),
      )
  return matched_any


class CustomHatchedAreaSymbol:

  def __init__(
      self,
      facecolor,
      edgecolor,
      linewidth,
      linestyle,
      alpha,
      hatch_angles,
      hatch_color,
      hatch_width,
      hatch_alpha,
      label,
      hatch_char=None,
      hatch_path=None,
      hatch_size=5.5,
  ):
    self.facecolor = facecolor
    self.edgecolor = edgecolor
    self.linewidth = linewidth
    self.linestyle = linestyle
    self.alpha = alpha
    self.hatch_angles = hatch_angles
    self.hatch_color = hatch_color
    self.hatch_width = hatch_width
    self.hatch_alpha = hatch_alpha
    self.label = label
    self.hatch_char = hatch_char
    self.hatch_path = hatch_path
    self.hatch_size = hatch_size


class HandlerCustomHatchedArea:

  def legend_artist(self, legend, orig_handle, fontsize, handlebox):
    x0, y0 = handlebox.xdescent, handlebox.ydescent
    w, h = handlebox.width, handlebox.height
    trans = handlebox.get_transform()

    rect = Rectangle(
        (x0, y0),
        w,
        h,
        facecolor=orig_handle.facecolor,
        edgecolor=orig_handle.edgecolor,
        linewidth=orig_handle.linewidth,
        linestyle=orig_handle.linestyle,
        alpha=orig_handle.alpha,
        transform=trans,
    )
    handlebox.add_artist(rect)

    pad = max(0.25, orig_handle.linewidth * 0.5)
    clip_box = shp_box(x0 + pad, y0 + pad, x0 + w - pad, y0 + h - pad)
    cx, cy = x0 + w * 0.5, y0 + h * 0.5
    diag = math.hypot(w, h) * 0.65
    step = max(1.8, min(w, h) * 0.34)
    n_steps = int(math.ceil((2.0 * diag) / step)) + 1

    for ang in orig_handle.hatch_angles:
      for i in range(n_steps):
        yy = (cy - diag) + i * step
        ln = LineString(((cx - diag, yy), (cx + diag, yy)))
        if abs(ang) > 1e-6:
          ln = rotate(ln, ang, origin=(cx, cy))
        seg = ln.intersection(clip_box)
        if not seg.is_empty and seg.geom_type == "LineString":
          xs, ys = seg.xy
          art = Line2D(
              xs,
              ys,
              color=orig_handle.hatch_color,
              lw=max(0.35, min(0.75, orig_handle.hatch_width)),
              alpha=orig_handle.hatch_alpha,
              solid_capstyle="butt",
              transform=trans,
          )
          handlebox.add_artist(art)

    if orig_handle.hatch_path is not None:
      sym_sz = min(w, h) * 0.72
      tf = Affine2D().scale(sym_sz, sym_sz).translate(cx, cy) + trans
      pa = PathPatch(
          orig_handle.hatch_path,
          facecolor=orig_handle.hatch_color,
          edgecolor="none",
          alpha=orig_handle.hatch_alpha,
          transform=tf,
      )
      pa.set_clip_path(rect)
      handlebox.add_artist(pa)
    elif orig_handle.hatch_char:
      max_char_pt = max(1.8, min(w, h) * 0.85)
      tx = MplText(
          cx,
          cy,
          orig_handle.hatch_char,
          color=orig_handle.hatch_color,
          fontsize=max_char_pt,
          alpha=orig_handle.hatch_alpha,
          ha="center",
          va="center",
          transform=trans,
      )
      tx.set_clip_path(rect)
      handlebox.add_artist(tx)

    return rect
class CustomCompositeNodeSymbol:

  def __init__(self, bg_marker, bg_color, fg_marker, fg_color, label):
    self.bg_marker = bg_marker
    self.bg_color = bg_color
    self.fg_marker = fg_marker
    self.fg_color = fg_color
    self.label = label


class HandlerCustomCompositeNode:

  def legend_artist(self, legend, orig_handle, fontsize, handlebox):
    cx = handlebox.xdescent + handlebox.width * 0.5
    cy = handlebox.ydescent + handlebox.height * 0.5
    trans = handlebox.get_transform()
    side = min(handlebox.width, handlebox.height) * 1.15

    bg_art = Line2D(
        (cx,),
        (cy,),
        marker=orig_handle.bg_marker,
        color="none",
        markerfacecolor=orig_handle.bg_color,
        markeredgecolor="#ffffff",
        markeredgewidth=0.4,
        markersize=side,
        transform=trans,
    )
    fg_art = Line2D(
        (cx,),
        (cy,),
        marker=orig_handle.fg_marker,
        color="none",
        markerfacecolor=orig_handle.fg_color,
        markeredgecolor=orig_handle.fg_color,
        markeredgewidth=0.1,
        markersize=side * 0.68,
        transform=trans,
    )
    handlebox.add_artist(bg_art)
    handlebox.add_artist(fg_art)
    return bg_art


def build_custom_legend_groups(custom_styles, map_scale=25000):
  if not custom_styles:
    return [], [], []

  line_entries = []
  for rule in custom_styles.get("lines", ()):
    if not rule.get("legend"):
      continue
    scale_conds = rule.get("match").get("scale", ())
    if scale_conds and not all(
        _check_numeric_cond(map_scale, op, thr) for op, thr in scale_conds
    ):
      continue
    line = Line2D(
        (0,),
        (0,),
        color=rule.get("color"),
        lw=max(0.8, min(2.4, rule.get("width"))),
        ls=rule.get("linestyle"),
        alpha=rule.get("alpha"),
        label=rule.get("legend"),
    )
    bcol = rule.get("border_color")
    bwidth = rule.get("border_width")
    w = rule.get("width")
    if bcol.lower() != "none" and bwidth > w:
      line.set_path_effects([
          PathEffects.withStroke(
              linewidth=max(1.2, min(3.0, bwidth)),
              foreground=bcol,
          )
      ])
    line_entries.append(line)

  area_entries = []
  for rule in custom_styles.get("areas", ()):
    if not rule.get("legend"):
      continue
    scale_conds = rule.get("match").get("scale", ())
    if scale_conds and not all(
        _check_numeric_cond(map_scale, op, thr) for op, thr in scale_conds
    ):
      continue
    raw_c = rule.get("color")
    raw_ec = rule.get("border_color")
    fcol = raw_c if raw_c.lower() != "none" else "none"
    ecol = raw_ec if raw_ec.lower() != "none" else "none"
    h_cfg = rule.get("hatch_cfg")
    if h_cfg:
      area_entries.append(
          CustomHatchedAreaSymbol(
              facecolor=fcol,
              edgecolor=ecol,
              linewidth=max(0.4, rule.get("border_width")) if ecol != "none" else 0.0,
              linestyle=rule.get("linestyle"),
              alpha=rule.get("alpha"),
              hatch_angles=h_cfg.get("angles", ()),
              hatch_color=rule.get("hatch_color", "#444444"),
              hatch_width=rule.get("hatch_width", 0.4),
              hatch_alpha=rule.get("hatch_alpha", rule.get("alpha")),
              label=rule.get("legend"),
              hatch_char=h_cfg.get("char"),
              hatch_path=h_cfg.get("path"),
              hatch_size=rule.get("hatch_size", 5.5),
          )
      )
    else:
      area_entries.append(
          Patch(
              facecolor=fcol,
              edgecolor=ecol,
              linewidth=max(0.4, rule.get("border_width")) if ecol != "none" else 0.0,
              linestyle=rule.get("linestyle"),
              alpha=rule.get("alpha"),
              label=rule.get("legend"),
          )
      )

  node_entries = []
  for rule in custom_styles.get("nodes", ()):
    if not rule.get("legend") or not rule.get("marker"):
      continue
    scale_conds = rule.get("match").get("scale", ())
    if scale_conds and not all(
        _check_numeric_cond(map_scale, op, thr) for op, thr in scale_conds
    ):
      continue
    bg_m = rule.get("bg_marker")
    bg_c = rule.get("bg_color", "none")
    if bg_m and bg_c.lower() != "none":
      node_entries.append(
          CustomCompositeNodeSymbol(
              bg_marker=bg_m,
              bg_color=bg_c,
              fg_marker=rule.get("marker"),
              fg_color=rule.get("color") or "#ffffff",
              label=rule.get("legend"),
          )
      )
      continue

    ms = max(4.2, min(6.5, math.sqrt(max(1.0, rule.get("size"))) * 1.1))
    raw_ec = rule.get("edgecolor")
    has_ec = raw_ec.lower() != "none"
    node_entries.append(
        Line2D(
            (0,),
            (0,),
            marker=rule.get("marker"),
            color="w",
            markerfacecolor=rule.get("color"),
            markeredgecolor=raw_ec if has_ec else rule.get("color"),
            markeredgewidth=0.35 if has_ec else 0.15,
            markersize=ms,
            label=rule.get("legend"),
        )
    )

  return line_entries, area_entries, node_entries
