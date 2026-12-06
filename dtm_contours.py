import glob
import math
import os
import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
from pyproj import CRS, Transformer
from scipy.ndimage import binary_erosion, gaussian_filter
from shapely.geometry import LineString, box
from shapely.ops import transform as shp_transform

try:
  import tifffile
except ImportError:
  tifffile = None

_TIFF_EXTS = (".tif", ".tiff")


def _read_asc_header(f):
  header = {}
  for _ in range(6):
    line = f.readline()
    if not line:
      raise ValueError("Incomplete .asc file header.")
    parts = line.strip().split()
    if len(parts) < 2:
      raise ValueError(f"Invalid .asc header line: {line!r}")
    raw_key, raw_val = parts[:2]
    key = raw_key.lower()
    val_str = raw_val.replace(",", ".")
    if key in ("ncols", "nrows"):
      header[key] = int(float(val_str))
    else:
      header[key] = float(val_str)
  return header


def _resolve_dtm_list(dtm_path):
  exts = ("*.asc", "*.ASC", "*.tif", "*.TIF", "*.tiff", "*.TIFF")
  if os.path.isdir(dtm_path):
    files = []
    for pat in exts:
      files.extend(glob.glob(os.path.join(dtm_path, pat)))
    return sorted(list(dict.fromkeys(files)))
  if any(ch in dtm_path for ch in ("*", "?")):
    return sorted(glob.glob(dtm_path))
  if os.path.isfile(dtm_path):
    return [dtm_path]
  return []


def _find_prj_crs(dtm_file):
  base, _ = os.path.splitext(dtm_file)
  for ext in (".prj", ".PRJ"):
    prj_path = base + ext
    if os.path.isfile(prj_path):
      try:
        with open(prj_path, "r", encoding="utf-8", errors="ignore") as f:
          wkt = f.read().strip()
        if wkt:
          return CRS.from_wkt(wkt), prj_path
      except Exception as exc:
        print(
            f"[WARNING] Unreadable .prj file '{prj_path}': {exc}",
            flush=True,
        )
  return None, None


def _check_empirical_utm_congruence(tile, utm_epsg):
  x_mid = 0.5 * (tile["x0"] + tile["x_right"])
  y_mid = 0.5 * (tile["y0"] + tile["y_top"])
  name = os.path.basename(tile["path"])
  src_desc = "GeoTIFF tags or .prj file" if tile.get("fmt") == "tif" else ".prj file"

  if -180.0 <= x_mid <= 180.0 and -90.0 <= y_mid <= 90.0:
    return (
        f"[WARNING] DTM '{name}' has no {src_desc} and its coordinates "
        f"(X={x_mid:.4f}, Y={y_mid:.4f}) look like geographic degrees "
        f"(WGS84 / EPSG:4326) rather than projected {utm_epsg} meters."
    )

  if 1300000.0 <= x_mid <= 2800000.0 and 4000000.0 <= y_mid <= 5500000.0:
    return (
        f"[WARNING] DTM '{name}' has no {src_desc} and its coordinates "
        f"(X={int(x_mid)}, Y={int(y_mid)}) look like Italian Gauss-Boaga / "
        f"Monte Mario (EPSG:3003/3004) rather than {utm_epsg}."
    )

  if not (100000.0 <= x_mid <= 900000.0 and -10000000.0 <= y_mid <= 10000000.0):
    return (
        f"[WARNING] DTM '{name}' has no {src_desc} and its coordinates "
        f"(X={int(x_mid)}, Y={int(y_mid)}) fall outside standard UTM meter "
        f"bounds (possible feet units or local grid instead of {utm_epsg})."
    )

  return None


