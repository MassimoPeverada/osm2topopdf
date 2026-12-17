import numpy as np
from topo_custom import draw_custom_lines
import math
import geopandas as gpd
import matplotlib.patheffects as path_effects
import pandas as pd
from shapely.geometry import LineString, MultiLineString
from shapely.ops import linemerge

# Set to True to render underground/tunnel railway tracks (dashed grey/white); False hides them by default
SHOW_TUNNEL_RAILWAY = False

# Extra bridge length in mm on paper (0.0 = exact OSM bridge nodes; try 0.25 - 0.50)
BRIDGE_EXTEND_MM = 0.3

def _col(df, name):
  return df[name] if name in df.columns else pd.Series(None, index=df.index)


CRT_ROAD_STYLES = [
    (
        "footpaths",
        lambda df: _col(df, "highway").isin(
            ["path", "footway", "steps", "bridleway", "via_ferrata"]
        ),
        "none",
        0,
        "#000000",
        0.55,
        (0, (2.5, 2.5)),
        1.0,
        35.0,
        35.1,
    ),
    (
        "cycleways",
        lambda df: _col(df, "highway") == "cycleway",
        "none",
        0,
        "#0054ff",
        0.85,
        (0, (2.5, 2.1)),
        1.0,
        36.0,
        36.1,
    ),
    (
        "service_roads",
        lambda df: _col(df, "highway") == "service",
        "#000000",
        1.0,
        "#ffffff",
        0.65,
        "-",
        1.0,
        40.0,
        46.0,
    ),
    (
        "minor_roads",
        lambda df: _col(df, "highway").isin([
            "unclassified",
            "residential",
            "living_street",
            "pedestrian",
        ]),
        "#000000",
        1.45,
        "#ffffff",
        1.0,
        "-",
        1.0,
        40.0,
        46.0,
    ),
    (
        "tertiary_roads",
        lambda df: _col(df, "highway").isin(["tertiary", "tertiary_link"]),
        "#000000",
        2.0,
        "#ffffff",
        1.4,
        "-",
        1.0,
        40.0,
        46.0,
    ),
    (
        "secondary_roads",
        lambda df: _col(df, "highway").isin(["secondary", "secondary_link"]),
        "#000000",
        2.3,
        "#fff65c",
        1.7,
        "-",
        1.0,
        40.0,
        47.0,
    ),
    (
        "primary_roads",
        lambda df: _col(df, "highway").isin([
            "primary",
            "primary_link",
            "trunk",
            "trunk_link",
        ]),
        "#000000",
        2.5,
        "#fff65c",
        1.9,
        "-",
        1.0,
        40.0,
        47.0,
    ),
    (
        "motorways",
        lambda df: _col(df, "highway").isin(["motorway", "motorway_link"]),
        "#000000",
        3.1,
        "#e890a0",
        2.3,
        "-",
        1.0,
        40.0,
        49.0,
    ),
]

def _generate_parallels(gdf, distance_m):
  geoms_left = []
  geoms_right = []
  for geom in gdf.geometry:
    if geom is None or geom.is_empty:
      continue
    g_left = geom.parallel_offset(distance_m, "left", join_style=2)
    g_right = geom.parallel_offset(distance_m, "right", join_style=2)
    if not g_left.is_empty:
      geoms_left.append(g_left)
    if not g_right.is_empty:
      geoms_right.append(g_right)
  gs_left = (
      gpd.GeoSeries(geoms_left, crs=gdf.crs)
      if geoms_left
      else gpd.GeoSeries([], crs=gdf.crs)
  )
  gs_right = (
      gpd.GeoSeries(geoms_right, crs=gdf.crs)
      if geoms_right
      else gpd.GeoSeries([], crs=gdf.crs)
  )
  return gs_left, gs_right

def _safe_linemerge(geom):
  if geom is None or geom.is_empty:
    return geom
  if isinstance(geom, LineString):
    return geom
  return linemerge(geom)

