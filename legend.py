from topo_polygons import SHOW_MILITARY_DETAILS
import math
import re
from matplotlib.legend_handler import HandlerBase
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, Patch, Rectangle
import matplotlib.patheffects as PathEffects
from matplotlib.text import Text
from topo_custom import (
    CustomCompositeNodeSymbol,
    CustomHatchedAreaSymbol,
    HandlerCustomCompositeNode,
    HandlerCustomHatchedArea,
    build_custom_legend_groups,
)
from topo_symbols import TOPO_MARKERS

# Increase by 1 every time you add a new built-in element to `items` in `draw_legend()`
BASE_LEGEND_ITEM_COUNT = 57

class _BoxSymbol:

  def __init__(self, shape, facecolor, letter, textcolor="#ffffff"):
    self.shape = shape
    self.facecolor = facecolor
    self.letter = letter
    self.textcolor = textcolor


class _TrackNormSymbol:

  def __init__(self, label):
    self.label = label


class _HandlerTrackNormSymbol(HandlerBase):

  def create_artists(
      self,
      legend,
      orig_handle,
      xdescent,
      ydescent,
      width,
      height,
      fontsize,
      trans,
  ):
    cy = ydescent + height * 0.5
    dy = height * 0.22
    x0, x1 = xdescent, xdescent + width
    bg = Line2D((x0, x1), (cy, cy), color="#ffffff", lw=1.4, transform=trans)
    top_edge = Line2D(
        (x0, x1), (cy + dy, cy + dy), color="#000000", lw=0.55, transform=trans
    )
    bot_edge = Line2D(
        (x0, x1),
        (cy - dy, cy - dy),
        color="#000000",
        lw=0.55,
        ls=(0, (3.2, 1.8)),
        transform=trans,
    )
    return (bg, top_edge, bot_edge)


class _TrackRoughSymbol:

  def __init__(self, label):
    self.label = label


class _HandlerTrackRoughSymbol(HandlerBase):

  def create_artists(
      self,
      legend,
      orig_handle,
      xdescent,
      ydescent,
      width,
      height,
      fontsize,
      trans,
  ):
    cy = ydescent + height * 0.5
    dy = height * 0.22
    x0, x1 = xdescent, xdescent + width
    bg = Line2D((x0, x1), (cy, cy), color="#ffffff", lw=1.4, transform=trans)
    top_edge = Line2D(
        (x0, x1),
        (cy + dy, cy + dy),
        color="#000000",
        lw=0.55,
        ls=(0, (3.0, 1.8)),
        transform=trans,
    )
    bot_edge = Line2D(
        (x0, x1),
        (cy - dy, cy - dy),
        color="#000000",
        lw=0.55,
        ls=(0, (3.0, 1.8)),
        transform=trans,
    )
    return (bg, top_edge, bot_edge)


class _FunicularSymbol:

  def __init__(self, label):
    self.label = label


class _HandlerFunicularSymbol(HandlerBase):

  def create_artists(
      self,
      legend,
      orig_handle,
      xdescent,
      ydescent,
      width,
      height,
      fontsize,
      trans,
  ):
    cy = ydescent + height * 0.5
    x0, x1 = xdescent, xdescent + width
    line = Line2D((x0, x1), (cy, cy), color="#000000", lw=0.85, transform=trans)
    ticks = Line2D(
        (x0, x1),
        (cy, cy),
        color="#000000",
        lw=2.8,
        ls=(0, (0.6, 2.4)),
        solid_capstyle="butt",
        transform=trans,
    )
    return (line, ticks)


class _DamSymbol:

  def __init__(self, label):
    self.label = label


class _HandlerDamSymbol(HandlerBase):

  def create_artists(
      self,
      legend,
      orig_handle,
      xdescent,
      ydescent,
      width,
      height,
      fontsize,
      trans,
  ):
    cy = ydescent + height * 0.58
    x0, x1 = xdescent, xdescent + width
    line = Line2D(
        (x0, x1),
        (cy, cy),
        color="#000000",
        lw=1.1,
        solid_capstyle="butt",
        transform=trans,
    )
    teeth = Line2D(
        (x0, x1),
        (cy - height * 0.22, cy - height * 0.22),
        color="#000000",
        lw=1.5,
        ls=(0, (1.2, 2.4)),
        solid_capstyle="butt",
        transform=trans,
    )
    return (line, teeth)
