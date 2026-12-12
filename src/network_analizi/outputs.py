# -*- coding: utf-8 -*-
"""
Map Layer Generation & Visual Styling for Green Space Accessibility & Pedshed Analysis.
Author / Developer: Baran Adsuna (https://github.com/baranadsuna)
CRS Standard: EPSG:5253 (TUREF / TM30)
Dual Compatible: QGIS 3 & QGIS 4 / Qt5 & Qt6
"""
from __future__ import annotations

from typing import Any, Dict, List, Tuple

from qgis.core import (
    QgsCategorizedSymbolRenderer,
    QgsCoordinateTransform,
    QgsFeature,
    QgsFillSymbol,
    QgsGeometry,
    QgsLineSymbol,
    QgsMarkerSymbol,
    QgsPointXY,
    QgsRendererCategory,
    QgsSingleSymbolRenderer,
    QgsVectorLayer,
)

from . import i18n
from .compat import make_field
from .report import fmt_m

# Harmonious, high-readability cartographic palettes aligned with clean planning symbology
RAMP = ["#16a34a", "#65a30d", "#eab308", "#f97316", "#dc2626"]
ROUTE_RAMP = ["#10b981", "#84cc16", "#eab308", "#f97316", "#ef4444"]
TIME_RAMP = ["#10b981", "#06b6d4", "#f59e0b", "#f97316", "#ef4444"]
NO_ACCESS = "#dc2626"
NO_SNAP = "#9ca3af"

# Cartographic sizes (mm): facility points (schools, mosques, parks…) are drawn at 3,
# residential / demand points at 1, and network route lines at 0.5.
FROM_POINT_SIZE = "3"
TO_POINT_SIZE = "1"
ROUTE_LINE_WIDTH = "0.5"
# Pedshed threshold below which a facility is labelled Isolated (Leslie et al., 2007).
PEDSHED_MIN_PCT = 40.0


def threshold_colors(n: int, palette: List[str] | None = None) -> List[str]:
    pal = palette or RAMP
    if n <= 1:
        return [pal[0]]
    return [pal[int(round(i * (len(pal) - 1) / float(n - 1)))] for i in range(n)]


def class_labels(thresholds: List[float], lang: str = "en") -> Tuple[List[str], str, str]:
    labels, prev = [], 0.0
    for t in thresholds:
        if prev == 0.0:
            labels.append(f"0–{fmt_m(t)} m")
        else:
            labels.append(f"{fmt_m(prev)}–{fmt_m(t)} m")
        prev = t

    no_access_suffix = {
        "en": f"> {fmt_m(thresholds[-1])} m (Unreached)",
        "tr": f"> {fmt_m(thresholds[-1])} m (Erişim Dışı)",
        "zh": f"> {fmt_m(thresholds[-1])} 米 (不可达)",
        "es": f"> {fmt_m(thresholds[-1])} m (Sin acceso)",
        "id": f"> {fmt_m(thresholds[-1])} m (Di luar jangkauan)",
    }.get(lang, f"> {fmt_m(thresholds[-1])} m (Unreached)")

    no_snap_str = {
        "en": "Unsnapped to Road Network",
        "tr": "Ağa Bağlanamadı",
        "zh": "未吸附至路网",
        "es": "No conectado a la red",
        "id": "Tidak tersambung ke jalan",
    }.get(lang, "Unsnapped to Road Network")

    return labels, no_access_suffix, no_snap_str


def time_class_labels(
    minutes_list: List[float],
    thresholds_m: List[float],
    lang: str = "en",
) -> Tuple[List[str], str, str]:
    unit_min = {"en": "min", "tr": "dk", "zh": "分钟", "es": "min", "id": "mnt"}.get(lang, "min")
    labels, prev = [], 0.0
    for m, d_m in zip(minutes_list, thresholds_m):
        if prev == 0.0:
            labels.append(f"0–{fmt_m(m)} {unit_min} ({fmt_m(round(d_m))} m)")
        else:
            labels.append(f"{fmt_m(prev)}–{fmt_m(m)} {unit_min} ({fmt_m(round(d_m))} m)")
        prev = m

    last_m = fmt_m(minutes_list[-1]) if minutes_list else "?"
    no_access_suffix = {
        "en": f"> {last_m} min (Unreached)",
        "tr": f"> {last_m} dk (Erişim Dışı)",
        "zh": f"> {last_m} 分钟 (不可达)",
        "es": f"> {last_m} min (Sin acceso)",
        "id": f"> {last_m} mnt (Di luar jangkauan)",
    }.get(lang, f"> {last_m} min (Unreached)")

    _, _, no_snap_str = class_labels(thresholds_m or [500.0], lang=lang)
    return labels, no_access_suffix, no_snap_str