def _inspect_asc_tile(asc_path):
  with open(asc_path, "r", encoding="utf-8", errors="ignore") as f:
    hdr = _read_asc_header(f)
  ncols = hdr["ncols"]
  nrows = hdr["nrows"]
  cs = hdr["cellsize"]
  nodata = hdr.get("nodata_value", -9999.0)
  x0 = hdr["xllcenter"] if "xllcenter" in hdr else hdr["xllcorner"] + 0.5 * cs
  y0 = hdr["yllcenter"] if "yllcenter" in hdr else hdr["yllcorner"] + 0.5 * cs
  y_top = y0 + (nrows - 1) * cs
  x_right = x0 + (ncols - 1) * cs
  crs_obj, prj_path = _find_prj_crs(asc_path)
  return {
      "fmt": "asc",
      "path": asc_path,
      "ncols": ncols,
      "nrows": nrows,
      "cs": cs,
      "nodata": nodata,
      "x0": x0,
      "y0": y0,
      "y_top": y_top,
      "x_right": x_right,
      "flip_y": False,
      "crs": crs_obj,
      "crs_source": ".prj" if crs_obj else None,
      "prj_path": prj_path,
      "bbox": box(
          x0 - 0.5 * cs, y0 - 0.5 * cs, x_right + 0.5 * cs, y_top + 0.5 * cs
      ),
  }


def _extract_geotiff_crs(gt_tags, tif_path):
  if gt_tags:
    proj_code = gt_tags.get("ProjectedCSTypeGeoKey")
    if isinstance(proj_code, int) and 0 < proj_code < 32767:
      try:
        return CRS.from_epsg(proj_code), "GeoTIFF tags"
      except Exception:
        pass
    geog_code = gt_tags.get("GeographicTypeGeoKey")
    if isinstance(geog_code, int) and 0 < geog_code < 32767:
      try:
        return CRS.from_epsg(geog_code), "GeoTIFF tags"
      except Exception:
        pass
  crs_obj, prj_path = _find_prj_crs(tif_path)
  if crs_obj is not None:
    return crs_obj, ".prj"
  return None, None