class _HandlerBoxSymbol(HandlerBase):

  def create_artists(
      self,
      legend,
      orig_handle,
      xdescent,
      ydescent,
      width,
      height,
      fontsize,
      trans,
  ):
    cx = xdescent + width * 0.5
    cy = ydescent + height * 0.5
    side = min(width, height) * 1.05
    if orig_handle.shape == "circle":
      patch = Circle(
          (cx, cy),
          radius=side * 0.52,
          facecolor=orig_handle.facecolor,
          edgecolor="#ffffff",
          linewidth=0.4,
          transform=trans,
      )
    else:
      patch = Rectangle(
          (cx - side * 0.5, cy - side * 0.5),
          side,
          side,
          facecolor=orig_handle.facecolor,
          edgecolor="#ffffff",
          linewidth=0.4,
          transform=trans,
      )
    if orig_handle.letter == "AIRPLANE":
      air_side = fontsize * 1.25
      patch_air = Rectangle(
          (cx - air_side * 0.5, cy - air_side * 0.5),
          air_side,
          air_side,
          facecolor="#000000",
          edgecolor="#000000",
          linewidth=0.4,
          transform=trans,
      )
      plane = Line2D(
          (cx,),
          (cy,),
          marker=TOPO_MARKERS.get("airplane"),
          color="none",
          markerfacecolor="#ffffff",
          markeredgecolor="#ffffff",
          markersize=air_side * 0.78,
          transform=trans,
      )
      return (patch_air, plane)

    if orig_handle.letter == "+":
      r_cross = side * 0.28
      cross_h = Line2D(
          (cx - r_cross, cx + r_cross),
          (cy, cy),
          color="#ffffff",
          lw=0.75,
          solid_capstyle="butt",
          transform=trans,
      )
      cross_v = Line2D(
          (cx, cx),
          (cy - r_cross, cy + r_cross),
          color="#ffffff",
          lw=0.75,
          solid_capstyle="butt",
          transform=trans,
      )
      return (patch, cross_h, cross_v)

    if orig_handle.letter == "-":
      r_bar = side * 0.27
      bar = Line2D(
          (cx - r_bar, cx + r_bar),
          (cy, cy),
          color="#ffffff",
          lw=0.80,
          solid_capstyle="butt",
          transform=trans,
      )
      return (patch, bar)

    txt = Text(
        cx,
        cy - fontsize * 0.06,
        orig_handle.letter,
        color=orig_handle.textcolor,
        fontsize=fontsize * 0.88,
        fontweight="bold",
        ha="center",
        va="center_baseline",
        transform=trans,
    )
    return (patch, txt)


class _AerialwaySymbol:

  def __init__(self, label):
    self.label = label


class _HandlerAerialwaySymbol(HandlerBase):

  def create_artists(
      self,
      legend,
      orig_handle,
      xdescent,
      ydescent,
      width,
      height,
      fontsize,
      trans,
  ):
    cy = ydescent + height * 0.5
    x0 = xdescent
    x1 = xdescent + width
    base_line = Line2D(
        (x0, x1), (cy, cy), color="#000000", lw=0.65, transform=trans
    )
    squares = Line2D(
        (x0, x1),
        (cy, cy),
        color="#000000",
        lw=2.3,
        ls=(0, (0.8, 3.8)),
        transform=trans,
    )
    return (base_line, squares)


class _RailwaySymbol:

  def __init__(self, label):
    self.label = label