def _new_layer(geom_type: str, name: str, crs: Any, fields: List[Tuple[str, str]]) -> QgsVectorLayer:
    lyr = QgsVectorLayer(geom_type, name, "memory")
    lyr.setCrs(crs)
    lyr.dataProvider().addAttributes([make_field(n, k) for n, k in fields])
    lyr.updateFields()
    return lyr


def _fill(lyr: QgsVectorLayer, geoms_attrs: List[Tuple[QgsGeometry, List[Any]]], transform: Any) -> QgsVectorLayer:
    feats = []
    for geom, attrs in geoms_attrs:
        if geom is None or geom.isNull() or geom.isEmpty():
            continue
        g_copy = QgsGeometry(geom)
        if transform is not None:
            try:
                g_copy.transform(transform)
            except Exception:
                pass
        f = QgsFeature(lyr.fields())
        f.setGeometry(g_copy)
        f.setAttributes(attrs)
        feats.append(f)
    if feats:
        lyr.dataProvider().addFeatures(feats)
    lyr.updateExtents()
    return lyr


def _multi(g: QgsGeometry) -> QgsGeometry:
    if g is not None and not g.isNull() and not g.isMultipart():
        g.convertToMultiType()
    return g


def _point(x: float, y: float) -> QgsGeometry:
    return QgsGeometry.fromPointXY(QgsPointXY(x, y))


def _cap_status_label(canonical: str, lang: str = "en") -> str:
    key_map = {
        "within_capacity": "status_cap_within_cat",
        "overcapacity": "status_cap_over_cat",
        "unused": "status_cap_unused_cat",
        "unsnapped": "status_cap_unsnapped_cat",
        "unreached": "status_unreached_cat",
        "adequate": "status_adequate_cat",
        "inadequate": "status_inadequate_cat",
    }
    return i18n.tr(key_map.get(canonical, "status_well_connected"), lang)


def _make_bldg_poly_renderer(
    attr_name: str,
    labels: List[str],
    colors: List[str],
    none_lbl: str,
    nosnap_lbl: str | None = None,
) -> QgsCategorizedSymbolRenderer:
    poly_cats = []
    for lbl, col in zip(labels, colors):
        sym = QgsFillSymbol.createSimple(
            {"color": col, "outline_color": "#1e293b", "outline_width": "0.28"}
        )
        sym.setOpacity(0.65)
        poly_cats.append(QgsRendererCategory(lbl, sym, lbl))
    sym_none = QgsFillSymbol.createSimple(
        {"color": NO_ACCESS, "outline_color": "#1e293b", "outline_width": "0.25"}
    )
    sym_none.setOpacity(0.42)
    poly_cats.append(QgsRendererCategory(none_lbl, sym_none, none_lbl))
    if nosnap_lbl:
        sym_nosnap = QgsFillSymbol.createSimple(
            {"color": NO_SNAP, "outline_color": "#475569", "outline_width": "0.25"}
        )
        sym_nosnap.setOpacity(0.35)
        poly_cats.append(QgsRendererCategory(nosnap_lbl, sym_nosnap, nosnap_lbl))
    return QgsCategorizedSymbolRenderer(attr_name, poly_cats)


def _make_bldg_point_renderer(
    attr_name: str,
    labels: List[str],
    colors: List[str],
    none_lbl: str,
    nosnap_lbl: str | None = None,
) -> QgsCategorizedSymbolRenderer:
    cats = []
    for lbl, col in zip(labels, colors):
        cats.append(
            QgsRendererCategory(
                lbl,
                QgsMarkerSymbol.createSimple(
                    {
                        "name": "circle",
                        "color": col,
                        "size": TO_POINT_SIZE,
                        "outline_color": "#ffffff",
                        "outline_width": "0.1",
                    }
                ),
                lbl,
            )
        )
    cats.append(
        QgsRendererCategory(
            none_lbl,
            QgsMarkerSymbol.createSimple(
                {"name": "circle", "color": NO_ACCESS, "size": TO_POINT_SIZE, "outline_style": "no"}
            ),
            none_lbl,
        )
    )
    if nosnap_lbl:
        cats.append(
            QgsRendererCategory(
                nosnap_lbl,
                QgsMarkerSymbol.createSimple(
                    {"name": "circle", "color": NO_SNAP, "size": TO_POINT_SIZE, "outline_style": "no"}
                ),
                nosnap_lbl,
            )
        )
    return QgsCategorizedSymbolRenderer(attr_name, cats)