def _inspect_tif_tile(tif_path):
  if tifffile is None:
    raise ImportError(
        "Library 'tifffile' is required to read GeoTIFF DTM files. "
        "Install it with: pip install tifffile imagecodecs"
    )
  with tifffile.TiffFile(tif_path) as tif:
    page = tif.pages.first
    shape = page.shape
    if len(shape) == 2:
      nrows, ncols = int(shape[0]), int(shape[1])
    elif len(shape) == 3:
      nrows, ncols = int(shape[0]), int(shape[1])
    else:
      raise ValueError(f"Unsupported GeoTIFF dimensions: {shape}")

    tags = page.tags
    gt_tags = getattr(page, "geotiff_tags", None) or getattr(tif, "geotiff_tags", None) or {}
    if not gt_tags and "GeoKeyDirectoryTag" in tags:
      gk = tags["GeoKeyDirectoryTag"].value
      if len(gk) >= 4:
        n_keys = int(gk[3])
        for k_i in range(n_keys):
          base_i = 4 + k_i * 4
          if base_i + 3 >= len(gk):
            break
          key_id, tiff_loc, count, val_off = int(gk[base_i]), int(gk[base_i + 1]), int(gk[base_i + 2]), int(gk[base_i + 3])
          if tiff_loc == 0 and count == 1:
            if key_id == 1025:
              gt_tags["GTRasterTypeGeoKey"] = val_off
            elif key_id == 2048:
              gt_tags["GeographicTypeGeoKey"] = val_off
            elif key_id == 3072:
              gt_tags["ProjectedCSTypeGeoKey"] = val_off

    is_area = True
    raster_type = gt_tags.get("GTRasterTypeGeoKey")
    if raster_type == 2:
      is_area = False

    if "ModelPixelScaleTag" in tags and "ModelTiepointTag" in tags:
      scale_vals = tags["ModelPixelScaleTag"].value
      tie_vals = tags["ModelTiepointTag"].value
      dx = float(scale_vals[0])
      dy = float(scale_vals[1])
      if dx <= 0.0 or dy <= 0.0:
        raise ValueError(f"Invalid pixel scale in GeoTIFF: ({dx}, {dy})")
      i_tie, j_tie = float(tie_vals[0]), float(tie_vals[1])
      x_tie, y_tie = float(tie_vals[3]), float(tie_vals[4])
      if is_area:
        x0 = x_tie - i_tie * dx + 0.5 * dx
        y_top = y_tie + j_tie * dy - 0.5 * dy
      else:
        x0 = x_tie - i_tie * dx
        y_top = y_tie + j_tie * dy
      flip_y = False
    elif "ModelTransformationTag" in tags:
      mat = tags["ModelTransformationTag"].value
      dx = abs(float(mat[0]))
      x_ul = float(mat[3])
      dy_signed = float(mat[5])
      dy = abs(dy_signed)
      y_ul = float(mat[7])
      if dx <= 0.0 or dy <= 0.0:
        raise ValueError("Invalid ModelTransformationTag scale in GeoTIFF.")
      if dy_signed < 0.0:
        flip_y = False
        x0 = x_ul + (0.5 * dx if is_area else 0.0)
        y_top = y_ul - (0.5 * dy if is_area else 0.0)
      else:
        flip_y = True
        x0 = x_ul + (0.5 * dx if is_area else 0.0)
        y_bottom = y_ul + (0.5 * dy if is_area else 0.0)
        y_top = y_bottom + (nrows - 1) * dy
    else:
      raise ValueError("Missing GeoTIFF georeferencing tags (ModelTiepoint/Scale).")

    nodata = None
    if "GDAL_NODATA" in tags:
      raw_nd = str(tags["GDAL_NODATA"].value).strip().rstrip("\x00")
      if raw_nd:
        try:
          nodata = float(raw_nd.replace(",", "."))
        except ValueError:
          nodata = None

    cs = dx
    x_right = x0 + (ncols - 1) * dx
    y0 = y_top - (nrows - 1) * dy
    crs_obj, crs_src = _extract_geotiff_crs(gt_tags, tif_path)

  return {
      "fmt": "tif",
      "path": tif_path,
      "ncols": ncols,
      "nrows": nrows,
      "cs": cs,
      "dx": dx,
      "dy": dy,
      "nodata": nodata,
      "x0": x0,
      "y0": y0,
      "y_top": y_top,
      "x_right": x_right,
      "flip_y": flip_y,
      "crs": crs_obj,
      "crs_source": crs_src,
      "prj_path": None,
      "bbox": box(
          x0 - 0.5 * dx, y0 - 0.5 * dy, x_right + 0.5 * dx, y_top + 0.5 * dy
      ),
  }
def _inspect_dtm_tile(dtm_file):
  if dtm_file.lower().endswith(_TIFF_EXTS):
    return _inspect_tif_tile(dtm_file)
  return _inspect_asc_tile(dtm_file)


def _crs_matches_target(src_crs, target_crs):
  if src_crs is None:
    return True
  if src_crs.equals(target_crs):
    return True
  src_epsg = src_crs.to_epsg()
  tgt_epsg = target_crs.to_epsg()
  if src_epsg and tgt_epsg and src_epsg == tgt_epsg:
    return True
  if src_epsg and tgt_epsg:
    if (32601 <= tgt_epsg <= 32660) and src_epsg == (25800 + (tgt_epsg - 32600)):
      return True
  return False