class _HandlerRailwaySymbol(HandlerBase):

  def create_artists(
      self,
      legend,
      orig_handle,
      xdescent,
      ydescent,
      width,
      height,
      fontsize,
      trans,
  ):
    cy = ydescent + height * 0.5
    x0 = xdescent
    x1 = xdescent + width
    black_edge = Line2D(
        (x0, x1),
        (cy, cy),
        color="#000000",
        lw=1.45,
        solid_capstyle="butt",
        transform=trans,
    )
    white_dashes = Line2D(
        (x0, x1),
        (cy, cy),
        color="#ffffff",
        lw=0.90,
        ls=(0, (3.2, 3.2)),
        solid_capstyle="butt",
        transform=trans,
    )
    return (black_edge, white_dashes)

class _NationalBorderSymbol:

  def __init__(self, label):
    self.label = label

# Legend swatch for international / national borders (admin_level=2):
# wide semi-transparent light-grey halo with a centered dark-grey dash-cross line

class _HandlerNationalBorderSymbol(HandlerBase):

  def create_artists(
      self,
      legend,
      orig_handle,
      xdescent,
      ydescent,
      width,
      height,
      fontsize,
      trans,
  ):
    cy = ydescent + height * 0.5
    x0 = xdescent
    x1 = xdescent + width
    cx = xdescent + width * 0.5
    arm = min(width, height) * 0.22

    halo = Line2D(
        (x0, x1),
        (cy, cy),
        color="#8a8a8a",
        lw=4.2,
        alpha=0.28,
        solid_capstyle="butt",
        transform=trans,
    )
    dash_l = Line2D(
        (x0, cx - arm * 1.65),
        (cy, cy),
        color="#2b2b2b",
        lw=0.85,
        solid_capstyle="butt",
        transform=trans,
    )
    dash_r = Line2D(
        (cx + arm * 1.65, x1),
        (cy, cy),
        color="#2b2b2b",
        lw=0.85,
        solid_capstyle="butt",
        transform=trans,
    )
    cross_h = Line2D(
        (cx - arm, cx + arm),
        (cy, cy),
        color="#2b2b2b",
        lw=0.80,
        solid_capstyle="butt",
        transform=trans,
    )
    cross_v = Line2D(
        (cx, cx),
        (cy - arm, cy + arm),
        color="#2b2b2b",
        lw=0.80,
        solid_capstyle="butt",
        transform=trans,
    )
    return (halo, dash_l, dash_r, cross_h, cross_v)

class _FlagSymbol:

  def __init__(self, label, color="#ffffff"):
    self.label = label
    self.color = color


class _HandlerFlagSymbol(HandlerBase):

  def create_artists(
      self,
      legend,
      orig_handle,
      xdescent,
      ydescent,
      width,
      height,
      fontsize,
      trans,
  ):
    h_tot = fontsize * 1.25
    u = h_tot * 0.28
    x0 = xdescent + width * 0.5 - u * 1.4
    y0 = ydescent + height * 0.5 - h_tot * 0.5
    artists = [
        Line2D(
            (x0, x0),
            (y0, y0 + h_tot),
            color="#000000",
            lw=1.1,
            transform=trans,
        )
    ]
    for col_i in range(3):
      for row_i in range(2):
        sq_col = "#000000" if (col_i + row_i) % 2 == 1 else orig_handle.color
        artists.append(
            Rectangle(
                (x0 + col_i * u, y0 + h_tot - (row_i + 1) * u),
                u,
                u,
                facecolor=sq_col,
                edgecolor="#000000",
                linewidth=0.4,
                transform=trans,
            )
        )
    return artists

class _SplitAreaSymbol:

  def __init__(self, left_color, right_color, edgecolor, label):
    self.left_color = left_color
    self.right_color = right_color
    self.edgecolor = edgecolor
    self.label = label