def _extend_bridge_along_roads(brdg_geom, norm_geom, ext_m):
  if (
      ext_m <= 0.0
      or brdg_geom is None
      or brdg_geom.is_empty
      or norm_geom is None
      or norm_geom.is_empty
  ):
    return brdg_geom
  merged = _safe_linemerge(brdg_geom)
  parts = (
      list(merged.geoms)
      if isinstance(merged, MultiLineString)
      else ([merged] if isinstance(merged, LineString) else [])
  )
  end_buffers = []
  for ls in parts:
    coords = list(ls.coords)
    if len(coords) >= 2:
      end_buffers.append(LineString([coords[0], coords[0]]).buffer(ext_m))
      end_buffers.append(LineString([coords[-1], coords[-1]]).buffer(ext_m))
  if not end_buffers:
    return brdg_geom
  from shapely.ops import unary_union
  stubs = norm_geom.intersection(unary_union(end_buffers))
  if stubs.is_empty:
    return brdg_geom
  return unary_union([brdg_geom, stubs])


def _clip_track_bridges_at_junctions(brdg_gdf, road_polys_with_nodes):
  if brdg_gdf.empty or not road_polys_with_nodes:
    return brdg_gdf.geometry
  from shapely.ops import unary_union
  result_geoms = list()
  for geom in brdg_gdf.geometry:
    if geom is None or geom.is_empty:
      continue
    parts = (
        list(geom.geoms)
        if isinstance(geom, MultiLineString)
        else ([geom] if isinstance(geom, LineString) else list())
    )
    for ls in parts:
      coords = list(ls.coords)
      if len(coords) < 2:
        continue
      end_keys = {
          (round(coords[0][0], 2), round(coords[0][1], 2)),
          (round(coords[-1][0], 2), round(coords[-1][1], 2)),
      }
      cutters = [
          poly for poly, nodes in road_polys_with_nodes if not end_keys.isdisjoint(nodes)
      ]
      if cutters:
        diff = ls.difference(unary_union(cutters))
        if not diff.is_empty:
          result_geoms.append(diff)
      else:
        result_geoms.append(ls)
  return gpd.GeoSeries(result_geoms, crs=brdg_gdf.crs)


def _draw_topo_tracks(ax, lines, is_tunnel, is_bridge, scale=25000, symscale=1.0):
  # Half-offset of 0.20 mm on paper -> total track width 0.40 mm (as in TOPO)
  mm_to_m = (symscale * float(scale)) / 1000.0
  offset_m = 0.20 * mm_to_m
  is_track = _col(lines, "highway") == "track"
  is_rough = is_track & _col(lines, "tracktype").isin(["grade4", "grade5"])
  is_norm = is_track & (~_col(lines, "tracktype").isin(["grade4", "grade5"]))

  road_polys_with_nodes = list()
  for _, filter_fn, col_b, lw_b, _, _, _, _, _, _ in CRT_ROAD_STYLES:
    if col_b == "none":
      continue
    r_surf = lines[filter_fn(lines) & (~is_tunnel) & (~is_bridge)]
    if r_surf.empty:
      continue
    half_w = max(0.05, (lw_b * 0.5 - 0.08) * mm_to_m)
    for geom in r_surf.geometry:
      if geom is None or geom.is_empty:
        continue
      parts = (
          list(geom.geoms)
          if isinstance(geom, MultiLineString)
          else ([geom] if isinstance(geom, LineString) else list())
      )
      for ls in parts:
        coords = list(ls.coords)
        if len(coords) >= 2:
          ep_set = {
              (round(coords[0][0], 2), round(coords[0][1], 2)),
              (round(coords[-1][0], 2), round(coords[-1][1], 2)),
          }
          road_polys_with_nodes.append((ls.buffer(half_w, cap_style=1), ep_set))

  def _plot_track_group(gdf_sub, rough_flag, z_par, z_fill):
    if gdf_sub.empty:
      return
    gdf_sub.plot(
        ax=ax, color="#ffffff", linewidth=0.65 * symscale, capstyle="butt", zorder=z_fill
    )
    gs_left, gs_right = _generate_parallels(gdf_sub, offset_m)
    ls_left = (0, (2.6, 1.8)) if rough_flag else "-"
    ls_right = (0, (2.6, 1.8)) if rough_flag else (0, (2.8, 1.8))
    if not gs_left.empty:
      gs_left.plot(
          ax=ax,
          color="#000000",
          linewidth=0.40 * symscale,
          linestyle=ls_left,
          capstyle="butt",
          zorder=z_par,
      )
    if not gs_right.empty:
      gs_right.plot(
          ax=ax,
          color="#000000",
          linewidth=0.40 * symscale,
          linestyle=ls_right,
          capstyle="butt",
          zorder=z_par,
      )

  rough_surf = lines[is_rough & (~is_tunnel) & (~is_bridge)]
  rough_brdg = lines[is_rough & (~is_tunnel) & is_bridge]
  rough_tunn = lines[is_rough & is_tunnel]
  _plot_track_group(rough_surf, True, 40.0, 46.0)
  if not rough_brdg.empty:
    clipped_rb = _clip_track_bridges_at_junctions(rough_brdg, road_polys_with_nodes)
    _plot_track_group(clipped_rb, True, 54.0, 54.1)
  if not rough_tunn.empty:
    rough_tunn.plot(
        ax=ax,
        color="#666666",
        linewidth=0.85 * symscale,
        linestyle="--",
        alpha=0.75,
        zorder=37.0,
    )

  norm_surf = lines[is_norm & (~is_tunnel) & (~is_bridge)]
  norm_brdg = lines[is_norm & (~is_tunnel) & is_bridge]
  norm_tunn = lines[is_norm & is_tunnel]
  _plot_track_group(norm_surf, False, 40.0, 46.0)
  if not norm_brdg.empty:
    clipped_nb = _clip_track_bridges_at_junctions(norm_brdg, road_polys_with_nodes)
    _plot_track_group(clipped_nb, False, 54.0, 54.1)
  if not norm_tunn.empty:
    norm_tunn.plot(
        ax=ax,
        color="#666666",
        linewidth=0.95 * symscale,
        linestyle="--",
        alpha=0.75,
        zorder=38.0,
    )