def build_layers(
    result: Dict[str, Any],
    params: Dict[str, Any],
    calc_crs: Any,
    project: Any,
    group_title: str,
    lang: str = "en",
) -> List[str]:
    """
    Generates clean, strictly isolated cartographic outputs per analysis mode:
      - route_access: From points (#2563eb) + Categorized Road Routes + Reached To Blocks (+ optional isochrones/circles).
      - capacity_only: ONLY From Capacity Status (Overcapacity Red / Within Capacity Green) + To Demand Adequacy (NO route lines/circles).
      - travel_time: Outward From points + 5/10/15-min Travel-Time Roads + Reached To Blocks + Non-overlapping Isochrones.
    """
    proj_crs = project.crs()
    ct = None
    if calc_crs.isValid() and proj_crs.isValid() and calc_crs != proj_crs:
        ct = QgsCoordinateTransform(calc_crs, proj_crs, project)
    out_crs = proj_crs if proj_crs.isValid() else calc_crs

    ths = result["thresholds"]
    stats = result.get("stats", {})
    mode = str(result.get("analysis_mode") or params.get("analysis_mode") or "route_access")
    is_time = mode == "travel_time"
    is_cap_only = mode == "capacity_only"
    time_mins = result.get("time_intervals_min") or params.get("time_intervals_min") or []
    cap_active = (
        (is_cap_only or mode == "network_capacity")
        and bool(stats.get("capacity_enabled"))
        and float(stats.get("total_capacity", 0.0) or 0.0) > 0.0
        and not is_time
    )

    if is_time and len(time_mins) == len(ths):
        colors = threshold_colors(len(ths), TIME_RAMP)
        labels, none_lbl, nosnap_lbl = time_class_labels(time_mins, ths, lang=lang)
        band_summary = " / ".join(f"{fmt_m(m)}" for m in time_mins) + (
            " dk" if lang == "tr" else " min"
        )
    else:
        colors = threshold_colors(len(ths), ROUTE_RAMP)
        labels, none_lbl, nosnap_lbl = class_labels(ths, lang=lang)
        band_summary = " / ".join(fmt_m(t) for t in ths) + " m"

    root = project.layerTreeRoot()
    group = root.insertGroup(0, group_title)
    created: List[str] = []

    def add_to_group(target_grp: Any, layer: QgsVectorLayer, visible: bool = True) -> None:
        project.addMapLayer(layer, False)
        node = target_grp.addLayer(layer)
        if node is not None and not visible:
            node.setItemVisibilityChecked(False)
        created.append(layer.name())

    # ==================================================================
    # 0. TOP LAYER: From (Origin) Layer — Always Placed First (created[0])
    # ==================================================================
    park_geoms = result.get("park_geoms", {})
    allocations = result.get("allocations", {})
    if park_geoms and allocations:
        fac_fields = [
            ("From_ID", "int"),
            ("Name", "string"),
            ("Area_m2", "double"),
            ("Capacity", "double"),
            ("Assigned_P", "double"),
            ("Load_Ratio", "double"),
            ("Load_Pct", "double"),
            ("Cap_Diff", "double"),
            ("Cap_Status", "string"),
            ("Served_To", "int"),
            ("Mean_Dist", "double"),
            ("FCA_Dem", "double"),
            ("FCA_R", "double"),
            ("Pedshed_Pct", "double"),
        ]
        fac_ped = stats.get("fac_pedshed") or {}
        if is_cap_only or cap_active:
            layer_name = i18n.tr("layer_cap_from_name", lang)
        elif is_time:
            layer_name = i18n.tr("layer_origin_tt_name", lang)
        else:
            layer_name = i18n.tr("layer_parks_summary_name", lang)

        pt_rows = []
        poly_rows = []
        for pid, data in allocations.items():
            geom = park_geoms.get(pid)
            if geom and not geom.isEmpty():
                p_area_m2 = round(float(data.get("area_m2", 0.0)), 1)
                blds_cnt = int(data.get("buildings", 0))
                mean_d = data.get("mean_dist")
                served_pop = round(float(data.get("weight", 0.0)), 1)
                cap_val = data.get("capacity")
                load_r = data.get("load_ratio")
                load_pct = data.get("load_pct")
                cap_diff = data.get("cap_diff")
                canonical_st = data.get("cap_status") or (
                    "within_capacity" if blds_cnt > 0 else "unused"
                )
                ped = fac_ped.get(pid)
                if cap_active:
                    status_str = _cap_status_label(canonical_st, lang)
                elif ped is not None:
                    # Isolated = facility's own pedshed ratio below 40% (not "no destination reached").
                    status_str = i18n.tr("status_well_connected" if ped >= PEDSHED_MIN_PCT else "status_isolated", lang)
                else:
                    status_str = ""
                row_attrs = [
                    pid,
                    str(data.get("name") or f"#{pid}"),
                    p_area_m2,
                    None if cap_val is None else round(float(cap_val), 1),
                    served_pop,
                    None if load_r is None else round(float(load_r), 3),
                    None if load_pct is None else round(float(load_pct), 1),
                    None if cap_diff is None else round(float(cap_diff), 1),
                    status_str,
                    blds_cnt,
                    None if mean_d is None else round(float(mean_d), 1),
                    round(float(data.get("catchment_demand", 0.0)), 1),
                    round(float(data.get("supply_ratio_r", 0.0)), 5),
                    ped,
                ]
                c = geom.centroid()
                if c and not c.isEmpty():
                    pt = c.asPoint()
                    pt_rows.append((_point(pt.x(), pt.y()), list(row_attrs)))
                if geom.area() > 0:
                    poly_rows.append((_multi(QgsGeometry(geom)), list(row_attrs)))

        cap_specs = (
            ("within_capacity", "22,163,74,155", "#15803d", "0.55", "#16a34a", FROM_POINT_SIZE),
            ("overcapacity", "220,38,38,165", "#991b1b", "0.75", "#dc2626", FROM_POINT_SIZE),
            ("unused", "100,116,139,120", "#475569", "0.45", "#64748b", FROM_POINT_SIZE),
            ("unsnapped", "203,213,225,95", "#64748b", "0.40", "#cbd5e1", FROM_POINT_SIZE),
        )

        if pt_rows:
            pt_lyr = _new_layer("Point", layer_name, out_crs, fac_fields)
            _fill(pt_lyr, pt_rows, ct)
            if cap_active:
                cats_pt = []
                for canon, _fcol, _ecol, _ew, mcol, msize in cap_specs:
                    lbl = _cap_status_label(canon, lang)
                    cats_pt.append(
                        QgsRendererCategory(
                            lbl,
                            QgsMarkerSymbol.createSimple(
                                {
                                    "name": "circle",
                                    "color": mcol,
                                    "size": msize,
                                    "outline_color": "#ffffff",
                                    "outline_width": "0.4",
                                }
                            ),
                            lbl,
                        )
                    )
                pt_lyr.setRenderer(QgsCategorizedSymbolRenderer("Cap_Status", cats_pt))
            else:
                sym_pt = QgsMarkerSymbol.createSimple(
                    {
                        "name": "circle",
                        "color": "#2563eb",
                        "size": FROM_POINT_SIZE,
                        "outline_color": "#ffffff",
                        "outline_width": "0.4",
                    }
                )
                pt_lyr.setRenderer(QgsSingleSymbolRenderer(sym_pt))
            project.addMapLayer(pt_lyr, False)
            group.insertLayer(0, pt_lyr)
            created.insert(0, pt_lyr.name())

        if poly_rows:
            poly_lyr = _new_layer("MultiPolygon", f"{layer_name} (Polygon)", out_crs, fac_fields)
            _fill(poly_lyr, poly_rows, ct)
            if cap_active:
                cats_poly = []
                for canon, fcol, ecol, ew, _mcol, _msize in cap_specs:
                    lbl = _cap_status_label(canon, lang)
                    cats_poly.append(
                        QgsFillSymbol.createSimple(
                            {"color": fcol, "outline_color": ecol, "outline_width": ew}
                        )
                    )
                    # attach category
                    cats_poly[-1] = QgsRendererCategory(lbl, cats_poly[-1], lbl)
                poly_lyr.setRenderer(QgsCategorizedSymbolRenderer("Cap_Status", cats_poly))
            else:
                sym_poly = QgsFillSymbol.createSimple(
                    {"color": "#3b82f6", "outline_color": "#1d4ed8", "outline_width": "0.6"}
                )
                sym_poly.setOpacity(0.40)
                poly_lyr.setRenderer(QgsSingleSymbolRenderer(sym_poly))
            project.addMapLayer(poly_lyr, False)
            group.insertLayer(1 if pt_rows else 0, poly_lyr)
            created.insert(1 if pt_rows else 0, poly_lyr.name())

    blds = result.get("buildings", [])
    bldg_geoms = result.get("bldg_geoms", {})
    bldg_metrics = result.get("building_metrics", {})

    # ==================================================================
    # BRANCH A: CAPACITY ONLY (No road routes, no isochrones, no circles)
    # ==================================================================
    if is_cap_only:
        if blds:
            cap_b_fields = [
                ("To_ID", "int"),
                ("From_ID", "int"),
                ("Area_m2", "double"),
                ("Population", "double"),
                ("Dist_m", "double"),
                ("FCA_Score", "double"),
                ("Cap_Status", "string"),
            ]
            c_pt_rows = []
            c_poly_rows = []
            for bid, x, y, w, cost, lab, snap in blds:
                bm = bldg_metrics.get(bid, {})
                b_area = float(bm.get("area_m2", 0.0) or 0.0)
                fca_sc = float(bm.get("fca_score", 0.0) or 0.0)
                fac_canon = bm.get("fac_status") or (
                    "unsnapped" if snap is None else ("unreached" if cost is None else "within_capacity")
                )
                st_lbl = _cap_status_label(fac_canon, lang)
                attrs = [
                    bid,
                    lab,
                    round(b_area, 1),
                    round(float(w), 2),
                    None if cost is None else round(cost, 1),
                    round(fca_sc, 5),
                    st_lbl,
                ]
                c_pt_rows.append((_point(x, y), list(attrs)))
                if bid in bldg_geoms:
                    bg = bldg_geoms[bid]
                    if bg is not None and not bg.isEmpty():
                        c_poly_rows.append((_multi(QgsGeometry(bg)), list(attrs)))

            cap_to_specs = (
                ("adequate", "16,185,129,145", "#059669", "0.35", "#10b981", TO_POINT_SIZE),
                ("inadequate", "239,68,68,155", "#dc2626", "0.45", "#ef4444", TO_POINT_SIZE),
                ("unreached", "249,115,22,115", "#c2410c", "0.35", "#f97316", TO_POINT_SIZE),
                ("unsnapped", "156,163,175,90", "#64748b", "0.30", "#9ca3af", TO_POINT_SIZE),
            )
            to_cap_name = i18n.tr("layer_cap_to_name", lang)
            if c_poly_rows:
                to_poly_lyr = _new_layer("MultiPolygon", to_cap_name, out_crs, cap_b_fields)
                _fill(to_poly_lyr, c_poly_rows, ct)
                cats = [
                    QgsRendererCategory(
                        _cap_status_label(cn, lang),
                        QgsFillSymbol.createSimple({"color": fc, "outline_color": ec, "outline_width": ew}),
                        _cap_status_label(cn, lang),
                    )
                    for cn, fc, ec, ew, _mc, _ms in cap_to_specs
                ]
                to_poly_lyr.setRenderer(QgsCategorizedSymbolRenderer("Cap_Status", cats))
                add_to_group(group, to_poly_lyr, visible=True)
            else:
                to_pt_lyr = _new_layer("Point", to_cap_name, out_crs, cap_b_fields)
                _fill(to_pt_lyr, c_pt_rows, ct)
                cats = [
                    QgsRendererCategory(
                        _cap_status_label(cn, lang),
                        QgsMarkerSymbol.createSimple(
                            {"name": "circle", "color": mc, "size": ms, "outline_color": "#ffffff", "outline_width": "0.1"}
                        ),
                        _cap_status_label(cn, lang),
                    )
                    for cn, _fc, _ec, _ew, mc, ms in cap_to_specs
                ]
                to_pt_lyr.setRenderer(QgsCategorizedSymbolRenderer("Cap_Status", cats))
                add_to_group(group, to_pt_lyr, visible=True)

        if params.get("add_debug", False):
            _add_debug_group(result, params, out_crs, ct, group, add_to_group, lang)
        return created

    # ==================================================================
    # BRANCH B: ROUTE ACCESS & TRAVEL-TIME (Clean Routes & Reached Blocks)
    # ==================================================================
    grp_route_title = i18n.tr(
        "subgroup_tt_route_name" if is_time else "subgroup_route_name", lang, band_summary
    )
    grp_route = group.addGroup(grp_route_title)

    # 1A. Clipped Non-Overlapping Service Route Bands (Single MultiLineString Layer)
    prev_road_geoms: Dict[Any, QgsGeometry] = {}
    road_band_rows = []
    for t, col, lbl in zip(ths, colors, labels):
        pcs = result.get("service", {}).get(t, [])
        for rid, g, cost, lab in pcs:
            if g is None or g.isEmpty():
                continue
            disp_g = QgsGeometry(g)
            if rid in prev_road_geoms:
                try:
                    diff_g = disp_g.difference(prev_road_geoms[rid])
                    if diff_g is None or diff_g.isEmpty():
                        prev_road_geoms[rid] = QgsGeometry(g)
                        continue
                    disp_g = diff_g
                except Exception:
                    pass
            prev_road_geoms[rid] = QgsGeometry(g)
            road_band_rows.append(
                (_multi(disp_g), [rid, float(t), lbl, None if cost is None else round(cost, 1), lab])
            )

    if road_band_rows:
        route_lyr_name = i18n.tr(
            "layer_tt_roads_name" if is_time else "layer_route_lines_name", lang
        )
        route_lyr = _new_layer(
            "MultiLineString",
            route_lyr_name,
            out_crs,
            [
                ("Road_ID", "int"),
                ("Threshold_m", "double"),
                ("Band", "string"),
                ("Dist_m", "double"),
                ("From_ID", "int"),
            ],
        )
        _fill(route_lyr, road_band_rows, ct)
        road_cats = [
            QgsRendererCategory(
                lbl,
                QgsLineSymbol.createSimple(
                    {"line_color": col, "line_width": ROUTE_LINE_WIDTH, "capstyle": "round", "joinstyle": "round"}
                ),
                lbl,
            )
            for lbl, col in zip(labels, colors)
        ]
        route_lyr.setRenderer(QgsCategorizedSymbolRenderer("Band", road_cats))
        add_to_group(grp_route, route_lyr, visible=True)

    # 1B. Destination (To) Blocks / Buildings
    if blds:
        spd = stats.get("speed_mps") or (4.8 * 1000.0 / 3600.0)
        b_fields = [
            ("To_ID", "int"),
            ("From_ID", "int"),
            ("Area_m2", "double"),
            ("Dist_m", "double"),
            ("Time_min", "double"),
            ("Class", "string"),
            ("Snap_m", "double"),
        ]
        if is_time and len(time_mins) == len(ths):
            for m in time_mins:
                b_fields.append((f"Reach_{fmt_m(m)}min", "int"))
        else:
            for t in ths:
                b_fields.append((f"Reach_{fmt_m(t)}m", "int"))

        pt_rows = []
        poly_rows = []
        for bid, x, y, _w, cost, lab, snap in blds:
            if snap is None:
                cls = nosnap_lbl
            elif cost is None:
                cls = none_lbl
            else:
                cls = none_lbl
                for t, lbl in zip(ths, labels):
                    if cost <= t:
                        cls = lbl
                        break
            bm = bldg_metrics.get(bid, {})
            b_area = float(bm.get("area_m2", 0.0) or 0.0)
            attrs = [
                bid,
                lab,
                round(b_area, 1),
                None if cost is None else round(cost, 1),
                None if (cost is None or not spd) else round(cost / spd / 60.0, 1),
                cls,
                None if snap is None else round(snap, 1),
            ]
            attrs += [1 if (cost is not None and cost <= t) else 0 for t in ths]
            pt_rows.append((_point(x, y), list(attrs)))
            if bid in bldg_geoms:
                bg = bldg_geoms[bid]
                if bg is not None and not bg.isEmpty():
                    poly_rows.append((_multi(QgsGeometry(bg)), list(attrs)))

        if poly_rows:
            poly_bldg_name = i18n.tr(
                "layer_tt_dest_poly_name" if is_time else "layer_bldgs_poly_name", lang
            )
            poly_bldg_lyr = _new_layer("MultiPolygon", poly_bldg_name, out_crs, b_fields)
            _fill(poly_bldg_lyr, poly_rows, ct)
            poly_bldg_lyr.setRenderer(_make_bldg_poly_renderer("Class", labels, colors, none_lbl, nosnap_lbl))
            add_to_group(grp_route, poly_bldg_lyr, visible=True)

        pt_bldg_name = i18n.tr("layer_tt_dest_pt_name" if is_time else "layer_bldgs_name", lang)
        pt_bldg_lyr = _new_layer("Point", pt_bldg_name, out_crs, b_fields)
        _fill(pt_bldg_lyr, pt_rows, ct)
        pt_bldg_lyr.setRenderer(_make_bldg_point_renderer("Class", labels, colors, none_lbl, nosnap_lbl))
        add_to_group(grp_route, pt_bldg_lyr, visible=(not poly_rows))

    # ==================================================================
    # 2. SUBGROUP 2 (Optional): Non-Overlapping Isochrones & Circles
    # ==================================================================
    polygons_dict = result.get("polygons", {}) if params.get("generate_polygons", True) else {}
    circles_dict = result.get("circles", {}) if params.get("generate_circles", True) else {}
    if polygons_dict or circles_dict:
        grp_catch_title = i18n.tr(
            "subgroup_tt_iso_name" if is_time else "subgroup_catchment_name", lang, band_summary
        )
        grp_catch = group.addGroup(grp_catch_title)

        if polygons_dict:
            prev_iso_geom = None
            ring_items = []
            for idx_b, (t, col, lbl) in enumerate(zip(ths, colors, labels)):
                if t in polygons_dict:
                    geom, area_m2 = polygons_dict[t]
                    disp_geom = QgsGeometry(geom)
                    if prev_iso_geom is not None:
                        try:
                            diff = disp_geom.difference(prev_iso_geom)
                            if diff is not None and not diff.isEmpty():
                                disp_geom = diff
                        except Exception:
                            pass
                    prev_iso_geom = QgsGeometry(geom)
                    mins_v = time_mins[idx_b] if (is_time and idx_b < len(time_mins)) else None
                    ring_items.append((disp_geom, float(t), mins_v, lbl, col, round(area_m2 / 10000.0, 2)))

            if ring_items:
                iso_rows = [
                    (_multi(g), [t_v, m_v, lbl, area_ha])
                    for g, t_v, m_v, lbl, _col, area_ha in reversed(ring_items)
                ]
                iso_cats = []
                for _g, _t_v, _m_v, lbl, col, _area_ha in ring_items:
                    sym_iso = QgsFillSymbol.createSimple(
                        {"color": col, "outline_color": col, "outline_width": "0.4"}
                    )
                    sym_iso.setOpacity(0.36)
                    iso_cats.append(QgsRendererCategory(lbl, sym_iso, lbl))
                iso_lyr_name = i18n.tr(
                    "layer_tt_iso_name" if is_time else "layer_isochrones_name", lang, band_summary
                )
                iso_lyr = _new_layer(
                    "MultiPolygon",
                    iso_lyr_name,
                    out_crs,
                    [("Threshold_m", "double"), ("Minutes", "double"), ("Band", "string"), ("Area_ha", "double")],
                )
                _fill(iso_lyr, iso_rows, ct)
                iso_lyr.setRenderer(QgsCategorizedSymbolRenderer("Band", iso_cats))
                add_to_group(grp_catch, iso_lyr, visible=True)

        if circles_dict:
            circ_rows = []
            circ_cats = []
            for t, col, lbl in zip(ths, colors, labels):
                if t in circles_dict:
                    geom, circ_m2 = circles_dict[t]
                    circ_rows.append((_multi(QgsGeometry(geom)), [float(t), lbl, round(circ_m2 / 10000.0, 2)]))
                    sym_c = QgsFillSymbol.createSimple(
                        {
                            "color": "0,0,0,0",
                            "outline_color": col,
                            "outline_width": "0.75",
                            "outline_style": "dash",
                        }
                    )
                    circ_cats.append(QgsRendererCategory(lbl, sym_c, lbl))
            if circ_rows:
                circ_lyr_name = i18n.tr("layer_circles_name", lang, band_summary)
                circ_lyr = _new_layer(
                    "MultiPolygon",
                    circ_lyr_name,
                    out_crs,
                    [("Threshold_m", "double"), ("Band", "string"), ("Area_ha", "double")],
                )
                _fill(circ_lyr, circ_rows, ct)
                circ_lyr.setRenderer(QgsCategorizedSymbolRenderer("Band", circ_cats))
                add_to_group(grp_catch, circ_lyr, visible=True)

    # ==================================================================
    # 3. SUBGROUP 3 (OPTIONAL): Audit & Debug Layers
    # ==================================================================
    if params.get("add_debug", False):
        _add_debug_group(result, params, out_crs, ct, group, add_to_group, lang)

    return created