class _HandlerSplitAreaSymbol(HandlerBase):

  def create_artists(
      self,
      legend,
      orig_handle,
      xdescent,
      ydescent,
      width,
      height,
      fontsize,
      trans,
  ):
    hw = width * 0.5
    left_rect = Rectangle(
        (xdescent, ydescent),
        hw,
        height,
        facecolor=orig_handle.left_color,
        edgecolor="none",
        transform=trans,
    )
    right_rect = Rectangle(
        (xdescent + hw, ydescent),
        hw,
        height,
        facecolor=orig_handle.right_color,
        edgecolor="none",
        transform=trans,
    )
    border = Rectangle(
        (xdescent, ydescent),
        width,
        height,
        facecolor="none",
        edgecolor=orig_handle.edgecolor,
        linewidth=0.6,
        transform=trans,
    )
    return (left_rect, right_rect, border)

def estimate_min_legend_height_mm(
    scale=25000,
    custom_styles=None,
    has_meta=True,
    credit_line_count=6,
    extra_track_items=0,
):
  c_lines, c_areas, c_nodes = build_custom_legend_groups(
      custom_styles, map_scale=scale
  )
  total_items = (
      BASE_LEGEND_ITEM_COUNT
      + extra_track_items
      + len(c_lines)
      + len(c_areas)
      + len(c_nodes)
  )
  rows_2col = math.ceil(total_items / 2.0)

  font_pt = 4.55
  spacing = 0.38
  header_pt = (9.0 * 1.45) + (7.2 * 1.45) + ((5.2 * 1.65) if has_meta else 4.0)
  legend_pt = (rows_2col * font_pt * (1.35 + spacing)) + (font_pt * 1.2)
  credits_pt = (max(1, credit_line_count) * 5.2 * 1.32) + 6.0

  total_pt = header_pt + legend_pt + credits_pt
  return math.ceil((total_pt * 25.4 / 72.0) * 10.0) / 10.0


def compute_legend_layout(map_h_mm=0.0, min_2col_h_mm=138.0):
  if map_h_mm >= 198.0:
    return {
        "ncol": 1,
        "w_mm": 64.0,
        "h_mm": map_h_mm,
        "font": 4.85,
        "spacing": 0.38,
    }
  return {
      "ncol": 2,
      "w_mm": 98.0,
      "h_mm": max(map_h_mm, min_2col_h_mm),
      "font": 4.55,
      "spacing": 0.38,
  }


def _legend_road(col_fill, lw_fill, lw_border, label, ls="-", alpha=1.0):
  line = Line2D(
      (0,), (0,), color=col_fill, lw=lw_fill, ls=ls, alpha=alpha, label=label
  )
  line.set_path_effects(
      [PathEffects.withStroke(linewidth=lw_border, foreground="#000000")]
  )
  return line


REPO_URL = "https:" + chr(47) + chr(47) + "github.com" + chr(47) + "MassimoPeverada" + chr(47) + "osm2topopdf"
OSM_COPYRIGHT_URL = "https:" + chr(47) + chr(47) + "openstreetmap.org" + chr(47) + "copyright"


def _parse_credit_line(line):
  """Return (visible_text, url_or_none) for a single credit line."""
  s = line.strip()
  if not s:
    return "", None

  # Markdown link syntax
  m_md = re.search(r"\[([^\]]+)\]\((https?:" + chr(47) + chr(47) + r"[^\s)]+)\)", s)
  if m_md:
    clean_text = s[:m_md.start()] + m_md.group(1) + s[m_md.end():]
    return clean_text, m_md.group(2)

  # Explicit http or https URL in the line
  m_url = re.search(r"(https?:" + chr(47) + chr(47) + r"[^\s)]+)", s)
  if m_url:
    return s, m_url.group(1)

  # Automatic fallback URLs for standard credit lines without explicit links
  low = s.lower()
  if "osm2topopdf" in low:
    return s, REPO_URL
  if "openstreetmap" in low:
    return s, OSM_COPYRIGHT_URL

  return s, None


def _trunc_track_label(name, ncol):
  max_len = 36 if ncol == 1 else 28
  s = str(name or "").strip()
  if len(s) <= max_len:
    return s
  return s[: max_len - 3].rstrip() + "..."


