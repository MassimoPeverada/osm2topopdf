import os
import tempfile
import time
import geopandas as gpd
import osmium
import osmium.osm.mutable as osm_mutable
import shapely.wkb as wkblib
from shapely.geometry import LineString, MultiLineString, MultiPolygon, Point, Polygon, box
from shapely.prepared import prep


def _print_bar(label, fraction):
  fraction = max(0.0, min(1.0, float(fraction)))
  filled = int(round(28 * fraction))
  bar = "#" * filled + "-" * (28 - filled)
  print(
      f"\r    {label}: [{bar}] {int(round(fraction * 100.0)):3d}%",
      end="",
      flush=True,
  )


def _preclip_fast(inosm_path, temp_path, min_lon, min_lat, max_lon, max_lat):
  margin_deg = 0.25
  ext_lon_min = min_lon - margin_deg
  ext_lon_max = max_lon + margin_deg
  ext_lat_min = min_lat - margin_deg
  ext_lat_max = max_lat + margin_deg

  total_size = max(1, os.path.getsize(inosm_path))
  bytes_per_obj = 9.0 if inosm_path.lower().endswith(".pbf") else 110.0
  est_objects = max(1.0, total_size / bytes_per_obj)

  _print_bar("Pre-clip Pass 1/2 (scanning)", 0.0)
  nodes_in_box = set()
  nearby_nodes = set()
  way_nodes = {}
  rel_members = {}
  count = 0
  last_print = time.monotonic()

  for obj in osmium.FileProcessor(inosm_path):
    count += 1
    if (count & 131071) == 0:
      now = time.monotonic()
      if now - last_print >= 30.0:
        last_print = now
        ratio = count / est_objects
        frac = min(0.99, ratio / (1.0 + 0.12 * ratio))
        _print_bar("Pre-clip Pass 1/2 (scanning)", frac)
    if obj.is_node():
      loc = obj.location
      if loc.valid():
        lon, lat = loc.lon, loc.lat
        if ext_lon_min <= lon <= ext_lon_max and ext_lat_min <= lat <= ext_lat_max:
          nid = obj.id
          nearby_nodes.add(nid)
          if min_lon <= lon <= max_lon and min_lat <= lat <= max_lat:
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
  _print_bar("Pre-clip Pass 1/2 (scanning)", 1.0)
  print("", flush=True)

  final_nodes = set(nodes_in_box)
  final_ways = {wid for wid, nids in way_nodes.items() if any(nid in final_nodes for nid in nids)}

  reverse_index = {}
  for rid, members in rel_members.items():
    for mtype, mref in members:
      reverse_index.setdefault((mtype, mref), []).append(rid)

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

  _print_bar("Pre-clip Pass 2/2 (C++ write)", 0.0)
  all_ids = final_nodes | final_ways | final_rels
  tot_write = max(1, len(all_ids))
  w_count = 0
  last_print_w = time.monotonic()

  writer = osmium.SimpleWriter(temp_path)
  try:
    for obj in osmium.FileProcessor(inosm_path).with_filter(
        osmium.filter.IdFilter(all_ids)
    ):
      w_count += 1
      if (w_count & 4095) == 0:
        now = time.monotonic()
        if now - last_print_w >= 30.0:
          last_print_w = now
          _print_bar("Pre-clip Pass 2/2 (C++ write)", min(0.99, w_count / tot_write))
      if obj.is_node() and obj.id in final_nodes and obj.location.valid():
        writer.add_node(obj)
      elif obj.is_way() and obj.id in final_ways:
        writer.add_way(obj)
      elif obj.is_relation() and obj.id in final_rels:
        writer.add_relation(obj)
  finally:
    writer.close()

  _print_bar("Pre-clip Pass 2/2 (C++ write)", 1.0)
  print("", flush=True)