def _add_debug_group(
    result: Dict[str, Any],
    params: Dict[str, Any],
    out_crs: Any,
    ct: Any,
    group: Any,
    add_to_group: Any,
    lang: str,
) -> None:
    has_debug = bool(
        result.get("building_connectors") or result.get("bridges") or result.get("access_points")
    )
    if not has_debug:
        return
    grp_extra = group.addGroup(i18n.tr("subgroup_extra_name", lang))
    grp_extra.setExpanded(False)

    if result.get("building_connectors"):
        conn_rows = []
        for bid, _cx, _cy, fx, fy, qx, qy, cost, lab, snap_d in result["building_connectors"]:
            if snap_d is not None and snap_d > 0.05:
                conn_rows.append((
                    QgsGeometry.fromPolylineXY([QgsPointXY(fx, fy), QgsPointXY(qx, qy)]),
                    [bid, lab, None if cost is None else round(cost, 1), round(snap_d, 1)],
                ))
        if conn_rows:
            lyr = _new_layer(
                "LineString",
                i18n.tr("layer_connectors_name", lang),
                out_crs,
                [("To_ID", "int"), ("From_ID", "int"), ("Dist_m", "double"), ("Snap_m", "double")],
            )
            _fill(lyr, conn_rows, ct)
            lyr.setRenderer(
                QgsSingleSymbolRenderer(
                    QgsLineSymbol.createSimple(
                        {"line_color": "#c2410c", "line_width": "0.7", "line_style": "dot"}
                    )
                )
            )
            add_to_group(grp_extra, lyr, visible=False)

    if result.get("bridges"):
        lyr = _new_layer(
            "LineString",
            i18n.tr("layer_bridges_name", lang),
            out_crs,
            [("Length_m", "double"), ("Bridge_Type", "string")],
        )
        rows = [
            (
                QgsGeometry.fromPolylineXY([QgsPointXY(x1, y1), QgsPointXY(x2, y2)]),
                [round(L, 2), "node-node" if kind == "node" else "T-junction"],
            )
            for x1, y1, x2, y2, L, kind in result["bridges"]
        ]
        _fill(lyr, rows, ct)
        lyr.setRenderer(
            QgsSingleSymbolRenderer(
                QgsLineSymbol.createSimple(
                    {"line_color": "#d97706", "line_width": "1.3", "line_style": "dash"}
                )
            )
        )
        add_to_group(grp_extra, lyr, visible=False)

    if result.get("access_points"):
        lyr = _new_layer(
            "Point",
            i18n.tr("layer_access_points_name", lang),
            out_crs,
            [("From_ID", "int"), ("Snap_m", "double")],
        )
        rows = [
            (_point(px, py), [pid, round(off, 1)])
            for pid, px, py, off in result["access_points"]
        ]
        _fill(lyr, rows, ct)
        lyr.setRenderer(
            QgsSingleSymbolRenderer(
                QgsMarkerSymbol.createSimple(
                    {
                        "name": "circle",
                        "color": "#3b82f6",
                        "size": "3.2",
                        "outline_color": "#ffffff",
                        "outline_width": "0.5",
                    }
                )
            )
        )
        add_to_group(grp_extra, lyr, visible=False)