def _fill_asc_tile_into_mosaic(tile, q_xmin, q_ymin, q_xmax, q_ymax, ref, cs, c0_glob, r0_glob, z_sub):
  total_rows, total_cols = z_sub.shape
  t_cs = tile["cs"]
  r_start = max(0, int(math.floor((tile["y_top"] - q_ymax) / t_cs)))
  r_end = min(
      tile["nrows"] - 1, int(math.ceil((tile["y_top"] - q_ymin) / t_cs))
  )
  c_start = max(0, int(math.floor((q_xmin - tile["x0"]) / t_cs)))
  c_end = min(
      tile["ncols"] - 1, int(math.ceil((q_xmax - tile["x0"]) / t_cs))
  )
  if r_start > r_end or c_start > c_end:
    return

  with open(tile["path"], "r", encoding="utf-8", errors="ignore") as f:
    for _ in range(6 + r_start):
      if not f.readline():
        break

    for r_idx in range(r_start, r_end + 1):
      line = f.readline()
      if not line:
        break
      y_val = tile["y_top"] - r_idx * t_cs
      dst_r = int(round((ref["y_top"] - y_val) / cs)) - r0_glob
      if dst_r < 0 or dst_r >= total_rows:
        continue

      norm_line = line.replace(",", ".") if "," in line else line
      vals = np.fromstring(norm_line, sep=" ", dtype=np.float64)
      if vals.size < c_end + 1:
        continue

      row_slice = vals[slice(c_start, c_end + 1)]
      valid = np.isfinite(row_slice) & (~np.isclose(row_slice, tile["nodata"]))
      if not np.any(valid):
        continue

      x_vals = (
          tile["x0"] + np.arange(c_start, c_end + 1, dtype=np.float64) * t_cs
      )
      dst_cols = np.rint((x_vals - ref["x0"]) / cs).astype(int) - c0_glob
      in_bounds = (dst_cols >= 0) & (dst_cols < total_cols) & valid
      z_sub[dst_r, dst_cols[in_bounds]] = row_slice[in_bounds]


def _fill_tif_tile_into_mosaic(tile, q_xmin, q_ymin, q_xmax, q_ymax, ref, cs, c0_glob, r0_glob, z_sub):
  total_rows, total_cols = z_sub.shape
  dx = tile.get("dx", tile["cs"])
  dy = tile.get("dy", tile["cs"])

  r_start = max(0, int(math.floor((tile["y_top"] - q_ymax) / dy)))
  r_end = min(
      tile["nrows"] - 1, int(math.ceil((tile["y_top"] - q_ymin) / dy))
  )
  c_start = max(0, int(math.floor((q_xmin - tile["x0"]) / dx)))
  c_end = min(
      tile["ncols"] - 1, int(math.ceil((q_xmax - tile["x0"]) / dx))
  )
  if r_start > r_end or c_start > c_end:
    return

  arr = tifffile.imread(tile["path"])
  if arr.ndim == 3:
    arr = arr[:, :, 0]
  if tile.get("flip_y"):
    arr = np.flipud(arr)

  sub_arr = np.asarray(
      arr[slice(r_start, r_end + 1), slice(c_start, c_end + 1)],
      dtype=np.float64,
  )
  del arr

  nodata = tile.get("nodata")
  valid = np.isfinite(sub_arr)
  if nodata is not None and np.isfinite(nodata):
    valid = valid & (~np.isclose(sub_arr, nodata, rtol=1e-6, atol=1e-6))
  else:
    valid = valid & (sub_arr > -9990.0)

  if not np.any(valid):
    return

  x_vals = tile["x0"] + np.arange(c_start, c_end + 1, dtype=np.float64) * dx
  dst_cols = np.rint((x_vals - ref["x0"]) / cs).astype(int) - c0_glob
  col_ok = (dst_cols >= 0) & (dst_cols < total_cols)
  if not np.any(col_ok):
    return

  valid_cols = dst_cols[col_ok]
  sub_arr = sub_arr[:, col_ok]
  valid = valid[:, col_ok]

  for idx_r, r_idx in enumerate(range(r_start, r_end + 1)):
    row_valid = valid[idx_r]
    if not np.any(row_valid):
      continue
    y_val = tile["y_top"] - r_idx * dy
    dst_r = int(round((ref["y_top"] - y_val) / cs)) - r0_glob
    if dst_r < 0 or dst_r >= total_rows:
      continue
    z_sub[dst_r, valid_cols[row_valid]] = sub_arr[idx_r, row_valid]