def clip_with_pyosmium_fast2bound(
    file_in,
    file_out,
    xmin,
    ymin,
    xmax,
    ymax,
    utm_epsg,
    preclip_fn=None,
):
  """Ritaglia file_in e taglia geometricamente tutti gli elementi sul perimetro UTM/WGS84 esatto."""
  t0 = time.time()
  box_utm = gpd.GeoDataFrame(
      geometry=[box(xmin, ymin, xmax, ymax)],
      crs=utm_epsg,
  )
  min_lon, min_lat, max_lon, max_lat = [
      float(v) for v in box_utm.to_crs("EPSG:4326").total_bounds
  ]

  print(
      f"Starting pyosmium -fast2bound exact clip on '{file_in}' -> '{file_out}' "
      f"(lat: {min_lat:.5f}..{max_lat:.5f}, lon: {min_lon:.5f}..{max_lon:.5f})...",
      flush=True,
  )

  clip_bound = box(min_lon, min_lat, max_lon, max_lat)
  prepared_bound = prep(clip_bound)

  margin_deg = 0.02
  out_dir = os.path.dirname(os.path.abspath(file_out)) or "."
  fd, pre_temp = tempfile.mkstemp(
      prefix="fast2bound_pre_", suffix=".osm", dir=out_dir
  )
  os.close(fd)
  fd_out, out_temp = tempfile.mkstemp(
      prefix="fast2bound_out_",
      suffix=os.path.splitext(file_out)[1] or ".osm",
      dir=out_dir,
  )
  os.close(fd_out)

  try:
    if os.path.exists(pre_temp):
      os.remove(pre_temp)
    if os.path.exists(out_temp):
      os.remove(out_temp)

    print("  Step 1/4: Pre-clipping bounding area...", flush=True)
    if preclip_fn is not None:
      preclip_fn(file_in, pre_temp, xmin, ymin, xmax, ymax, utm_epsg)
    else:
      _preclip_fast(
          file_in,
          pre_temp,
          min_lon - margin_deg,
          min_lat - margin_deg,
          max_lon + margin_deg,
          max_lat + margin_deg,
      )

    wkbfab = osmium.geom.WKBFactory()
    nodes_dict = {}
    ways_list = []
    rels_list = []
    old_to_new_nodes = {}
    old_to_new_ways = {}
    old_to_new_rels = {}

    next_node_id = 1
    next_way_id = 1
    next_rel_id = 1

    def get_or_create_node(lon, lat, tags=None):
      nonlocal next_node_id
      key = (round(lon, 7), round(lat, 7))
      if key not in nodes_dict:
        nodes_dict[key] = {
            "id": next_node_id,
            "tags": dict(tags) if tags else {},
        }
        next_node_id += 1
      elif tags:
        nodes_dict[key]["tags"].update(tags)
      return nodes_dict[key]["id"]

    def add_way_from_coords(coords, tags=None):
      nonlocal next_way_id
      node_refs = [get_or_create_node(lon, lat) for lon, lat in coords]
      clean_refs = [node_refs[0]] + [
          n for i, n in enumerate(node_refs[1:]) if n != node_refs[i]
      ]
      if len(clean_refs) < 2:
        return None
      wid = next_way_id
      next_way_id += 1
      ways_list.append((wid, clean_refs, dict(tags) if tags else {}))
      return wid

    def add_polygon(poly, tags):
      nonlocal next_rel_id
      if len(poly.interiors) == 0:
        return add_way_from_coords(list(poly.exterior.coords), tags)
      members = []
      outer_id = add_way_from_coords(list(poly.exterior.coords))
      if outer_id:
        members.append(("w", outer_id, "outer"))
      for interior in poly.interiors:
        inner_id = add_way_from_coords(list(interior.coords))
        if inner_id:
          members.append(("w", inner_id, "inner"))
      if members:
        rel_tags = dict(tags)
        rel_tags["type"] = "multipolygon"
        rid = next_rel_id
        next_rel_id += 1
        rels_list.append((rid, members, rel_tags))
        return rid
      return None

    print("  Step 2/4: Clipping nodes and closed areas to exact bounds...", flush=True)
    for obj in osmium.FileProcessor(pre_temp):
      if obj.is_node() and obj.location.valid():
        if prepared_bound.covers(Point(obj.location.lon, obj.location.lat)):
          new_nid = get_or_create_node(
              obj.location.lon,
              obj.location.lat,
              obj.tags if len(obj.tags) > 0 else None,
          )
          old_to_new_nodes[obj.id] = new_nid

    processed_area_way_ids = set()
    for obj in osmium.FileProcessor(pre_temp).with_areas():
      if obj.is_area() and len(obj.tags) > 0:
        if obj.from_way():
          processed_area_way_ids.add(obj.orig_id())
        try:
          mpoly = wkblib.loads(wkbfab.create_multipolygon(obj), hex=True)
          clipped = mpoly.intersection(clip_bound)
          if clipped.is_empty:
            continue
          if isinstance(clipped, Polygon):
            add_polygon(clipped, obj.tags)
          elif isinstance(clipped, MultiPolygon):
            for poly in clipped.geoms:
              add_polygon(poly, obj.tags)
        except RuntimeError:
          pass

    print("  Step 3/4: Clipping open ways and remapping relations...", flush=True)
    for obj in osmium.FileProcessor(pre_temp).with_locations():
      if obj.is_way() and obj.id not in processed_area_way_ids:
        try:
          line = wkblib.loads(wkbfab.create_linestring(obj), hex=True)
          clipped = line.intersection(clip_bound)
          if clipped.is_empty:
            continue
          new_wids = []
          if isinstance(clipped, LineString):
            wid = add_way_from_coords(list(clipped.coords), obj.tags)
            if wid:
              new_wids.append(wid)
          elif isinstance(clipped, MultiLineString):
            for part in clipped.geoms:
              wid = add_way_from_coords(list(part.coords), obj.tags)
              if wid:
                new_wids.append(wid)
          if new_wids:
            old_to_new_ways[obj.id] = new_wids
        except RuntimeError:
          pass

    pending_super_rels = []
    for obj in osmium.FileProcessor(pre_temp):
      if obj.is_relation() and obj.tags.get("type") not in ("multipolygon", "boundary"):
        new_members = []
        has_sub_rels = False
        raw_members = [(m.type, m.ref, m.role) for m in obj.members]
        raw_tags = dict(obj.tags)
        for mtype, mref, mrole in raw_members:
          if mtype == "w" and mref in old_to_new_ways:
            for new_wid in old_to_new_ways[mref]:
              new_members.append(("w", new_wid, mrole))
          elif mtype == "n" and mref in old_to_new_nodes:
            new_members.append(("n", old_to_new_nodes[mref], mrole))
          elif mtype == "r":
            has_sub_rels = True
        if has_sub_rels:
          pending_super_rels.append((raw_members, raw_tags))
        elif new_members:
          rid = next_rel_id
          next_rel_id += 1
          rels_list.append((rid, new_members, raw_tags))
          old_to_new_rels[obj.id] = rid

    for raw_members, raw_tags in pending_super_rels:
      new_members = []
      for mtype, mref, mrole in raw_members:
        if mtype == "w" and mref in old_to_new_ways:
          for new_wid in old_to_new_ways[mref]:
            new_members.append(("w", new_wid, mrole))
        elif mtype == "n" and mref in old_to_new_nodes:
          new_members.append(("n", old_to_new_nodes[mref], mrole))
        elif mtype == "r" and mref in old_to_new_rels:
          new_members.append(("r", old_to_new_rels[mref], mrole))
      if new_members:
        rid = next_rel_id
        next_rel_id += 1
        rels_list.append((rid, new_members, raw_tags))
    print("  Step 4/4: Writing canonical OSM output...", flush=True)
    header = osmium.io.Header()
    header.add_box(
        osmium.osm.Box(
            osmium.osm.Location(min_lon, min_lat),
            osmium.osm.Location(max_lon, max_lat),
        )
    )
    writer = osmium.SimpleWriter(out_temp, header=header)
    try:
      for (lon, lat), data in sorted(nodes_dict.items(), key=lambda x: x[1]["id"]):
        writer.add_node(
            osm_mutable.Node(
                id=data["id"],
                location=osmium.osm.Location(lon, lat),
                tags=data["tags"],
            )
        )
      for wid, refs, tags in sorted(ways_list, key=lambda x: x[0]):
        writer.add_way(osm_mutable.Way(id=wid, nodes=refs, tags=tags))
      for rid, members, tags in sorted(rels_list, key=lambda x: x[0]):
        writer.add_relation(
            osm_mutable.Relation(id=rid, members=members, tags=tags)
        )
    finally:
      writer.close()

    if os.path.exists(file_out):
      os.remove(file_out)
    os.replace(out_temp, file_out)
    dt = time.time() - t0
    print(
        f"pyosmium -fast2bound clip completed in {dt:.1f}s: "
        f"{len(nodes_dict)} nodes, {len(ways_list)} ways, {len(rels_list)} relations saved to '{file_out}'.",
        flush=True,
    )
  finally:
    for p in (pre_temp, out_temp):
      if os.path.exists(p):
        try:
          os.remove(p)
        except OSError:
          pass