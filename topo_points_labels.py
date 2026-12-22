import math

from topo_classifier import classify_feature
from topo_custom import match_custom_area, match_custom_line, match_custom_node
from topo_labels_config import (
    KHARTUM_RULES,
    TOPO_FONT_STYLES,
    load_label_overrides,
)
import matplotlib.patheffects as PathEffects
from shapely.geometry import box
from matplotlib.font_manager import FontProperties
from matplotlib.patches import FancyBboxPatch
from matplotlib.textpath import TextPath

LABEL_DEDUP_RADIUS_M = 400.0
LABEL_COLLISION_PAD_X_PT = 1.1
LABEL_COLLISION_PAD_Y_PT = 1.1

def draw_points_and_labels(
    ax,
    points,
    lines,
    polygons,
    scale,
    map_bbox=None,
    overrides_path="labels.txt",
    symscale=1.0,
    flag_pts=None,
    custom_styles=None,
):
  txt_overrides, custom_prio = load_label_overrides(overrides_path)
  candidates = []

  edge_margin_m = (1.2 * scale) / 1000.0
  inner_area = (
      map_bbox.buffer(-edge_margin_m)
      if map_bbox is not None
      else None
  )

  for is_node, gdf in ((True, points), (False, polygons), (False, lines)):
    if gdf is None or gdf.empty:
      continue
    for _, row in gdf.iterrows():
      custom_rule = None
      custom_col = None
      custom_ecol = None
      custom_bg_marker = None
      custom_bg_col = None
      custom_lbl_style = {}
      if custom_styles:
        if is_node:
          custom_rule = match_custom_node(row, custom_styles, map_scale=scale)
        elif row.geometry.geom_type in ("Polygon", "MultiPolygon"):
          custom_rule = match_custom_area(row, custom_styles, map_scale=scale)
          if custom_rule is None:
            custom_rule = match_custom_node(row, custom_styles, map_scale=scale)
        else:
          custom_rule = match_custom_line(row, custom_styles, map_scale=scale)

      if custom_rule is not None:
        custom_lbl_style = {
            "label_size": custom_rule.get("label_size"),
            "label_color": custom_rule.get("label_color"),
            "label_weight": custom_rule.get("label_weight"),
            "label_bg": custom_rule.get("label_bg"),
            "label_border_color": custom_rule.get("label_border_color"),
            "label_border_width": custom_rule.get("label_border_width"),
        }

      if custom_rule is not None:
        cat = custom_rule.get("id")
        if is_node or (
            row.geometry.geom_type in ("Polygon", "MultiPolygon")
            and "marker" in custom_rule
        ):
          t1 = (
              str(row.get("clean_name", "")).strip()
              if custom_rule.get("show_label")
              else ""
          )
          ele_v = str(row.get("ele", "")).strip() if "ele" in row.index else ""
          t2 = f"{ele_v} m" if (t1 and ele_v and ele_v.lower() != "nan") else ""
          prio = custom_rule.get("priority")
          font_code = custom_rule.get("font")
          marker = custom_rule.get("marker")
          msize = custom_rule.get("size")
          has_icon = marker is not None
          custom_col = custom_rule.get("color")
          custom_ecol = custom_rule.get("edgecolor")
          custom_bg_marker = custom_rule.get("bg_marker")
          custom_bg_col = custom_rule.get("bg_color")
        elif row.geometry.geom_type in ("Polygon", "MultiPolygon"):
          t1 = (
              str(row.get("clean_name", "")).strip()
              if custom_rule.get("show_label")
              else ""
          )
          t2 = ""
          prio = custom_rule.get("priority")
          font_code = custom_rule.get("font")
          marker = None
          msize = 0
          has_icon = False
        else:
          fld = custom_rule.get("label_field", "name")
          raw_lbl = (
              row.get("ref", "")
              if fld == "ref"
              else row.get("clean_name", "")
          )
          t1 = str(raw_lbl).strip() if custom_rule.get("show_label") else ""
          if t1.lower() == "nan" or row.geometry.length < 200:
            t1 = ""
          t2 = ""
          prio = custom_rule.get("priority")
          font_code = custom_rule.get("font")
          marker = None
          msize = 0
          has_icon = False
      else:
        cat, t1, t2 = classify_feature(row, is_node)
        if cat not in KHARTUM_RULES:
          continue

        prio, font_code, marker, msize, has_icon = KHARTUM_RULES.get(cat)
        if cat == "amenity_place_of_worship":
          t1_low = t1.lower()
          prio = (
              122
              if ("parrocchia" in t1_low or "parish" in t1_low)
              else (121 if ("chiesa" in t1_low or "church" in t1_low) else 120)
          )
        if (
            cat == "boundary_protected_area"
            and hasattr(row.geometry, "area")
            and row.geometry.area > 5000000
        ):
          font_code = "Text12G"
      if t1 in custom_prio:
        prio = custom_prio.get(t1)
      if not has_icon and not t1 and not t2:
        continue

      geom = row.geometry
      if inner_area is not None and geom.geom_type in (
          "Polygon",
          "MultiPolygon",
          "LineString",
          "MultiLineString",
      ):
        geom_clip = geom.intersection(inner_area)
        if not geom_clip.is_empty:
          geom = geom_clip

      pt = (
          geom.interpolate(0.5, normalized=True)
          if geom.geom_type in ("LineString", "MultiLineString")
          else (
              geom.representative_point()
              if geom.geom_type in ("Polygon", "MultiPolygon")
              else geom
          )
      )
      x, y = pt.x, pt.y

      for mod in txt_overrides:
        if t1 == mod.get("name") and (
            not mod.get("icon") or mod.get("icon") == cat
        ):
          x += mod.get("offsetlon")
          y += mod.get("offsetlat")
          if mod.get("setlon") != 0:
            x = mod.get("setlon")
          if mod.get("setlat") != 0:
            y = mod.get("setlat")
          if mod.get("replacename"):
            t1 = mod.get("replacename")

      member_hw = ""
      if "_member_highway" in row.index and row.get("_member_highway") is not None:
        val_hw = str(row.get("_member_highway")).strip().lower()
        if val_hw != "nan":
          member_hw = val_hw

      candidates.append({
          "cat": cat,
          "prio": prio,
          "x": x,
          "y": y,
          "t1": t1,
          "t2": t2,
          "font": font_code,
          "marker": marker,
          "msize": msize * (symscale ** 2),
          "has_icon": has_icon,
          "member_hw": member_hw,
          "custom_color": custom_col,
          "custom_edgecolor": custom_ecol,
          "custom_bg_marker": custom_bg_marker,
          "custom_bg_color": custom_bg_col,
          **custom_lbl_style,
      })

  candidates.sort(key=lambda c: c.get("prio"), reverse=True)
  dedup = []
  for item in candidates:
    if item.get("t1") and any(
        e.get("t1") == item.get("t1")
        and math.hypot(item.get("x") - e.get("x"), item.get("y") - e.get("y"))
        <= LABEL_DEDUP_RADIUS_M
        for e in dedup
    ):
      item["t1"], item["t2"] = "", ""
      if not item.get("has_icon"):
        continue
    dedup.append(item)

  occ_boxes = []
  if flag_pts:
    u = (1.1 * symscale * scale) / 1000.0
    flag_margin = 0.5 * u
    for sx, sy in flag_pts:
      occ_boxes.append(
          box(
              sx - flag_margin,
              sy - flag_margin,
              sx + 3.0 * u + flag_margin,
              sy + 4.2 * u + flag_margin,
          )
      )

  pt_to_m = (0.3527 * scale) / 1000.0
  drawn_count = 0

  for item in dedup:
    x, y = item.get("x"), item.get("y")
    fsize_base, fweight, fstyle, col = TOPO_FONT_STYLES.get(
        item.get("font"), TOPO_FONT_STYLES.get("Text4")
    )
    if item.get("label_size") is not None:
      fsize_base = item.get("label_size")
    if item.get("label_color"):
      col = item.get("label_color")
    if item.get("label_weight"):
      fweight = item.get("label_weight")
    elif item.get("label_bg"):
      fweight = "bold"
    fsize = fsize_base * symscale
    text = f"{item.get('t1')}\n{item.get('t2')}".strip()
    icon_box = None
    if item.get("has_icon") and item.get("marker"):
      r_m = (math.sqrt(item.get("msize")) * 0.45) * pt_to_m
      icon_box = box(x - r_m, y - r_m, x + r_m, y + r_m)
      if inner_area is not None and not inner_area.contains(icon_box):
        continue
      if any(icon_box.intersects(b) for b in occ_boxes):
        continue

    lines_txt = text.split("\n") if text else []
    num_lines = len(lines_txt)
    r_ic_m = (
        (math.sqrt(item.get("msize")) * 0.5) * pt_to_m
        if (item.get("has_icon") and item.get("marker"))
        else 0.0
    )

    if item.get("has_icon") and item.get("marker"):
      y_txt = y + r_ic_m + (0.4 * symscale * scale / 1000.0)
      va_align = "bottom"
    else:
      y_txt = y
      va_align = "center_baseline"

    has_custom_bg = bool(item.get("label_bg"))
    is_boxed = (
        has_custom_bg
        or (item.get("cat") in ("TextHiking3", "TextBike3", "TextRoad"))
        or (
            item.get("font")
            in ("TextHiking3", "Text4RBox", "Text4MBox", "TextBike3", "TextRoad")
        )
    )
    fp = FontProperties(family="sans-serif", weight=fweight, style=fstyle)
    tp_lbl = None
    bb_lbl = None
    text_box = None
    if text:
      tp_lbl = TextPath((0, 0), text, size=fsize, prop=fp)
      bb_lbl = tp_lbl.get_extents()
      w_m = (bb_lbl.width + LABEL_COLLISION_PAD_X_PT * symscale) * pt_to_m
      h_m = (bb_lbl.height + LABEL_COLLISION_PAD_Y_PT * symscale) * pt_to_m
      half_w = w_m * 0.5
      half_h = h_m * 0.5
      if va_align == "bottom":
        text_box = box(x - half_w, y_txt, x + half_w, y_txt + h_m)
      else:
        text_box = box(
            x - half_w, y_txt - half_h, x + half_w, y_txt + half_h
        )
      if (inner_area is not None and not inner_area.contains(text_box)) or any(
          text_box.intersects(b) for b in occ_boxes
      ):
        text, text_box = "", None

    if not (item.get("has_icon") and item.get("marker")) and not text:
      continue
    if icon_box:
      occ_boxes.append(icon_box)
    if text_box:
      occ_boxes.append(text_box)

    drawn_count += 1
    if item.get("has_icon") and item.get("marker"):
      cat_id = item.get("cat")
      m_sz = item.get("msize")
      if cat_id == "icon_parking":
        ax.scatter(
            x,
            y,
            marker="s",
            color="#0054ff",
            edgecolor="#ffffff",
            s=m_sz,
            zorder=110,
            linewidths=0.6 * symscale,
        )
        ax.text(
            x,
            y,
            "P",
            color="#ffffff",
            fontsize=4.6 * symscale,
            fontweight="bold",
            ha="center",
            va="center_baseline",
            zorder=111,
        )
      elif cat_id == "hospital":
        ax.scatter(
            x,
            y,
            marker="s",
            color="#bf0000",
            edgecolor="#ffffff",
            s=m_sz,
            zorder=110,
            linewidths=0.6 * symscale,
        )
        r_m = (math.sqrt(m_sz) * 0.28) * pt_to_m
        ax.plot(
            (x - r_m, x + r_m),
            (y, y),
            color="#ffffff",
            linewidth=0.75 * symscale,
            solid_capstyle="butt",
            zorder=111,
        )
        ax.plot(
            (x, x),
            (y - r_m, y + r_m),
            color="#ffffff",
            linewidth=0.75 * symscale,
            solid_capstyle="butt",
            zorder=111,
        )
      elif cat_id == "helipad":
        ax.scatter(
            x,
            y,
            marker="o",
            color="#000000",
            edgecolor="#ffffff",
            s=m_sz,
            zorder=110,
            linewidths=0.6 * symscale,
        )
        ax.text(
            x,
            y,
            "H",
            color="#ffffff",
            fontsize=4.5 * symscale,
            fontweight="bold",
            ha="center",
            va="center_baseline",
            zorder=111,
        )
      elif cat_id in ("barrier_gate", "barrier"):
        s_ban = max(m_sz, 28.0 * (symscale ** 2))
        ax.scatter(
            x,
            y,
            marker="o",
            color="#bf0000",
            edgecolor="#ffffff",
            s=s_ban,
            zorder=110,
            linewidths=0.5 * symscale,
        )
        r_m = (math.sqrt(s_ban) * 0.27) * pt_to_m
        ax.plot(
            (x - r_m, x + r_m),
            (y, y),
            color="#ffffff",
            linewidth=0.85 * symscale,
            solid_capstyle="butt",
            zorder=111,
        )
      elif cat_id == "aerodrome":
        ax.scatter(
            x,
            y,
            marker="s",
            color="#000000",
            edgecolor="#ffffff",
            s=m_sz,
            zorder=110,
            linewidths=0.6 * symscale,
        )
        ax.scatter(
            x,
            y,
            marker=item.get("marker"),
            color="#ffffff",
            s=m_sz * 0.48,
            zorder=111,
            linewidths=0.1 * symscale,
        )
      elif cat_id == "spring":
        ax.scatter(
            x,
            y,
            marker="o",
            facecolors="none",
            edgecolors=col,
            s=m_sz,
            zorder=110,
            linewidths=1.05 * symscale,
        )
      else:
        bg_m = item.get("custom_bg_marker")
        bg_c = item.get("custom_bg_color")
        if bg_m and bg_c and bg_c.lower() != "none":
          ax.scatter(
              x,
              y,
              marker=bg_m,
              color=bg_c,
              edgecolor="#ffffff",
              s=m_sz,
              zorder=110,
              linewidths=0.5 * symscale,
          )
          ax.scatter(
              x,
              y,
              marker=item.get("marker"),
              color=item.get("custom_color") or "#ffffff",
              s=m_sz * 0.48,
              zorder=111,
              linewidths=0.1 * symscale,
          )
        else:
          c_ic = (
              item.get("custom_color")
              if item.get("custom_color")
              else ("#bf0000" if cat_id == "alpine_hut" else col)
          )
          ec_ic = item.get("custom_edgecolor")
          lw_ic = 0.0 if cat_id == "historic_castle" else 0.95 * symscale
          scatter_kw = dict(
              marker=item.get("marker"),
              color=c_ic,
              s=m_sz,
              zorder=110,
              linewidths=lw_ic,
          )
          if ec_ic and ec_ic.lower() != "none":
            scatter_kw["edgecolors"] = ec_ic
          ax.scatter(x, y, **scatter_kw)

    if text:
      if is_boxed:
        bb = bb_lbl
        glyph_w_m = bb.width * pt_to_m
        glyph_h_m = bb.height * pt_to_m

        is_compact_box = has_custom_bg or (
            item.get("font") in ("Text4RBox", "Text4MBox")
        )
        pad_x = (0.20 if is_compact_box else 0.28) * fsize * pt_to_m
        pad_y = (0.16 if is_compact_box else 0.22) * fsize * pt_to_m
        box_w = glyph_w_m + 2.0 * pad_x
        box_h = glyph_h_m + 2.0 * pad_y

        if va_align == "bottom":
          box_cy = y_txt + box_h * 0.5
        else:
          box_cy = y_txt

        # Centra verticalmente l'inchiostro reale dei glifi dentro il riquadro
        glyph_center_offset = (bb.y0 + bb.height * 0.5) * pt_to_m
        y_draw = box_cy - glyph_center_offset

        if has_custom_bg:
          bstyle = f"round,pad=0,rounding_size={0.18 * fsize * pt_to_m}"
          fcol = item.get("label_bg")
          raw_bc = item.get("label_border_color")
          bw_base = (
              item.get("label_border_width")
              if item.get("label_border_width") is not None
              else 0.45
          )
          if raw_bc and raw_bc.lower() in ("no", "none", "false", "0"):
            ecol, blw = "none", 0.0
          elif not raw_bc or raw_bc.lower() in ("yes", "auto", "true", "1"):
            ecol, blw = col, bw_base * symscale
          else:
            ecol, blw = raw_bc, bw_base * symscale
        elif item.get("font") == "Text4RBox":
          bstyle = f"round,pad=0,rounding_size={0.18 * fsize * pt_to_m}"
          fcol, ecol, blw = "#ff0000", "#ffffff", 0.45 * symscale
        elif item.get("font") == "Text4MBox":
          bstyle = f"round,pad=0,rounding_size={0.18 * fsize * pt_to_m}"
          fcol, ecol, blw = "#8e007a", "#ffffff", 0.45 * symscale
        elif item.get("cat") == "TextHiking3" or item.get("font") == "TextHiking3":
          bstyle = f"round,pad=0,rounding_size={0.18 * fsize * pt_to_m}"
          fcol, ecol, blw = "white", "#ff0000", 0.6 * symscale
        elif item.get("cat") == "TextBike3" or item.get("font") == "TextBike3":
          bstyle = f"round,pad=0,rounding_size={0.18 * fsize * pt_to_m}"
          fcol, ecol, blw = "#ffd166", "#8e007a", 0.6 * symscale
        else:  # TextRoad
          bstyle = "square,pad=0"
          is_yellow_road = item.get("member_hw") in (
              "primary",
              "primary_link",
              "trunk",
              "trunk_link",
              "secondary",
              "secondary_link",
          )
          fcol = "#fff65c" if is_yellow_road else "#ffffff"
          ecol, blw = "#000000", 0.5 * symscale

        patch = FancyBboxPatch(
            (x - box_w * 0.5, box_cy - box_h * 0.5),
            box_w,
            box_h,
            boxstyle=bstyle,
            facecolor=fcol,
            edgecolor=ecol,
            linewidth=blw,
            zorder=114,
        )
        ax.add_patch(patch)

        ax.text(
            x,
            y_draw,
            text,
            fontsize=fsize,
            fontweight=fweight,
            fontstyle=fstyle,
            color=col,
            ha="center",
            va="baseline",
            zorder=115,
        )
      else:
        t = ax.text(
            x,
            y_txt,
            text,
            fontsize=fsize,
            fontweight=fweight,
            fontstyle=fstyle,
            color=col,
            ha="center",
            va=va_align,
            zorder=115,
        )
        t.set_path_effects([
            PathEffects.withStroke(
                linewidth=1.4 * symscale, foreground="white"
            )
        ])

  print(
      f"  Labels/icons drawn: {drawn_count} (out of {len(dedup)} OSM candidates)",
      flush=True,
  )