def draw_legend(
    ax_l,
    map_title,
    scale,
    layout,
    strings,
    author="",
    date_str="",
    credits_text="",
    utm_label="UTM 32N",
    version="",
    dtmmain=100,
    dtmsec=25,
    custom_styles=None,
    track_color=False,
    flag_mode="yes",
    main_tracks=None,
    var_tracks=None,
):

  z = (0,)

  c_lines, c_areas, c_nodes = build_custom_legend_groups(
      custom_styles, map_scale=scale
  )

  ncol = layout.get("ncol", 1)
  track_items = []
  if track_color and main_tracks:
    for trk in main_tracks:
      track_items.append(
          Line2D(
              z,
              z,
              color=trk["hex"],
              lw=2.3,
              label=_trunc_track_label(trk["name"], ncol),
          )
      )
    if flag_mode != "no":
      track_items.append(
          _FlagSymbol(strings.get("legend_start"), color="#ffffff")
      )
    for trk in (var_tracks or []):
      track_items.append(
          Line2D(
              z,
              z,
              color=trk["hex"],
              lw=2.1,
              ls=(0, (1.6, 1.3)),
              label=_trunc_track_label(trk["name"], ncol),
          )
      )
  else:
    track_items.append(
        Line2D(z, z, color="#d90429", lw=2.3, label=strings.get("legend_itinerary"))
    )
    if flag_mode != "no":
      track_items.append(
          _FlagSymbol(strings.get("legend_start"), color="#ffffff")
      )
    track_items.append(
        Line2D(
            z,
            z,
            color="#d90429",
            lw=2.1,
            ls=(0, (1.6, 1.3)),
            label=strings.get("legend_variant"),
        )
    )


  items = [
      *track_items,
      Line2D(
          z,
          z,
          color="#e60000",
          lw=1.8,
          alpha=0.55,
          label=strings.get("legend_hiking_route"),
      ),
      Line2D(
          z,
          z,
          color="#8e007a",
          lw=1.8,
          alpha=0.55,
          label=strings.get("legend_bike_route"),
      ),
      _legend_road("#e890a0", 2.0, 2.8, strings.get("legend_motorway")),
      _legend_road(
          "#e890a0",
          2.0,
          2.8,
          strings.get("legend_motorway_tunnel"),
          ls=(0, (2, 2)),
          alpha=0.75,
      ),
      _legend_road("#fff65c", 1.7, 2.4, strings.get("legend_major_road")),
      _legend_road(
          "#fff65c",
          1.7,
          2.4,
          strings.get("legend_major_road_tunnel"),
          ls=(0, (2, 2)),
          alpha=0.75,
      ),
      _legend_road("#ffffff", 1.0, 1.45, strings.get("legend_local_road")),
      _legend_road(
          "#ffffff",
          1.0,
          1.45,
          strings.get("legend_local_road_tunnel"),
          ls=(0, (2, 2)),
          alpha=0.75,
      ),
      _TrackNormSymbol(strings.get("legend_track_norm")),
      _TrackRoughSymbol(strings.get("legend_track_rough")),
      Line2D(
          z,
          z,
          color="#000000",
          lw=0.6,
          ls=(0, (2.5, 2.5)),
          label=strings.get("legend_footpath"),
      ),
      Line2D(
          z,
          z,
          color="#0054ff",
          lw=0.9,
          ls=(0, (2.5, 2.1)),
          label=strings.get("legend_cycleway"),
      ),
      _RailwaySymbol(strings.get("legend_railway")),
      _NationalBorderSymbol(strings.get("legend_national_border")),
      _AerialwaySymbol(strings.get("legend_aerialway")),
      _DamSymbol(strings.get("legend_dam")),
      Line2D(z, z, color="#5cc2d1", lw=0.9, label=strings.get("legend_waterway")),
      Line2D(
          z,
          z,
          color="#c85a00",
          lw=0.65,
          label=strings.get("legend_contour_major").format(dtmmain=dtmmain),
      ),
      Line2D(
          z,
          z,
          color="#d98a2b",
          lw=0.3,
          alpha=0.65,
          label=strings.get("legend_contour_minor").format(dtmsec=dtmsec),
      ),
      *c_lines,
      Patch(
          facecolor="#80ed99",
          alpha=0.35,
          edgecolor="#007f5f",
          linewidth=1.2,
          linestyle=(0, (5, 2, 1.5, 2)),
          label=strings.get("legend_park"),
      ),
      Patch(facecolor="#ace5b6", edgecolor="none", label=strings.get("legend_forest")),
      Patch(facecolor="#dff0cf", edgecolor="none", label=strings.get("legend_meadow")),
      Patch(
          facecolor="#f2fae3",
          edgecolor="#d8e2c8",
          label=strings.get("legend_farmland"),
      ),
      Patch(facecolor="#d8e8c8", edgecolor="none", label=strings.get("legend_scrub")),
      Patch(
          facecolor="#f7e7b4", edgecolor="#e0c989", label=strings.get("legend_sand")
      ),
      Patch(
          facecolor="#e0fbfc", edgecolor="#90e0ef", label=strings.get("legend_glacier")
      ),
      _SplitAreaSymbol(
          "#e6dedb", "#d1cdc9", "#a39d98", strings.get("legend_rock")
      ),
      Patch(
          facecolor="#bae8ff", edgecolor="#5cc2d1", label=strings.get("legend_water")
      ),
      CustomHatchedAreaSymbol(
          facecolor="#cdeef7",
          edgecolor="#7cc6de",
          linewidth=0.5,
          linestyle="-",
          alpha=1.0,
          hatch_angles=(45.0,),
          hatch_color="#3399bb",
          hatch_width=0.30,
          hatch_alpha=1.0,
          label=strings.get("legend_wetland"),
      ),
      Patch(
          facecolor="#d9f2d9",
          edgecolor="#52b788",
          label=strings.get("legend_sports"),
      ),
      Patch(facecolor="#c9d6c8", edgecolor="#6c757d", label=strings.get("legend_cemetery")),
      CustomHatchedAreaSymbol(
          facecolor="#d8c3c3" if not SHOW_MILITARY_DETAILS else "#f5d0d0",
          edgecolor="#c9184a",
          linewidth=0.75,
          linestyle=(0, (4, 2)),
          alpha=1.0,
          hatch_angles=(45.0,) if not SHOW_MILITARY_DETAILS else (),
          hatch_color="#c9184a",
          hatch_width=0.35,
          hatch_alpha=1.0,
          label=strings.get("legend_military"),
      ),
      Patch(facecolor="#c2995d", edgecolor="#2b2d42", label=strings.get("legend_building")),
      Patch(
          facecolor="#d1d1d1", edgecolor="none", label=strings.get("legend_urban")
      ),
      *c_areas,
      Line2D(
          z,
          z,
          marker=TOPO_MARKERS.get("church"),
          color="w",
          markeredgecolor="#000",
          markerfacecolor="#000",
          markersize=5.5,
          label=strings.get("legend_church"),
      ),
      Line2D(
          z,
          z,
          marker=TOPO_MARKERS.get("worship_other"),
          color="w",
          markeredgecolor="#000",
          markerfacecolor="#000",
          markersize=5.5,
          label=strings.get("legend_place_of_worship_other"),
      ),

      Line2D(
          z,
          z,
          marker=TOPO_MARKERS.get("train"),
          color="w",
          markeredgecolor="#000",
          markerfacecolor="#000",
          markersize=5.5,
          label=strings.get("legend_station"),
      ),
      Line2D(
          z,
          z,
          marker=TOPO_MARKERS.get("castle"),
          color="w",
          markeredgecolor="none",
          markeredgewidth=0.0,
          markerfacecolor="#000000",
          markersize=6.2,
          label=strings.get("legend_castle"),
      ),
      Line2D(
          z,
          z,
          marker="*",
          color="w",
          markerfacecolor="#000000",
          markeredgecolor="#000000",
          markersize=6.2,
          label=strings.get("legend_attraction"),
      ),
      _BoxSymbol("square", "#bf0000", "+"),
      _BoxSymbol("square", "#000000", "AIRPLANE"),
      Line2D(
          z,
          z,
          marker=TOPO_MARKERS.get("viewpoint"),
          color="w",
          markeredgecolor="#000",
          markersize=5.5,
          label=strings.get("legend_viewpoint"),
      ),
      Line2D(
          z,
          z,
          marker=TOPO_MARKERS.get("alpine_hut"),
          color="w",
          markerfacecolor="#bf0000",
          markeredgecolor="#bf0000",
          markersize=5.5,
          label=strings.get("legend_alpine_hut"),
      ),
      Line2D(
          z,
          z,
          marker=TOPO_MARKERS.get("golf"),
          color="w",
          markeredgecolor="#006100",
          markersize=5.5,
          label=strings.get("legend_golf"),
      ),
      Line2D(
          z,
          z,
          marker=TOPO_MARKERS.get("tent"),
          color="w",
          markeredgecolor="#000",
          markersize=5.5,
          label=strings.get("legend_camp_site"),
      ),
      Line2D(
          z,
          z,
          marker=TOPO_MARKERS.get("landfill"),
          color="w",
          markeredgecolor="#000",
          markersize=5.5,
          label=strings.get("legend_landfill"),
      ),
      Line2D(
          z,
          z,
          marker=TOPO_MARKERS.get("quarry"),
          color="w",
          markeredgecolor="#000",
          markersize=4.5,
          label=strings.get("legend_quarry"),
      ),
      Line2D(
          z,
          z,
          marker=TOPO_MARKERS.get("antenna"),
          color="w",
          markeredgecolor="#000",
          markersize=5.5,
          label=strings.get("legend_tower"),
      ),
      Line2D(
          z,
          z,
          marker=TOPO_MARKERS.get("wayside_cross"),
          color="w",
          markeredgecolor="#000",
          markersize=5,
          label=strings.get("legend_wayside_cross"),
      ),
      Line2D(
          z,
          z,
          marker="^",
          color="w",
          markerfacecolor="#000",
          markersize=4.5,
          label=strings.get("legend_peak"),
      ),
      Line2D(
          z,
          z,
          marker=TOPO_MARKERS.get("saddle"),
          color="w",
          markeredgecolor="#000",
          markersize=5.5,
          label=strings.get("legend_saddle"),
      ),
      _BoxSymbol("square", "#0054ff", "P"),
      Line2D(
          z,
          z,
          marker=TOPO_MARKERS.get("drop"),
          color="w",
          markerfacecolor="#0054ff",
          markeredgecolor="#0054ff",
          markersize=5,
          label=strings.get("legend_fountain"),
      ),
      Line2D(
          z,
          z,
          marker="o",
          color="w",
          markerfacecolor="none",
          markeredgecolor="#0054ff",
          markeredgewidth=1.05,
          markersize=4.5,
          label=strings.get("legend_spring"),
      ),
      Line2D(
          z,
          z,
          marker=TOPO_MARKERS.get("ford"),
          color="w",
          markeredgecolor="#0054ff",
          markersize=5,
          label=strings.get("legend_ford"),
      ),
      Line2D(
          z,
          z,
          marker=TOPO_MARKERS.get("cave"),
          color="w",
          markeredgecolor="#000",
          markersize=5,
          label=strings.get("legend_cave"),
      ),
      _BoxSymbol("circle", "#bf0000", "-"),
      Line2D(
          z,
          z,
          marker="o",
          color="w",
          markerfacecolor="#000",
          markersize=4,
          label=strings.get("legend_poi"),
      ),
      _BoxSymbol("circle", "#000000", "H"),
      *c_nodes,
  ]

  labels = []
  for v in items:
    if isinstance(v, _BoxSymbol):
      if v.letter == "+":
        labels.append(strings.get("legend_hospital"))
      elif v.letter == "P":
        labels.append(strings.get("legend_parking"))
      elif v.letter == "H":
        labels.append(strings.get("legend_helipad"))
      elif v.letter == "-":
        labels.append(strings.get("legend_gate"))
      elif v.letter == "AIRPLANE":
        labels.append(strings.get("legend_aerodrome"))
    elif isinstance(
        v,
        (
            _TrackNormSymbol,
            _TrackRoughSymbol,
            _AerialwaySymbol,
            _FlagSymbol,
            _RailwaySymbol,
            _FunicularSymbol,
            _DamSymbol,
            CustomHatchedAreaSymbol,
            CustomCompositeNodeSymbol,
            _NationalBorderSymbol,
            _SplitAreaSymbol,
        ),
    ):
      labels.append(v.label)
    else:
      labels.append(v.get_label())

  legend_h_pt = max(1.0, layout.get("h_mm") * 72.0 / 25.4)
  y_cursor = 0.994

  ax_l.text(0.0, y_cursor, map_title, fontsize=9.0, fontweight="bold", va="top")
  y_cursor -= (9.0 * 1.45) / legend_h_pt

  # Format map scale using the language-specific thousands separator (defaults to ",")
  sep = strings.get("thousands_sep", ",")
  scale_str = f"{scale:,}".replace(",", sep)

  ax_l.text(
      0.0,
      y_cursor,
      f"{strings.get('scale_prefix')}{scale_str}",
      fontsize=7.2,
      fontweight="bold",
      va="top",
  )
  y_cursor -= (7.2 * 1.45) / legend_h_pt

  meta_info = []
  if author:
    meta_info.append(f"{strings.get('author_prefix')} {author}")
  if date_str:
    meta_info.append(f"{strings.get('date_prefix')} {date_str}")

  if meta_info:
    ax_l.text(
        0.0,
        y_cursor,
        "  |  ".join(meta_info),
        fontsize=5.2,
        color="#222222",
        va="top",
    )
    y_cursor -= (5.2 * 1.65) / legend_h_pt
  else:
    y_cursor -= 4.0 / legend_h_pt

  y_legend = y_cursor

  ax_l.legend(
      handles=items,
      labels=labels,
      handler_map={
          _BoxSymbol: _HandlerBoxSymbol(),
          _TrackNormSymbol: _HandlerTrackNormSymbol(),
          _TrackRoughSymbol: _HandlerTrackRoughSymbol(),
          _AerialwaySymbol: _HandlerAerialwaySymbol(),
          _FlagSymbol: _HandlerFlagSymbol(),
          _RailwaySymbol: _HandlerRailwaySymbol(),
          _FunicularSymbol: _HandlerFunicularSymbol(),
          _DamSymbol: _HandlerDamSymbol(),
          CustomHatchedAreaSymbol: HandlerCustomHatchedArea(),
          CustomCompositeNodeSymbol: HandlerCustomCompositeNode(),
          _NationalBorderSymbol: _HandlerNationalBorderSymbol(),
          _SplitAreaSymbol: _HandlerSplitAreaSymbol(),
      },
      loc="upper left",
      bbox_to_anchor=(-0.02, y_legend),
      ncol=layout.get("ncol"),
      columnspacing=0.65,
      handlelength=1.4,
      handletextpad=0.45,
      frameon=False,
      fontsize=layout.get("font"),
      labelspacing=layout.get("spacing"),
  )

  credits = credits_text.strip() or strings.get("default_credits").format(
      version=version, dtmsec=dtmsec, utm=utm_label
  )

  credit_lines = [ln for ln in credits.splitlines() if ln.strip()]
  legend_h_pt = max(1.0, layout.get("h_mm") * 72.0 / 25.4)
  font_pt = 5.2
  line_step = (font_pt * 1.32) / legend_h_pt
  y_pos = 0.005

  for line in reversed(credit_lines):
    text_str, url_str = _parse_credit_line(line)
    is_explicit_url = text_str.startswith(("http:" + chr(47) + chr(47), "https:" + chr(47) + chr(47)))
    ax_l.text(
        0.0,
        y_pos,
        text_str,
        fontsize=font_pt,
        fontweight="bold" if is_explicit_url else "normal",
        color="#111111",
        va="bottom",
        url=url_str,
    )
    y_pos += line_step