def generate_contours_from_dtm(
    dtm_path,
    utm_bbox,
    step_m=25.0,
    major_step_m=100.0,
    smooth_sigma=1.0,
    min_length_m=35.0,
    utm_epsg="EPSG:32632",
):
  dtm_files = _resolve_dtm_list(dtm_path)
  if not dtm_files:
    print(
        f"[WARNING] No DTM (.asc, .tif, .tiff) files found in '{dtm_path}'. "
        "Skipping contour line generation.",
        flush=True,
    )
    return gpd.GeoDataFrame(columns=["geometry"], crs=utm_epsg)

  target_crs = CRS.from_user_input(utm_epsg)
  xmin, ymin, xmax, ymax = utm_bbox.bounds
  pad_m = 150.0
  query_box_utm = box(xmin - pad_m, ymin - pad_m, xmax + pad_m, ymax + pad_m)

  inspected = []
  warned_empirical = set()
  for fp in dtm_files:
    try:
      info = _inspect_dtm_tile(fp)
      if info["crs"] is None:
        emp_msg = _check_empirical_utm_congruence(info, utm_epsg)
        if emp_msg and emp_msg not in warned_empirical:
          print(emp_msg, flush=True)
          warned_empirical.add(emp_msg)
      inspected.append(info)
    except Exception as exc:
      print(f"[WARNING] Skipping unreadable DTM file '{fp}': {exc}", flush=True)

  if not inspected:
    print(
        f"[WARNING] No valid DTM (.asc, .tif, .tiff) files could be read from '{dtm_path}'. "
        "Skipping contour line generation.",
        flush=True,
    )
    return gpd.GeoDataFrame(columns=["geometry"], crs=utm_epsg)

  src_tile_with_crs = next((t for t in inspected if t["crs"] is not None), None)
  src_crs = src_tile_with_crs["crs"] if src_tile_with_crs else None
  need_reproject = src_crs is not None and not _crs_matches_target(src_crs, target_crs)

  if need_reproject:
    to_src = Transformer.from_crs(target_crs, src_crs, always_xy=True).transform
    to_utm = Transformer.from_crs(src_crs, target_crs, always_xy=True).transform
    query_box_src = shp_transform(to_src, query_box_utm)
    src_label = src_crs.to_string() if src_crs.to_epsg() else src_crs.name
    crs_origin = src_tile_with_crs.get("crs_source") or "DTM metadata"
    print(
        f"DTM projection from {crs_origin} ({src_label}) differs from map ({utm_epsg}): "
        "reprojecting contours automatically...",
        flush=True,
    )
  else:
    to_utm = None
    query_box_src = query_box_utm

  valid_tiles = [t for t in inspected if t["bbox"].intersects(query_box_src)]

  if not valid_tiles:
    print(
        "[WARNING] Map bounding box is outside the extent of provided DTM files. "
        "Skipping contour line generation.",
        flush=True,
    )
    return gpd.GeoDataFrame(columns=["geometry"], crs=utm_epsg)

  valid_tiles.sort(key=lambda t: t["cs"], reverse=True)
  ref = valid_tiles[-1]

  if len(valid_tiles) > 1:
    names = ", ".join(os.path.basename(t["path"]) for t in reversed(valid_tiles))
    print(f"DTM mosaic from {len(valid_tiles)} tiles (grid {ref['cs']} m): {names}", flush=True)

  q_xmin, q_ymin, q_xmax, q_ymax = query_box_src.bounds
  cs = ref["cs"]
  c0_glob = int(math.floor((q_xmin - ref["x0"]) / cs))
  c1_glob = int(math.ceil((q_xmax - ref["x0"]) / cs))
  r0_glob = int(math.floor((ref["y_top"] - q_ymax) / cs))
  r1_glob = int(math.ceil((ref["y_top"] - q_ymin) / cs))

  xs = ref["x0"] + np.arange(c0_glob, c1_glob + 1, dtype=np.float64) * cs
  ys = ref["y_top"] - np.arange(r0_glob, r1_glob + 1, dtype=np.float64) * cs
  total_rows = ys.size
  total_cols = xs.size
  z_sub = np.full((total_rows, total_cols), np.nan, dtype=np.float64)

  for tile in valid_tiles:
    if tile.get("fmt") == "tif":
      _fill_tif_tile_into_mosaic(
          tile, q_xmin, q_ymin, q_xmax, q_ymax, ref, cs, c0_glob, r0_glob, z_sub
      )
    else:
      _fill_asc_tile_into_mosaic(
          tile, q_xmin, q_ymin, q_xmax, q_ymax, ref, cs, c0_glob, r0_glob, z_sub
      )

  if np.all(np.isnan(z_sub)):
    return gpd.GeoDataFrame(columns=["geometry"], crs=utm_epsg)

  raw_valid_mask = ~np.isnan(z_sub)
  is_partial_cov = False
  map_xmin, map_ymin, map_xmax, map_ymax = (
      shp_transform(to_src, utm_bbox).bounds if need_reproject else utm_bbox.bounds
  )
  in_map_x = (xs >= map_xmin) & (xs <= map_xmax)
  in_map_y = (ys >= map_ymin) & (ys <= map_ymax)
  if np.any(in_map_x) and np.any(in_map_y):
    z_map = z_sub[np.ix_(in_map_y, in_map_x)]
    cov_pct = 100.0 * float(np.count_nonzero(~np.isnan(z_map))) / float(z_map.size)
    if cov_pct < 98.0:
      is_partial_cov = True
      print(
          f"[WARNING] DTM coverage is partial ({cov_pct:.1f}% of map area covered): "
          "some DTM tiles/sectors may be missing.",
          flush=True,
      )

  # When DTM coverage is partial (e.g. national borders or missing tiles), erode
  # the valid data mask by 2 pixels so truncated raster edges never produce
  # artificial contour ripples or extrapolated fringes where elevation data ends.

  keep_mask = (
      binary_erosion(raw_valid_mask, iterations=2)
      if is_partial_cov
      else raw_valid_mask
  )

  if smooth_sigma and smooth_sigma > 0:
    z_zero = np.where(raw_valid_mask, z_sub, 0.0)
    w_blur = gaussian_filter(raw_valid_mask.astype(np.float64), sigma=smooth_sigma)
    z_blur = gaussian_filter(z_zero, sigma=smooth_sigma)
    with np.errstate(invalid="ignore", divide="ignore"):
      z_sub = np.where(keep_mask & (w_blur > 0.5), z_blur / w_blur, np.nan)
  elif is_partial_cov:
    z_sub = np.where(keep_mask, z_sub, np.nan)

  X, Y = np.meshgrid(xs, ys)
  z_min = float(np.nanmin(z_sub))
  z_max = float(np.nanmax(z_sub))
  lv_start = math.floor(z_min / step_m) * step_m
  lv_end = math.ceil(z_max / step_m) * step_m
  levels = np.arange(lv_start, lv_end + step_m * 0.5, step_m)
  levels = levels[(levels >= z_min) & (levels <= z_max)]

  if levels.size == 0:
    return gpd.GeoDataFrame(columns=["geometry"], crs=utm_epsg)

  fig_tmp, ax_tmp = plt.subplots()
  try:
    cs_set = ax_tmp.contour(X, Y, z_sub, levels=levels)
    records = []
    for idx_lv, elev in enumerate(cs_set.levels):
      elev_int = int(round(float(elev)))
      is_major = (elev_int % int(round(major_step_m))) == 0
      ext_type = "elevation_major" if is_major else "elevation_minor"

      segs = cs_set.allsegs[idx_lv]
      for seg in segs:
        if len(seg) < 2:
          continue
        ls = LineString(seg)
        if need_reproject and to_utm is not None:
          ls = shp_transform(to_utm, ls)
        if ls.is_empty or ls.length < min_length_m:
          continue
        if not ls.intersects(utm_bbox):
          continue
        records.append({
            "contour": "elevation",
            "contour_ext": ext_type,
            "ele": str(elev_int),
            "elevation": str(elev_int),
            "name": str(elev_int),
            "clean_name": str(elev_int),
            "geometry": ls,
        })
  finally:
    plt.close(fig_tmp)

  if not records:
    return gpd.GeoDataFrame(columns=["geometry"], crs=utm_epsg)

  return gpd.GeoDataFrame(records, crs=utm_epsg)