def _detect_major_contours(df, major_step_m=100.0):
  if "contour_ext" in df.columns:
    has_ext = df["contour_ext"].isin(["elevation_major", "elevation_minor"])
    if has_ext.any():
      return df["contour_ext"] == "elevation_major"
  is_main = pd.Series(False, index=df.index)
  step = max(1, int(round(float(major_step_m))))
  for col in ("ele", "elevation"):
    if col in df.columns:
      elevs = pd.to_numeric(df[col], errors="coerce")
      is_main = is_main | (elevs.notna() & ((elevs.round() % step) == 0))
  return is_main


def _extract_elevation_text(row):
  for col in ("ele", "elevation", "name"):
    val = row.get(col)
    if val is not None and pd.notna(val):
      num = pd.to_numeric(val, errors="coerce")
      if pd.notna(num):
        return f"{int(round(float(num)))}"
  return ""


def _label_major_contours(ax, c_pri, utm_bbox):
  xmin, ymin, xmax, ymax = utm_bbox.bounds
  margin = 180.0
  placed_points = []
  min_dist_sq = 450.0 * 450.0
  repeat_step = 1400.0

  for _, row in c_pri.iterrows():
    text = _extract_elevation_text(row)
    if not text:
      continue
    geom = row.geometry
    if geom is None or geom.is_empty:
      continue

    parts = (
        list(geom.geoms)
        if isinstance(geom, MultiLineString)
        else ([geom] if isinstance(geom, LineString) else [])
    )

    for ls in parts:
      length = ls.length
      if length < 260.0:
        continue

      n_lbl = max(1, int(length // repeat_step))
      for k in range(n_lbl):
        dist = length * (k + 0.5) / n_lbl
        pt = ls.interpolate(dist)
        px, py = pt.x, pt.y

        if (
            px < xmin + margin
            or px > xmax - margin
            or py < ymin + margin
            or py > ymax - margin
        ):
          continue

        if any(
            (px - ox) ** 2 + (py - oy) ** 2 < min_dist_sq
            for ox, oy in placed_points
        ):
          continue

        p_prev = ls.interpolate(max(0.0, dist - 20.0))
        p_next = ls.interpolate(min(length, dist + 20.0))
        dx = p_next.x - p_prev.x
        dy = p_next.y - p_prev.y
        if dx == 0.0 and dy == 0.0:
          ang = 0.0
        else:
          ang = math.degrees(math.atan2(dy, dx))
          if ang > 90.0:
            ang -= 180.0
          elif ang < -90.0:
            ang += 180.0

        txt = ax.text(
            px,
            py,
            text,
            fontsize=4.6,
            fontweight="bold",
            color="#7a3500",
            ha="center",
            va="center",
            rotation=ang,
            rotation_mode="anchor",
            zorder=17,
        )
        txt.set_path_effects([
            path_effects.Stroke(linewidth=1.4, foreground="#ffffff", alpha=0.82),
            path_effects.Normal(),
        ])
        placed_points.append((px, py))

# National / international borders (boundary=administrative + admin_level=2)
def _draw_national_borders(ax, lines, scale=25000, symscale=1.0):
  """Draw international/national borders (admin_level=2) with a wide light-grey halo and dark-grey dash-cross line."""
  borders = lines[
      (_col(lines, "boundary") == "administrative")
      & (_col(lines, "admin_level").astype(str).str.strip() == "2")
  ]
  if borders.empty:
    return

  merged = _safe_linemerge(borders.geometry.unary_union)
  if merged is None or merged.is_empty:
    return

  gs_borders = gpd.GeoSeries([merged], crs=borders.crs)
  gs_borders.plot(
      ax=ax,
      color="#8a8a8a",
      linewidth=4.6 * symscale,
      alpha=0.28,
      capstyle="round",
      joinstyle="round",
      zorder=57.0,
  )

  mm_to_m = (float(scale) * symscale) / 1000.0
  dash_len = 2.6 * mm_to_m
  gap_len = 1.15 * mm_to_m
  cross_half = 0.55 * mm_to_m

  parts = (
      list(merged.geoms)
      if isinstance(merged, MultiLineString)
      else ([merged] if isinstance(merged, LineString) else [])
  )
  dash_geoms = []
  cross_geoms = []

  for ls in parts:
    coords = np.asarray(ls.coords, dtype=np.float64)
    if len(coords) < 2:
      continue
    seg_lens = np.hypot(np.diff(coords[:, 0]), np.diff(coords[:, 1]))
    s = np.concatenate(([0.0], np.cumsum(seg_lens)))
    total_s = s[-1]
    if total_s <= 0.0:
      continue

    pos = 0.0
    while pos < total_s:
      s1 = min(pos + dash_len, total_s)
      if s1 - pos > 0.2 * mm_to_m:
        p0 = ls.interpolate(pos)
        p1 = ls.interpolate(s1)
        idx_mid = np.where((s > pos) & (s < s1))[0]
        pts = (
            [(p0.x, p0.y)]
            + [(coords[i, 0], coords[i, 1]) for i in idx_mid]
            + [(p1.x, p1.y)]
        )
        dash_geoms.append(LineString(pts))
      pos = s1 + gap_len
      if pos >= total_s:
        break
      pt_c = ls.interpolate(pos)
      pa = ls.interpolate(max(0.0, pos - 0.5))
      pb = ls.interpolate(min(total_s, pos + 0.5))
      dx, dy = pb.x - pa.x, pb.y - pa.y
      norm = math.hypot(dx, dy)
      if norm > 0.0:
        ux, uy = dx / norm, dy / norm
        nx, ny = -uy, ux
        cx, cy = pt_c.x, pt_c.y
        cross_geoms.append(
            LineString([
                (cx - ux * cross_half, cy - uy * cross_half),
                (cx + ux * cross_half, cy + uy * cross_half),
            ])
        )
        cross_geoms.append(
            LineString([
                (cx - nx * cross_half, cy - ny * cross_half),
                (cx + nx * cross_half, cy + ny * cross_half),
            ])
        )
      pos += gap_len

  if dash_geoms:
    gpd.GeoSeries(dash_geoms, crs=borders.crs).plot(
        ax=ax,
        color="#2b2b2b",
        linewidth=0.85 * symscale,
        capstyle="butt",
        zorder=57.1,
    )
  if cross_geoms:
    gpd.GeoSeries(cross_geoms, crs=borders.crs).plot(
        ax=ax,
        color="#2b2b2b",
        linewidth=0.80 * symscale,
        capstyle="butt",
        zorder=57.1,
    )



def draw_lines_and_contours(
    ax,
    lines,
    gdf_contours,
    utm_bbox,
    scale=25000,
    major_step_m=100.0,
    symscale=1.0,
    custom_styles=None,
):
  if gdf_contours is not None and not gdf_contours.empty:
    c_clip = gpd.clip(gdf_contours, utm_bbox)
    if not c_clip.empty:
      has_contour_tag = (
          (_col(c_clip, "contour") == "elevation")
          | _col(c_clip, "contour_ext").isin(["elevation_major", "elevation_minor"])
      )
      c_clip = c_clip[has_contour_tag]
    if not c_clip.empty:
      is_main = _detect_major_contours(c_clip, major_step_m=major_step_m)
      c_sec = c_clip[~is_main]
      c_pri = c_clip[is_main]
      if not c_sec.empty:
        c_sec.plot(
            ax=ax, color="#d98a2b", linewidth=0.25, alpha=0.55, zorder=15
        )
      if not c_pri.empty:
        c_pri.plot(
            ax=ax, color="#c85a00", linewidth=0.60, alpha=0.80, zorder=16
        )
        _label_major_contours(ax, c_pri, utm_bbox)

  if lines.empty:
    return

  custom_mask = draw_custom_lines(
      ax, lines, custom_styles, map_scale=scale, symscale=symscale
  )
  if custom_mask is not None and custom_mask.any():
    lines = lines.loc[~custom_mask]
    if lines.empty:
      return


  rivers = lines[_col(lines, "waterway").isin(["river", "canal"])]
  if not rivers.empty:
    rivers.plot(ax=ax, color="#247ba0", linewidth=2.2 * symscale, zorder=18.1)
    rivers.plot(ax=ax, color="#72d6ff", linewidth=1.6 * symscale, zorder=18.2)

  streams = lines[_col(lines, "waterway") == "stream"]
  if not streams.empty:
    streams.plot(ax=ax, color="#5cc2d1", linewidth=0.85 * symscale, zorder=18.05)

  ditches = lines[_col(lines, "waterway").isin(["drain", "ditch"])]
  if not ditches.empty:
    ditches.plot(
        ax=ax,
        color="#5cc2d1",
        linewidth=0.45 * symscale,
        linestyle=(0, (3, 1.5)),
        zorder=18.0,
    )

  runways = lines[_col(lines, "aeroway") == "runway"]
  if not runways.empty:
    runways.plot(ax=ax, color="#555555", linewidth=3.5 * symscale, zorder=39)

  route_h = lines[_col(lines, "route") == "hiking"]
  if not route_h.empty:
    merged_h = _safe_linemerge(route_h.geometry.unary_union)
    gpd.GeoSeries([merged_h], crs=route_h.crs).plot(
        ax=ax,
        color="#e60000",
        linewidth=2.2 * symscale,
        alpha=0.38,
        capstyle="butt",
        joinstyle="round",
        zorder=55,
    )

  route_b = lines[_col(lines, "route").isin(["bicycle", "mtb"])]
  if not route_b.empty:
    merged_b = _safe_linemerge(route_b.geometry.unary_union)
    gpd.GeoSeries([merged_b], crs=route_b.crs).plot(
        ax=ax,
        color="#8e007a",
        linewidth=2.2 * symscale,
        alpha=0.38,
        capstyle="butt",
        joinstyle="round",
        zorder=55.1,
    )

  is_tunnel = _col(lines, "tunnel").isin(["yes", "building_passage"])
  b_val = _col(lines, "bridge").fillna("").astype(str).str.strip().str.lower()
  is_bridge = (b_val != "") & (b_val != "no")
  _draw_topo_tracks(ax, lines, is_tunnel, is_bridge, scale=scale, symscale=symscale)

  for (
      _,
      filter_fn,
      col_b,
      lw_b,
      col_f,
      lw_f,
      ls,
      alpha,
      zord_b,
      zord_f,
  ) in CRT_ROAD_STYLES:
    mask = filter_fn(lines)
    norm = lines[mask & (~is_tunnel) & (~is_bridge)]
    brdg = lines[mask & (~is_tunnel) & is_bridge]
    tunn = lines[mask & is_tunnel]

    if not norm.empty:
      if col_b != "none":
        norm_u = gpd.GeoSeries([norm.geometry.unary_union], crs=norm.crs)
        norm_u.plot(
            ax=ax,
            color=col_b,
            linewidth=lw_b * symscale,
            capstyle="round",
            joinstyle="round",
            zorder=zord_b,
        )
        norm_u.plot(
            ax=ax,
            color=col_f,
            linewidth=lw_f * symscale,
            linestyle=ls,
            alpha=alpha,
            capstyle="round",
            joinstyle="round",
            zorder=zord_f,
        )
      else:
        norm.plot(
            ax=ax,
            color=col_f,
            linewidth=lw_f * symscale,
            linestyle=ls,
            alpha=alpha,
            zorder=zord_f,
        )

    if not brdg.empty:
      z_brdg_b = 54.0
      z_brdg_f = 54.0 + (zord_f - 45.0) * 0.1
      if col_b != "none":
        ext_m = (BRIDGE_EXTEND_MM * symscale * float(scale)) / 1000.0
        norm_geom = norm.geometry.unary_union if not norm.empty else None
        brdg_geom = _extend_bridge_along_roads(
            brdg.geometry.unary_union, norm_geom, ext_m
        )
        brdg_u = gpd.GeoSeries([brdg_geom], crs=brdg.crs)
        brdg_u.plot(
            ax=ax,
            color=col_b,
            linewidth=lw_b * symscale,
            capstyle="butt",
            joinstyle="round",
            zorder=z_brdg_b,
        )
        brdg_u.plot(
            ax=ax,
            color=col_f,
            linewidth=lw_f * symscale,
            linestyle=ls,
            alpha=alpha,
            capstyle="projecting",
            joinstyle="round",
            zorder=z_brdg_f,
        )
      else:
        brdg.plot(
            ax=ax,
            color=col_f,
            linewidth=lw_f * symscale,
            linestyle=ls,
            alpha=alpha,
            capstyle="butt",
            zorder=z_brdg_f,
        )

    if not tunn.empty:
      tunn.plot(
          ax=ax,
          color="#666666",
          linewidth=max(lw_f, 1.0) * symscale,
          linestyle="--",
          alpha=0.75,
          zorder=zord_b,
      )

  railways = lines[
      _col(lines, "railway").isin(["rail", "narrow_gauge", "light_rail"])
  ]
  if not railways.empty:
    t_val = _col(railways, "tunnel").fillna("").astype(str).str.strip().str.lower()
    c_val = _col(railways, "covered").fillna("").astype(str).str.strip().str.lower()
    rail_tunnel = ((t_val != "") & (t_val != "no")) | (
        (c_val != "") & (c_val != "no")
    )
    rail_norm = railways[~rail_tunnel]
    rail_tunn = railways[rail_tunnel]

    if not rail_norm.empty:
      rail_norm.plot(
          ax=ax,
          color="#000000",
          linewidth=1.45 * symscale,
          capstyle="butt",
          zorder=52,
      )
      rail_norm.plot(
          ax=ax,
          color="#ffffff",
          linewidth=0.90 * symscale,
          linestyle=(0, (3.2, 3.2)),
          capstyle="butt",
          zorder=52.1,
      )

    if SHOW_TUNNEL_RAILWAY and not rail_tunn.empty:
      rail_tunn.plot(
          ax=ax,
          color="#666666",
          linewidth=1.35 * symscale,
          linestyle="--",
          alpha=0.75,
          zorder=52,
      )
      rail_tunn.plot(
          ax=ax,
          color="#ffffff",
          linewidth=0.80 * symscale,
          linestyle=(0, (3.2, 3.2)),
          alpha=0.85,
          zorder=52.1,
      )

  aerialways = lines[
      (_col(lines, "aerialway").notna() & (_col(lines, "aerialway") != "no"))
      | (_col(lines, "railway") == "funicular")
  ]
  if not aerialways.empty:
    aerialways.plot(ax=ax, color="#000000", linewidth=0.65 * symscale, zorder=53)
    aerialways.plot(
        ax=ax,
        color="#000000",
        linewidth=2.3 * symscale,
        linestyle=(0, (0.7, 5.5)),
        zorder=53.1,
    )

  dams_l = lines[
      _col(lines, "waterway").isin(["dam", "weir"])
      | (_col(lines, "man_made").isin(["dam", "weir"]))
  ]
  if not dams_l.empty:
    dams_l.plot(
        ax=ax,
        color="#000000",
        linewidth=1.1 * symscale,
        capstyle="butt",
        zorder=34,
    )
    offset_dam_m = (0.35 * symscale * float(scale)) / 1000.0
    _, gs_downstream = _generate_parallels(dams_l, offset_dam_m)
    if not gs_downstream.empty:
      gs_downstream.plot(
          ax=ax,
          color="#000000",
          linewidth=1.5 * symscale,
          linestyle=(0, (1.2, 2.4)),
          capstyle="butt",
          zorder=34.1,
      )

  _draw_national_borders(ax, lines, scale=scale, symscale=symscale)
